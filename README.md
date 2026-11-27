# HALO V5.2 calibration

The HALO Pi captures lab data using the installed routing capture image. Keep calibration recordings and results on HALO in the ignored `raw/` and `results/` directories or in a separate HALO-local data directory. The capture wrapper calls the production capture script directly with an isolated mount and live segmentation disabled. It bypasses the extractor, transfer queue, and SENSE. The solvers run offline on HALO. [Original design](halo_calibration_design.md)

## Setup

Use the included snapshot of `HALO_V5_2_Parameter.json` from the V5.2 CAD directory. The solver records its SHA-256. Use Python 3.11 or newer and FFmpeg/FFprobe on HALO. Capture and export commands use Python's standard library. The solvers and installer use the dependencies in `requirements.txt`. Use a virtual environment and prepare wheels for the target Python version and architecture on an internet-connected machine before offline installation. The installer alone needs PyYAML.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links /path/to/wheelhouse -r requirements.txt
```

## Capture and Stage 0

Arrange exclusive access to the cameras for all lab runs. Confirm the PetG parts and V5.2 P2 Pro clamp, verify seating play below 0.05 mm, verify optical left/right by blocking each lens, and record the lens model, focus setup and deployed image mode. Verify focus at the closest capture distance after locking the focus rings. Verify the P2 Pro gain and apparent temperature decoding with known-temperature targets before setting the high-gain sign-off. Use the same production capture configuration throughout. Leave RGB hardware flips and ISP orientation fixed. The export starts from the recorded pixels before the production extraction rotation.

```sh
ROUTING_HALO=/home/pacehalo/Documents/development/HALO
LAB="$PWD/raw/v52-lab-01"
mkdir -p "$LAB/poses" "$LAB/thermal"
cp lab_inputs.example.yaml "$LAB/lab_inputs.yaml"
bash capture_lab.sh "$ROUTING_HALO" "$LAB/captures" stage0 70
python3 lab_capture.py "$LAB/captures/stage0" stage0 "$LAB/stage0.json"
```

Stage 0 uses one-to-one nearest pairing in the Pi's common sensor timestamp domain after `SyncReady`. It requires at least 20 pairs and maximum skew below 1 ms in the first ten seconds of eligible pairs. It also requires 60 seconds of both I²C logs with zero reported read failures and at most a one-second sample gap. The installed camera application must expose per-frame `SensorTimestamp` and `SyncReady` in JSON. Missing evidence causes the check to fail. Keep the original metadata and sensor logs. If software sync fails, diagnose the installed camera tooling or verify a hardware-sync setup before adapting the measurement method. [Raspberry Pi camera software](https://www.raspberrypi.com/documentation/accessories/camera-software.html)

## Geometry and radiometry

Record each geometry pose as a short timed clip, holding it still for at least a second before and after the selected exposure. Choose a zero-based left encoded frame index after sync. With `--thermal`, the export also selects the nearest LWIR frame within 50 ms of the left frame's encoder-derived UTC time. Use static dual-target poses because this pairing uses host timestamp estimates. The exporter writes one directory per pose with native-format `left.png`, `right.png`, optional native 256×192 little-endian `lwir.raw`, the IMU window when available, and `pose.json`.

```sh
bash capture_lab.sh "$ROUTING_HALO" "$LAB/captures" stereo-01 8
python3 lab_capture.py "$LAB/captures/stereo-01" pose "$LAB/poses/stereo-01" 90
```

- Fill `lab_inputs.yaml` with measured inner-corner grid dimensions and the pitch in millimetres. Use a thin asymmetric circle target visible to RGB and LWIR. Capture at least 25 chessboard fit poses and 20 thermal fit poses. Use at least three separate holdouts for each modality and one or two further dual-target poses for numerical overlays. Capture the overlay poses 3–5 m from the front bezel with a large heated circle board described by `overlay_grid` (the 18 mm training grid spans only about 1.4 thermal pixels per circle at 3 m; about 160 mm spacing, roughly 1.1 m × 1.6 m for a 4×11 grid, keeps about 8 px at 5 m). List the poses as `{pose, distance_m}`. The solver rejects other distances and any typed distance that differs by more than 15 % from the target distance it measures. Vary tilt, range, and image coverage. Keep the target fully visible and point order unambiguous in both views. Use the same chessboard orientation throughout each pairing.
- Capture at least six additional leveled upright chessboard poses for IMU alignment. Keep the detected board's negative Y direction physically up. Cover both pitch and roll with at least 20° of variation. The IMU fit uses stationary accelerometer readings as the upward specific-force vector and rejects excessive motion or poor pose diversity. The production logger supplies no per-report calibration status for this mode.
- For each laser pose, use a board perpendicular to the left optical axis and measure axial distance from the V5.2 front bezel datum, with the laser aligned parallel to that axis. Include one pose at 2.5–3.0 m and one at 5.0 m ± 0.05 m.
- Record one continuous radiometry clip in the closed rig. Start cold, keep the camera facing a constant target through the warmup window, then observe the flat field and the temperature references while the same capture is running. Keep a written time log from the start of the recording (a stopwatch is enough) with the start and end of each stable view and the contact thermometer readings. Set each window at least 5 s away from scene changes, and afterwards compare `measured_celsius` in the result with the log. Use disjoint windows in seconds from the first thermal timestamp. Provide 2–3 distinct targets between 10 and 45 °C with high emissivity. For flat field, fill the thermal view with a uniform warm target. Allow room for the large lossless source and packed thermal export.

```sh
bash capture_lab.sh "$ROUTING_HALO" "$LAB/captures" radio 1150
python3 lab_capture.py "$LAB/captures/radio" thermal "$LAB/thermal/radio"
```

Raw capture and derived export paths are case-sensitive on HALO. The exporter refuses to overwrite them. Use a new label or output name after a failed or interrupted run. The radiometry solver checks a stable 300 s window with at least 6,000 valid samples, then evaluates flat-field and reference windows. It rejects blank and frozen frames and three subsequent frames.

## Solve and install

```sh
CAD="$PWD/cad/HALO_V5_2_Parameter.json"
YAML="$PWD/results/v52-lab-01/calibration_v5.yaml"
.venv/bin/python calibrate_geom.py --session-dir "$LAB" --cad-params "$CAD" --output "$YAML"
.venv/bin/python calibrate_radio.py --session-dir "$LAB" --cad-params "$CAD" --calib-yaml "$YAML"
```

Run the offline tests after any code change: `.venv/bin/python -m unittest test_calibration -v`. The geometry result lists violated gates in `qa_failed_gates` and records the session paths in `raw_data_refs`.

Use `--apply-offset` only after checking the reference results for a constant bias. The offset is accepted only within ±3 °C and with maximum corrected reference error ≤1 °C. Select the RGB distortion model with `--distortion-model`: `plumb_bob` (default, five coefficients), `rational_model`, or `kannala_brandt` (fisheye). With fisheye RGB and pinhole LWIR, the relative pose is fitted in a common undistorted ray plane and validated in native thermal pixels. Inspect the numeric gates and the thermal overlays. Green marks measured points and red marks predicted points. The geometry step writes an intermediate artifact. The radiometry step writes the final status and checks it is using the same input manifest and CAD revision. [OpenCV fisheye model](https://docs.opencv.org/4.x/db/d58/group__calib3d__fisheye.html)

On HALO, run the installer only after the lab acceptance passes. It checks the running profile configuration, proper rotation, and all three QA results. It publishes a HALO-local runtime file in the uploader's existing config mount, retains the previous file if present, and restarts the uploader using its existing image. Keep both runtime files out of routing Git. The uploader uses the native IMU rotation and applies the 180° image transform once when configured. Stereo matrices and radiometry are available to downstream processing in the artifact.

```sh
.venv/bin/python install_calibration.py "$YAML" "$ROUTING_HALO"
sudo docker compose --project-directory "$ROUTING_HALO" logs --tail 40 uploader
```

Verify the startup line reports `imu_calibrated=True` and check a live frame at a known orientation with a matching IMU sample. If a previously published file is needed, retain a copy outside the routing checkout before reinstalling it through the same validation. Laboratory acceptance and deployment must be recorded on the physical rig.
