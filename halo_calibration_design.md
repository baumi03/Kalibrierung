# HALO Multi-Modal Calibration Plan (V5.2)

*   **Author:** Pascal Baumann
*   **Status:** Plan an die V5.2-Implementierung angeglichen (EGM-Review Stage 9, 2026-11-27); Code-To-dos aus dem Review umgesetzt (15/15 Offline-Tests grün); physische Laborabnahme ausstehend
*   **Date:** 2026-11-19 (Revision 2026-11-27)

--------------------------------------------------------------------------------

## Overview

Dieses Design-Dokument spezifiziert den reproduzierbaren Labor-Kalibrierungs- und Verifikationsprozess für das kopfgetragene Sensorsystem **HALO (V5.2)** im PACE/SENSE-Ökosystem (urbane 3D-Fassadenrekonstruktion, metrische Tiefenschätzung und mikroklimatische Thermal-Segmentierung). Es grenzt die **offline auf HALO durchgeführte Multi-Sensor-Kalibrierung (`Kalibrierung/`)** von zwei vorgelagerten Arbeitspaketen ab: den mechanischen V5.2-CAD-Anpassungen (`3D-Modellierung/V5/`, über den lokalen CAD-Prozess `.agents/skills/halo-cad-workflow`; historische Herleitung in `halo_v5_1_calibration_hardware_design.md`) und dem produktiven Routing-Capture-Image auf dem Raspberry Pi 5 (Checkout `ROUTING_HALO`).

Der Plan deckt die mechanischen und erfassungsseitigen Vorbedingungen (Stage 0), die statische Geometriekalibrierung (Stage 1: Stereo-RGB, RGB$\leftrightarrow$LWIR-Thermal, statische Kamera$\leftrightarrow$IMU-Schwerkraftausrichtung), die radiometrische Verifikation der `Thermal Master P2 Pro` (Stage 2), das synchrone Logging des `BH1750FVI` (kurz: `BH1750`, Stage 3) sowie die messbaren Abnahme-Gates und das Deployment (Stage 4) ab. Geometrie-Baseline ist `3D-Modellierung/V5/HALO_V5_2_Parameter.json`; die Solver lesen den eingefrorenen Snapshot `Kalibrierung/cad/HALO_V5_2_Parameter.json`, dessen SHA-256 als `cad_sha256` im Ergebnis steht.

## The Problem

HALO vereint vier Sensormodalitäten (`2× IMX477 M12 Stereo`, `Thermal Master P2 Pro LWIR`, `Adafruit BNO085 IMU`, `BH1750FVI`) auf einem 3D-gedruckten Kopfträger, um im Straßenraum maßstabsgetreue 3D-Fassadenmodelle (SfM + metrische Stereo-Tiefe) zu erzeugen und thermische Bilddaten innerhalb definierter Projektionsgrenzen (`< 1.5 Thermal-px`) in dieses 3D-Modell zu projizieren.

Ohne einen strukturierten Kalibrierprozess scheitert diese Pipeline an vier konkreten Fehlerquellen:

1. **Verlust der Kalibrierung durch Mechanik und Wärme:** Ohne Klemmung hat die `P2 Pro` in der Tasche `0.25 mm` Spiel pro Seite sowie `4.0 mm` Spiel in Z (Ausgangslage vor der V5.2-Klemme, siehe `3D-Modellierung/V5/HALO_V5_2_Parameter.json`). Kabelzug am `+Z`-USB-C-Stecker kann die Kamera um `1.06°–1.59°` verkippen (`4.8–7.3` native Thermal-Pixel Versatz). Ungesicherte M12-Fokusgewinde und thermische Drift durch den `Raspberry Pi 5` direkt über der `P2 Pro` verfälschen Intrinsik und Radiometrie.
2. **Unbrauchbare Stereo-Tiefe bei Bewegung:** Freilaufende `IMX477`-Kameras mit Rolling Shutter und Software-Timestamps laufen im Millisekundenbereich auseinander. Bei Kopfbewegungen (`60–150 °/s`) erzeugt das Disparitätsfehler im zweistelligen Pixelbereich und macht die metrische Tiefenschätzung unbrauchbar.
3. **Unabgestimmte Sensormodalitäten:** Ein normales optisches Schachbrett ist im LWIR (`8–14 µm`) unsichtbar, dicke Lochmasken erzeugen Parallaxenfehler, und der gepollte I2C-`BNO085` ohne `INT`-Pin eignet sich nicht für voll-dynamische VIO-Kalibratoren wie *Kalibr*.
4. **Fehlende Abnahmekriterien:** Ohne physikalisch realistische, distanzabhängige Pass/Fail-Grenzen (angesichts der `90 mm` Stereo-Baseline bei `15–20 m` Fassaden und der `±2 °C`-Sensorgrenze eines ungekühlten Mikrobolometers) bleibt unklar, wann eine Kalibrierung belastbar für die PACE/SENSE-Auswertung ist.

**Lösungsansatz:** Ein fünfstufiger Kalibrier- und Verifikationsplan mit klarer Trennung: V5.2-Mechanik in PETG ist vorgelagerte Stage-0-Vorbedingung; die Laborerfassung nutzt das produktive Routing-Capture-Image über einen dünnen Wrapper (`capture_lab.sh`) und einen Exporter (`lab_capture.py`); die eigentliche Kalibrierung läuft streng statisch auf einem Stativ-Jig über zwei Offline-Skripte auf HALO (`calibrate_geom.py`, `calibrate_radio.py`), prüft alle Abnahmegrenzen und schreibt `results/<session>/calibration_v5.yaml`; erst danach veröffentlicht `install_calibration.py` das Ergebnis für den Uploader.

## Goals

*   **G1 – Mechanische & optische Vorbedingung (Stage 0, entkoppelt in `3D-Modellierung/V5/`):** V5.2-Klemmbrücke (`HALO_V5_2_P2_Pro_Klemme`) fixiert die `P2 Pro` gegen einen eindeutigen 3-Achs-Anschlag mit `< 0.05 mm` Spiel (Druck-QA: Fühlerlehre / spielfreier Sitz gegen Anschlag); Druck in **PETG**; separater V5.2-Stativadapter; fixierter M12-Fokus mit Schärfecheck bei der kürzesten Kalibrierdistanz $d_{\min} \ge H/2$.
*   **G2 – Verifizierte Stereo-Synchronisation im produktiven Erfassungspfad (Stage 0):** Zeitversatz zwischen linker und rechter `IMX477` liegt unter `1 ms` (Pi-5-`libcamera`-Software-Sync im Routing-Capture-Image, verifiziert durch `lab_capture.py stage0` über `SensorTimestamp`-Deltas nach `SyncReady == true`: `≥ 20` Paare, max. Skew `< 1 ms` in den ersten `10 s`; External Vertical Sync `XVS` als dokumentierter Hardware-Fallback).
*   **G3 – Belastbare Stereo-RGB-Kalibrierung (Stage 1 & 4):** Reprojektionsfehler `< 0.5 px` RMS (je Einzelkamera und stereo), vertikaler Epipolarfehler `< 0.5 px` RMS, kalibrierte Baseline innerhalb `1.0 mm` der CAD-Baseline **und** innerhalb `90.0 ± 1.0 mm` (Richtung konsistent mit CAD) und metrischer Stereo-Tiefenfehler gegen Laser-Entfernungsmesser `< 2 %` bei `2.5–3.0 m` sowie `< 5 %` bei `5.0 ± 0.05 m` (als Maßstabsanker für `15–20 m` Fassaden-SfM).
*   **G4 – Präzise RGB$\leftrightarrow$LWIR-Projektion (Stage 1 & 4):** Intrinsik und Extrinsik der `P2 Pro` auf nativen `256×192 px` 16-Bit-Rohdaten mit `< 1.0 Thermal-px` RMS Reprojektionsfehler auf zurückgehaltenen Validierungsposen und numerischem Overlay-Gate `overlay_rms_px < 1.5 Thermal-px` auf 1–2 separaten Dual-Target-Posen in `3–5 m` Entfernung mit einem großen beheizten Overlay-Kreisraster (`overlay_grid`; deklarierte Distanz `distance_m`, gegengeprüft gegen die von `cam_left` gemessene Target-Distanz, Toleranz `15 %`); Marker-PNGs (grün = gemessen, rot = prädiziert) dienen der Sichtkontrolle.
*   **G5 – Horizont- und Schwerkraft-Ausrichtung (Stage 1 & 4):** Statische Rotationsmatrix $R_{\text{left}\leftarrow\text{imu}}$ zwischen linker Kamera und `BNO085` aus `≥ 6` statischen, nivellierten Stativ-Posen (`≥ 20°` Kippspanne in Pitch und Roll), mit Stage-4-QA-Gate `< 0.5°` Winkel-RMS-Residuum (kombiniert mit CAD-Translation aus `HALO_V5_2_Parameter.json`).
*   **G6 – Verifizierte radiometrische Temperaturgenauigkeit (Stage 2 & 4):** Dokumentierte Aufwärmkurve im geschlossenen, laufenden Rig unter voller Erfassungslast (Drift `< 0.2 °C` über `300 s`), Flat-Field-Homogenität `< 0.5 °C` (Mitte-zu-Ecke) sowie Verifikation der Werkskalibrierung an 2–3 Labor-Referenzen (`10–45 °C`, `ε ≈ 0.98`) innerhalb `±1.5 °C` (optional ein skalarer Offset $b$ mit `|b| ≤ 3.0 °C` und Residuum `≤ 1.0 °C`) bei aktiver Flat-Field-Correction-Filterung (`FFC`).
*   **G7 – Reproduzierbares Kalibrier-Artefakt:** Ablage aller Parameter, Metadaten, Rohdaten-Verweise (`raw_data_refs` als lesbare Pfade plus `session_fingerprint` und `cad_sha256` als Hash-Bindung) und Pass/Fail-Ergebnisse in `results/<session>/calibration_v5.yaml` (OpenCV-/ROS-Konventionen) inklusive `BH1750`-Metadatum (`roof_tilt_deg: 21.0`).

