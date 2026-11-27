# Implementation Readiness Report — Stage 9

- **Target:** `halo_calibration_design.md`, DetailedRange lines 313–401 (FeatureRange 1–312 used as background)
- **Round:** 1
- **Reviewers:** `egm-implementation-readiness` (completed), `egm-codebase-details` (completed), `egm-style` (completed). Failed reviewers: none.
- **GoldfishContext:** `../AGENTS.md`, `../3D-Modellierung/V5/README.md`, `calibrate_geom.py`, `calibrate_radio.py`, `calibration.py`, `test_calibration.py`, `lab_capture.py`, `capture_lab.sh`, `install_calibration.py`, `lab_inputs.example.yaml`, `requirements.txt`, `README.md`, `cad/HALO_V5_2_Parameter.json`. Left out because missing on disk: `../3D-Modellierung/V5/HALO_V5_Parameter.json`, `../docs/designs/halo_calibration_plan.md`.

## Verdict: NOT READY (as a plan)

All three reviewers reached the same conclusion on their own. The Detailed Implementation Plan describes a **V5.1 / uv + pytest / `halo-stereo --snapshot` / PC-side** workflow. The repository implements a different **V5.2 / requirements.txt + offline wheelhouse + unittest / docker `capture_lab.sh` + `lab_capture.py` / solvers on HALO / `install_calibration.py`** workflow.

If someone follows lines 313–401 literally:
- they would "Create" files that already exist with a different contract, and could overwrite them;
- they would point at CAD files and build scripts that do not exist;
- they would run verification commands that cannot work;
- they would get no instructions for capturing lab data or deploying the result.

**Scope of this verdict:** the reviewers judged whether the document is a usable, accurate plan. They did not run the code. The code itself may be close to lab-ready: CLI flags, the CAD→OpenCV matrix, the offset rule (1.5 °C / 3 °C / 1 °C) and the 0.1 mm extrinsic test tolerance all match the plan. Whether the code works was not tested here.

Counts after deduplication: **6 Blockers, 14 Majors, 10 Nits.**

---

## 🔴 Blockers

**IR-B1 — V5.1 references everywhere; Phase 1 is already done** (lines 315, 321–328, 342, 354, 392)
*Raised by: implementation-readiness B1, codebase-details B1/B4, style B1*
- `3D-Modellierung/V5/HALO_V5_Parameter.json` and `build_v5_1.py` do not exist. The files that do exist are `HALO_V5_2_Parameter.json` and `build_v5_2.py`.
- Every "Modify" edit in item 1 is already present in the V5.2 JSON: `filament_material: PETG`, `optical_left_cad_key`, `m12_lens_model`, `focal_length_mm`, `hyperfocal_distance_m`, and `roof_tilt_deg: 21.0`.
- The code rejects non-V5.2 CAD (`calibrate_geom.py:177`, `calibration.py:69`).
- The plan never mentions the `Kalibrierung/cad/` snapshot or its `cad_sha256` binding.
- Line 21 of the same document already says "V5.2", so the document contradicts itself.
- `blender` is not on PATH. The V5 README uses the full Blender 5.2 path.

**IR-B2 — Toolchain and verification commands cannot run** (lines 330–333, 363, 382, 386–390)
*Raised by: implementation-readiness B5, codebase-details B2, style M1*
- There is no `pyproject.toml`, no `tests/` directory, no `uv`, no `pytest` and no `ruff`.
- What exists is `requirements.txt`, an offline `.wheelhouse/cp311-aarch64` install into `.venv`, and `test_calibration.py` written with `unittest` at the repo root.
- `uv sync` also conflicts with the offline requirement (line 295).
- The execution host is unclear: the plan says "PC", but the README says the solvers run on HALO (aarch64). `install_calibration.py` needs Linux `fcntl`.
- `Kalibrierung` is its own git repo, so "paths relative to `03_HALO/`" is ambiguous.

**IR-B3 — `calibrate_geom.py`, `calibrate_radio.py`, `README.md` marked "Create" but exist with a different contract** (lines 337, 349, 374)
*Raised by: codebase-details B3/M2, implementation-readiness M1*
- Planned writes and actual writes are assigned to different scripts. The plan says radiometry writes `bh1750` and reads `roof_tilt_deg`; in the code, `calibrate_geom.py:190,322` does both.
- Radiometry has preconditions the plan does not mention: `qa_status_geom == PASS`, and matching `session_fingerprint` and `cad_sha256`.
- Following the plan would overwrite working V5.2 code and the existing README.

