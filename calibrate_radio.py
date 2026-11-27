"""Verify HALO apparent-temperature radiometry and finalize the calibration."""
import argparse
import csv
from pathlib import Path

import numpy as np
import yaml

from calibration import digest, load_yaml, select, session_inputs, write_yaml


WIDTH, HEIGHT = 256, 192
CENTER_ROI = (118, 86, 20, 20)
CORNER_ORIGINS = ((26, 19), (210, 19), (26, 153), (210, 153))
FLAT_FIELD_LIMIT_C = 0.5


def sequence(root, name):
    stem = select(root, name)
    with stem.with_suffix(".csv").open(newline="", encoding="utf-8") as stream:
        times = np.array([int(row["utc_ns"]) for row in csv.DictReader(stream)], dtype=np.int64)
    if len(times) < 30 or np.any(np.diff(times) <= 0):
        raise ValueError(f"{name}: requires at least 30 frames with increasing timestamps")
    path = stem.with_suffix(".raw")
    if path.stat().st_size != len(times) * WIDTH * HEIGHT * 2:
        raise ValueError(f"{name}: thermal byte count disagrees with timestamps")
    frames = np.memmap(path, mode="r", dtype="<u2", shape=(len(times), HEIGHT, WIDTH))
    return times, frames


def usable_frames(frames):
    excluded = np.zeros(len(frames), dtype=bool)
    for index, frame in enumerate(frames):
        blank = np.all(frame == 0) or np.all(frame == 32768)
        if blank or (index and np.array_equal(frames[index - 1], frame)):
            start = index - 1 if not blank else index
            excluded[start:index + 4] = True
    return ~excluded


def roi(spec):
    x, y, width, height = map(int, spec)
    if x < 0 or y < 0 or width < 1 or height < 1 or x + width > WIDTH or y + height > HEIGHT:
        raise ValueError("ROI must lie entirely inside the native thermal grid")
    return slice(y, y + height), slice(x, x + width)


def means(frames, indices, window):
    ys, xs = window
    return np.array([frames[index, ys, xs].mean(dtype=np.float64) / 64 - 273.15 for index in indices])


def flat_field_delta(frames, indices):
    """Largest absolute difference between the centre ROI and the four 20×20 px corner ROIs (°C)."""
    center_mean = means(frames, indices, roi(CENTER_ROI)).mean()
    return float(max(abs(center_mean - means(frames, indices, roi((*corner, 20, 20))).mean())
                     for corner in CORNER_ORIGINS))


def warmup(times, values):
    for end in range(np.searchsorted(times, times[0] + 300_000_000_000), len(times)):
        start = np.searchsorted(times, times[end] - 300_000_000_000, side="right") - 1
        window = times[start:end + 1]
        if len(window) < 6000 or np.max(np.diff(window)) > 1_000_000_000:
            continue
        drift = float(np.ptp(values[start:end + 1]))
        if drift < 0.2:
            return times[end], drift
    raise ValueError("No stable, sufficiently sampled 300 s warmup window")


def offset_for(reference, raw, apply_offset):
    delta = np.asarray(reference) - np.asarray(raw)
    if not np.all(np.isfinite(delta)):
        raise ValueError("Nonfinite temperatures")
    uncorrected = float(np.max(np.abs(delta)))
    if uncorrected <= 1.5:
        return 0.0, uncorrected, True
    if not apply_offset:
        return 0.0, uncorrected, False
    offset = float(delta.mean())
    residual = float(np.max(np.abs(delta - offset)))
    return (offset if abs(offset) <= 3 and residual <= 1 else 0.0,
            residual if abs(offset) <= 3 and residual <= 1 else uncorrected,
            abs(offset) <= 3 and residual <= 1)


def verify(root, spec, apply_offset):
    times, frames = sequence(root, spec["sequence"])
    usable = usable_frames(frames)
    elapsed = (times - times[0]) / 1e9
    references = spec["references"]
    expected = [float(item["temperature_c"]) for item in references]
    if (len(expected) not in (2, 3) or len(set(expected)) != len(expected)
            or any(not 10 <= value <= 45 for value in expected)):
        raise ValueError("Provide 2–3 distinct references between 10 and 45 °C")
    intervals = [spec["warmup_s"], spec["flatfield_s"]] + [item["window_s"] for item in references]
    previous_end = 0.0
    runs = []
    for interval in intervals:
        start, end = map(float, interval)
        if not previous_end <= start < end <= elapsed[-1]:
            raise ValueError("Radiometry windows must be ordered, disjoint, and within the continuous run")
        runs.append(np.flatnonzero(usable & (elapsed >= start) & (elapsed < end)))
        previous_end = end
    good, valid, *reference_frames = runs
    if len(good) < 6000:
        raise ValueError("Warmup needs at least 6000 non-FFC samples")
    settled_at, drift = warmup(times[good], means(frames, good, roi(CENTER_ROI)))
    valid = valid[:30]
    if len(valid) != 30:
        raise ValueError("Flat field requires 30 valid frames after warmup")
    flat_delta = flat_field_delta(frames, valid)
    measured = []
    for item, valid in zip(references, reference_frames):
        if len(valid) < 30:
            raise ValueError("Each reference requires 30 valid frames after warmup")
        measured.append(float(means(frames, valid, roi(item["roi"])).mean()))
    offset, residual, passed = offset_for(expected, measured, apply_offset)
    return {"gain_mode": "high_gain_-20_120C", "raw_to_celsius_formula": "raw_u16 / 64.0 - 273.15",
            "warmup_minutes": float((settled_at - times[0]) / 60e9),
            "warmup_drift_c_per_5min": drift, "flat_field_max_delta_c": flat_delta,
            "scalar_offset_b_celsius": offset, "lab_max_error_celsius": residual,
            "references_celsius": expected, "measured_celsius": measured}, passed and flat_delta < FLAT_FIELD_LIMIT_C


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-dir", type=Path, required=True)
    parser.add_argument("--cad-params", type=Path, required=True)
    parser.add_argument("--calib-yaml", type=Path, required=True)
    parser.add_argument("--apply-offset", action="store_true")
    args = parser.parse_args()
    try:
        artifact = load_yaml(args.calib_yaml)
    except (ValueError, OSError, yaml.YAMLError) as error:
        parser.exit(1, f"Geometry artifact unavailable: {error}\n")
    artifact.update(qa_status="FAIL", qa_status_radio="FAIL")
    artifact.pop("radiometry_error", None)
    try:
        if artifact.get("qa_status_geom") != "PASS":
            raise ValueError("A passing geometry result is required")
        data, _, fingerprint = session_inputs(args.session_dir)
        if artifact.get("session_fingerprint") != fingerprint or artifact.get("cad_sha256") != digest(args.cad_params):
            raise ValueError("Geometry artifact belongs to a different manifest, evidence, or CAD revision")
        camera = artifact["cameras"]["p2_pro_lwir"]
        camera.pop("radiometry", None)
        camera["radiometry"], passed = verify(args.session_dir, data["radiometry"], args.apply_offset)
        if passed:
            artifact.update(qa_status="PASS", qa_status_radio="PASS")
    except (ValueError, TypeError, KeyError, OSError, yaml.YAMLError) as error:
        artifact["radiometry_error"] = str(error)
    write_yaml(args.calib_yaml, artifact)
    return 0 if artifact["qa_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