## Non-Goals

*   **NG1 – Dynamische kontinuierliche Kamera–IMU-Kalibrierung:** Keine *Kalibr*-Spline-, Zeitversatz- oder Rolling-Shutter-VIO-Kalibrierung für den gepollten I2C-`BNO085` ohne `INT`-Pin.
*   **NG2 – Feld-Emissionsgrad- und Atmosphärenkorrektur:** Keine Modellierung materialspezifischer Emissionsgrade (`ε` für Glas, Metall, Asphalt), Himmelsreflexionen oder Luftfeuchte – dies gehört in die nachgelagerte PACE/SENSE-Datenauswertung.
*   **NG3 – `BH1750`-Kalibrierung:** Keine Kosinus- oder Neigungskorrektur (`21°`) des Lichtsensors; er wird ausschließlich synchron mitgeloggt.
*   **NG4 – Eigene pixelweise NUC-Tabellen oder 2-Parameter-Fits:** Kein Ersetzen der internen Non-Uniformity Correction (`NUC`) der `P2 Pro` und kein 2-Parameter-Steigungsfit auf nur 2–3 Laborpunkten.
*   **NG5 – Separater Sensor-Erfassungsstack oder Online-Selbstkalibrierung:** Keine eigene Pi-5-Sensorlogik neben dem produktiven Routing-Capture-Image. `capture_lab.sh` ist nur ein Wrapper, der das produktive `capture_stereo.sh` mit isoliertem Lab-Mount startet (Live-Segmentierung, Extractor und Transfer aus). Keine laufende Nachkalibrierung während mobiler Feldaufnahmen.

## Open Questions

*   **OQ1 – M12-Objektiv-Spezifikation (Stage-0-To-do):** Welches konkrete M12-Objektiv (exakte Brennweite in `mm`, Blende, HFOV) wird verbaut? Davon hängen Hyperfokaldistanz $H$, minimale Kalibrierdistanz ($d_{\min} \ge H/2$), Wahl des Verzeichnungsmodells (`plumb_bob` = Default, `rational_model`, `kannala_brandt`), die Lage der Eintrittspupille (Laser-Bias, siehe Risiken) und die numerische Tiefenfehler-Kurve ab. Eintrag in `HALO_V5_2_Parameter.json` (Master + Snapshot) und `lab_inputs.yaml: lens_model`. Auswahlregel bis zur Klärung: das Modell mit dem kleineren Hold-out-RMS, bei weitwinkligen Objektiven (HFOV `> 100°`) `kannala_brandt`.
*   **OQ2 – `IMX477`-Auflösung & Binning (Stage-0-To-do):** Wird im Kalibrier- und Feldmodus `2028×1520` (2×2-Binning) oder `4056×3040` gefahren? `calibrate_geom.py` übernimmt `resolution_px` aus dem in `stage0.json` erfassten `capture_profile` und verwirft Bilder abweichender Größe; `install_calibration.py` prüft, dass das deployte Profil identisch ist.
*   **OQ3 – Physische Beschaffenheit der Labor-Lochmasken:** Wie dick sind die im Labor vorhandenen Lochmasken und welchen Lochabstand haben sie? Bei Materialstärke `> 1.5 mm` ist vor Stage 1 eine dünne asymmetrische Kreismaske (`≤ 1.5 mm`) oder ein Vinyl-auf-Aluminium-Target zu verwenden; die vermessenen Target-Maße (`±0.1 mm`) werden in `lab_inputs.yaml` (`chessboard`, `thermal_grid`) eingetragen.
*   **OQ4 – I2C-Bus-Topologie (`BNO085` + `BH1750`):** Teilen sich `BNO085` und `BH1750` am Pi 5 denselben Bus (`i2c-1`) oder werden getrennte Busse genutzt? Verifikation in Stage 0 über `0` I2C-Lesefehler und Lücken `≤ 1 s` in `60 s` (`stage0.json`).

## Critical User Journeys (CUJs)

### CUJ 1: Stage 0 – Vorbedingungen & Sync-Nachweis

*   **Given:** Die V5.2-Mechanik ist als separates CAD-Arbeitspaket in PETG gedruckt (`P2 Pro`-Klemmbrücke `< 0.05 mm` Spiel + Stativadapter), OQ1 ist in `HALO_V5_2_Parameter.json` (Master und Snapshot) eingetragen, die M12-Fokusringe sind gesichert, das Routing-Capture-Image ist auf HALO deployt (`ROUTING_HALO`) und die Kalibrier-`.venv` ist offline installiert.
*   **When:** Der Bediener nimmt mit `capture_lab.sh "$ROUTING_HALO" "$LAB/captures" stage0 70` einen Stage-0-Clip auf, erzeugt mit `lab_capture.py "$LAB/captures/stage0" stage0 "$LAB/stage0.json"` den Sync- und I²C-Nachweis und trägt die manuellen Prüfungen (Fokus bei $d_{\min}$, Links/Rechts-Zuordnung durch Abdecken je eines Objektivs, spielfreier Sitz der `P2 Pro`, High-Gain-Plausibilität an Eiswasser/Raumtemperatur) als `stage0.*`-Booleans samt `evidence_note` in `lab_inputs.yaml` ein.
*   **Then:** `stage0.json` erfüllt die Grenzwerte (`≥ 20` SyncReady-Paare, max. Skew `< 1 ms`, `60 s` I²C ohne Lesefehler, Lücken `≤ 1 s`) und alle `stage0.*`-Booleans sind `true`; andernfalls verweigern die Solver den Lauf.

### CUJ 2: Statische Multi-Modal-Geometriekalibrierung im Labor

*   **Given:** Stage 0 ist bestanden, HALO sitzt auf dem Stativ-Jig, das optische Stereo-Target, das dual-sichtbare RGB/LWIR-Kreis-Target sowie ein 2-achsig (Pitch & Roll) nivelliertes Target sind aufgebaut.
*   **When:** Der Bediener nimmt je Pose einen kurzen Clip mit `capture_lab.sh` auf (`≥ 1 s` Stillstand vor und nach dem gewählten Frame), exportiert ihn mit `lab_capture.py <clip> pose poses/<name> <frame_idx> [--thermal]`, ordnet die Posen in `lab_inputs.yaml` den Gruppen `stereo_train`, `stereo_holdout`, `thermal_train`, `thermal_holdout`, `imu`, `overlay` und `laser` zu und startet auf HALO `calibrate_geom.py`.
*   **Then:** Das Skript liest den CAD-Snapshot `cad/HALO_V5_2_Parameter.json`, berechnet Stereo-RGB, RGB$\leftrightarrow$LWIR und $R_{\text{left}\leftarrow\text{imu}}$, prüft alle Geometrie-Gates (`< 0.5 px` RMS, Baseline vs. CAD und `90.0 ± 1.0 mm`, Laser-Tiefe `< 2 %`/`< 5 %`, LWIR-Hold-out `< 1.0 Thermal-px`, Overlay `< 1.5 Thermal-px`, IMU-RMS `< 0.5°`), schreibt Marker-Overlays nach `results/<session>/overlays/` und die Geometrie-Sektion samt `bh1750` und `qa_status_geom` nach `results/<session>/calibration_v5.yaml`.

### CUJ 3: Radiometrische Verifikation, Endabnahme & Deployment

*   **Given:** Stage 1 ist mit `qa_status_geom: "PASS"` abgeschlossen, HALO läuft im geschlossenen PETG-Gehäuse unter voller Erfassungslast, und Labor-Referenzen (`10–45 °C`, `ε ≈ 0.98`, mattschwarze Platte / gerührtes abgedecktes Wasserbad + Kontaktthermometer `≤ ±0.2 °C`) sind aufgebaut.
*   **When:** Der Bediener zeichnet mit `capture_lab.sh … radio 1150` **eine durchgehende** Aufnahme auf (kalter Start → Aufwärmen vor konstanter Fläche → Flat-Field → 2–3 Referenzen), protokolliert dabei die Start-/Endzeiten jeder Phase und die Thermometerwerte, exportiert mit `lab_capture.py <clip> thermal thermal/radio`, trägt die Zeitfenster in `lab_inputs.yaml: radiometry` ein und startet `calibrate_radio.py`.
*   **Then:** Das Skript prüft Aufwärm-Drift, Flat-Field und Referenzabweichung (inkl. `FFC`-Filterung), ergänzt `cameras.p2_pro_lwir.radiometry`, setzt `qa_status_radio` und den finalen `qa_status` (`PASS` genau dann, wenn Geometrie **und** Radiometrie `PASS`) und beendet bei `PASS` mit Exit-Code `0`. Anschließend veröffentlicht `install_calibration.py` das Artefakt für den Uploader; die Uploader-Logs zeigen `imu_calibrated=True`.

## Technical Plan (Architecture)

