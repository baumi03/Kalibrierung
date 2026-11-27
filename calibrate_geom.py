"""Solve native-frame HALO V5.2 stereo, thermal and static IMU geometry."""
import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np
import yaml
from scipy.spatial.transform import Rotation

from calibration import digest, rotation_is_valid, select, session_inputs, write_yaml


CAD_TO_CV = np.array([[-1, 0, 0], [0, 0, -1], [0, -1, 0]])
THERMAL_SIZE = (256, 192)
OVERLAY_RANGE_M = (3.0, 5.0)
OVERLAY_DISTANCE_TOLERANCE = 0.15


def overlay_target(data):
    """Large heated circle grid for the 3–5 m overlay poses; falls back to the training grid."""
    return target_model(data.get("overlay_grid") or data["thermal_grid"], True)


def overlay_poses(entries):
    """Validate the overlay group: 1-2 dual-target poses at field-like distances."""
    if not 1 <= len(entries) <= 2:
        raise ValueError("Need one or two independent dual-target overlay poses")
    names, distances = [], []
    for entry in entries:
        if not isinstance(entry, dict) or "pose" not in entry or "distance_m" not in entry:
            raise ValueError("Overlay poses need {pose, distance_m} entries")
        distance = float(entry["distance_m"])
        if not OVERLAY_RANGE_M[0] <= distance <= OVERLAY_RANGE_M[1]:
            raise ValueError("Overlay poses must be 3–5 m from the rig")
        names.append(entry["pose"])
        distances.append(distance)
    return names, distances


def check_overlay_distance(name, declared, measured):
    """Reject a typed overlay distance that disagrees with the target pose seen by cam_left."""
    if not abs(measured - declared) <= OVERLAY_DISTANCE_TOLERANCE * declared:
        raise ValueError(f"Overlay {name}: declared {declared:.2f} m, target measured at {measured:.2f} m")


def laser_band(distance):
    if 2.5 <= distance <= 3:
        return "near"
    if 4.95 <= distance <= 5.05:
        return "far"
    raise ValueError("Laser distance must be 2.5–3.0 m or 5.0 m ± 0.05 m")


def triangulated_depth(rectified_left, rectified_right, left_projection, right_projection, left_rectification):
    """Mean Z of triangulated target points in the unrectified cam_left frame."""
    homogeneous = cv2.triangulatePoints(left_projection, right_projection,
                                        rectified_left.reshape(-1, 2).T, rectified_right.reshape(-1, 2).T)
    xyz = left_rectification.T @ (homogeneous[:3] / homogeneous[3])
    return float(xyz[2].mean())


def geometry_failures(metrics, baseline_direction_ok):
    """Return the names of all violated Stage-4 geometry gates (empty list = PASS)."""
    gates = {
        "cam_left_reproj_rms_px": metrics["cam_left_reproj_rms_px"] < 0.5,
        "cam_right_reproj_rms_px": metrics["cam_right_reproj_rms_px"] < 0.5,
        "stereo_reproj_rms_px": metrics["stereo_reproj_rms_px"] < 0.5,
        "epipolar_error_px": metrics["epipolar_error_px"] < 0.5,
        "baseline_vs_cad": abs(metrics["baseline_mm"] - metrics["cad_baseline_mm"]) <= 1,
        "baseline_vs_nominal": abs(metrics["baseline_mm"] - 90) <= 1,
        "baseline_direction": bool(baseline_direction_ok),
        "depth_error_pct_3m": metrics["depth_error_pct_3m"] < 2,
        "depth_error_pct_5m": metrics["depth_error_pct_5m"] < 5,
        "lwir_reproj_rms_px": metrics["lwir_reproj_rms_px"] < 1,
        "overlay_rms_px": metrics["overlay_rms_px"] < 1.5,
        "imu_gravity_rms_deg": metrics["imu_gravity_rms_deg"] < 0.5,
    }
    failures = [name for name, ok in gates.items() if not ok]
    failures += [name for name, value in metrics.items() if not np.isfinite(value) and name not in failures]
    return failures


