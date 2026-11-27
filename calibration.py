"""Shared inputs, validation, and atomic artifact writing."""
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

import yaml


class FlowMatrix(list):
    """Emit the IMU rotation in the form understood by HALO's current uploader."""


class CalibrationDumper(yaml.SafeDumper):
    pass


CalibrationDumper.add_representer(
    FlowMatrix, lambda dumper, value: dumper.represent_sequence(
        "tag:yaml.org,2002:seq", value, flow_style=True))


def load_yaml(path):
    with path.open(encoding="utf-8") as stream:
        data = yaml.safe_load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"Expected a YAML mapping in {path}")
    return data


def select(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Input path leaves session: {name}")
    return path


def write_yaml(path, data):
    payload = dict(data)
    if "imu_bno085" in data:
        payload["imu_bno085"] = dict(data["imu_bno085"])
        payload["imu_bno085"]["R_left_from_imu"] = FlowMatrix(
            data["imu_bno085"]["R_left_from_imu"])
    atomic_text(path, yaml.dump(payload, Dumper=CalibrationDumper, sort_keys=False, width=10000))


def atomic_text(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def session_inputs(root):
    path = root / "lab_inputs.yaml"
    data = load_yaml(path)
    if data.get("schema_version") != 1 or data.get("rig_version") != "HALO_V5.2":
        raise ValueError("Expected schema 1 for HALO_V5.2")
    sync = json.loads(select(root, data["sync_evidence"]).read_text(encoding="utf-8"))
    if (sync["verified_under_1ms"] is not True or not 0 <= sync["max_skew_ns"] < 1_000_000
            or sync["paired_frames"] < 20):
        raise ValueError("Stage 0 stereo sync evidence is required")
    for sensor in ("imu", "light"):
        item = sync["i2c"][sensor]
        if item["duration_s"] < 60 or item["read_failures"] != 0 or item["max_gap_s"] > 1:
            raise ValueError(f"Stage 0 {sensor} evidence failed")
    checks = data["stage0"]
    if any(checks[name] is not True for name in ("focus_verified", "chirality_verified",
                                                 "p2_pro_seated", "high_gain_verified")):
        raise ValueError("Complete physical and thermal Stage 0 checks")
    if not data["lens_model"] or not str(checks["evidence_note"]).strip():
        raise ValueError("Lens identity and Stage 0 evidence note are required")
    if data.get("image_rotation_degrees") not in (0, 180):
        raise ValueError("Expected a 0 or 180 degree deployment rotation")
    if data["image_rotation_degrees"] != sync["image_rotation_degrees"]:
        raise ValueError("Deployment rotation differs from Stage 0")
    encoded = json.dumps({"manifest": digest(path), "sync": sync}, sort_keys=True)
    return data, sync, hashlib.sha256(encoded.encode()).hexdigest()


def rotation_is_valid(matrix):
    try:
        if len(matrix) != 3 or any(len(row) != 3 for row in matrix):
            return False
        a, b, c = [[float(value) for value in row] for row in matrix]
        rows = (a, b, c)
        if not all(math.isfinite(value) for row in rows for value in row):
            return False
        determinant = (a[0] * (b[1]*c[2] - b[2]*c[1]) - a[1] * (b[0]*c[2] - b[2]*c[0])
                       + a[2] * (b[0]*c[1] - b[1]*c[0]))
        return (abs(determinant - 1) <= 1e-5
                and all(abs(sum(a * b for a, b in zip(row, other)) - (i == j)) <= 1e-5
                        for i, row in enumerate(rows) for j, other in enumerate(rows)))
    except (ValueError, TypeError):
        return False
