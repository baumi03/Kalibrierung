import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

import calibrate_geom
import calibrate_radio
from calibrate_geom import (CAD_TO_CV, cad_values, check_overlay_distance, estimate_pose, fixed_extrinsics,
                            geometry_failures, imu_alignment, intrinsics, laser_band, overlay_poses, overlay_target,
                            reprojection, target_model, triangulated_depth, undistort)
from calibrate_radio import flat_field_delta, offset_for, usable_frames, warmup
from calibration import digest, load_yaml, session_inputs, write_yaml
from install_calibration import validate
from lab_capture import stereo_pairs

HERE = Path(__file__).resolve().parent
GOOD_METRICS = dict(cam_left_reproj_rms_px=0.3, cam_right_reproj_rms_px=0.3, stereo_reproj_rms_px=0.3,
                    epipolar_error_px=0.3, baseline_mm=90.2, cad_baseline_mm=90.0, depth_error_pct_3m=1.0,
                    depth_error_pct_5m=3.0, lwir_reproj_rms_px=0.7, overlay_rms_px=1.0,
                    imu_gravity_rms_deg=0.2)
K_RGB = np.array([[1000., 0, 960], [0, 1000, 540], [0, 0, 1]])
RGB_SIZE = (1920, 1080)


def synthetic_stereo(translation, noise_px=0.0, poses=25, seed=7):
    """Project a chessboard into two pinhole cameras: right = left + translation (OpenCV convention)."""
    rng = np.random.default_rng(seed)
    _, model = target_model({"pattern": [9, 6], "spacing_mm": 25}, False)
    left, right = [], []
    for _ in range(poses):
        rotation = Rotation.from_euler("xyz", rng.uniform(-25, 25, size=3), degrees=True).as_rotvec()
        position = np.array([*rng.uniform(-0.15, 0.15, size=2), rng.uniform(0.65, 2.5)])
        for collection, offset in ((left, np.zeros(3)), (right, np.asarray(translation))):
            pixels, _ = cv2.projectPoints(model, rotation, position + offset, K_RGB, np.zeros(5))
            collection.append((pixels + rng.normal(0, noise_px, pixels.shape)).astype(np.float32))
    objects = [model] * poses
    return (objects, left, right, intrinsics(objects, left, RGB_SIZE, "plumb_bob"),
            intrinsics(objects, right, RGB_SIZE, "plumb_bob"))


