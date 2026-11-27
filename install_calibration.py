"""Install a validated calibration for the existing HALO uploader."""
import argparse
import hashlib
import subprocess
from pathlib import Path

import yaml

from calibration import atomic_text, load_yaml, rotation_is_valid, write_yaml


def validate(data, profile, image_rotation):
    if (data.get("schema_version") != 1 or data.get("rig_version") != "HALO_V5.2"
            or data.get("coordinate_frame") != "native_optical_left"):
        raise ValueError("Expected a V5.2 native optical-frame artifact")
    if any(data.get(key) != "PASS" for key in ("qa_status", "qa_status_geom", "qa_status_radio")):
        raise ValueError("Both solvers and final QA must PASS before installation")
    if data["capture_profile"] != profile or data["image_rotation_degrees"] != image_rotation:
        raise ValueError("Artifact does not match the uploader's deployed image profile")
    matrix = data["imu_bno085"]["R_left_from_imu"]
    if not rotation_is_valid(matrix):
        raise ValueError("IMU rotation is not a finite proper rotation")
    return [[float(value) for value in row] for row in matrix]


def deployed_profile(routing):
    query = r"""
set -eu
source "$1"
printf '%s\n' "${VIDEO_WIDTH:?}" "${VIDEO_HEIGHT:?}" "${VIDEO_FPS:?}" \
    "${LEFT_CAMERA_INDEX:?}" "${RIGHT_CAMERA_INDEX:?}" "${IMAGE_ROTATION:-180}" \
    "${HALO_CALIBRATION_FILE:-/etc/halo-camera/config/calibration_v5.yaml}"
printf '%s\0' "${CAMERA_COMMON_ARGS:-}" "${LEFT_CAMERA_ARGS:-}" "${RIGHT_CAMERA_ARGS:-}"
"""
    result = subprocess.run(["bash", "-c", query, "bash", "config/capture.env"], cwd=routing,
                            capture_output=True, check=True)
    width, height, fps, left, right, rotation, target, camera_args = result.stdout.split(b"\n", 7)
    if target != b"/etc/halo-camera/config/calibration_v5.yaml":
        raise ValueError("Installer requires the standard HALO_CALIBRATION_FILE path")
    return dict(width=int(width), height=int(height), fps=int(fps),
                left_camera_index=int(left), right_camera_index=int(right),
                camera_args_sha256=hashlib.sha256(camera_args).hexdigest()), int(rotation)


def install(source, routing):
    profile, rotation = deployed_profile(routing)
    data = load_yaml(source)
    matrix = validate(data, profile, rotation)
    target = routing / "config" / "calibration_v5.yaml"
    tracked = subprocess.check_output(
        ["git", "ls-files", "--", "config/calibration_v5.yaml"], cwd=routing, text=True).strip()
    if tracked:
        raise ValueError("The deployment destination must be HALO-local configuration")
    data["imu_bno085"]["R_left_from_imu"] = matrix
    previous = target.read_text(encoding="utf-8") if target.is_file() else None
    if previous is not None:
        atomic_text(target.with_name("calibration_v5.previous.yaml"), previous)
    write_yaml(target, data)
    try:
        # The image runs the uploader as the configured host UID, which must be able to read the mounted file.
        target.chmod(0o644)
        subprocess.run(["sudo", "docker", "compose", "restart", "uploader"], cwd=routing, check=True)
    except (OSError, subprocess.CalledProcessError):
        if previous is not None:
            atomic_text(target, previous)
            target.chmod(0o644)
        else:
            target.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("routing_halo", type=Path)
    args = parser.parse_args()
    try:
        import fcntl

        routing = args.routing_halo.resolve(strict=True)
        (routing / "data").mkdir(exist_ok=True)
        with (routing / "data" / ".record.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            install(args.artifact.resolve(), routing)
    except (ValueError, TypeError, KeyError, OSError, yaml.YAMLError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Calibration installation failed: {error}\n")


if __name__ == "__main__":
    main()