Die Architektur trennt drei Verantwortlichkeiten:
1. **Mechanische Voraussetzung (extern in `3D-Modellierung/V5/`):** Die V5.2-Teile (`P2 Pro`-Klemmbrücke `< 0.05 mm` + Stativadapter in PETG) laufen als eigenes CAD-Arbeitspaket. `HALO_V5_2_Parameter.json` ist die einzige Quelle für physische CAD- und Optik-Geometriedaten (keine Software-Auflösung OQ2 im CAD-JSON); `Kalibrierung/cad/` enthält einen eingefrorenen Snapshot, den die Solver per SHA-256 binden.
2. **Datenerfassung auf dem Raspberry Pi 5 (produktives Routing-Capture-Image):** Es wird keine eigene Sensorlogik gebaut. `capture_lab.sh` startet das produktive `capture_stereo.sh` des Routing-Checkouts per `docker compose run` mit isoliertem Lab-Mount und deaktivierter Live-Segmentierung; Extractor, Transfer-Queue und SENSE werden umgangen. `lab_capture.py` exportiert aus den Clips den Stage-0-Nachweis, Posen und die Thermal-Sequenz. Damit nutzen Kalibrierung und Feldeinsatz denselben Kamerapfad und dasselbe Bildprofil.
3. **Offline-Kalibrierung auf HALO (`Kalibrierung/`):** Zwei Python-Skripte (`calibrate_geom.py`, `calibrate_radio.py`) mit gemeinsamen Hilfsfunktionen (`calibration.py`) verarbeiten unveränderliche Labor-Rohdaten (`raw/<session>/`) mit OpenCV und SciPy, prüfen alle Stage-4-Gates und schreiben sequenziell `results/<session>/calibration_v5.yaml`. `install_calibration.py` validiert und veröffentlicht das Artefakt für den Uploader.

### 1. System- & Datenfluss-Architektur

```mermaid
flowchart TD
    subgraph Prereq["Externe Vorbedingungen"]
        CAD["3D-Modellierung/V5/HALO_V5_2_Parameter.json (Master)"]
        SNAP["Kalibrierung/cad/HALO_V5_2_Parameter.json (Snapshot, cad_sha256)"]
        PROD["Routing-Capture-Image auf HALO (capture_stereo.sh, LWIR, BNO085, BH1750)"]
    end

    CAD -->|"manuell synchronisiert"| SNAP

    subgraph Capture["Laborerfassung (Kalibrierung/, auf HALO)"]
        WRAP["capture_lab.sh (Wrapper, isolierter Lab-Mount)"]
        EXP["lab_capture.py (stage0 | pose | thermal)"]
    end

    PROD --> WRAP --> EXP

    subgraph RawStore["Unveränderliche Labor-Rohdaten (raw/<session>/)"]
        LAB["lab_inputs.yaml (Targets, Posen-Gruppen, Laser, Radiometrie-Fenster, Stage-0-Flags)"]
        S0["stage0.json (Sync- & I2C-Nachweis)"]
        P["poses/<name>/ (left.png, right.png, lwir.raw, imu.csv, pose.json)"]
        T["thermal/<seq>.raw + .csv"]
    end

    EXP --> S0
    EXP --> P
    EXP --> T

    subgraph Offline["Offline-Solver (Kalibrierung/, auf HALO)"]
        G["calibrate_geom.py (Stereo, LWIR, IMU, Laser, Overlay, bh1750)"]
        R["calibrate_radio.py (FFC-Filter, Warmup, Flat-Field, Referenzen, Final-QA)"]
        I["install_calibration.py (Profil-/Rotations-/QA-Prüfung, Publish, Uploader-Restart)"]
    end

    SNAP --> G
    LAB --> G
    S0 --> G
    P --> G
    G -->|"geom + bh1750 + qa_status_geom"| OUT["results/<session>/calibration_v5.yaml"]
    SNAP -->|"nur SHA-256-Abgleich"| R
    LAB --> R
    T --> R
    OUT -->|"qa_status_geom, session_fingerprint, cad_sha256"| R
    R -->|"radiometry + qa_status_radio + qa_status"| OUT
    OUT --> I
    I --> UP["ROUTING_HALO/config/calibration_v5.yaml (Uploader)"]
```

### 2. Daten-Kontrakt (implementiert, `raw/<session>/`)

Vorlage für `lab_inputs.yaml` ist [`lab_inputs.example.yaml`](lab_inputs.example.yaml). Pfade in `lab_inputs.yaml` sind relativ zum Session-Ordner; `calibration.py:select` verweigert Pfade außerhalb davon. Der Exporter überschreibt keine bestehenden Dateien.

**Session-Layout**

| Pfad | Format | Inhalt & Zweck |
| :--- | :--- | :--- |
| `lab_inputs.yaml` | YAML, manuell gepflegt | Schema siehe nächste Tabelle |
| `stage0.json` | JSON aus `lab_capture.py stage0` | `capture_profile` (Breite, Höhe, fps, Kamera-Indizes, Kamera-Args-Hash), SyncReady-Paare, max. Skew, I²C-Statistik |
| `captures/<label>/` | Rohclips aus `capture_lab.sh` inkl. `left-metadata.json`/`right-metadata.json` | Originale, unveränderte Aufnahmen |
| `poses/<name>/left.png`, `right.png` | PNG in nativer Auflösung (vor der Produktions-Rotation) | Eine statische Pose |
| `poses/<name>/lwir.raw` | `uint16` little-endian, `256×192` (optional, nur mit `--thermal`) | Nächster LWIR-Frame innerhalb `50 ms` zum linken Frame |
| `poses/<name>/imu.csv` | `utc_ns, accel_{x,y,z}_m_s2, gyro_{x,y,z}_rad_s` | IMU-Fenster um die Pose (sofern verfügbar) |
| `poses/<name>/pose.json` | JSON | `utc_ns`, `left_index`, `right_index`, `stereo_skew_ns`, `capture_id`, `capture_profile` (+ LWIR-Skew bei `--thermal`) |
| `thermal/<seq>.raw` + `<seq>.csv` | `uint16` LE `256×192` je Frame + `utc_ns` je Frame | Durchgehende Radiometrie-Aufnahme |

**`lab_inputs.yaml`-Schema (`schema_version: 1`)**

| Schlüssel | Typ / Einheit | Bedeutung |
| :--- | :--- | :--- |
| `schema_version`, `rig_version` | int, `"HALO_V5.2"` | Formatversion, Rig |
| `sync_evidence` | Pfad | Meist `stage0.json` |
| `lens_model` | String | OQ1 |
| `image_rotation_degrees` | `0` \| `180` | Produktions-Bildrotation (muss zum deployten Profil passen) |
| `optical_left_cad_key` | `left_camera_xyz_mm` \| `right_camera_xyz_mm` | **Einzige** maßgebliche Angabe, welcher CAD-Eintrag `cam_left` ist (nach Stage-0-Chiralitätscheck) |
| `stage0.{focus_verified, chirality_verified, p2_pro_seated, high_gain_verified}` | bool | Manuelle Stage-0-Prüfungen |
| `stage0.evidence_note` | String | Kurzprotokoll (wer, wann, womit) |
| `chessboard.{pattern, spacing_mm}` | `[cols, rows]` innere Ecken, `mm` | Stereo-/IMU-/Laser-Target (OQ3) |
| `thermal_grid.{pattern, spacing_mm}` | `[cols, rows]`, `mm` | Asymmetrisches Kreisraster (Beispiel `4×11`, `18 mm`) |
| `geometry.{stereo_train, stereo_holdout, thermal_train, thermal_holdout, imu}` | Listen von Posen-Pfaden | Gruppen; jede Pose darf nur in einer Gruppe stehen |
| `overlay_grid.{pattern, spacing_mm}` | `[cols, rows]`, `mm` (optional, sonst `thermal_grid`) | Großes beheiztes Kreisraster für die Overlay-Posen (Beispiel `4×11`, `160 mm`, ca. `1.1 m × 1.6 m`) |
| `geometry.overlay[]` | `{pose, distance_m}` | 1–2 Dual-Target-Posen in `3–5 m` ab Front-Bezel (gegen gemessene Target-Distanz `± 15 %` geprüft) |
| `geometry.laser[]` | `{pose, distance_m}` | Laser-Distanz ab Front-Bezel-Bezugsfläche, `m` |
| `radiometry.sequence` | Pfad-Stamm | z. B. `thermal/radio` |
| `radiometry.warmup_s`, `radiometry.flatfield_s` | `[start, end]` in `s` ab erstem Thermal-Zeitstempel | Zeitfenster |
| `radiometry.references[]` | `{window_s, temperature_c, roi: [x, y, w, h]}` | 2–3 Referenzen, Kontaktthermometer-Wert |

### 3. Koordinatensysteme & Transformationskette

Master-Referenz ist das **rechtshändige optische Koordinatensystem der linken RGB-Kamera (`cam_left`)** in OpenCV-Konvention (`+X` rechts, `+Y` unten, `+Z` entlang der optischen Achse nach vorn, Einheit `m`), in nativer Bildorientierung vor der Produktions-Rotation (`coordinate_frame: native_optical_left`). **Einheitliche Punkt-Transformationsgleichung** für alle Tabellen- und YAML-Einträge:

$$\mathbf{p}_{\text{cam\_left}} = R_{\text{left}\leftarrow\text{sensor}}\,\mathbf{p}_{\text{sensor}} + \mathbf{t}_{\text{left}\leftarrow\text{sensor}}$$

**Rechtshändige CAD$\rightarrow$OpenCV-Rotation ($\det = +1$):** In `HALO_V5_2_Parameter.json` liegt die optische Achse auf `-Y_cad` (`+Z_cv`) und oben auf `+Z_cad` (`-Y_cv`). Daraus folgt zwingend `+X_cv = (+Y_cv) × (+Z_cv) = (-Z_cad) × (-Y_cad) = -X_cad`:

$$R_{\text{cv}\leftarrow\text{cad}} = \begin{pmatrix} -1 & 0 & 0 \\ 0 & 0 & -1 \\ 0 & -1 & 0 \end{pmatrix}, \quad \det(R_{\text{cv}\leftarrow\text{cad}}) = +1$$