def target_model(spec, asymmetric):
    columns, rows = map(int, spec["pattern"])
    spacing = float(spec["spacing_mm"]) / 1000
    if columns < 3 or rows < 3 or not np.isfinite(spacing) or spacing <= 0:
        raise ValueError("Need at least 3x3 target points and positive spacing")
    points = np.array([(2*x + y % 2 if asymmetric else x, y, 0)
                       for y in range(rows) for x in range(columns)], np.float32) * spacing
    return (columns, rows), points


def image(path, size, thermal=False):
    if thermal:
        frame = np.fromfile(path, dtype="<u2")
        if frame.size != size[0] * size[1] or np.ptp(frame) == 0:
            raise ValueError(f"Invalid thermal pose {path}")
        values = frame.reshape(size[1], size[0])
        return cv2.normalize(values, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
    # imdecode accepts paths outside the current Windows code page.
    values = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if values is None or values.shape[::-1] != size:
        raise ValueError(f"Image size disagrees with capture profile: {path}")
    return values


def detect(frame, pattern, circles):
    if circles:
        found, points = cv2.findCirclesGrid(frame, pattern,
                                             flags=cv2.CALIB_CB_ASYMMETRIC_GRID | cv2.CALIB_CB_CLUSTERING)
        if not found:
            found, points = cv2.findCirclesGrid(255 - frame, pattern,
                                                 flags=cv2.CALIB_CB_ASYMMETRIC_GRID | cv2.CALIB_CB_CLUSTERING)
    else:
        found, points = cv2.findChessboardCornersSB(frame, pattern)
    if not found:
        raise ValueError("Target was not detected")
    return points


def read_pose(root, name, profile, pattern, sensors):
    directory = select(root, name)
    record = json.loads((directory / "pose.json").read_text(encoding="utf-8"))
    if record["capture_profile"] != profile or not 0 <= record["stereo_skew_ns"] < 1_000_000:
        raise ValueError(f"Pose {name} does not meet the Stage 0 profile and timing")
    if "lwir" in sensors and not 0 <= record["thermal_skew_ns"] <= 50_000_000:
        raise ValueError(f"Pose {name} does not meet the thermal pairing limit")
    frames, points = {}, {}
    for sensor in sensors:
        thermal = sensor == "lwir"
        frames[sensor] = image(directory / ("lwir.raw" if thermal else f"{sensor}.png"),
                               THERMAL_SIZE if thermal else (profile["width"], profile["height"]), thermal)
        try:
            points[sensor] = detect(frames[sensor], pattern, "lwir" in sensors)
        except ValueError as error:
            raise ValueError(f"{name}/{sensor}: {error}") from error
    return points, frames


def intrinsics(object_points, observations, size, model):
    if model == "kannala_brandt":
        objects = [points.reshape(-1, 1, 3).astype(np.float64) for points in object_points]
        pixels = [points.astype(np.float64) for points in observations]
        error, matrix, coefficients, _, _ = cv2.fisheye.calibrate(
            objects, pixels, size, None, None,
            flags=cv2.fisheye.CALIB_RECOMPUTE_EXTRINSIC | cv2.fisheye.CALIB_FIX_SKEW)
        return float(error), matrix, coefficients.reshape(-1)
    flags = cv2.CALIB_RATIONAL_MODEL if model == "rational_model" else 0
    error, matrix, coefficients, _, _ = cv2.calibrateCamera(
        object_points, observations, size, None, None, flags=flags)
    coefficient_count = 8 if model == "rational_model" else 5
    return float(error), matrix, coefficients.reshape(-1)[:coefficient_count]


def undistort(points, camera, rotation=None, projection=None):
    _, matrix, coefficients = camera
    undistorter = cv2.fisheye.undistortPoints if len(coefficients) == 4 else cv2.undistortPoints
    return undistorter(points, matrix, coefficients, R=rotation, P=projection)


def fixed_extrinsics(model_points, left, right, left_intrinsics, right_intrinsics, size):
    _, kl, dl = left_intrinsics
    _, kr, dr = right_intrinsics
    if len(dl) == len(dr) == 4:
        objects = [points.reshape(-1, 1, 3).astype(np.float64) for points in model_points]
        left_pixels = [points.astype(np.float64) for points in left]
        right_pixels = [points.astype(np.float64) for points in right]
        result = cv2.fisheye.stereoCalibrate(objects, left_pixels, right_pixels, kl, dl, kr, dr, size,
                                             flags=cv2.fisheye.CALIB_FIX_INTRINSIC)
        return float(result[0]), result[5], result[6].reshape(3)
    if len(dl) == 4 or len(dr) == 4:
        # Fuse the two models in the common undistorted ray plane. For cross-modal
        # QA we measure error in held-out thermal pixels, independently of this fit.
        left = [undistort(points, left_intrinsics).astype(np.float32) for points in left]
        right = [undistort(points, right_intrinsics).astype(np.float32) for points in right]
        kl = kr = np.eye(3)
        dl = dr = np.zeros(5)
    error, _, _, _, _, rotation, translation, _, _ = cv2.stereoCalibrate(
        model_points, left, right, kl, dl, kr, dr, size, flags=cv2.CALIB_FIX_INTRINSIC)
    return float(error), rotation, translation.reshape(3)


def estimate_pose(model, pixels, intrinsics_data):
    _, matrix, coefficients = intrinsics_data
    if len(coefficients) == 4:
        pixels = undistort(pixels, intrinsics_data)
        matrix, coefficients = np.eye(3), None
    ok, rvec, tvec = cv2.solvePnP(model, pixels, matrix, coefficients)
    if not ok:
        raise ValueError("Target pose solve failed")
    return cv2.Rodrigues(rvec)[0], tvec.reshape(3)


def reprojection(model, target_pose, left_to_lwir, intrinsics_data):
    rotation, translation = target_pose
    relative_rotation, relative_translation = left_to_lwir
    points = (relative_rotation @ (rotation @ model.T + translation[:, None])
              + relative_translation[:, None]).T
    if np.any(points[:, 2] <= 0):
        raise ValueError("Thermal projection behind camera")
    pixels, _ = cv2.projectPoints(points, np.zeros(3), np.zeros(3), *intrinsics_data[1:])
    return pixels


def gravity_vector(path):
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) < 20 or int(rows[-1]["utc_ns"]) - int(rows[0]["utc_ns"]) < 1_500_000_000:
        raise ValueError("Each IMU pose needs at least 20 samples covering 1.5 s of a 2 s window")
    acceleration = np.array([[float(row[f"accel_{axis}_m_s2"]) for axis in "xyz"] for row in rows])
    gyro = np.array([[float(row[f"gyro_{axis}_rad_s"]) for axis in "xyz"] for row in rows])
    value = acceleration.mean(axis=0)
    if (not np.all(np.isfinite(acceleration)) or not np.all(np.isfinite(gyro))
            or not 8 < np.linalg.norm(value) < 11
            or np.max(np.linalg.norm(gyro, axis=1)) > 0.1
            or np.max(np.linalg.norm(acceleration - value, axis=1)) > 0.5):
        raise ValueError("IMU pose did not remain stationary")
    return value / np.linalg.norm(value)


