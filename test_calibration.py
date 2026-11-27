import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from calibrate_geom import estimate_pose, fixed_extrinsics, imu_alignment, intrinsics, target_model, undistort
from calibrate_radio import offset_for, usable_frames, warmup
from calibration import load_yaml, write_yaml
from install_calibration import validate
from lab_capture import stereo_pairs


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


if __name__ == "__main__":
    unittest.main()