*Wichtige Stage-0-Chiralitätsprüfung:* Unter `+X_cv = -X_cad` liegt `stereo_rgb_reference.left_camera_xyz_mm = [-45, 0, 35]` auf `+X_cv = +45 mm` (optisch rechts = Front-Betrachtersicht), während `right_camera_xyz_mm = [+45, 0, 35]` auf `-X_cv = -45 mm` (optisch links = Trägersicht) liegt. In Stage 0 wird einmalig verifiziert, welche physikalische Kamera `cam_left` ist; das Ergebnis steht ausschließlich in `lab_inputs.yaml: optical_left_cad_key` (der gleichnamige Eintrag im CAD-JSON ist nur Dokumentation und wird nicht gelesen). Die CAD-Translation ergibt sich allgemein über $\mathbf{t}_{\text{left}\leftarrow\text{sensor}}^{\text{cad}} = R_{\text{cv}\leftarrow\text{cad}} \cdot (\mathbf{p}_{\text{sensor}}^{\text{cad}} - \mathbf{p}_{\text{cam\_left}}^{\text{cad}}) / 1000$.

| Transformation | Quelle $\rightarrow$ Ziel | Bestimmungsverfahren | CAD-Plausibilitätsanker V5.2 (bei `optical_left_cad_key = right_camera_xyz_mm`) |
| :--- | :--- | :--- | :--- |
| $T_{\text{left}\leftarrow\text{right}}$ | `cam_right` $\rightarrow$ `cam_left` | Stereo-Extrinsik bei fixierten Intrinsiken (OpenCV, invertiert) | Baseline $\|\mathbf{t}\| = 90.0 \pm 1.0\,\text{mm}$ (`[+90.0, 0.0, 0.0] mm`) |
| $T_{\text{left}\leftarrow\text{lwir}}$ | `p2_pro_lwir` $\rightarrow$ `cam_left` | Extrinsik über duales Kreis-Target bei fixierten Intrinsiken | $\approx [+50.75, -21.25, +6.51]\,\text{mm}$ (`v5a_sensor_bridge_cradle.optical_center_xyz_mm`) |
| $T_{\text{left}\leftarrow\text{imu}}$ | `imu_bno085` $\rightarrow$ `cam_left` | Rotation via statischer Schwerkraft-Ausrichtung (`Rotation.align_vectors`); Translation aus CAD | $\approx [+45.0, +7.5, -1.3]\,\text{mm}$ |
| `bh1750` | `rig` $\rightarrow$ `bh1750` | Keine Kalibrierung; Metadaten aus `HALO_V5_2_Parameter.json` | `roof_tilt_deg: 21.0` |

### 4. Ablauf je Stage

#### Stage 0: Vorbedingungen & Sync-Nachweis
* **V5.2-Mechanik & Druck-QA:** Prüfung, dass das Rig in PETG gedruckt ist und die `P2 Pro` unter angezogener Klemmbrücke (`HALO_V5_2_P2_Pro_Klemme`) spielfrei (`< 0.05 mm` Fühlerlehre) am 3-Achs-Anschlag der Tasche anliegt → `stage0.p2_pro_seated`.
* **Parameter-Freeze & Fokus:** OQ1 wird in `HALO_V5_2_Parameter.json` (Master und Snapshot) und `lab_inputs.yaml: lens_model` eingetragen, OQ3 in `chessboard`/`thermal_grid`. Die M12-Fokusringe werden gesichert und die Schärfe bei $d_{\min} \ge H/2$ geprüft → `stage0.focus_verified`.
* **Chiralität:** Abdecken je eines Objektivs; Ergebnis in `optical_left_cad_key` → `stage0.chirality_verified`.
* **LWIR-Dekodierung:** High-Gain-Plausibilität (`raw_u16 / 64.0 - 273.15`) an Eiswasser/Raumtemperatur → `stage0.high_gain_verified`.
* **Sync & I²C (automatisch):** `lab_capture.py stage0` paart Frames eins-zu-eins im gemeinsamen `SensorTimestamp`-Bereich nach `SyncReady` und fordert `≥ 20` Paare mit max. Skew `< 1 ms` in den ersten `10 s` sowie `60 s` beider I²C-Logs ohne gemeldete Lesefehler und mit Lücken `≤ 1 s`. Fehlende Metadaten führen zu FAIL. Bei Sync-Fehler: Kamera-Tooling diagnostizieren bzw. `XVS`-Fallback prüfen.

#### Stage 1: Statische Geometriekalibrierung (`calibrate_geom.py`)
* **Rolling-Shutter-Schutz:** Alle Posen werden statisch auf dem Stativ-Jig aufgenommen (`≥ 1 s` Stillstand vor und nach dem gewählten Frame); Stereo-Skew je Pose `< 1 ms`, LWIR-Skew `≤ 50 ms`.
* **Stereo-RGB:** `≥ 25` Fit-Posen (`stereo_train`) und `≥ 3` Hold-outs über das gesamte Bildfeld (`[d_min, 2.5 m]`). Verzeichnungsmodell per CLI-Flag (Default `plumb_bob`; `rational_model` wird auf 8 Koeffizienten begrenzt; `kannala_brandt` = Fisheye). Intrinsiken je Kamera, dann Extrinsik bei fixierten Intrinsiken. Epipolarfehler als rektifizierter RMS $|y'_L - y'_R|$ (`< 0.5 px`).
* **Laser-Tiefenprüfung (`geometry.laser`):** Schachbrett senkrecht zur optischen Achse von `cam_left`, Laser parallel zur Achse, Messung ab der Front-Bezel-Bezugsfläche (`front_bezel_y_mm`). Metrik: mittleres $Z$ der triangulierten Schachbrett-Ecken im unrektifizierten `cam_left`-Frame gegen $Z_{\text{ref}} = d_{\text{laser}} + (y_{\text{cam\_left}}^{\text{cad}} - y_{\text{front\_bezel}}^{\text{cad}})/1000$ (bei V5.2: $d_{\text{laser}} + 6.8\,\text{mm}$, aus dem CAD-JSON gelesen). Je `≥ 1` Pose in `2.5–3.0 m` (`< 2 %`) und `5.0 ± 0.05 m` (`< 5 %`).
* **RGB $\leftrightarrow$ LWIR:** (1) LWIR-Intrinsik mit `cv2.calibrateCamera` (`plumb_bob`) auf `≥ 20` Posen `thermal_train` (asymmetrisches Kreisraster, Min-Max-Normierung 16→8 Bit für `findCirclesGrid`; dünne Kreismaske `≤ 1.5 mm` oder Vinyl-auf-Aluminium nach OQ3). (2) LWIR↔`cam_left`-Extrinsik bei fixierten Intrinsiken **beider** Kameras; bei `kannala_brandt` in der gemeinsamen entzerrten Strahlebene, da OpenCV Fisheye und Pinhole nicht in einem `stereoCalibrate` mischt. (3) Validierung `< 1.0 Thermal-px` RMS auf `≥ 3` Posen `thermal_holdout`. (4) Overlay-Gate `overlay_rms_px < 1.5 Thermal-px` auf 1–2 Posen `geometry.overlay` in `3–5 m` mit dem Raster `overlay_grid` (`distance_m`, gegengeprüft gegen die gemessene Target-Distanz `± 15 %`); Marker-PNGs nach `<output-dir>/overlays/overlay-N.png`.
* **Statische Kamera $\leftrightarrow$ IMU-Schwerkraftausrichtung (`static_accelerometer_up`):** `≥ 6` nivellierte, aufrechte Schachbrett-Posen (`geometry.imu`), bei denen die −Y-Richtung des erkannten Boards physikalisch nach oben zeigt. IMU-„oben" = gemittelter Beschleunigungsvektor je Pose. Stillstandsprüfung: `≥ 20` Samples über `≥ 1.5 s`, $|a| \in [8, 11]\,\text{m/s}^2$, Gyro `≤ 0.1 rad/s`, Streuung `< 0.5 m/s²`. Degenerationsprüfung: kleinster Singulärwert der Richtungsmatrix `≥ 0.15` und `≥ 20°` Kippspanne je Achse. `Rotation.align_vectors` berechnet $R_{\text{left}\leftarrow\text{imu}}$; Gate: Winkel-RMS `< 0.5°`. Der Produktions-Logger liefert für diesen Modus keinen Kalibrierstatus.

#### Stage 2: Radiometrische Verifikation & Offset-Abgleich (`calibrate_radio.py`)
* **Eine durchgehende Aufnahme:** Aufwärmen, Flat-Field und Referenzen liegen in **einer** Thermal-Sequenz, damit der thermische Zustand des Rigs zwischen den Phasen nicht durch Neustarts gestört wird. Die Fenster (`warmup_s`, `flatfield_s`, `references[].window_s`) müssen geordnet, disjunkt und innerhalb der Aufnahme liegen.
* **FFC- & Transienten-Filterung:** Verworfen werden leere Frames (alle Pixel `0` oder `32768`), identische Folgeframes samt dem Frame davor sowie jeweils die `3` nachfolgenden Einschwing-Frames.
* **Aufwärmkurve im geschlossenen Rig:** Innerhalb `warmup_s` (`≥ 6000` gültige Samples) wird ein gleitendes `300 s`-Fenster über den Mittelwert des Zentrum-ROI (`[118, 86, 20, 20]`) gesucht, in dem `max - min < 0.2 °C` gilt, bei `≥ 6000` Samples im Fenster und keiner Lücke `> 1 s`. `warmup_minutes` = Zeit bis zum Fensterende. Wird das innerhalb von `warmup_s` nicht erreicht, ist das Ergebnis FAIL; die maximale Aufwärmdauer ist damit die Länge von `warmup_s`.
* **Flat-Field-Prüfung:** Die ersten `30` gültigen Frames in `flatfield_s` (homogene Warmfläche `~30–35 °C`); Zentrum-ROI gegen vier `20×20 px`-Eck-ROIs (Ursprünge `(26,19)`, `(210,19)`, `(26,153)`, `(210,153)`), Gate: `max(|mean_center - mean_corner_i|) < 0.5 °C`.
* **Referenz-Verifikation & begrenzter Offset $b$:** 2–3 unterschiedliche Referenzen (`10–45 °C`, `ε ≈ 0.98`, mattschwarze Metallplatte oder gerührtes abgedecktes Bad + Kontaktthermometer `≤ ±0.2 °C`), je `≥ 30` gültige Frames im ROI. Entscheidungsregel:
  * Zuerst Verifikation: falls `max(|T_raw - T_ref|) ≤ 1.5 °C` → `scalar_offset_b_celsius = 0.0`, `PASS`.
  * Nur wenn diese fehlschlägt **und** `--apply-offset` gesetzt ist: `b = mean(T_ref - T_raw)`. `PASS` nur bei `|b| ≤ 3.0 °C` **und** `max(|T_raw + b - T_ref|) ≤ 1.0 °C`; andernfalls `FAIL` mit `b = 0.0` (kein Clipping von $b$; Hinweis auf fehlerhafte Dekodierung oder Hardware-Defekt). `--apply-offset` nur nach Sichtprüfung auf konstanten Bias verwenden.