def imu_alignment(camera_up, imu_up):
    for directions in (camera_up, imu_up):
        values = np.asarray(directions)
        if len(values) < 6 or np.linalg.svd(values, compute_uv=False)[-1] < 0.15:
            raise ValueError("IMU poses must span three axes")
        center = values.mean(axis=0)
        center /= np.linalg.norm(center)
        normal = values @ center
        tangent = values - normal[:, None] * center
        _, _, axes = np.linalg.svd(tangent - tangent.mean(axis=0), full_matrices=False)
        tilt = np.rad2deg(np.arctan2(tangent @ axes[:2].T, normal[:, None]))
        if np.any(np.ptp(tilt, axis=0) < 20):
            raise ValueError("IMU poses must span at least 20 degrees in both tilt directions")
    rotation, _ = Rotation.align_vectors(camera_up, imu_up)
    angles = np.rad2deg(np.arccos(np.clip(np.sum(rotation.apply(imu_up) * camera_up, axis=1), -1, 1)))
    return rotation.as_matrix(), float(np.sqrt(np.mean(angles**2)))


def cad_values(path, key):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not data["model_version"].startswith("V5.2 "):
        raise ValueError("Expected the V5.2 CAD parameters")
    stereo = data["stereo_rgb_reference"]
    allowed = ("left_camera_xyz_mm", "right_camera_xyz_mm")
    if key not in allowed:
        raise ValueError("Choose the measured optical-left CAD key")
    other = next(value for value in allowed if value != key)
    origin = np.asarray(stereo[key])
    cradle = data["v5a_sensor_bridge_cradle"]
    imu = CAD_TO_CV @ (np.asarray(stereo["imu_center_xyz_mm"]) - origin) / 1000
    lwir = CAD_TO_CV @ (np.asarray(cradle["optical_center_xyz_mm"]) - origin) / 1000
    baseline = CAD_TO_CV @ (np.asarray(stereo[other]) - origin)
    laser_datum_z = (origin[1] - cradle["front_bezel_y_mm"]) / 1000
    return imu, lwir, baseline, laser_datum_z, data["bh1750_ambient_light_sensor_mount"]["roof_tilt_deg"]


