"""Inspect isolated HALO recordings and export their native sensor data."""
import argparse
import bisect
import csv
import json
import subprocess
from fractions import Fraction
from pathlib import Path


PROFILE_KEYS = ("width", "height", "fps", "left_camera_index", "right_camera_index")


def source_session(capture):
    sessions = [p for p in (capture / "sessions").iterdir() if (p / ".capture_complete").is_file()]
    if len(sessions) != 1:
        raise ValueError("Expected exactly one complete capture")
    return sessions[0]


def camera_samples(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError(f"Expected per-frame metadata array in {path}")
    rows = [(int(item["SensorTimestamp"]), str(item.get("SyncReady")).lower() in ("1", "true"))
            for item in data]
    require_ordered([ns for ns, _ in rows])
    return rows


def require_ordered(times):
    if not times or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("Timestamps must be present and strictly increasing")


def stereo_pairs(left, right):
    left_ready = [(index, stamp) for index, (stamp, ok) in enumerate(left) if ok]
    right_ready = [(index, stamp) for index, (stamp, ok) in enumerate(right) if ok]
    left_times = [stamp for _, stamp in left_ready]
    right_times = [stamp for _, stamp in right_ready]
    last = -1
    for position, (index, stamp) in enumerate(left_ready):
        if not right_times:
            return
        right_index, right_stamp = right_ready[nearest(right_times, stamp)]
        if right_index > last and nearest(left_times, right_stamp) == position:
            last = right_index
            yield index, right_index, stamp, abs(stamp - right_stamp)


def nearest(times, stamp):
    index = bisect.bisect_left(times, stamp)
    return min(range(max(0, index - 1), min(len(times), index + 1)),
               key=lambda i: abs(times[i] - stamp))


def probe(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=time_base,width,height:frame=best_effort_timestamp", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    )
    data = json.loads(result.stdout)
    stream, = data["streams"]
    period = Fraction(stream["time_base"]) * 1_000_000_000
    timestamps = [int(int(row["best_effort_timestamp"]) * period) for row in data["frames"]]
    require_ordered(timestamps)
    return (stream["width"], stream["height"]), timestamps


def i2c_check(session):
    report = {}
    for source in ("imu", "light"):
        log = (session / "logs" / f"{source}.log").read_text(encoding="utf-8")
        with (session / f"{source}.csv").open(newline="", encoding="utf-8") as file:
            times = [int(row["monotonic_ns"]) for row in csv.DictReader(file)]
        require_ordered(times)
        duration = (times[-1] - times[0]) / 1e9
        gap = max(((b - a) / 1e9 for a, b in zip(times, times[1:])), default=0)
        failures = sum("read failed" in line.lower() for line in log.splitlines())
        if duration < 60 or gap > 1 or failures:
            raise ValueError(f"{source}: need 60 s, no read errors and <=1 s gaps")
        report[source] = {"samples": len(times), "duration_s": duration, "max_gap_s": gap,
                          "read_failures": failures}
    return report


def capture_profile(capture, meta):
    return {**{key: meta[key] for key in PROFILE_KEYS},
            "camera_args_sha256": (capture / "camera-args.sha256").read_text().split()[0]}


def stage0(capture, session):
    pairs = list(stereo_pairs(camera_samples(capture / "left-metadata.json"),
                              camera_samples(capture / "right-metadata.json")))
    if len(pairs) < 20:
        raise ValueError("Expected 20 paired exposures with both cameras SyncReady")
    first_ten_seconds = [row for row in pairs if row[2] - pairs[0][2] <= 10_000_000_000]
    if len(first_ten_seconds) < 20 or max(row[3] for row in first_ten_seconds) >= 1_000_000:
        raise ValueError("Stereo sync gate failed in the first 10 s after readiness")
    meta = json.loads((session / "capture.json").read_text(encoding="utf-8"))
    return {"method": "rpi.sync", "verified_under_1ms": True,
            "paired_frames": len(first_ten_seconds),
            "max_skew_ns": max(row[3] for row in first_ten_seconds),
            "capture_profile": capture_profile(capture, meta),
            "image_rotation_degrees": int((capture / "image-rotation.txt").read_text()),
            "i2c": i2c_check(session), "capture_id": meta["session_id"]}


def thermal_source(session):
    source = session / ".thermal.partial" / "thermal.nut"
    size, times = probe(source)
    meta = json.loads((session / "capture.json").read_text(encoding="utf-8"))
    if (size != (256, 384) or times[0] < meta["started_at_utc_ns"] - 10_000_000_000
            or times[-1] > meta["finished_at_utc_ns"] + 10_000_000_000):
        raise ValueError("Thermal source format or host UTC timeline disagrees with capture")
    return source, times


def export_thermal(source, times, output):
    """Store all native little-endian counts in one packed file, with UTC times."""
    frame_bytes = 256 * 192 * 2
    command = ["ffmpeg", "-v", "error", "-i", str(source), "-fps_mode",
               "passthrough", "-pix_fmt", "yuyv422", "-f", "rawvideo", "pipe:1"]
    with output.with_suffix(".raw").open("xb") as raw, +            subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        try:
            for _ in times:
                frame = process.stdout.read(frame_bytes * 2)
                if len(frame) != frame_bytes * 2:
                    raise ValueError("Thermal stream truncated")
                raw.write(frame[frame_bytes:])
            if process.stdout.read(1) or process.wait():
                raise ValueError("Thermal video and timestamp counts differ")
        finally:
            if process.poll() is None:
                process.kill()
    with output.with_suffix(".csv").open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["utc_ns"])
        writer.writerows((stamp,) for stamp in times)


def export_pose(capture, session, output, left_index, thermal):
    meta = json.loads((session / "capture.json").read_text(encoding="utf-8"))
    left = camera_samples(capture / "left-metadata.json")
    right = camera_samples(capture / "right-metadata.json")
    videos = [session / "video" / f"{side}.mkv" for side in ("left", "right")]
    timing = [probe(video) for video in videos]
    if any(size != (meta["width"], meta["height"]) or len(times) != len(samples)
           for (size, times), samples in zip(timing, (left, right))):
        raise ValueError("Video dimensions or frame counts disagree with camera metadata")
    _, right_index, _, skew = next((row for row in stereo_pairs(left, right) if row[0] == left_index),
                                   (-1, -1, -1, 1_000_000))
    if skew >= 1_000_000:
        raise ValueError("Selected left frame has no unique right match under 1 ms")
    pts = timing[0][1]
    utc_ns = meta["left_first_frame_utc_ns"] + pts[left_index] - pts[0]
    output.mkdir()
    for side, video, index in zip(("left", "right"), videos, (left_index, right_index)):
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{index})",
                        "-frames:v", "1", str(output / f"{side}.png")], check=True)
    evidence = {"utc_ns": utc_ns, "left_index": left_index, "right_index": right_index,
                "stereo_skew_ns": skew, "capture_id": meta["session_id"],
                "capture_profile": capture_profile(capture, meta)}
    if thermal:
        source, times = thermal_source(session)
        index = nearest(times, utc_ns)
        skew = abs(times[index] - utc_ns)
        if skew > 50_000_000:
            raise ValueError("Thermal sample more than 50 ms from camera frame")
        result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-vf",
                                 f"select=eq(n\\,{index})", "-frames:v", "1", "-pix_fmt", "yuyv422",
                                 "-f", "rawvideo", "pipe:1"], check=True, capture_output=True)
        if len(result.stdout) != 256 * 384 * 2:
            raise ValueError("Expected one full thermal frame")
        (output / "lwir.raw").write_bytes(result.stdout[256 * 192 * 2:])
        evidence.update(thermal_utc_ns=times[index], thermal_skew_ns=skew)
    imu = session / "imu.csv"
    if imu.is_file():
        with imu.open(newline="", encoding="utf-8") as file:
            rows = [r for r in csv.DictReader(file) if abs(int(r["utc_ns"]) - utc_ns) <= 1_000_000_000]
        if rows:
            with (output / "imu.csv").open("x", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    (output / "pose.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("stage0")
    check.add_argument("output", type=Path)
    pose = commands.add_parser("pose")
    pose.add_argument("output", type=Path)
    pose.add_argument("left_frame", type=int)
    pose.add_argument("--thermal", action="store_true")
    radio = commands.add_parser("thermal")
    radio.add_argument("output_stem", type=Path)
    args = parser.parse_args()
    try:
        session = source_session(args.capture)
        if args.command == "stage0":
            evidence = stage0(args.capture, session)
            with args.output.open("x", encoding="utf-8") as file:
                json.dump(evidence, file, indent=2)
        elif args.command == "pose":
            export_pose(args.capture, session, args.output, args.left_frame, args.thermal)
        else:
            export_thermal(*thermal_source(session), args.output_stem)
    except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Lab export failed: {error}\n")


if __name__ == "__main__":
    main()
