Status: resolved (2026-11-27)

# Goldfish Annotated Review Report

## Resolution Log (user decisions)

**Rule set by the user after item 5:** where the code is equal or better, the document follows the code. Only where the code is worse is a code fix decided.

| Item | Decision | Result |
|---|---|---|
| 1 V5.1→V5.2 | Accepted, whole document | applied |
| 2 Toolchain | Accepted, HALO only | applied |
| 3 Create→Verify, bh1750 in geom | Accepted | applied |
| 4 Capture path | Accepted; `halo-stereo` assumed replaced by the routing capture image (assumption noted in the doc's change log) | applied |
| 5 Data contract | Accepted with a risk note on the manually typed radiometry windows | applied |
| 6 Overlay distance | B: code fix, `geometry.overlay[].distance_m` with a 3–10 m check | doc applied; **code to-do** |
| 7, 8, 10–14, 16–18, 20–22 | Code equal or better → document follows code (automatic under the user's rule) | applied |
| 9 `raw_data_refs` | A: code fix, add paths alongside the hashes | doc applied; **code to-do** |
| 15 Laser datum | Physics limit, the same assumption in spec and code → documented as a known bias (≈ 0.4 % at 2.75 m for 10 mm) | applied |
| 19 Missing tests | A: all 7 recorded as to-dos (plus 2 tests for items 6 and 9) | doc applied; **code to-do** |
| Declined Nits | no change | — |

**Totals:** 22 accepted (19 doc-only, 3 with code to-dos), 0 contested, 0 escalated, 8 declined, 0 unaddressed.

**New observation while applying the fixes:** `calibration.py:89` builds `session_fingerprint` only from the digest of `lab_inputs.yaml` and the contents of `stage0.json`. Pose images and thermal raw data are not hashed. The document now states this, but no item covers it. This is a G7 reproducibility gap: changed raw images would not change the fingerprint.

**Target:** `halo_calibration_design.md` (lines 313–401, Detailed Implementation Plan)
**Source findings:** [implementation_readiness_report.md](implementation_readiness_report.md) (Stage 9, round 1)
**Mode:** interactive breakdown, one item at a time. No edits are applied until every item is decided.

**Elephant spot-check before classifying.** I opened the code and docs myself to confirm the reviewers' central claims:
- [README.md](README.md) describes V5.2, `capture_lab.sh` + `lab_capture.py`, a `.venv` built from a wheelhouse, solvers running on HALO, and `install_calibration.py`.
- `calibrate_geom.py:177` rejects any CAD file that is not V5.2.
- `calibrate_geom.py:213–221` enforces the pose counts.
- `calibrate_geom.py:334–335` writes the initial statuses `FAIL` / `PENDING`.
- `3D-Modellierung/V5/` contains `build_v5_2.py` and `HALO_V5_2_Parameter.json`. It has no `build_v5_1.py` and no `HALO_V5_Parameter.json`.

**Cross-cutting note.** The FeatureRange (lines 1–312) carries the same V5.1 references and the old data contract: lines 11, 13, 21, 30–36, 57, 64–65, 76–78, 85–126, 150–151, 170, 177–231 and 301–303. Fixes restricted to lines 313–401 would leave the spec contradicting the plan. Item 1 asks whether the fixes should cover the whole document.

Category totals:
- PROPOSE FIX: 22 (6 Blockers, 14 Majors, 2 Nits)
- CONTEST: 0
- ESCALATE: 0
- DECLINE: 8 Nits

Four PROPOSE FIX items need a design decision from you before the fix text can be final. Each of them lists the options: items 6, 9, 15 and 16.

---

## Prioritized Findings & AI Suggestions

### [Issue 1] [`implementation-readiness`, `codebase-details`, `style`] - Severity: Blocker — IR-B1 V5.1 references; Phase 1 already done
*   **Affected Scope:** [Lines 315–328, 342, 354, 392](halo_calibration_design.md#L315-L392)
*   **Discrepancy Description:** The plan modifies `3D-Modellierung/V5/HALO_V5_Parameter.json` (V5.1) and runs `build_v5_1.py`. Neither file exists. All of the item-1 fields are already in `HALO_V5_2_Parameter.json`. The `cad/` snapshot and its `cad_sha256` binding are not mentioned. `blender` is not on PATH.
*   **Rationale:** An implementer hits missing files immediately, and the code rejects non-V5.2 CAD.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Verified on disk.
*   ***Proposed Edit:***
    *   Location: line 315, item 1 (lines 321–328), lines 342, 354, 391–394.
    *   Change:
        *   Every `HALO_V5_Parameter.json` (V5.1) becomes `HALO_V5_2_Parameter.json`. `3D-Modellierung/V5/` is the master copy; the solvers read the snapshot `Kalibrierung/cad/HALO_V5_2_Parameter.json`, whose SHA-256 is recorded as `cad_sha256` and checked again by `calibrate_radio.py`.
        *   Item 1 becomes "(Verify — Felder bereits vorhanden)": confirm that the fields are present, keep the snapshot in sync with the master copy, and fill in OQ1 (`m12_lens_model`, `focal_length_mm`, `hyperfocal_distance_m`) in both copies.
        *   `build_v5_1.py` becomes `build_v5_2.py`.
        *   `blender` becomes `"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"`.
        *   "V5.1-Mechanik" becomes "V5.2-Mechanik (`HALO_V5_2_P2_Pro_Klemme`)". `halo_v5_1_calibration_hardware_design.md` stays as the historical source.
    *   **Scope question:** should the same V5.1→V5.2 replacement also be made in the FeatureRange?

### [Issue 2] [`implementation-readiness`, `codebase-details`, `style`] - Severity: Blocker — IR-B2 Toolchain and commands
*   **Affected Scope:** [Lines 330–333, 363–365, 382, 386–390](halo_calibration_design.md#L330-L390)
*   **Discrepancy Description:** The plan uses `pyproject.toml`, `uv`, `pytest`, `ruff` and a `tests/` directory. None of these exist. The repo uses `requirements.txt`, a `.venv`, an offline wheelhouse and `unittest`. The plan names a PC as the execution host, but the code runs on HALO (aarch64, Linux `fcntl`).
*   **Rationale:** The verification commands cannot run.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:***
    *   Item 2 becomes "`Kalibrierung/requirements.txt` (Verify)": `numpy>=1.26,<3`, `opencv-python-headless>=4.10,<5`, `scipy>=1.12,<2`, `PyYAML>=6,<7`; Python ≥ 3.11; offline install with `python3 -m venv .venv && .venv/bin/python -m pip install --no-index --find-links <wheelhouse> -r requirements.txt`, with the wheelhouse built in advance for cp311-aarch64.
    *   Line 315 becomes: "Pfade unter `Kalibrierung/` sind relativ zum Git-Repository `Kalibrierung/`; CAD-Pfade relativ zu `03_HALO/`. Ausführungsort der Solver: HALO (Raspberry Pi 5, aarch64, Linux)".
    *   Verification Plan: replace the uv/ruff lines with `cd Kalibrierung && .venv/bin/python -m unittest test_calibration -v`. Drop linting, or name a tool explicitly.
    *   Line 382: change the test gate to the same command.

### [Issue 3] [`codebase-details`, `implementation-readiness`] - Severity: Blocker — IR-B3 Solvers and README marked "Create"
*   **Affected Scope:** [Lines 337–359, 374–377](halo_calibration_design.md#L337-L377)
*   **Discrepancy Description:** `calibrate_geom.py`, `calibrate_radio.py` and `README.md` exist. The responsibilities differ: `calibrate_geom.py` writes `bh1750` and `roof_tilt_deg`. Radiometry requires `qa_status_geom == PASS` and matching `session_fingerprint` / `cad_sha256`.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:***
    *   Items 3, 4 and 6 change from "(Create)" to "(Verify/Modify — existiert, V5.2-Implementierung)".
    *   Move the `bh1750` / `roof_tilt_deg` bullet from item 4 to item 3.
    *   Add to item 4: "Vorbedingungen: `qa_status_geom == "PASS"`, identischer `session_fingerprint` und `cad_sha256` wie im Geometrie-Artefakt; sonst `radiometry_error` + Exit-Code `1`."

### [Issue 4] [`implementation-readiness`, `codebase-details`] - Severity: Blocker — IR-B4 No lab capture path
*   **Affected Scope:** [Lines 315, 384–397](halo_calibration_design.md#L315-L397); conflicts with NG5 (line 44)
*   **Discrepancy Description:** The plan names `halo-stereo --snapshot/--duration`. In reality the capture path is `capture_lab.sh` (docker `capture` service, production `capture_stereo.sh`) followed by `lab_capture.py stage0|pose|thermal`. Neither file is in the plan.
*   ***AI Suggestion:*** PROPOSE FIX. The NG5 part is partly contestable: according to the README, `capture_lab.sh` calls the production capture script, so it is not a separate capture stack. The plan still has to name it.
*   ***Proposed Edit:***
    *   Add item "`Kalibrierung/capture_lab.sh` (Verify)" with the signature `capture_lab.sh <ROUTING_HALO> <LAB_ROOT> <LABEL> <DURATION_S>`. It runs the production capture image through `docker compose run`, with segmentation, extractor and transfer disabled.
    *   Add item "`Kalibrierung/lab_capture.py` (Verify)" with the modes `stage0 <capture> <stage0.json>`, `pose <capture> <out> <frame_idx> [--thermal]` and `thermal <capture> <out>`. It pairs LWIR to the left frame within 50 ms and unpacks the 256×384 YUYV P2 Pro frame.
    *   Line 315 and NG5: clarify that the lab capture goes through the production capture image via a wrapper, without its own sensor logic.

### [Issue 5] [`implementation-readiness`, `codebase-details`] - Severity: Blocker — IR-B5 Raw-data contract and `lab_inputs.yaml` schema
*   **Affected Scope:** [Lines 337–359](halo_calibration_design.md#L337-L359); spec §2 lines 117–126
*   **Discrepancy Description:** The plan defines no schema, and the spec contract does not match the code.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:***
    *   Add a subsection "Daten-Kontrakt (implementiert)" before Phase 2. It holds two tables.
    *   **Session layout:**
        *   `raw/<session>/lab_inputs.yaml`
        *   `stage0.json`
        *   `poses/<name>/{left.png,right.png,lwir.raw (uint16 LE 256×192),imu.csv (utc_ns,accel_{x,y,z}_m_s2,gyro_{x,y,z}_rad_s),pose.json}`
        *   `thermal/<seq>.raw + <seq>.csv (utc_ns)`
    *   **`lab_inputs.yaml` keys (type / unit / meaning):**
        *   `schema_version`, `rig_version: HALO_V5.2`, `sync_evidence`
        *   `lens_model`, `image_rotation_degrees ∈ {0,180}`, `optical_left_cad_key`
        *   `stage0.{focus_verified,chirality_verified,p2_pro_seated,high_gain_verified}` (bool) and `stage0.evidence_note`
        *   `chessboard.{pattern,spacing_mm}`, `thermal_grid.{pattern,spacing_mm}`
        *   `geometry.{stereo_train,stereo_holdout,thermal_train,thermal_holdout,imu,overlay}` (lists of pose paths) and `geometry.laser[].{pose,distance_m}`
        *   `radiometry.{sequence,warmup_s,flatfield_s}` and `radiometry.references[].{window_s,temperature_c,roi}`
    *   Reference `lab_inputs.example.yaml` as the template.
    *   If whole-document scope is chosen in item 1, spec §2 is replaced by the same table.

### [Issue 6] [`implementation-readiness`, `codebase-details`, `style`] - Severity: Blocker — IR-B6 Overlay acceptance (G4)
*   **Affected Scope:** [Lines 345, 368, 395–397](halo_calibration_design.md#L345-L397); G4 line 33
*   **Discrepancy Description:** The visual alpha-blend check at 3–10 m cannot be measured. The code computes `overlay_rms_px < 1.5` on 1–2 dual-target poses and draws green/red markers in `<output>/overlays/`.
*   ***AI Suggestion:*** PROPOSE FIX, **decision needed**
*   ***Proposed Edit (option A, recommended: adopt what the code does):***
    *   Line 345 becomes: "Overlay-Gate numerisch: `overlay_rms_px < 1.5` Thermal-px auf 1–2 separaten Dual-Target-Posen (`geometry.overlay`), Marker-PNGs (grün = gemessen, rot = prädiziert) unter `<output-dir>/overlays/` zur Sichtkontrolle."
    *   Adjust G4 and test line 368 to match.
*   **Option B:** keep 3–10 m as a requirement. The code and `lab_inputs` would then need a distance check, which is new code.

### [Issue 7] [`codebase-details`, `implementation-readiness`] - Severity: Major — IR-M1 Incomplete file allowlist
*   **Affected Scope:** [Lines 317–382](halo_calibration_design.md#L317-L382)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Add the following items, each marked (Verify):
    *   `calibration.py`: shared helpers `load_yaml`, `select`, `write_yaml`, `digest`, `session_inputs`, `rotation_is_valid`. Both solvers must reuse them.
    *   `install_calibration.py` (see Issue 8)
    *   `lab_inputs.example.yaml`
    *   `.gitignore`: `/raw/`, `/results/`, `/.venv/`, `/.wheelhouse/`
    *   `cad/HALO_V5_2_Parameter.json`

    `capture_lab.sh` and `lab_capture.py` are covered by Issue 4.

### [Issue 8] [`implementation-readiness`, `codebase-details`] - Severity: Major — IR-M2 Deployment missing
*   **Affected Scope:** [Lines 395–397](halo_calibration_design.md#L395-L397)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:***
    *   Add item "`install_calibration.py <yaml> <ROUTING_HALO>` (Verify)". It checks `capture_profile`, `image_rotation_degrees`, `coordinate_frame: native_optical_left` and all three QA statuses. It then writes `config/calibration_v5.yaml` in the routing checkout and restarts the uploader.
    *   Lab acceptance gets two more steps: run the installer, then check `docker compose logs uploader` for `imu_calibrated=True`.
    *   The output path becomes `results/<session>/calibration_v5.yaml`.

### [Issue 9] [`implementation-readiness`] - Severity: Major — IR-M3 Output YAML schema drift / `raw_data_refs`
*   **Affected Scope:** [Lines 342–347](halo_calibration_design.md#L342-L347); spec lines 175–248, G7
*   ***AI Suggestion:*** PROPOSE FIX, **decision needed**
*   ***Proposed Edit:***
    *   Add the implemented top-level key set to item 3: `schema_version`, `rig_version`, `qa_status*`, `session_fingerprint`, `cad_sha256`, `capture_profile`, `image_rotation_degrees`, `coordinate_frame`, `sync`, `cameras`, `lens_model`, `imu_bno085`, `bh1750`, `qa_metrics`.
    *   **Option A:** `session_fingerprint` + `cad_sha256` replace `raw_data_refs`, and G7 is reworded to say so.
    *   **Option B:** add `raw_data_refs` to the code, which is a code change.

### [Issue 10] [`style`, `codebase-details`, `implementation-readiness`] - Severity: Major — IR-M4 QA status lifecycle
*   **Affected Scope:** [Lines 347, 359](halo_calibration_design.md#L347-L359)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Line 347: "Schreibt initial `qa_status: FAIL`, `qa_status_radio: PENDING`; `qa_status_geom` = `PASS`/`FAIL`. Nur `calibrate_radio.py` kann `qa_status` auf `PASS` setzen. Exit-Code `0` nur bei `qa_status_geom == PASS`."

### [Issue 11] [`style`] - Severity: Major — IR-M5 `--apply-offset` condition and wording "Cap"
*   **Affected Scope:** [Line 358](halo_calibration_design.md#L358)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** "Zuerst Verifikation (`max|T_raw − T_ref| ≤ 1.5 °C` → `b = 0`, PASS). Nur wenn diese fehlschlägt **und** `--apply-offset` gesetzt ist: `b = mean(T_ref − T_raw)`; PASS nur bei `|b| ≤ 3.0 °C` und `max|T_raw + b − T_ref| ≤ 1.0 °C`, sonst FAIL (kein Clipping von `b`)."

### [Issue 12] [`style`, `implementation-readiness`, `codebase-details`] - Severity: Major — IR-M6 LWIR intrinsics / mixed fisheye-pinhole
*   **Affected Scope:** [Lines 343, 345](halo_calibration_design.md#L343-L345)
*   ***AI Suggestion:*** PROPOSE FIX (also absorbs the default-model Nit IR-N1 and the normalisation Nit IR-N3)
*   ***Proposed Edit:*** Line 345 is rewritten as an ordered list:
    1. LWIR intrinsics with `cv2.calibrateCamera` (`plumb_bob`) on `thermal_train` (4×11 asymmetric circle grid, spacing from `lab_inputs`, min–max 16→8-bit normalisation).
    2. LWIR↔left extrinsics with both sets of intrinsics fixed. For `kannala_brandt`, fitted in the common undistorted ray plane.
    3. Pairing: LWIR frame within 50 ms of the left frame, static poses only.
    4. Validation on `thermal_holdout` (< 1.0 px).

    Line 343: "Default `plumb_bob`".

### [Issue 13] [`style`, `codebase-details`, `implementation-readiness`] - Severity: Major — IR-M7 Source of `optical_left_cad_key`
*   **Affected Scope:** [Lines 327, 342](halo_calibration_design.md#L327-L342)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Line 342: "`cam_left` = CAD-Eintrag, den `lab_inputs.yaml: optical_left_cad_key` benennt (nach Stage-0-Chiralitätscheck). Die gleichnamige CAD-JSON-Kopie ist nur Dokumentation und wird nicht gelesen."

### [Issue 14] [`implementation-readiness`, `codebase-details`, `style`] - Severity: Major — IR-M8 IMU method and thresholds
*   **Affected Scope:** [Line 346](halo_calibration_design.md#L346)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:***
    *   Method: "`static_accelerometer_up`: gemittelter Beschleunigungsvektor je Pose als 'oben'; Kamera-'oben' = −Y des erkannten Schachbretts."
    *   Stationarity: "≥ 20 Samples über ≥ 1.5 s, |a| ∈ [8, 11] m/s², Gyro ≤ 0.1 rad/s, Streuung < 0.5 m/s²".
    *   Degeneracy: "kleinster Singulärwert ≥ 0.15 und ≥ 20° Kippspanne je Achse".
    *   Remove "Kalibrierstatus ≥ 2" and `GAME_ROTATION_VECTOR`.

### [Issue 15] [`implementation-readiness`, `style`] - Severity: Major — IR-M9 Laser depth metric and datum
*   **Affected Scope:** [Line 344](halo_calibration_design.md#L344)
*   ***AI Suggestion:*** PROPOSE FIX, **decision needed** (entrance pupil)
*   ***Proposed Edit:***
    *   "Metrik: mittleres Z der triangulierten Schachbrett-Ecken im unrektifizierten `cam_left`-Frame vs. `distance_m + (origin_y − front_bezel_y_mm)/1000` (aus CAD-JSON, kein hartkodierter Wert). Aufbau: Board senkrecht zur optischen Achse, Laser parallel, Messung ab Front-Bezel-Bezugsfläche. Bänder: 2.5–3.0 m und 5.0 ± 0.05 m, je ≥ 1 Pose."
    *   "CAD-Datum-Offset" becomes "Offset ab CAD-Bezugsfläche".
    *   **Open point:** the optical centre is taken as the CAD PCB plane, while the real M12 entrance pupil lies further forward. Should this be recorded as a known bias, or should a correction field be planned once OQ1 is answered?

### [Issue 16] [`style`, `implementation-readiness`, `codebase-details`] - Severity: Major — IR-M10 Radiometry thresholds and windows
*   **Affected Scope:** [Lines 355–357](halo_calibration_design.md#L355-L357)
*   ***AI Suggestion:*** PROPOSE FIX, **decision needed** (maximum warmup)
*   ***Proposed Edit:***
    *   FFC: "verwirft leere Frames (alle 0 oder 32768), identische Folgeframes, den Frame davor und k = 3 Nachfolger".
    *   Warmup: "≥ 6000 gültige Samples im 300-s-Fenster, keine Lücke > 1 s, innerhalb `radiometry.warmup_s`; nicht erreicht → FAIL".
    *   Flat field and references: "erste 30 gültige Frames im jeweiligen Fenster; Fenster geordnet und disjunkt in einer durchgehenden Aufnahme; 2–3 unterschiedliche Referenzen 10–45 °C".
    *   One term throughout: "gleitendes Fenster".
    *   **Open point:** the maximum warmup duration is implicitly the length of `warmup_s` (900 s in the example). Is that intended?

### [Issue 17] [`codebase-details`, `style`] - Severity: Major — IR-M11 Undocumented gates / assertion list
*   **Affected Scope:** [Line 347](halo_calibration_design.md#L347)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:***
    *   Replace the assertion list with the gates the code implements:
        *   rotation orthonormal with det = 1 (atol 1e-5)
        *   finite K with fx, fy > 0
        *   finite t
        *   baseline within 1 mm of the CAD baseline and of 90 mm, plus the direction check
        *   pose counts: 25 stereo, 20 thermal, ≥ 3 hold-outs per modality, 1–2 overlays, distinct directories
        *   `resolution_px` from the Stage-0 `capture_profile`
    *   Remove `len(D) ∈ {12, 14}`.
    *   Add: "Gate-Verletzungen → FAIL + Exit 1, kein Python-`assert`".

### [Issue 18] [`implementation-readiness`, `codebase-details`] - Severity: Major — IR-M12 Error handling
*   **Affected Scope:** [Lines 337–359](halo_calibration_design.md#L337-L359)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Add to items 3 and 4: "Jede Ausnahme (fehlende Datei, Detektion fehlgeschlagen, ungültiges YAML) → `geometry_error`/`radiometry_error` im YAML, Status bleibt FAIL, Exit 1. Nach Fehler: neues Session-Label, Rohdaten nicht überschreiben."

### [Issue 19] [`codebase-details`, `implementation-readiness`] - Severity: Major — IR-M13 Test plan vs. existing tests / phase checkpoint
*   **Affected Scope:** [Lines 317–372](halo_calibration_design.md#L317-L372)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:***
    *   Item 5 becomes `Kalibrierung/test_calibration.py` (unittest, Modify).
    *   Split it into "vorhanden": SensorTimestamp pairing, stereo/mixed-resolution extrinsics, IMU incl. degenerate input, fisheye + pinhole, FFC/warmup/offset, installer `validate()`.
    *   And "zu ergänzen": laser gate, reprojection/epipolar FAIL, CAD-baseline abort, LWIR hold-out gate, `cad_values` / det = +1, flat-field ROI, two-script merge exit code.
    *   Each item gets a one-line fixture description.
    *   Add a checkpoint after Phase 2: the existing tests are green.

### [Issue 20] [`implementation-readiness`, `codebase-details`] - Severity: Major — IR-M14 Stage 0 is machine-checked
*   **Affected Scope:** [Lines 377, 396](halo_calibration_design.md#L377-L396)
*   ***AI Suggestion:*** PROPOSE FIX (also absorbs the redundancy Nit IR-N7)
*   ***Proposed Edit:*** Line 396 becomes: "Stage 0: `lab_capture.py stage0` erzeugt `stage0.json` (≥ 20 SyncReady-Paare, max. Skew < 1 ms, 60 s I²C ohne Lesefehler, Lücken ≤ 1 s) + `lab_inputs.stage0.*` = true + `evidence_note`; die Solver verweigern sonst den Lauf." Point to this single place from line 377.

### [Issue 21] [`implementation-readiness`, `style`] - Severity: Nit — IR-N10 Equipment list / FAIL procedure / footer
*   **Affected Scope:** [Lines 384–401](halo_calibration_design.md#L384-L401)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:***
    *   Add a short equipment list to the Verification Plan: laser rangefinder (state its accuracy), contact thermometer ≤ ±0.2 °C, references 10–45 °C, 2-axis level, tripod jig.
    *   Add one sentence on recapture after a FAIL.
    *   Line 401: remove "Drafted & Finalized" and set the status at line 4 to "Plan an V5.2-Implementierung angeglichen".

### [Issue 22] [`implementation-readiness`] - Severity: Nit — IR-N8 `AGENTS.md` item 7
*   **Affected Scope:** [Lines 379–382](halo_calibration_design.md#L379-L382)
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Keep item 7 and fix the test gate (Issue 2). Note that `03_HALO/AGENTS.md` lies outside the `Kalibrierung` repo and still points to `Hardware-Modelling/V3`. That cleanup is a separate task.

### Declined Nits (recorded, no change)
| ID | Reason |
|---|---|
| IR-N1 default distortion model | absorbed in Issue 12 |
| IR-N2 `--output` vs `--calib-yaml` | flag names match the code; renaming would be a code change |
| IR-N3 normalisation method | absorbed in Issue 12 |
| IR-N4 "rollend" vs "gleitend" | absorbed in Issue 16 |
| IR-N5 "30 frames" / "10 %" | "30" absorbed in Issue 16; "10 %" ROIs are hard-coded in the code, low value |
| IR-N6 `requires-python` | moot after Issue 2 |
| IR-N7 redundancy | absorbed in Issue 20 |
| IR-N9 stale LWIR anchor | lies in the FeatureRange; handled by the Issue 1 scope decision |