class CalibrationTests(unittest.TestCase):
    def test_sensor_timestamp_pairs(self):
        period = 33_333_333
        left = [(period * index, index >= 2) for index in range(30)]
        right = [(period * index + 320_000, index >= 3) for index in range(30)]
        pairs = list(stereo_pairs(left, right))
        self.assertEqual(pairs[0], (3, 3, period * 3, 320_000))
        self.assertEqual(len(pairs), 27)

    def test_stereo_and_mixed_resolution_extrinsics(self):
        rng = np.random.default_rng(42)
        size = (1920, 1080)
        per_camera = [(np.array([[1000., 0, 950], [0, 1001, 540], [0, 0, 1]]), np.zeros(5)),
                      (np.array([[1002., 0, 960], [0, 998, 535], [0, 0, 1]]), np.zeros(5)),
                      (np.array([[220., 0, 128], [0, 224, 96], [0, 0, 1]]), np.zeros(5))]
        _, model = target_model({"pattern": [9, 6], "spacing_mm": 25}, False)
        stereo_translation = np.array([-0.09, 0, 0])
        thermal_translation = np.array([-0.05, 0.02, -0.006])
        thermal_rotation = Rotation.from_euler("xyz", [2, 3, -2], degrees=True)
        samples = [[], [], []]
        for _ in range(25):
            r = Rotation.from_euler("xyz", rng.uniform(-25, 25, size=3), degrees=True)
            t = np.array([*rng.uniform(-0.15, 0.15, size=2), rng.uniform(0.65, 2.5)])
            poses = [(r, t), (r, t + stereo_translation),
                     (thermal_rotation * r, thermal_rotation.apply(t) + thermal_translation)]
            for collection, (rotation, position), camera in zip(samples, poses, per_camera):
                pixels, _ = cv2.projectPoints(model, rotation.as_rotvec(), position, *camera)
                collection.append(pixels)
        objects = [model] * len(samples[0])
        left, right, thermal = [intrinsics(objects, points, resolution, "plumb_bob")
                                for points, resolution in zip(samples, (size, size, (256, 192)))]
        for target, solution, expected_rotation, expected_translation in (
                (samples[1], right, np.eye(3), stereo_translation),
                (samples[2], thermal, thermal_rotation.as_matrix(), thermal_translation)):
            error, rotation, translation = fixed_extrinsics(objects, samples[0], target, left, solution, size)
            self.assertLess(error, 0.01)
            np.testing.assert_allclose(rotation, expected_rotation, atol=0.001)
            np.testing.assert_allclose(translation, expected_translation, atol=0.0001)

    def test_imu_pose_rotation_and_degenerate_input(self):
        pose_angles = [(0, 0), (30, 0), (-30, 0), (0, 30), (0, -30), (30, 30)]
        imu = Rotation.from_euler("xz", pose_angles, degrees=True).apply([0, 1, 0])
        expected = Rotation.from_euler("xyz", [17, -8, 32], degrees=True)
        matrix, error = imu_alignment(expected.apply(imu), imu)
        self.assertLess(error, 0.01)
        np.testing.assert_allclose(matrix, expected.as_matrix(), atol=1e-8)
        with self.assertRaises(ValueError):
            imu_alignment(np.tile(imu[0], (6, 1)), np.tile(imu[0], (6, 1)))

    def test_fisheye_rgb_and_pinhole_thermal(self):
        rng = np.random.default_rng(41)
        size = (1920, 1080)
        _, model = target_model({"pattern": [9, 6], "spacing_mm": 30}, False)
        k_rgb = np.array([[750., 0, 950], [0, 747, 545], [0, 0, 1]])
        k_thermal = np.array([[220., 0, 128], [0, 218, 97], [0, 0, 1]])
        d_rgb = np.array([0.1, -0.02, 0.003, 0.001])
        d_thermal = np.zeros(5)
        relative = np.array([-0.09, 0, 0])
        left, right, thermal = [], [], []
        for _ in range(18):
            rotation = rng.uniform(-0.3, 0.3, size=3)
            translation = np.array([*rng.uniform(-0.35, 0.35, size=2), rng.uniform(0.6, 1.4)])
            object_points = model.reshape(-1, 1, 3)
            left.append(cv2.fisheye.projectPoints(object_points, rotation, translation, k_rgb, d_rgb)[0])
            right.append(cv2.fisheye.projectPoints(object_points, rotation, translation + relative, k_rgb, d_rgb)[0])
            thermal.append(cv2.projectPoints(model, rotation, translation + relative, k_thermal, d_thermal)[0])
        objects = [model] * len(left)
        rgb = intrinsics(objects, left, size, "kannala_brandt")
        self.assertLess(rgb[0], 0.01)
        for images, camera in ((right, (0, k_rgb, d_rgb)), (thermal, (0, k_thermal, d_thermal))):
            error, rotation, translation = fixed_extrinsics(objects, left, images, rgb, camera, size)
            self.assertLess(error, 0.01)
            np.testing.assert_allclose(rotation, np.eye(3), atol=0.001)
            np.testing.assert_allclose(translation, relative, atol=0.0001)
        self.assertEqual(undistort(left[0], rgb).shape, left[0].shape)
        self.assertGreater(estimate_pose(model, left[0], rgb)[1][2], 0)

    def test_radiometry_duplicate_window_and_offset(self):
        frames = np.array([4, 5, 8, 8, 8, 9, 10, 11, 12, 13])[:, None, None]
        self.assertEqual(np.flatnonzero(usable_frames(frames)).tolist(), [0, 1, 8, 9])
        timestamps = np.arange(8000, dtype=np.int64) * 40_000_000
        self.assertEqual(warmup(timestamps, np.full(8000, 22.0)), (300_000_000_000, 0.0))
        with self.assertRaises(ValueError):
            warmup(timestamps[::2], np.full(4000, 22.0))
        self.assertEqual(offset_for([20, 30], [18, 28], True), (2.0, 0.0, True))
        self.assertFalse(offset_for([20, 30], [16, 26], True)[2])
        self.assertFalse(offset_for([20, 30], [18, 28], False)[2])

    def test_qa_rejects_failed_or_mismatched_configuration(self):
        profile = dict(width=1920, height=1080, fps=30, left_camera_index=0, right_camera_index=1)
        angle = 1e-6
        matrix = [[math.cos(angle), -math.sin(angle), 0.0],
                  [math.sin(angle), math.cos(angle), 0.0], [0.0, 0.0, 1.0]]
        artifact = dict(schema_version=1, rig_version="HALO_V5.2", qa_status="PASS",
                        qa_status_geom="PASS", qa_status_radio="PASS", capture_profile=profile,
                        coordinate_frame="native_optical_left", image_rotation_degrees=180,
                        imu_bno085={"R_left_from_imu": matrix})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "calibration_v5.yaml"
            write_yaml(path, artifact)
            self.assertEqual(validate(load_yaml(path), profile, 180), matrix)
            match = re.search(r"R_left_from_imu\s*:\s*(\[\s*\[.*?\]\s*\])", path.read_text(), re.DOTALL)
            self.assertIsNotNone(match)
            self.assertEqual(json.loads(match.group(1)), matrix)
            routing = os.environ.get("HALO_ROUTING_BIN")
            if routing:
                result = subprocess.check_output(
                    [sys.executable, "-c",
                     "import pathlib, sys; sys.path.insert(0,sys.argv[1]); "
                     "from upload_sessions import load_r_left_from_imu; "
                     "print(load_r_left_from_imu(pathlib.Path(sys.argv[2])))",
                     routing, str(path)], text=True)
                self.assertEqual(json.loads(result), matrix)
        with self.assertRaises(ValueError):
            validate(artifact, profile, 0)
        artifact["qa_status_radio"] = "FAIL"
        with self.assertRaises(ValueError):
            validate(artifact, profile, 180)

    def test_laser_depth_gate(self):
        """Triangulated depth matches the laser reference; a 3 % / 6 % wrong reference fails the gate."""
        # A slightly toed-in pair, so the rectification rotation is far from identity.
        rotation = Rotation.from_euler("xyz", [1.5, 4.0, 0.8], degrees=True)
        translation = np.array([-0.09, 0.002, 0.003])
        rl, rr, pl, pr, *_ = cv2.stereoRectify(K_RGB, np.zeros(5), K_RGB, np.zeros(5), RGB_SIZE,
                                               rotation.as_matrix(), translation, alpha=0)
        _, board = target_model({"pattern": [9, 6], "spacing_mm": 60}, False)
        datum = 0.0068
        for distance, band, limit, wrong_factor in ((2.75, "near", 0.02, 1.03), (5.0, "far", 0.05, 1.06)):
            self.assertEqual(laser_band(distance), band)
            expected = distance + datum
            points = (board - board.mean(axis=0) + [0, 0, expected]).astype(np.float64)
            left, _ = cv2.projectPoints(points, np.zeros(3), np.zeros(3), K_RGB, np.zeros(5))
            right, _ = cv2.projectPoints(points, rotation.as_rotvec(), translation, K_RGB, np.zeros(5))
            a = cv2.undistortPoints(left, K_RGB, np.zeros(5), R=rl, P=pl)
            b = cv2.undistortPoints(right, K_RGB, np.zeros(5), R=rr, P=pr)
            measured = triangulated_depth(a, b, pl, pr, rl)
            self.assertLess(abs(measured - expected) / expected, 1e-4)
            wrong = distance * wrong_factor + datum
            self.assertGreater(abs(measured - wrong) / wrong, limit)
        for distance in (2.4, 4.0, 5.1):
            with self.assertRaises(ValueError):
                laser_band(distance)

    def test_reprojection_and_epipolar_fail_gates(self):
        self.assertEqual(geometry_failures(GOOD_METRICS, True), [])
        noisy = synthetic_stereo([-0.09, 0, 0], noise_px=1.0)
        self.assertGreater(noisy[3][0], 0.5)
        metrics = dict(GOOD_METRICS, cam_left_reproj_rms_px=noisy[3][0], epipolar_error_px=0.6)
        self.assertEqual(geometry_failures(metrics, True), ["cam_left_reproj_rms_px", "epipolar_error_px"])
        self.assertIn("overlay_rms_px", geometry_failures(dict(GOOD_METRICS, overlay_rms_px=float("nan")), True))

    def test_cad_baseline_and_direction_gate(self):
        objects, left, right, left_k, right_k = synthetic_stereo([-0.092, 0, 0])
        _, rotation, translation = fixed_extrinsics(objects, left, right, left_k, right_k, RGB_SIZE)
        cad_vector = np.array([90.0, 0, 0])
        baseline = float(np.linalg.norm(translation) * 1000)
        self.assertAlmostEqual(baseline, 92.0, delta=0.05)
        direction = np.dot(-rotation.T @ translation, cad_vector) > 0
        self.assertEqual(geometry_failures(dict(GOOD_METRICS, baseline_mm=baseline), direction),
                         ["baseline_vs_cad", "baseline_vs_nominal"])
        # Swapped cameras: the baseline length is right but points the wrong way.
        _, rotation, translation = fixed_extrinsics(objects, right, left, right_k, left_k, RGB_SIZE)
        direction = np.dot(-rotation.T @ translation, cad_vector) > 0
        self.assertEqual(geometry_failures(GOOD_METRICS, direction), ["baseline_direction"])

    def test_lwir_holdout_gate(self):
        _, dots = target_model({"pattern": [4, 11], "spacing_mm": 18}, True)
        k_thermal = np.array([[220., 0, 128], [0, 220, 96], [0, 0, 1]])
        camera = (0.0, k_thermal, np.zeros(5))
        true_extrinsic = (Rotation.from_euler("xyz", [1, -2, 1], degrees=True).as_matrix(),
                          np.array([-0.0508, 0.0213, -0.0065]))
        target_pose = (Rotation.from_euler("xyz", [10, -15, 5], degrees=True).as_matrix(),
                       np.array([-0.05, -0.08, 1.0]))
        actual = reprojection(dots, target_pose, true_extrinsic, camera)
        self.assertLess(np.abs(reprojection(dots, target_pose, true_extrinsic, camera) - actual).max(), 1e-9)
        shifted = (true_extrinsic[0], true_extrinsic[1] + [0.006, 0, 0])
        rms = float(np.sqrt(np.mean(np.sum(np.square(reprojection(dots, target_pose, shifted, camera) - actual),
                                           axis=2))))
        self.assertGreater(rms, 1.0)
        self.assertEqual(geometry_failures(dict(GOOD_METRICS, lwir_reproj_rms_px=rms), True),
                         ["lwir_reproj_rms_px"])

    def test_cad_parsing_and_chirality(self):
        self.assertAlmostEqual(np.linalg.det(CAD_TO_CV), 1.0)
        cad = HERE / "cad" / "HALO_V5_2_Parameter.json"
        imu, lwir, baseline, datum, tilt = cad_values(cad, "right_camera_xyz_mm")
        np.testing.assert_allclose(baseline, [90, 0, 0], atol=1e-9)
        np.testing.assert_allclose(lwir * 1000, [50.75, -21.25, 6.51], atol=1e-6)
        np.testing.assert_allclose(imu * 1000, [45.0, 7.5, -1.3], atol=1e-6)
        self.assertAlmostEqual(datum, 0.0068)
        self.assertEqual(tilt, 21.0)
        imu, lwir, baseline, _, _ = cad_values(cad, "left_camera_xyz_mm")
        np.testing.assert_allclose(baseline, [-90, 0, 0], atol=1e-9)
        np.testing.assert_allclose(lwir * 1000, [-39.25, -21.25, 6.51], atol=1e-6)
        np.testing.assert_allclose(imu * 1000, [-45.0, 7.5, -1.3], atol=1e-6)
        with self.assertRaises(ValueError):
            cad_values(cad, "imu_center_xyz_mm")
        data = json.loads(cad.read_text(encoding="utf-8"))
        data["model_version"] = "V5.1 legacy"
        with tempfile.TemporaryDirectory() as directory:
            legacy = Path(directory) / "legacy.json"
            legacy.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                cad_values(legacy, "right_camera_xyz_mm")

    def test_flat_field_roi_gate(self):
        def raw(celsius):
            return int(round((celsius + 273.15) * 64))

        frames = np.full((30, 192, 256), raw(30.0), dtype=np.uint16)
        frames[:, :10, :] = raw(40.0)  # outside every ROI: must not count
        self.assertLess(flat_field_delta(frames, np.arange(30)), 1e-9)
        for corner_offset, passes in ((0.6, False), (0.3, True)):
            sample = frames.copy()
            sample[:, 19:39, 26:46] = raw(30.0 + corner_offset)
            delta = flat_field_delta(sample, np.arange(30))
            self.assertAlmostEqual(delta, corner_offset, delta=0.02)
            self.assertEqual(delta < calibrate_radio.FLAT_FIELD_LIMIT_C, passes)

    def _radiometry_session(self, directory):
        root = Path(directory) / "session"
        root.mkdir()
        sync = {"verified_under_1ms": True, "max_skew_ns": 320_000, "paired_frames": 25,
                "image_rotation_degrees": 180,
                "i2c": {sensor: {"duration_s": 60, "read_failures": 0, "max_gap_s": 0.5}
                        for sensor in ("imu", "light")}}
        (root / "stage0.json").write_text(json.dumps(sync), encoding="utf-8")
        write_yaml(root / "lab_inputs.yaml", {
            "schema_version": 1, "rig_version": "HALO_V5.2", "sync_evidence": "stage0.json",
            "lens_model": "unit-test", "image_rotation_degrees": 180, "radiometry": {},
            "stage0": {"focus_verified": True, "chirality_verified": True, "p2_pro_seated": True,
                       "high_gain_verified": True, "evidence_note": "unit test"}})
        cad = Path(directory) / "cad.json"
        cad.write_text("{}", encoding="utf-8")
        return root, cad

    def _run_radio(self, root, cad, artifact, verify_result):
        path = root.parent / "calibration_v5.yaml"
        write_yaml(path, artifact)
        argv = ["calibrate_radio.py", "--session-dir", str(root), "--cad-params", str(cad),
                "--calib-yaml", str(path)]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(calibrate_radio, "verify", return_value=verify_result):
            code = calibrate_radio.main()
        return code, load_yaml(path)

    def test_two_script_merge_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as directory:
            root, cad = self._radiometry_session(directory)
            base = {"schema_version": 1, "rig_version": "HALO_V5.2", "qa_status": "FAIL",
                    "qa_status_geom": "PASS", "qa_status_radio": "PENDING",
                    "session_fingerprint": session_inputs(root)[2], "cad_sha256": digest(cad),
                    "cameras": {"p2_pro_lwir": {}}}
            passing = ({"stub": True}, True)
            code, result = self._run_radio(root, cad, dict(base, qa_status_geom="FAIL"), passing)
            self.assertEqual((code, result["qa_status"], result["qa_status_radio"]), (1, "FAIL", "FAIL"))
            self.assertIn("passing geometry", result["radiometry_error"])
            code, result = self._run_radio(root, cad, dict(base, session_fingerprint="0" * 64), passing)
            self.assertEqual((code, result["qa_status"]), (1, "FAIL"))
            self.assertIn("different manifest", result["radiometry_error"])
            code, result = self._run_radio(root, cad, base, ({"stub": True}, False))
            self.assertEqual((code, result["qa_status"], result["qa_status_radio"]), (1, "FAIL", "FAIL"))
            code, result = self._run_radio(root, cad, base, passing)
            self.assertEqual((code, result["qa_status"], result["qa_status_radio"]), (0, "PASS", "PASS"))
            self.assertEqual(result["cameras"]["p2_pro_lwir"]["radiometry"], {"stub": True})
            self.assertNotIn("radiometry_error", result)

    def test_overlay_pose_distance(self):
        self.assertEqual(overlay_poses([{"pose": "poses/o1", "distance_m": 5.0},
                                        {"pose": "poses/o2", "distance_m": 3.0}]),
                         (["poses/o1", "poses/o2"], [5.0, 3.0]))
        for entries in ([], [{"pose": "poses/o1", "distance_m": 2.0}], [{"pose": "poses/o1", "distance_m": 6.0}],
                        ["poses/o1"], [{"pose": "poses/o1", "distance_m": float("nan")}],
                        [{"pose": f"poses/o{i}", "distance_m": 5} for i in range(3)]):
            with self.assertRaises(ValueError):
                overlay_poses(entries)
        check_overlay_distance("poses/o1", 5.0, 5.4)
        with self.assertRaises(ValueError):
            check_overlay_distance("poses/o1", 5.0, 3.0)
        training = {"pattern": [4, 11], "spacing_mm": 18}
        large = {"pattern": [4, 11], "spacing_mm": 160}
        pattern, points = overlay_target({"thermal_grid": training, "overlay_grid": large})
        self.assertEqual(pattern, (4, 11))
        self.assertAlmostEqual(float(points[:, 1].max()), 1.6, places=5)
        np.testing.assert_allclose(overlay_target({"thermal_grid": training})[1],
                                   target_model(training, True)[1])

    def test_geometry_artifact_records_raw_data_refs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "raw" / "empty-session"
            root.mkdir(parents=True)
            output = Path(directory) / "results" / "calibration_v5.yaml"
            argv = ["calibrate_geom.py", "--session-dir", str(root), "--cad-params",
                    str(HERE / "cad" / "HALO_V5_2_Parameter.json"), "--output", str(output)]
            with mock.patch.object(sys, "argv", argv):
                self.assertEqual(calibrate_geom.main(), 1)
            result = load_yaml(output)
            self.assertEqual(result["raw_data_refs"], {"session_dir": str(root.resolve()),
                                                       "lab_inputs": str((root / "lab_inputs.yaml").resolve())})
            self.assertEqual(result["qa_status_geom"], "FAIL")
            self.assertIn("geometry_error", result)


if __name__ == "__main__":
    unittest.main()