**IR-B4 — No executable lab capture path** (lines 315, 386–397)
*Raised by: implementation-readiness B2, codebase-details M4*
- The plan treats capture as an external `halo-stereo --snapshot/--duration` step.
- The implemented path is `capture_lab.sh <ROUTING_HALO> <LAB_ROOT> <LABEL> <DURATION>`, which runs docker `capture_stereo.sh`, followed by `lab_capture.py stage0|pose|thermal`. That step does the frame selection, the ≤ 50 ms LWIR pairing and the P2 Pro YUYV unpacking.
- Neither file is in the plan. Non-goal NG5 ("no separate capture stack") is not reconciled with them.
- **This is the most critical gap for actually doing the calibration in the lab.**

**IR-B5 — Raw-data contract and `lab_inputs.yaml` schema undefined, and spec ≠ code** (lines 337–359 vs. spec 117–126)
*Raised by: implementation-readiness B3, codebase-details B3*
- **Spec contract:** `stage1_geom/left/*.png`, `lwir/*.npy`, `gravity/imu.csv` with columns `gx,gy,gz`, and `stage2_radio/{warmup,flatfield,refs}`.
- **Code contract:**
  - `poses/<name>/{left.png,right.png,lwir.raw,imu.csv,pose.json}`
  - IMU columns `utc_ns, accel_*_m_s2, gyro_*_rad_s`
  - one continuous `thermal/<seq>.raw + .csv`, cut into time windows
  - `lab_inputs.yaml` with keys `schema_version`, `sync_evidence`, `stage0.*`, `image_rotation_degrees`, `chessboard`, `thermal_grid`, `geometry.{stereo_train, stereo_holdout, thermal_train, thermal_holdout, imu, overlay, laser}`, `radiometry.{sequence, warmup_s, flatfield_s, references[]}`
- The plan defines neither contract.

**IR-B6 — RGB→LWIR overlay acceptance (G4) is not executable as written** (lines 345, 368, 395–397)
*Raised by: implementation-readiness B4, codebase-details M6, style M8*
- The plan asks for alpha-blend PNGs at 3–10 m and a visual check of "< 1.5 thermal px". It defines no depth or plane model for warping RGB pixels into LWIR, and no objective way to measure 1.5 px.
- The code instead computes a numeric `overlay_rms_px < 1.5` on 1–2 dual-target poses at any distance. It draws green/red circle markers and writes them to `<output>/overlays/`, not to `stage4_val/overlay/`.
- The plan has to choose one method and define how it is computed and where the result is recorded.

---

## 🟡 Majors

**IR-M1 — Incomplete file allowlist** (317–382)
*Raised by: codebase-details M3, implementation-readiness M1*
- These files are missing from the plan: `calibration.py` (shared helpers: `load_yaml`, the `select` path guard, atomic `write_yaml`, `digest`, `session_inputs`, `rotation_is_valid`), `lab_capture.py`, `capture_lab.sh`, `install_calibration.py`, `lab_inputs.example.yaml`, `requirements.txt`, `.gitignore` and `cad/`.

**IR-M2 — Deployment and downstream contract missing** (395–397)
*Raised by: implementation-readiness M2, codebase-details M11*
- `install_calibration.py <yaml> <ROUTING_HALO>` checks `capture_profile`, `image_rotation_degrees` ∈ {0, 180}, `coordinate_frame` and all three QA statuses. It then publishes the file in flow-matrix format and restarts the uploader.
- After that, the `imu_calibrated=True` log check should be made.
- The output path is `results/<session>/calibration_v5.yaml`, not `Kalibrierung/calibration_v5.yaml`.
- Without this step, a lab PASS never reaches the system that uses it.

**IR-M3 — Output YAML schema drifted** (342–347, spec 175–248)
*Raised by: implementation-readiness M3*
- The spec has `HALO_V5.1`, `cad_reference`, `raw_data_refs` (required by G7) and `sync.method`.
- The code writes `HALO_V5.2`, `schema_version`, `capture_profile`, `coordinate_frame`, `session_fingerprint`, `cad_sha256`, `overlay_rms_px` and `cad_baseline_mm`, and does **not** write `raw_data_refs`.
- Either add `raw_data_refs` or revise G7.

**IR-M4 — QA status lifecycle undefined** (347, 359, 173)
*Raised by: style M7, codebase-details B3, implementation-readiness N2*
- The geometry script always writes `qa_status: FAIL` and `qa_status_radio: PENDING`. The plan only allows PASS or FAIL and does not say what happens on a geometry PASS.

**IR-M5 — `--apply-offset` rule is ambiguous; "Cap" reads as clamping** (352, 358 vs. 166–167)
*Raised by: style M2/M3*
- Line 358 drops the condition "only when verification fails".
- "Hard cap |b| ≤ 3.0 °C" invites an implementation like `clip(b, -3, 3)`, but the intent is FAIL if |b| > 3.0 °C.
- The code matches the intent (`calibrate_radio.py:62–75`). Only the text is wrong.