def output_camera(solution, size, model):
    _, matrix, coefficients = solution
    if (matrix.shape != (3, 3) or not np.all(np.isfinite(matrix))
            or not np.all(np.isfinite(coefficients)) or min(matrix[0, 0], matrix[1, 1]) <= 0):
        raise ValueError("Camera intrinsics are invalid")
    return {"resolution_px": list(size), "distortion_model": model,
            "camera_matrix": matrix.tolist(), "distortion_coefficients": coefficients.tolist()}


def calibrate(root, data, evidence, cad, model, overlay_directory):
    profile = evidence["capture_profile"]
    size = profile["width"], profile["height"]
    if profile["left_camera_index"] == profile["right_camera_index"]:
        raise ValueError("Stereo cameras must have different indices")
    stereo_pattern, board = target_model(data["chessboard"], False)
    thermal_pattern, dots = target_model(data["thermal_grid"], True)
    overlay_pattern, overlay_dots = overlay_target(data)
    geometry = data["geometry"]
    training, stereo_holdout = geometry["stereo_train"], geometry["stereo_holdout"]
    thermal_training, thermal_holdout = geometry["thermal_train"], geometry["thermal_holdout"]
    overlays, overlay_distances = overlay_poses(geometry["overlay"])
    pose_groups = [training, stereo_holdout, thermal_training, thermal_holdout, overlays,
                   geometry["imu"], [entry["pose"] for entry in geometry["laser"]]]
    paths = [select(root, name) for group in pose_groups for name in group]
    if len(paths) != len(set(paths)):
        raise ValueError("Geometry pose directories must be distinct across the evaluation groups")
    if len(training) < 25 or len(thermal_training) < 20 or len(stereo_holdout) < 3 or len(thermal_holdout) < 3:
        raise ValueError("Need 25 stereo, 20 thermal fit poses and 3 independent holdouts per modality")
    stereo = [read_pose(root, p, profile, stereo_pattern, ("left", "right"))[0] for p in training]
    left = intrinsics([board] * len(stereo), [x["left"] for x in stereo], size, model)
    right = intrinsics([board] * len(stereo), [x["right"] for x in stereo], size, model)
    error, r_lr, t_lr = fixed_extrinsics([board] * len(stereo), [x["left"] for x in stereo],
                                        [x["right"] for x in stereo], left, right, size)
    if model == "kannala_brandt":
        rl, rr, pl, pr, _ = cv2.fisheye.stereoRectify(
            *left[1:], *right[1:], size, r_lr, t_lr, cv2.fisheye.CALIB_ZERO_DISPARITY)
    else:
        rl, rr, pl, pr, _, _, _ = cv2.stereoRectify(*left[1:], *right[1:], size, r_lr, t_lr, alpha=0)

    def rectify(points):
        return [undistort(points[sensor], camera, rectification, projection)
                for sensor, camera, rectification, projection in
                (("left", left, rl, pl), ("right", right, rr, pr))]

    y_errors = []
    for name in stereo_holdout:
        points, _ = read_pose(root, name, profile, stereo_pattern, ("left", "right"))
        a, b = rectify(points)
        y_errors.extend((a[..., 1] - b[..., 1]).ravel())
    epipolar = float(np.sqrt(np.mean(np.square(y_errors))))
    imu_cad, lwir_cad, cad_baseline_vector, laser_datum, roof_tilt = cad
    baseline_cad = float(np.linalg.norm(cad_baseline_vector))
    baseline = float(np.linalg.norm(t_lr) * 1000)
    thermal_points = [read_pose(root, p, profile, thermal_pattern, ("left", "lwir"))[0]
                      for p in thermal_training]
    lwir = intrinsics([dots] * len(thermal_points), [x["lwir"] for x in thermal_points],
                      THERMAL_SIZE, "plumb_bob")
    _, r_lt, t_lt = fixed_extrinsics([dots] * len(thermal_points), [x["left"] for x in thermal_points],
                                     [x["lwir"] for x in thermal_points], left, lwir, size)
    errors = []
    overlay_errors = []
    for index, name in enumerate(thermal_holdout + overlays):
        holdout = index < len(thermal_holdout)
        pattern, model_points = (thermal_pattern, dots) if holdout else (overlay_pattern, overlay_dots)
        points, frames = read_pose(root, name, profile, pattern, ("left", "lwir"))
        target_pose = estimate_pose(model_points, points["left"], left)
        projected = reprojection(model_points, target_pose, (r_lt, t_lt), lwir)
        distances = np.linalg.norm(projected - points["lwir"], axis=2).ravel()
        if holdout:
            errors.extend(distances)
            continue
        target_rotation, target_translation = target_pose
        measured_z = float((target_rotation @ model_points.T + target_translation[:, None])[2].mean())
        check_overlay_distance(name, overlay_distances[index - len(thermal_holdout)], measured_z)
        overlay_errors.extend(distances)
        overlay = cv2.cvtColor(frames["lwir"], cv2.COLOR_GRAY2BGR)
        for actual, predicted in zip(points["lwir"].reshape(-1, 2), projected.reshape(-1, 2)):
            cv2.circle(overlay, tuple(np.rint(actual).astype(int)), 2, (0, 255, 0), 1)
            cv2.circle(overlay, tuple(np.rint(predicted).astype(int)), 2, (0, 0, 255), 1)
        overlay_directory.mkdir(parents=True, exist_ok=True)
        ok, png = cv2.imencode(".png", overlay)
        if not ok:
            raise ValueError("Overlay export failed")
        (overlay_directory / f"overlay-{index - len(thermal_holdout) + 1}.png").write_bytes(png.tobytes())
    thermal_error = float(np.sqrt(np.mean(np.square(errors))))
    overlay_error = float(np.sqrt(np.mean(np.square(overlay_errors))))
    camera_up, imu_up = [], []
    for name in geometry["imu"]:
        points, _ = read_pose(root, name, profile, stereo_pattern, ("left",))
        r_board, _ = estimate_pose(board, points["left"], left)
        camera_up.append(r_board @ np.array([0, -1, 0]))
        imu_up.append(gravity_vector(select(root, name) / "imu.csv"))
    imu_rotation, imu_error = imu_alignment(camera_up, imu_up)
    laser_errors = {"near": [], "far": []}
    for item in geometry["laser"]:
        distance = float(item["distance_m"])
        band = laser_band(distance)
        points, _ = read_pose(root, item["pose"], profile, stereo_pattern, ("left", "right"))
        a, b = rectify(points)
        measured_z = triangulated_depth(a, b, pl, pr, rl)
        expected_z = distance + laser_datum
        laser_errors[band].append(abs(measured_z - expected_z) / expected_z)
    near, far = (max(laser_errors[band]) for band in ("near", "far"))
    if not all(rotation_is_valid(matrix.tolist()) for matrix in (r_lr, r_lt, imu_rotation)):
        raise ValueError("Invalid extrinsic rotation")
    if not all(np.all(np.isfinite(vector)) for vector in (t_lr, t_lt, imu_cad, lwir_cad)):
        raise ValueError("Invalid extrinsic translation")
    metrics = {"cam_left_reproj_rms_px": left[0], "cam_right_reproj_rms_px": right[0],
               "stereo_reproj_rms_px": error, "epipolar_error_px": epipolar,
               "baseline_mm": baseline, "cad_baseline_mm": baseline_cad,
               "depth_error_pct_3m": near * 100, "depth_error_pct_5m": far * 100,
               "lwir_reproj_rms_px": thermal_error, "overlay_rms_px": overlay_error,
               "imu_gravity_rms_deg": imu_error}
    failures = geometry_failures(metrics, np.dot(-r_lr.T @ t_lr, cad_baseline_vector) > 0)
    output_right = output_camera(right, size, model)
    output_right.update(R_left_from_right=r_lr.T.tolist(), t_left_from_right_m=(-r_lr.T @ t_lr).tolist())
    output_lwir = output_camera(lwir, THERMAL_SIZE, "plumb_bob")
    output_lwir.update(R_left_from_lwir=r_lt.T.tolist(), t_left_from_lwir_m=(-r_lt.T @ t_lt).tolist(),
                       t_left_from_lwir_m_cad=lwir_cad.tolist())
    return {"capture_profile": profile, "image_rotation_degrees": data["image_rotation_degrees"],
            "coordinate_frame": "native_optical_left", "sync": evidence,
            "cameras": {"cam_left": output_camera(left, size, model), "cam_right": output_right,
                        "p2_pro_lwir": output_lwir},
            "lens_model": data["lens_model"],
            "imu_bno085": {"R_left_from_imu": imu_rotation.tolist(), "t_left_from_imu_m_cad": imu_cad.tolist(),
                           "calibration_method": "static_accelerometer_up"},
            "bh1750": {"calibrated": False, "roof_tilt_deg": roof_tilt},
            "qa_metrics": metrics, "qa_failed_gates": failures,
            "qa_status_geom": "FAIL" if failures else "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-dir", type=Path, required=True)
    parser.add_argument("--cad-params", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--distortion-model", choices=("plumb_bob", "rational_model", "kannala_brandt"),
                        default="plumb_bob")
    args = parser.parse_args()
    output = {"schema_version": 1, "rig_version": "HALO_V5.2", "qa_status": "FAIL",
              "qa_status_geom": "FAIL", "qa_status_radio": "PENDING",
              "raw_data_refs": {"session_dir": str(args.session_dir.resolve()),
                                "lab_inputs": str((args.session_dir / "lab_inputs.yaml").resolve())}}
    try:
        data, evidence, fingerprint = session_inputs(args.session_dir)
        output.update(session_fingerprint=fingerprint, cad_sha256=digest(args.cad_params))
        cad = cad_values(args.cad_params, data["optical_left_cad_key"])
        output.update(calibrate(args.session_dir, data, evidence, cad, args.distortion_model,
                                args.output.parent / "overlays"))
    except (ValueError, TypeError, KeyError, OSError, cv2.error, np.linalg.LinAlgError, yaml.YAMLError) as error:
        output["geometry_error"] = str(error)
    write_yaml(args.output, output)
    return 0 if output["qa_status_geom"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