#### Stage 3: `BH1750` (Synchrones Logging)
* Kein eigener Kalibrierschritt; `lux_raw` wird im produktiven Capture mit Zeitstempel mitgeloggt. `calibrate_geom.py` übernimmt `roof_tilt_deg` aus dem CAD-Snapshot und schreibt `bh1750: {calibrated: false, roof_tilt_deg: 21.0}`.

#### Stage 4: Zwei-Skript-Übergabe, QA-Status & Deployment
* **`calibrate_geom.py`** schreibt `results/<session>/calibration_v5.yaml` mit den Startwerten `qa_status: "FAIL"`, `qa_status_radio: "PENDING"` und `qa_status_geom` = `PASS`/`FAIL`. Exit-Code `0` nur bei `qa_status_geom == "PASS"`, sonst `1`. Nur `calibrate_radio.py` kann `qa_status` auf `PASS` setzen.
* **`calibrate_radio.py`** liest das Artefakt (fehlt es → Exit `1`), setzt zunächst `qa_status`/`qa_status_radio` auf `FAIL`, prüft die Vorbedingungen (`qa_status_geom == "PASS"`, identischer `session_fingerprint` und `cad_sha256`), ergänzt `cameras.p2_pro_lwir.radiometry` und setzt `qa_status = qa_status_radio = "PASS"` genau dann, wenn Radiometrie-Gates und Flat-Field bestehen. Exit-Code `0` nur bei `qa_status == "PASS"`.
* **Fehlerbehandlung (beide Skripte):** Jede erwartete Ausnahme (fehlende Datei, fehlgeschlagene Detektion, ungültiges YAML, verletzte Vorbedingung) wird als `geometry_error` bzw. `radiometry_error` ins YAML geschrieben; der Status bleibt `FAIL`, Exit-Code `1`. Gate-Verletzungen werden als `FAIL` + Exit `1` signalisiert, nicht über Python-`assert`.
* **Deployment:** Nur bei `qa_status == "PASS"` ruft der Bediener auf HALO `install_calibration.py <yaml> <ROUTING_HALO>` auf. Es prüft `schema_version`, `rig_version`, `coordinate_frame: native_optical_left`, alle drei QA-Status, `capture_profile` und `image_rotation_degrees` gegen die deployte `config/capture.env` und die Gültigkeit von `R_left_from_imu`, schreibt `ROUTING_HALO/config/calibration_v5.yaml` (vorherige Datei wird behalten) und startet den Uploader neu.

```yaml
# Beispielwerte (keine gemessenen Laborwerte) – implementiertes Schema
schema_version: 1
rig_version: "HALO_V5.2"
qa_status: "PASS"        # nur calibrate_radio.py setzt PASS
qa_status_geom: "PASS"   # PASS | FAIL
qa_status_radio: "PASS"  # PENDING (nach Geometrie) | PASS | FAIL
session_fingerprint: "<hex>"      # SHA-256 über Digest von lab_inputs.yaml + Inhalt von stage0.json (nicht über Pose-Bilder/Thermal-Rohdaten)
cad_sha256: "<hex>"               # SHA-256 von Kalibrierung/cad/HALO_V5_2_Parameter.json
raw_data_refs:                    # G7, aufgelöste Pfade auf HALO
qa_failed_gates: []               # Namen verletzter Geometrie-Gates
  session_dir: "raw/v52-lab-01"
  lab_inputs: "raw/v52-lab-01/lab_inputs.yaml"
capture_profile: {width: 2028, height: 1520, fps: 30, left_camera_index: 0, right_camera_index: 1, camera_args_sha256: "…"}
image_rotation_degrees: 180
coordinate_frame: "native_optical_left"
sync: {…}                         # Auszug aus stage0.json
lens_model: "TBD"                 # OQ1

cameras:
  cam_left:
    resolution_px: [2028, 1520]   # aus capture_profile
    distortion_model: "plumb_bob" # plumb_bob | rational_model | kannala_brandt
    camera_matrix: [[fx, 0, cx], [0, fy, cy], [0, 0, 1]]
    distortion_coefficients: [...] # 5 | 8 | 4 je nach Modell
  cam_right:
    resolution_px: [2028, 1520]
    distortion_model: "plumb_bob"
    camera_matrix: [[fx, 0, cx], [0, fy, cy], [0, 0, 1]]
    distortion_coefficients: [...]
    R_left_from_right: [[...], [...], [...]]
    t_left_from_right_m: [0.090, 0.0, 0.0]
  p2_pro_lwir:
    resolution_px: [256, 192]     # strikt nativ
    distortion_model: "plumb_bob"
    camera_matrix: [[fx, 0, cx], [0, fy, cy], [0, 0, 1]]
    distortion_coefficients: [...]
    R_left_from_lwir: [[...], [...], [...]]
    t_left_from_lwir_m: [0.0508, -0.0213, 0.0065]
    t_left_from_lwir_m_cad: [0.05075, -0.02125, 0.00651]
    radiometry:
      gain_mode: "high_gain_-20_120C"
      raw_to_celsius_formula: "raw_u16 / 64.0 - 273.15"
      warmup_minutes: 15.2
      warmup_drift_c_per_5min: 0.14
      flat_field_max_delta_c: 0.35
      scalar_offset_b_celsius: 0.0
      lab_max_error_celsius: 0.85
      references_celsius: [15.0, 35.0]
      measured_celsius: [15.6, 35.4]

imu_bno085:
  R_left_from_imu: [[...], [...], [...]]
  t_left_from_imu_m_cad: [0.045, 0.0075, -0.0013]
  calibration_method: "static_accelerometer_up"

bh1750:
  calibrated: false
  roof_tilt_deg: 21.0

qa_metrics:
  cam_left_reproj_rms_px: 0.29
  cam_right_reproj_rms_px: 0.30
  stereo_reproj_rms_px: 0.31
  epipolar_error_px: 0.28
  baseline_mm: 90.2
  cad_baseline_mm: 90.0
  depth_error_pct_3m: 1.1
  depth_error_pct_5m: 3.4
  lwir_reproj_rms_px: 0.72
  overlay_rms_px: 1.1
  imu_gravity_rms_deg: 0.24
```

## Alternatives Considered

### Alternative A: Sofortiges `XVS`-Hardware-Sync-Löten statt Pi-5-`libcamera`-Software-Sync

*   **Pros:** Deterministische, rein elektrische Frame-Synchronisation auf Hardware-Ebene ohne Abhängigkeit von OS-Scheduling oder `libcamera`-Regelkreisen.
*   **Cons:** Erfordert Lötarbeiten an feinen `XVS`-Pads auf beiden `IMX477`-Platinen (Beschädigungsrisiko) und zusätzliche 2-adrige Verkabelung (`XVS` + `GND`) im engen V5-Monocoque.
*   **Reason for Rejection:** Der Pi-5-Software-Sync ist auf `< 100 µs` Synchronität ausgelegt und wird für HALO über `SensorTimestamp`-Deltas (`< 1 ms`, `stage0.json`) ohne Hardware-Eingriff verifiziert; `XVS` bleibt als Fallback dokumentiert.

### Alternative B: Voll-dynamische Kamera–IMU-Kalibrierung (*Kalibr*) statt statischer Schwerkraft-Ausrichtung

*   **Pros:** Schätzt neben $R_{\text{left}\leftarrow\text{imu}}$ auch Translation, Zeitversatz $t_d$ und IMU-Rauschparameter für eng gekoppelte VIO.
*   **Cons:** Der `BNO085` hat keinen verdrahteten `INT`-Pin, läuft über gepolltes I2C und paart sich mit Rolling-Shutter-`IMX477`-Kameras. Unter diesen Bedingungen divergiert *Kalibr* leicht, während HALO für SfM und Horizont-Ausrichtung primär den Schwerkraftvektor benötigt.
*   **Reason for Rejection:** Zu fragil und überdimensioniert für die aktuelle I2C-Hardware; statische Schwerkraft-Ausrichtung (`≥ 6` Posen + SciPy `Rotation.align_vectors`) mit CAD-Translation deckt den Anwendungsfall verlässlich ab.

### Alternative C: Dicke Lochmasken (`4–6 mm`) statt dünner Kreismaske (`≤ 1.5 mm`) bzw. Emissivitäts-Target