**IR-M6 — LWIR intrinsics and mixed fisheye/pinhole method unspecified** (343, 345)
*Raised by: style M4, implementation-readiness M5, codebase-details M6*
- `CALIB_FIX_INTRINSIC` fixes the intrinsics of **both** cameras, not just one.
- The plan never says that LWIR intrinsics are fitted first, with `calibrateCamera` and `plumb_bob`.
- `cv2.stereoCalibrate` cannot mix `kannala_brandt` and pinhole models. The code fits in an undistorted ray plane instead (`calibrate_geom.py:107–113`).
- Also missing:
  - the 50 ms pairing tolerance
  - the thermal target specification (4×11 asymmetric grid, 18 mm)
  - how the circle mask gets thermal contrast
  - the normalisation method (the code uses min–max)

**IR-M7 — Source of `optical_left_cad_key` ambiguous** (327, 342)
*Raised by: style M5, codebase-details B3, implementation-readiness N1*
- The key is defined both in the CAD JSON and in `lab_inputs.yaml`. The code reads only the `lab_inputs.yaml` copy (`calibrate_geom.py:339`).
- This is a chirality risk (line 138): the left and right cameras could be swapped.

**IR-M8 — IMU method and thresholds open** (346, 159)
*Raised by: implementation-readiness M7, codebase-details M8, style M6*
- The plan allows "SH2_ACCELEROMETER or GAME_ROTATION_VECTOR, status ≥ 2" without choosing.
- The code uses `static_accelerometer_up` only, with board −Y as "up", and there is no calibration status.
- The code's thresholds are in the plan nowhere:
  - degeneracy: smallest singular value ≥ 0.15 and ≥ 20° tilt span per axis
  - stationarity: ≥ 20 samples over ≥ 1.5 s, |a| between 8 and 11 m/s², gyro ≤ 0.1 rad/s, spread < 0.5 m/s²
- "Rank/collinearity check" has no measurable criterion.

**IR-M9 — Laser depth metric and datum undefined** (344, 157)
*Raised by: implementation-readiness M6, style N1*
- The error metric is not defined. The code uses the mean Z of triangulated corners against `distance + (origin_y − front_bezel_y)`.
- The camera's optical centre is taken as the back face of the CAD PCB. The real entrance pupil of the M12 lens sits mm to tens of mm further forward, which is a relevant share of the 2 % budget at 2.75 m.
- Not specified: the target type and its size for detection at 5 m, the ±0.05 m band, and the setup (board perpendicular, laser parallel to the axis).
- "CAD-Datum-Offset" is ambiguous in German ("Datum" reads as "date"), and the hard-coded −6.8 mm duplicates a value that is in the JSON.

**IR-M10 — Radiometry thresholds and windowing unspecified** (355–357)
*Raised by: style M9, implementation-readiness M8, codebase-details M9*
- Missing minimum data amounts: ≥ 6000 warmup samples and no gap > 1 s; ≥ 30 valid frames per flat-field or reference window.
- Missing frame handling: blank frames (all 0 or 32768) and the frame before each duplicate are dropped.
- Missing: the hard-coded ROIs, 2–3 distinct reference temperatures between 10 and 45 °C, and ordered, non-overlapping time windows within one continuous clip.
- Missing: a maximum warmup duration for deciding "did not converge".

**IR-M11 — Undocumented geometry gates and wrong assertion list** (347)
*Raised by: codebase-details M7/M10, style N6*
- The code enforces gates the plan does not list:
  - baseline within 1 mm of the CAD baseline and of 90 mm, plus a direction check
  - minimum poses: 25 stereo, 20 thermal, ≥ 3 hold-outs per modality, 1–2 overlays, all pose directories distinct
  - laser bands 2.5–3.0 m and 5.0 ± 0.05 m
  - `resolution_px` taken from the Stage-0 `capture_profile`, not from `img.shape`
- `len(D) ∈ {12, 14}` can never occur, because the rational model is truncated to 8 coefficients.
- The plan mixes "assert", "Abbruch" (abort) and "FAIL + exit code 1" for what may be the same outcome. Python `assert` is disabled under `python -O`.

**IR-M12 — Error handling unspecified** (337–359)
*Raised by: implementation-readiness M9, codebase-details B3*
- The plan does not say what happens on detection failure, a missing file, or radiometry started after a geometry FAIL.
- The code catches the exception, writes `geometry_error` or `radiometry_error` into the YAML and fails the run.