*   **Pros:** Eventuell direkt im Laborbestand vorhanden ohne Neuanfertigung.
*   **Cons:** Bei schrägen Kalibrierwinkeln ($\theta > 25^\circ$) verschiebt die Materialdicke den scheinbaren Kreismittelpunkt unterschiedlich zwischen RGB (Kante/Schattenwurf) und LWIR (thermische Apertur), was systematischen Extrinsik-Bias einträgt.
*   **Reason for Rejection:** Für Sub-Pixel-Extrinsik ungeeignet, falls die vorhandenen Lochmasken `> 1.5 mm` dick sind; stattdessen Einsatz einer `≤ 1.5 mm` mattschwarzen asymmetrischen Kreismaske oder eines parallaxenfreien Vinyl-auf-Aluminium-Targets (OQ3).

### Alternative D: 2-Parameter-Linearfit / Polynom-Modell statt Verifikation + begrenztem skalarem Offset $b$

*   **Pros:** Könnte theoretisch Steigungsfehler über große Temperaturspannen korrigieren.
*   **Cons:** Bei nur 2–3 Labor-Referenzpunkten hat ein 2-Parameter-Fit ($a, b$) 0–1 Freiheitsgrade; bereits kleines Messrauschen kippt die Steigung $a$ und verschlechtert die Genauigkeit außerhalb des Laborbereichs.
*   **Reason for Rejection:** Verifikation der `P2 Pro`-Werkskalibrierung im eingeschwungenen Rig (`10–45 °C`) und – nur bei konstantem Bias – ein einzelner begrenzter skalarer Offset $b$ (`|b| ≤ 3.0 °C`) vermeiden Überanpassung.

### Alternative E: Separater 8-Modi-Kalibrier-Capture-Stack & 4 Offline-CLIs mit JSON-Schema

*   **Pros:** Vollständige Automatisierung jedes einzelnen Prüfschritts (inkl. automatischer LED-Auslesung und formalem Schema-Validator).
*   **Cons:** Verdoppelt die Sensor-Erfassungslogik neben dem produktiven Capture-Image („calibrate X, fly Y"-Risiko) und erzeugt unverhältnismäßigen Entwicklungs- und Wartungsaufwand für ein einzelnes Forschungs-Rig.
*   **Reason for Rejection:** Erfassung über das produktive Capture-Image per dünnem Wrapper (`capture_lab.sh`) plus Exporter (`lab_capture.py`), maschinell geprüfter Stage-0-Nachweis (`stage0.json`) ergänzt um wenige manuelle Flags, und genau zwei Offline-Solver (`calibrate_geom.py`, `calibrate_radio.py`) mit expliziten Gates.

## Risks & Mitigations

| Risiko / Systemgrenze | Auswirkung | Gegenmaßnahme / Zuständigkeit |
| :--- | :--- | :--- |
| **RGB$\leftrightarrow$LWIR-Zeitversatz im Feld:** `P2 Pro` streamt asynchron über USB-C (~25 Hz, `40 ms` Periode, `~8–12 ms` Bolometer-Trägheit) ohne Hardware-Sync. | Bei `100 °/s` Kopfdrehung erzeugen `20 ms` Versatz `~9 Thermal-px` Projektionsfehler. | Im Labor nur statische Posen mit LWIR-Skew `≤ 50 ms`. Im Feld nachgelagerte Laufzeit-Mitigation in PACE/SENSE über `BNO085`-Gyro-Gating (Projektion nur unterhalb $|\omega_{\max}|$). |
| **`90 mm` Stereo-Baseline bei `15–20 m` Fassaden:** $\sigma_Z \approx \frac{Z^2}{f B}\sigma_d$. | Einzelbild-Tiefenfehler steigt auf `~1.0–1.7 m` bei `15–20 m`. | Einzelbild-Stereo dient als metrischer Nahbereichs-Anker (`2–5 m`); Fassadentiefe entsteht über Stereo-gestütztes Multi-View-SfM. |
| **Software-Sync-Drift unter Volllast:** Der Pi-5-Sync verliert unter CPU/USB-Last die `< 1 ms`-Synchronität. | Disparitätsfehler in Bewegung. | Verifikation über `stage0.json`; dokumentierter Hardware-Fallback über 2-adrige `XVS`/`GND`-Brücke. |
| **Mechanische Drift & Rekalibrier-Auslöser:** PETG-Kriechen durch Pi-5-Wärme, Stoß/Sturz, Berührung der M12-Linsen oder Pi-5-Demontage. | Schleichender Baseline- oder Extrinsik-Fehler. | Pflicht-Rekalibrierung nach Sturz, Objektivkontakt, Demontage oder saisonalem Umgebungstemperatur-Sprung `> 20 °C`. |
| **I2C-Bus-Konflikt (`BNO085` + `BH1750`):** Clock-Stretching am Raspberry Pi führt zu Polling-Hängern. | Fehlende IMU- oder Lux-Samples. | 60-Sekunden-Prüfung in `stage0.json` (`0` Lesefehler, Lücken `≤ 1 s`); bei Konflikten Trennung auf zweiten Pi-5-I2C-Bus (OQ4). |
| **Manuell eingetragene Radiometrie-Zeitfenster:** `warmup_s`, `flatfield_s` und `references[].window_s` werden von Hand in Sekunden eingetragen. | Ein falsch abgelesenes Fenster wertet die falsche Szene aus; der Solver erkennt das nur bei zu wenigen gültigen Frames oder unplausiblen Werten. | Während der Aufnahme ein Zeitprotokoll je Phase führen (Stoppuhr ab Aufnahmestart) und Thermometerwerte notieren; Fenster mit Sicherheitsabstand (`≥ 5 s`) zu Szenenwechseln setzen; `measured_celsius` im Ergebnis gegen das Protokoll prüfen. |
| **Laser-Bezugspunkt vs. Eintrittspupille:** Der Solver setzt das optische Zentrum von `cam_left` auf die CAD-Platinenebene; die reale Eintrittspupille des M12-Objektivs liegt einige mm davor (abhängig von OQ1). | Systematischer Tiefen-Bias; bei `10 mm` ca. `0.4 %` bei `2.75 m` (Budget `2 %`). | Als bekannter Bias akzeptiert und dokumentiert. Nach Klärung von OQ1 Lage der Eintrittspupille abschätzen; nur bei Bias `> 0.5 %` ein Korrekturfeld einführen. |
| **Target-Größe im LWIR:** Bei $f_x \approx 241\,\text{px}$ ergibt das Trainingsraster (`18 mm`) bei `3 m` nur `~1.4 px` Kreisabstand; für `~8 px` sind `~100 mm` bei `3 m` und `~166 mm` bei `5 m` nötig. Dasselbe begrenzt die Thermal-Trainingsposen mit `18 mm` auf `≲ 0.5–1 m`. | Overlay- oder Trainingsposen werden nicht erkannt (`geometry_error`). | Overlay-Posen auf `3–5 m` begrenzt und mit separatem großen, beheizten Raster `overlay_grid` (Beispiel `160 mm`, ca. `1.1 m × 1.6 m`) aufgenommen. Abstände über `5 m` werden nicht validiert. Vorab Testclips bei `5 m` (Overlay) und an der größten Trainingsdistanz aufnehmen. |

## Non-Functional Requirements

*   **Rohdaten-Unveränderlichkeit:** Labor-Rohaufnahmen unter `raw/` werden niemals überschrieben; `capture_lab.sh` und `lab_capture.py` verweigern bestehende Ziele. Nach einem FAIL wird mit neuem Label bzw. neuer Session neu aufgenommen. `raw/` und `results/` sind per `.gitignore` aus Git ausgeschlossen.
*   **Offline-Fähigkeit:** Erfassung und Auswertung laufen auf HALO vollständig lokal ohne Internetverbindung; Python-Wheels für cp311-aarch64 werden vorab auf einem Rechner mit Internet in ein Wheelhouse geladen.
*   **Thermische Realitätsnähe:** Die radiometrische Prüfung (Stage 2) läuft im geschlossenen PETG-Gehäuse unter voller Erfassungslast nach vollständiger Aufwärmzeit (typ. 10–20 min).
*   **Explizites Fail-Signal:** Verletzt ein Wert die Abnahmegrenzen oder tritt ein Fehler auf, bleibt `qa_status: "FAIL"`, der Fehler steht in `geometry_error`/`radiometry_error`, und das Skript beendet mit Exit-Code `1`. `install_calibration.py` verweigert jedes Artefakt ohne dreifaches `PASS`.

## Additional Resources

*   Hardware-Geometrie & CAD-Referenz (Master): [HALO_V5_2_Parameter.json](../3D-Modellierung/V5/HALO_V5_2_Parameter.json)
*   CAD-Snapshot der Solver: [cad/HALO_V5_2_Parameter.json](cad/HALO_V5_2_Parameter.json)
*   V5-Dokumentation: [README.md](../3D-Modellierung/V5/README.md)
*   Labor-SOP: [Kalibrierung/README.md](README.md), Vorlage [lab_inputs.example.yaml](lab_inputs.example.yaml)
*   Review-Berichte: [implementation_readiness_report.md](implementation_readiness_report.md), [goldfish_review_report.md](goldfish_review_report.md)
*   Systemkontext PACE/SENSE: [AGENTS.md](../AGENTS.md)
*   Der früher verlinkte Brainstorm-RFC `../docs/designs/halo_calibration_plan.md` ist nicht mehr vorhanden.

## Future Improvements

*   **Hardware-Revision mit SPI-IMU & Hardware-Trigger:** Ermöglicht später eine voll-dynamische VIO-Kalibrierung (*Kalibr*).
*   **Nachgelagerte Emissionsgrad-Korrektur (PACE/SENSE):** Verknüpfung der semantischen Segmentierungsmasken (Asphalt, Fassade, Glas, Vegetation) mit materialspezifischen Emissionsgraden zur Ableitung echter Oberflächentemperaturen.
*   **Hilfsskript für Radiometrie-Fenster:** Schlägt `warmup_s`, `flatfield_s` und Referenzfenster aus Szenenwechseln im Zentrum-ROI-Verlauf vor, damit die manuelle Eingabe (siehe Risiken) nur noch bestätigt werden muss.
*   **Eintrittspupillen-Korrektur:** Optionales Feld für den axialen Abstand Platine → Eintrittspupille, sobald OQ1 geklärt ist.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

**Pfade & Ausführungsort:** Pfade unter `Kalibrierung/` sind relativ zum eigenständigen Git-Repository `Kalibrierung/`; CAD-Pfade sind relativ zu `03_HALO/` (kein Git-Repository). Erfassung, Solver und Installer laufen auf **HALO (Raspberry Pi 5, aarch64, Linux, Python ≥ 3.11)**. Vorgelagert und außerhalb dieser Dateiliste: die V5.2-Mechanik unter `3D-Modellierung/V5/` (via `halo-cad-workflow`) und das produktive Routing-Capture-Image im Checkout `ROUTING_HALO`.

**Legende:** **Verify** = Datei existiert und entspricht diesem Plan, nur prüfen. **Modify** = Datei existiert, konkretes Code-To-do aus dem Review (2026-11-27). Keine Datei wird neu angelegt.

### Implementation Phases & Target Files

#### Phase 1: Hardware-Parameter & Umgebung

##### 1. `3D-Modellierung/V5/HALO_V5_2_Parameter.json` + `Kalibrierung/cad/HALO_V5_2_Parameter.json` (Verify)

*   **Scope:** Master und eingefrorener Snapshot der physischen Hardware- & Optik-Geometrie (aktuell byte-identisch).
*   **Prüfen:** `model_version` beginnt mit `"V5.2 "` (sonst lehnt `calibrate_geom.py` ab); vorhanden sind `filament_material: "PETG"`, `bh1750_ambient_light_sensor_mount.roof_tilt_deg: 21.0`, `stereo_rgb_reference.{left,right}_camera_xyz_mm`, `imu_center_xyz_mm`, `v5a_sensor_bridge_cradle.{optical_center_xyz_mm, front_bezel_y_mm}` sowie die OQ1-Platzhalter `m12_lens_model`, `focal_length_mm`, `hyperfocal_distance_m`.
*   **Bei Klärung von OQ1:** Werte in Master **und** Snapshot eintragen und beide byte-identisch halten. Jede Änderung am Snapshot ändert `cad_sha256`, damit ist eine Rekalibrierung nötig.
*   `stereo_rgb_reference.optical_left_cad_key` im CAD-JSON ist nur Dokumentation; maßgeblich ist `lab_inputs.yaml`.

##### 2. `Kalibrierung/requirements.txt` + `Kalibrierung/.gitignore` (Verify)

*   **Abhängigkeiten:** `numpy>=1.26,<3`, `opencv-python-headless>=4.10,<5`, `scipy>=1.12,<2`, `PyYAML>=6,<7`. Capture- und Export-Skripte nutzen nur die Standardbibliothek plus FFmpeg/FFprobe; der Installer benötigt nur PyYAML.
*   **Offline-Installation auf HALO:** Wheelhouse für cp311-aarch64 vorab auf einem Rechner mit Internet bauen, dann `python3 -m venv .venv && .venv/bin/python -m pip install --no-index --find-links <wheelhouse> -r requirements.txt`.
*   **`.gitignore`:** `/raw/`, `/results/`, `/.venv/`, `/.wheelhouse/`.

#### Phase 2: Laborerfassung

##### 3. `Kalibrierung/capture_lab.sh` (Verify)

*   **Signatur:** `bash capture_lab.sh <ROUTING_HALO> <LAB_ROOT> <LABEL> <DURATION_S>`.
*   **Verhalten:** Startet `capture_stereo.sh` des Routing-Images per `sudo docker compose run` mit Lab-Mount `/lab`, `LIVE_SEGMENTATION_ENABLED=false` und JSON-Metadaten je Kamera. Schreibt Kamera-Args-Hash und Bildrotation mit. Verweigert Ziele innerhalb des Routing-Checkouts, bestehende Labels und parallele Aufnahmen (`flock`).

##### 4. `Kalibrierung/lab_capture.py` (Verify)

*   **Signatur:** `python3 lab_capture.py <capture> stage0 <stage0.json>` | `<capture> pose <out_dir> <left_frame_idx> [--thermal]` | `<capture> thermal <out_stem>`.
*   **Verhalten:**
    *   `stage0`: Sync- und I²C-Nachweis wie in Stage 0 beschrieben.
    *   `pose`: exportiert eine Pose; mit `--thermal` nächster LWIR-Frame innerhalb `50 ms`, unteres Halbbild des `256×384`-YUYV-P2-Pro-Frames als `uint16`.
    *   `thermal`: exportiert die durchgehende Sequenz.
    *   Überschreibt nichts.

##### 5. `Kalibrierung/lab_inputs.example.yaml` (Modify)

*   **Inhalt:** Vorlage gemäß Schema in Abschnitt *Daten-Kontrakt*.
*   **Umgesetzt (Review-Item 6):** `geometry.overlay` ist eine Liste `{pose, distance_m}` (analog `laser`).

#### Phase 3: Offline-Solver

##### 6. `Kalibrierung/calibration.py` (Verify)

*   **Scope:** Gemeinsame Hilfsfunktionen, die beide Solver und der Installer wiederverwenden müssen:
    *   `load_yaml`
    *   `select`: Pfadschutz gegen Ausbrechen aus dem Session-Ordner
    *   `write_yaml` / `atomic_text`: atomares Schreiben
    *   `digest`: SHA-256
    *   `session_inputs`: Schema- und Stage-0-Validierung, `session_fingerprint` (SHA-256 über den Digest von `lab_inputs.yaml` und den Inhalt von `stage0.json`; Pose-Bilder und Thermal-Rohdaten gehen **nicht** ein, ihre Unveränderlichkeit sichert der überschreibschützende Exporter)
    *   `rotation_is_valid`: orthonormal, $\det = +1$, `atol = 1e-5`

##### 7. `Kalibrierung/calibrate_geom.py` (Modify)

*   **Signatur:** `--session-dir <path> --cad-params <path> --output <path> [--distortion-model {plumb_bob,rational_model,kannala_brandt}]` (Default `plumb_bob`).
*   **Ist-Verhalten (Verify):** Stage 1, Stage 3 und der Geometrie-Teil von Stage 4 wie oben beschrieben, außerdem:
    *   CAD-Werte über `cad_values(path, optical_left_cad_key)` mit $R_{\text{cv}\leftarrow\text{cad}}$ (`[-dx, -dz, -dy] / 1000`).
    *   Ausgabe: OpenCV-Ergebnis invertiert (`R_left_from_x = R.T`, `t_left_from_x_m = -R.T @ t`).
    *   Implementierte Gates:
        *   Rotationen gültig, `K` endlich mit `fx, fy > 0`, Translationen endlich.
        *   Baseline `≤ 1 mm` von der CAD-Baseline **und** von `90 mm`; Richtung `dot(-R.T t, cad_vector) > 0`.
        *   Pose-Mindestzahlen: `25` Stereo, `20` Thermal, je `≥ 3` Hold-outs, `1–2` Overlays, alle Pose-Ordner disjunkt.
        *   Laser-Bänder wie in Stage 1.
        *   Bildgröße = `capture_profile`.
        *   Alle Metriken endlich.
*   **Umgesetzt (Review-Item 6):**
    *   `overlay_poses()` erzwingt `3.0 ≤ distance_m ≤ 5.0`.
    *   `overlay_target()` nutzt `overlay_grid`, falls angegeben, sonst `thermal_grid`.
    *   `check_overlay_distance()` vergleicht die deklarierte Distanz mit der per `solvePnP` gemessenen mittleren Target-Tiefe in `cam_left` (Toleranz `15 %`).
    *   Verstöße → `geometry_error`, FAIL.
    *   Offen: Target-Größe, siehe Risiken.
*   **Umgesetzt (Review-Item 9):** `raw_data_refs: {session_dir, lab_inputs}` (aufgelöste Pfade) wird immer geschrieben, auch bei `geometry_error`; rein additiv.
*   **Umgesetzt (Testbarkeit):** Gate-Logik in reine Funktionen ausgelagert, ohne Verhaltensänderung:
    *   `geometry_failures()`: liefert die Namen der verletzten Gates, zusätzlich als `qa_failed_gates` im Artefakt
    *   `laser_band()`
    *   `triangulated_depth()`
    *   in `calibrate_radio.py`: `flat_field_delta()`

##### 8. `Kalibrierung/calibrate_radio.py` (Verify)

*   **Signatur:** `--session-dir <path> --cad-params <path> --calib-yaml <path> [--apply-offset]`.
*   **Verhalten:** Stage 2 und der Radiometrie-Teil von Stage 4 wie oben beschrieben. `--cad-params` dient nur dem `cad_sha256`-Abgleich.
*   **Vorbedingungen:** `qa_status_geom == "PASS"`, identischer `session_fingerprint` und `cad_sha256`; sonst `radiometry_error` + Exit `1`.

**Checkpoint nach Phase 3:** `cd Kalibrierung && .venv/bin/python -m unittest test_calibration -v` ist grün (Stand 2026-11-27: 15/15 lokal unter Python 3.14 / OpenCV 4.14; auf HALO unter Python 3.11 noch zu bestätigen).

#### Phase 4: Deployment

##### 9. `Kalibrierung/install_calibration.py` (Verify)

*   **Signatur:** `.venv/bin/python install_calibration.py <calibration_v5.yaml> <ROUTING_HALO>` (nur auf HALO; benötigt Linux `fcntl` und `sudo docker compose`).
*   **Verhalten:** Prüfungen und Veröffentlichung wie in Stage 4 *Deployment*. Ziel ist der Standardpfad `HALO_CALIBRATION_FILE=/etc/halo-camera/config/calibration_v5.yaml` im Container; Flow-Style-Matrizen; Uploader-Neustart.
*   **Nachweis:** `sudo docker compose --project-directory "$ROUTING_HALO" logs --tail 40 uploader` zeigt `imu_calibrated=True`. Zusätzlich einen Live-Frame mit bekannter Orientierung gegen ein passendes IMU-Sample prüfen.

#### Phase 5: Tests & Dokumentation

##### 10. `Kalibrierung/test_calibration.py` (Modify, `unittest`)

*   **Vorhanden (Verify):**
    *   `test_sensor_timestamp_pairs`: Stage-0-Paarung
    *   `test_stereo_and_mixed_resolution_extrinsics`: Extrinsik-Rückgewinnung `± 0.1 mm`
    *   `test_imu_pose_rotation_and_degenerate_input`
    *   `test_fisheye_rgb_and_pinhole_thermal`
    *   `test_radiometry_duplicate_window_and_offset`: FFC, Warmup, Offset
    *   `test_qa_rejects_failed_or_mismatched_configuration`: Installer `validate()`
*   **Ergänzt (Review-Item 19), je mit synthetischen Daten; per Mutationstest geprüft, dass jeder Test einen absichtlich eingebauten Fehler erkennt:**
    1. **Laser-Tiefen-Gate:** synthetische Stereo-Projektion eines Schachbretts bei `2.75 m` und `5.0 m` mit bekannter Kalibrierung; PASS bei exakter Distanz, FAIL bei `+3 %` bzw. `+6 %` Fehler in `distance_m`.
    2. **Reprojektions-/Epipolar-FAIL-Gate:** synthetische Ecken mit Gauß-Rauschen `σ` so gewählt, dass RMS `> 0.5 px`; Erwartung `qa_status_geom: FAIL`.
    3. **CAD-Baseline-Abbruch:** synthetische Stereo-Posen mit `92 mm` Baseline gegen CAD `90 mm`; Erwartung FAIL. Ebenso eine Variante mit vertauschter Richtung (Vorzeichen) für den Richtungscheck.
    4. **LWIR-Hold-out-Gate:** Hold-out-Posen mit künstlich verschobener LWIR-Extrinsik (`> 1.0 px` RMS); Erwartung FAIL.
    5. **CAD-Parsing / Chiralität:** `cad_values` auf einem minimalen V5.2-JSON; prüft $\det(R_{\text{cv}\leftarrow\text{cad}}) = +1$, die Anker `[+90, 0, 0] mm`, `[+50.75, -21.25, +6.51] mm`, `[+45.0, +7.5, -1.3] mm` für `right_camera_xyz_mm`, die gespiegelten Werte für `left_camera_xyz_mm` sowie Ablehnung von `model_version` ≠ V5.2 und unbekannten Keys.
    6. **Flat-Field-ROI-Gate:** synthetische Sequenz mit `0.6 °C` Ecken-Gradient; Erwartung FAIL, bei `0.3 °C` PASS.
    7. **Zwei-Skript-Merge:** Geometrie-Artefakt mit `qa_status_geom: FAIL` + gültiger Radiometrie → `qa_status: FAIL`, Exit `1`; außerdem Abweichung von `session_fingerprint`/`cad_sha256` → `radiometry_error`, Exit `1`.
    8. **Overlay-Distanz (Item 6):** Overlay-Pose mit `distance_m = 2.0` oder `6.0` → abgelehnt; `3.0`/`5.0` → akzeptiert; deklarierte vs. gemessene Distanz außerhalb `15 %` → abgelehnt; `overlay_grid` wird genutzt, ohne Angabe Rückfall auf `thermal_grid`.
    9. **`raw_data_refs` (Item 9):** Artefakt enthält `session_dir` und `lab_inputs`.

##### 11. `Kalibrierung/README.md` (Modify)

*   **Scope:** Englische Labor-SOP (existiert, beschreibt Capture, Stage 0, Geometrie, Radiometrie, Solve & Install).
*   **Ergänzen:**
    *   Overlay-Posen bei `3–5 m` mit `distance_m` und großem `overlay_grid` (Item 6).
    *   Zeitprotokoll-Pflicht für die Radiometrie-Fenster (siehe Risiken).
    *   Geräteliste aus dem *Verification Plan*.
    *   Hinweis auf den Unit-Test-Befehl.

##### 12. `03_HALO/AGENTS.md` (Modify, außerhalb des `Kalibrierung`-Repos)

*   **Ergänzen:** Abschnitt `Kalibrierung (Kalibrierung/)` mit Verweis auf `results/<session>/calibration_v5.yaml`, die Stage-0–4-Kette (Capture → Solver → Installer) und das Test-Gate `cd Kalibrierung && .venv/bin/python -m unittest test_calibration -v`.
*   **Separate Aufgabe (nicht Teil dieses Plans):** `AGENTS.md` verweist noch auf `Hardware-Modelling/V3/` und `Software-System/`, die unter `03_HALO/` nicht existieren.

### Verification Plan

*   **Umgebung (HALO):** Offline-Installation gemäß Item 2.
*   **Synthetische Tests (offline, ohne Hardware):** `cd Kalibrierung && .venv/bin/python -m unittest test_calibration -v`.
    *   Erwartung: 15/15 grün (6 ursprüngliche + 9 aus Item 10).
*   **Vorgelagerte CAD-QA (separat in `3D-Modellierung/V5/`, Windows-PC, Blender-CLI):**
    *   `"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --factory-startup -b --python 3D-Modellierung/V5/build_v5_2.py` (LWIR-FOV-Raycast `blocked_rays == 0` + Mesh `audit()`)
    *   `… --python 3D-Modellierung/V5/export_v5_stl.py` (STL-Roundtrip-Watertightness & `Z_min == 0.0 mm`)
    *   `… --python 3D-Modellierung/V5/check_v5_qa.py` (Wandstärken-Sampling, Kollisionsmatrix `< 0.001 mm³`, Schraubenfreiraum, `25 mm` `P2 Pro`-Einschub)
*   **Laborausstattung:** Stativ-Jig mit V5.2-Stativadapter; 2-Achs-Wasserwaage; Laser-Entfernungsmesser (Genauigkeit `≤ ±2 mm`); Schachbrett-Target (Maße auf `±0.1 mm` vermessen); dünnes asymmetrisches Kreisraster-Target mit Wärmequelle für Thermalkontrast (z. B. beheizte Rückplatte oder Lampe) für das Training; großes beheiztes Overlay-Kreisraster (Beispiel `4×11`, `160 mm` Abstand, ca. `1.1 m × 1.6 m`) für die `3–5 m`-Overlay-Posen; homogene Warmfläche `~30–35 °C`; 2–3 Referenzen `10–45 °C` (`ε ≈ 0.98`); Kontaktthermometer `≤ ±0.2 °C`; Stoppuhr für das Zeitprotokoll.
*   **Physische Labor-Abnahme (End-to-End am gedruckten V5.2-PETG-Rig, in dieser Reihenfolge):**
    1. **Stage 0:** `capture_lab.sh … stage0 70` → `lab_capture.py … stage0 stage0.json` besteht; `lab_inputs.stage0.*` alle `true`, `evidence_note` ausgefüllt.
    2. **Stage 1:** Posen aufnehmen und exportieren, `lab_inputs.geometry` füllen; `calibrate_geom.py --output results/<session>/calibration_v5.yaml` beendet mit Exit `0`; Overlay-PNGs gesichtet.
    3. **Stage 2:** Radiometrie-Aufnahme mit Zeitprotokoll, `lab_capture.py … thermal`, `lab_inputs.radiometry` füllen; `calibrate_radio.py` beendet mit Exit `0` und schreibt `qa_status: "PASS"`.
    4. **Stage 4:** `install_calibration.py results/<session>/calibration_v5.yaml "$ROUTING_HALO"` erfolgreich; Uploader-Log zeigt `imu_calibrated=True`; Live-Frame mit bekannter Orientierung geprüft.
*   **Vorgehen nach FAIL:** Fehlerursache aus `geometry_error`/`radiometry_error` bzw. `qa_metrics` ablesen; nur die betroffene Gruppe neu aufnehmen (neues Label, neue Pose-Namen), `lab_inputs.yaml` anpassen, Solver erneut ausführen. Ändert sich `lab_inputs.yaml`, ändert sich `session_fingerprint`, daher Geometrie vor Radiometrie stets neu rechnen. Rohdaten nie überschreiben.

--------------------------------------------------------------------------------

### Änderungsprotokoll

*   **2026-11-27 (EGM-Review Stage 9):** Plan an die vorhandene V5.2-Implementierung angeglichen:
    *   CAD-Pfade und Version auf V5.2
    *   Toolchain `requirements.txt` + `.venv` + `unittest`
    *   Ausführung auf HALO
    *   Laborerfassung über `capture_lab.sh` + `lab_capture.py`
    *   implementierter Daten-Kontrakt
    *   numerisches Overlay-Gate
    *   Deployment über `install_calibration.py`
    *   Code-To-dos am selben Tag umgesetzt: Overlay-Distanz mit Messwert-Gegenprüfung, `raw_data_refs`, `qa_failed_gates`, 9 Tests
    *   Overlay-Bereich nach Target-Größen-Abschätzung auf `3–5 m` begrenzt; neues optionales Raster `overlay_grid`

    Annahme: Die früher genannten `halo-stereo`-Erweiterungen (`--snapshot`/`--duration`) sind durch das Routing-Capture-Image ersetzt. Falls `halo-stereo` doch als eigenständiges Upstream-Paket weiterbesteht, sind Overview, NG5 und Architektur-Punkt 2 entsprechend zu ergänzen. Review-Berichte: `implementation_readiness_report.md`, `goldfish_review_report.md`.