**IR-M13 — Test plan does not match the implemented tests; Phase 2 has no checkpoint** (363–372, 317–382)
*Raised by: codebase-details M1, implementation-readiness M10/M12*
- **No tests yet for:** laser gate, reprojection/epipolar FAIL gate, CAD-baseline abort, LWIR hold-out gate, CAD parsing / det = +1, flat-field ROI, two-script merge exit code.
- **Tests that exist but are not in the plan:** stereo timestamp pairing, mixed fisheye/pinhole, installer `validate()`.
- Phase 2 builds both solvers with no tests in between; all tests come in Phase 3.

**IR-M14 — Stage 0 is a manual checklist in the plan but machine-checked in the code** (377, 396)
*Raised by: implementation-readiness M13, codebase-details M2*
- The code requires `stage0.json` with ≥ 20 SyncReady pairs, skew < 1 ms, and 60 s of I2C logging with zero failures and gaps ≤ 1 s.
- It also requires the `stage0.*` booleans and an `evidence_note` in `lab_inputs.yaml`. Without them the solvers refuse to run.

---

## 🟢 Nits

| ID | Lines | Finding | Source |
|---|---|---|---|
| IR-N1 | 343 | Default distortion model (`plumb_bob`) not stated; no selection rule while OQ1 is open (e.g. by HFOV or by comparing hold-out RMS) | IR M4, style N3 |
| IR-N2 | 340/352 | Same file passed as `--output` to one script and `--calib-yaml` to the other | style N3 |
| IR-N3 | 345 | 16→8-bit normalisation method not named | style N2, IR N4 |
| IR-N4 | 356/163 | "rollend" vs "gleitend" used for the same 300 s window | style N4 |
| IR-N5 | 357/164 | "30 valid frames" (exactly or at least?) and "10 % margin" (per axis?) underspecified | style N5 |
| IR-N6 | 333 | Python version belongs in `requires-python`, not in the dependency list; `ruff` has no config (moot after IR-B2) | style N7, CD N1 |
| IR-N7 | 315, 377, 390, 396 | Stage-0 checklist and `halo-stereo` prerequisites repeated 3–4 times; point to one place | style N8 |
| IR-N8 | 379–382 | `AGENTS.md` item 7 not done; the parent `AGENTS.md` still points to `Hardware-Modelling/V3` and `Software-System/`, which do not exist; it is outside the Kalibrierung git repo | IR N5, CD M5 |
| IR-N9 | spec 143/218 | LWIR CAD anchor `[+45.25, −21.25, +6.45]` is a V5.1 value (≈ `[+50.75, −21.25, +6.51]` for V5.2) | IR N7 |
| IR-N10 | 384–397, 401 | No lab equipment list (laser rangefinder accuracy, ≤ ±0.2 °C thermometer, 10–45 °C references, 2-axis level), no recapture procedure after a FAIL; "Drafted & Finalized" footer overstates the status | IR N8, style N9 |

---

## Recommended remediation path

The fastest way to "ready for calibration" is to **rewrite lines 313–401 against the existing V5.2 code**, not to implement the current plan:

1. Retarget every path and version to V5.2 (`HALO_V5_2_Parameter.json`, the `cad/` snapshot, `build_v5_2.py`) and turn Phase 1 into "verify". (B1)
2. Replace uv/pytest/ruff with `.venv` + `requirements.txt` + wheelhouse + `python -m unittest test_calibration -v`, and name HALO (aarch64) as the execution host. (B2)
3. Change items 3–6 from Create to Modify or Verify, and add `calibration.py`, `lab_capture.py`, `capture_lab.sh`, `install_calibration.py` and `lab_inputs.example.yaml` to the file list. (B3, M1)
4. Add a "lab run" section in the order the operator works:
   1. `capture_lab.sh`
   2. `lab_capture.py stage0/pose/thermal`
   3. fill in `lab_inputs.yaml`
   4. `calibrate_geom.py`
   5. `calibrate_radio.py`
   6. `install_calibration.py`
   7. check the log for `imu_calibrated=True`

   (B4, M2, M14)
5. Replace the raw-data contract in spec §2 with the implemented one and document the `lab_inputs.yaml` schema; reconcile the output YAML keys with G7. (B5, M3)
6. Redefine G4 as the numeric `overlay_rms_px` gate. (B6)
7. Write down the thresholds the code already enforces: M5, M8–M11, and the QA status lifecycle (M4).
8. Decide: add the missing tests (laser gate, CAD parsing, flat field, merge exit code) or drop them from the plan. (M13)

Separately from the document: run `python -m unittest test_calibration -v` on HALO to get evidence that the **code** is ready. This review did not run it.
