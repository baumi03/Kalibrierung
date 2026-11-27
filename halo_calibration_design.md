# HALO Multi-Modal Calibration Plan (V5)

*   **Author:** Pascal Baumann
*   **Status:** Approved for Implementation
*   **Date:** 2026-11-19

--------------------------------------------------------------------------------

## Overview

Dieses Design-Dokument spezifiziert den reproduzierbaren Labor-Kalibrierungs- und Verifikationsprozess für das kopfgetragene Sensorsystem **HALO (V5.1)** im PACE/SENSE-Ökosystem (urbane 3D-Fassadenrekonstruktion, metrische Tiefenschätzung und mikroklimatische Thermal-Segmentierung). Es grenzt die **offline durchgeführte Multi-Sensor-Kalibrierung (`Kalibrierung/`)** von zwei vorgelagerten Arbeitspaketen ab: den mechanischen V5.1-CAD-Anpassungen (`3D-Modellierung/V5/`, über den lokalen CAD-Prozess `.agents/skills/halo-cad-workflow` und `halo_v5_1_calibration_hardware_design.md`) und der produktiven Raspberry-Pi-5-Erfassungssoftware (`halo-stereo`).

Der Plan deckt die mechanischen und erfassungsseitigen Vorbedingungen (Stage 0), die statische Geometriekalibrierung (Stage 1: Stereo-RGB, RGB$\leftrightarrow$LWIR-Thermal, statische Kamera$\leftrightarrow$IMU-Schwerkraftausrichtung), die radiometrische Verifikation der `Thermal Master P2 Pro` (Stage 2), das synchrone Logging des `BH1750FVI` (kurz: `BH1750`, Stage 3) sowie die messbaren Abnahme-Gates (Stage 4) ab. Geometrie-Baseline ist `3D-Modellierung/V5/HALO_V5_Parameter.json` (`V5.1`).

## The Problem

HALO vereint vier Sensormodalitäten (`2× IMX477 M12 Stereo`, `Thermal Master P2 Pro LWIR`, `Adafruit BNO085 IMU`, `BH1750FVI`) auf einem 3D-gedruckten Kopfträger, um im Straßenraum maßstabsgetreue 3D-Fassadenmodelle (SfM + metrische Stereo-Tiefe) zu erzeugen und thermische Bilddaten innerhalb definierter Projektionsgrenzen (`< 1.5 Thermal-px`) in dieses 3D-Modell zu projizieren.

Ohne einen strukturierten Kalibrierprozess scheitert diese Pipeline an vier konkreten Fehlerquellen:

1. **Verlust der Kalibrierung durch Mechanik und Wärme:** In der aktuellen V5.2-Geometrie (`3D-Modellierung/V5/HALO_V5_Parameter.json`) hat die `P2 Pro` `0.25 mm` Spiel pro Seite sowie `4.0 mm` Spiel in Z. Kabelzug am `+Z`-USB-C-Stecker kann die Kamera um `1.06°–1.59°` verkippen (`4.8–7.3` native Thermal-Pixel Versatz). Ungesicherte M12-Fokusgewinde und thermische Drift durch den `Raspberry Pi 5` direkt über der `P2 Pro` verfälschen Intrinsik und Radiometrie.
2. **Unbrauchbare Stereo-Tiefe bei Bewegung:** Freilaufende `IMX477`-Kameras mit Rolling Shutter und Software-Timestamps laufen im Millisekundenbereich auseinander. Bei Kopfbewegungen (`60–150 °/s`) erzeugt das Disparitätsfehler im zweistelligen Pixelbereich und macht die metrische Tiefenschätzung unbrauchbar.
3. **Unabgestimmte Sensormodalitäten:** Ein normales optisches Schachbrett ist im LWIR (`8–14 µm`) unsichtbar, dicke Lochmasken erzeugen Parallaxenfehler, und der gepollte I2C-`BNO085` ohne `INT`-Pin eignet sich nicht für voll-dynamische VIO-Kalibratoren wie *Kalibr*.
4. **Fehlende Abnahmekriterien:** Ohne physikalisch realistische, distanzabhängige Pass/Fail-Grenzen (angesichts der `90 mm` Stereo-Baseline bei `15–20 m` Fassaden und der `±2 °C`-Sensorgrenze eines ungekühlten Mikrobolometers) bleibt unklar, wann eine Kalibrierung belastbar für die PACE/SENSE-Auswertung ist.

**Lösungsansatz:** Ein fünfstufiger Kalibrier- und Verifikationsplan mit klarer Trennung: V5.1-Mechanik in PETG und `rpi.sync`-Ausbau in `halo-stereo` sind vorgelagerte Stage-0-Vorbedingungen; die eigentliche Kalibrierung läuft streng statisch auf einem Stativ-Jig über zwei Offline-Skripte (`calibrate_geom.py`, `calibrate_radio.py`) und prüft alle Abnahmegrenzen vor dem Export von `Kalibrierung/calibration_v5.yaml`.

## Goals

*   **G1 – Mechanische & optische Vorbedingung (Stage 0, entkoppelt in `3D-Modellierung/V5/`):** V5.1-Klemmbrücke (`HALO_V5_1_P2_Pro_Klemme`) fixiert die `P2 Pro` gegen einen eindeutigen 3-Achs-Anschlag mit `< 0.05 mm` Spiel (Druck-QA: Fühlerlehre / spielfreier Sitz gegen Anschlag); Druck in **PETG**; separater Stativ-Jig (`HALO_V5_1_Stativadapter`); fixierter M12-Hyperfokalfokus mit Schärfecheck bei minimaler Kalibrierdistanz $d_{\min} \ge H/2$.
*   **G2 – Verifizierte Stereo-Synchronisation im produktiven Erfassungs-Stack (Stage 0):** Zeitversatz zwischen linker und rechter `IMX477` liegt unter `1 ms` (Ziel `< 100 µs` über Raspberry Pi 5 `libcamera` `rpi.sync` in `halo-stereo`, verifiziert über `SensorTimestamp`-Deltas nach `SyncReady == true` über 20 Frames / 10 s; External Vertical Sync `XVS` als dokumentierter Hardware-Fallback).
*   **G3 – Belastbare Stereo-RGB-Kalibrierung (Stage 1 & 4):** Reprojektionsfehler `< 0.5 px` RMS (je Einzelkamera und stereo), vertikaler Epipolarfehler `< 0.5 px` RMS, kalibrierte Baseline innerhalb `90.0 ± 1.0 mm` (gegen `HALO_V5_Parameter.json`) und metrischer Stereo-Tiefenfehler gegen Laser-Entfernungsmesser `< 2 %` bei `2.5–3.0 m` sowie `< 5 %` bei `5.0 m` (als Maßstabsanker für `15–20 m` Fassaden-SfM).
*   **G4 – Präzise RGB$\leftrightarrow$LWIR-Projektion (Stage 1 & 4):** Intrinsik und Extrinsik der `P2 Pro` auf nativen `256×192 px` 16-Bit-Rohdaten mit `< 1.0 Thermal-px` RMS Reprojektionsfehler auf zurückgehaltenen Validierungsposen und `< 1.5 Thermal-px` Kantenversatz im visuellen Overlay-Check (`3–10 m`, anhand exportierter Alpha-Blend-PNGs).
*   **G5 – Horizont- und Schwerkraft-Ausrichtung (Stage 1 & 4):** Statische Rotationsmatrix $R_{\text{left}\leftarrow\text{imu}}$ zwischen linker Kamera und `BNO085` aus `≥ 6` statischen Stativ-Posen (`≥ 20°` Kippung in Pitch und Roll) vor einem 2-achsig nivellierten Target, mit Stage-4-QA-Gate `< 0.5°` Winkel-RMS-Residuum (kombiniert mit CAD-Translation aus `HALO_V5_Parameter.json`).
*   **G6 – Verifizierte radiometrische Temperaturgenauigkeit (Stage 2 & 4):** Dokumentierte Aufwärmkurve im geschlossenen, laufenden Rig unter voller `halo-stereo`-Streaming-Last (Drift `< 0.2 °C / 5 min`), Flat-Field-Homogenität `< 0.5 °C` (Mitte-zu-Ecke) sowie Verifikation der Werkskalibrierung an 2–3 Labor-Referenzen (`10–45 °C`, `ε ≈ 0.98`) innerhalb `±1.5 °C` (optional ein skalarer Offset $b$ mit `|b| ≤ 3.0 °C` und Residuum `≤ 1.0 °C`) bei aktiver Flat-Field-Correction-Filterung (`FFC`).
*   **G7 – Reproduzierbares Kalibrier-Artefakt:** Ablage aller Parameter, Metadaten, Rohdaten-Verweise (`raw_data_refs`) und Pass/Fail-Ergebnisse in `Kalibrierung/calibration_v5.yaml` (OpenCV-/ROS-Konventionen) inklusive `BH1750`-Metadatum (`roof_tilt_deg: 21.0`).

## Non-Goals

*   **NG1 – Dynamische kontinuierliche Kamera–IMU-Kalibrierung:** Keine *Kalibr*-Spline-, Zeitversatz- oder Rolling-Shutter-VIO-Kalibrierung für den gepollten I2C-`BNO085` ohne `INT`-Pin.
*   **NG2 – Feld-Emissionsgrad- und Atmosphärenkorrektur:** Keine Modellierung materialspezifischer Emissionsgrade (`ε` für Glas, Metall, Asphalt), Himmelsreflexionen oder Luftfeuchte – dies gehört in die nachgelagerte PACE/SENSE-Datenauswertung.
*   **NG3 – `BH1750`-Kalibrierung:** Keine Kosinus- oder Neigungskorrektur (`21°`) des Lichtsensors; er wird ausschließlich synchron mitgeloggt.
*   **NG4 – Eigene pixelweise NUC-Tabellen oder 2-Parameter-Fits:** Kein Ersetzen der internen Non-Uniformity Correction (`NUC`) der `P2 Pro` und kein 2-Parameter-Steigungsfit auf nur 2–3 Laborpunkten.
*   **NG5 – Separater Kalibrier-Capture-Stack oder Online-Selbstkalibrierung:** Keine eigenständige Pi-5-Erfassungssoftware neben `halo-stereo` und keine laufende Nachkalibrierung während mobiler Feldaufnahmen.

## Open Questions

*   **OQ1 – M12-Objektiv-Spezifikation (Stage-0-To-Do):** Welches konkrete M12-Objektiv (exakte Brennweite in `mm`, Blende, HFOV) wird verbaut? Davon hängen Hyperfokaldistanz $H$, minimale Kalibrierdistanz ($d_{\min} \ge H/2$), Wahl des Verzeichnungsmodells (`plumb_bob`, `rational_model`, `kannala_brandt`) und die numerische Tiefenfehler-Kurve ab.
*   **OQ2 – `IMX477`-Auflösung & Binning (Stage-0-To-Do):** Wird im Kalibrier- und Feldmodus `2028×1520` (2×2-Binning, schnellerer Rolling Shutter, höheres SNR) oder `4056×3040` gefahren? `calibrate_geom.py` liest `resolution_px` direkt aus `img.shape` der aufgenommenen Frames; Feld- und Kalibrierauflösung müssen identisch sein.
*   **OQ3 – Physische Beschaffenheit der Labor-Lochmasken:** Wie dick sind die im Labor vorhandenen Lochmasken und welchen Lochabstand haben sie? Bei Materialstärke `> 1.5 mm` ist vor Stage 1 eine dünne asymmetrische Kreismaske (`≤ 1.5 mm`) oder ein Vinyl-auf-Aluminium-Target zu verwenden; die vermessenen Target-Maße (`±0.1 mm`) werden in `lab_inputs.yaml` eingetragen.
*   **OQ4 – I2C-Bus-Topologie (`BNO085` + `BH1750`):** Teilen sich `BNO085` und `BH1750` am Pi 5 denselben Bus (`i2c-1`) oder werden getrennte Busse genutzt? Verifikation in Stage 0 über `0` I2C-Lesefehler in `60 s`.

## Critical User Journeys (CUJs)

### CUJ 1: Stage-0 Vorab-Checkliste (Mechanik, Fokus, Sync, externe `halo-stereo`-Vorbedingungen)

*   **Given:** Die V5.1-Mechanik ist als separates CAD-Arbeitspaket in PETG gedruckt (`P2 Pro`-Klemmbrücke `< 0.05 mm` Spiel + Stativ-Jig), OQ1 ist in `HALO_V5_Parameter.json` eingetragen, die M12-Objektive sind auf Hyperfokaldistanz fokussiert und gesichert, und die externen `halo-stereo`-Upgrades (`rpi.sync` mit `SyncReady`, `256×192` 16-Bit-LWIR, `BNO085`/`BH1750`-Logging, `--snapshot`/`--duration`) sind auf dem Pi 5 bereit.
*   **When:** Der Bediener prüft anhand der Stage-0-Checkliste in `Kalibrierung/README.md` die `libcamera` `SensorTimestamp`-Deltas (`< 1 ms` über 20 Frames / 10 s nach `SyncReady == true`), die Schärfe bei $d_{\min} \ge H/2$, die physikalische Links/Rechts-Zuordnung der Stereo-Kameras, den `P2 Pro` High-Gain-Plausibilitätscheck (Eiswasser/Raumtemperatur), den spielfreien Sitz der `P2 Pro` sowie `0` I2C-Lesefehler über `60 s`.
*   **Then:** Alle Stage-0-Punkte sind abgehakt; erst danach startet die Labor-Kalibrierung.

### CUJ 2: Statische Multi-Modal-Geometriekalibrierung im Labor

*   **Given:** Stage 0 ist bestanden, HALO sitzt auf dem Stativ-Jig, das optische Stereo-Target, das dual-sichtbare RGB/LWIR-Target sowie ein 2-achsig (Pitch & Roll) nivelliertes Target sind aufgebaut, und `lab_inputs.yaml` enthält Target-Maße und Laser-Referenzdistanzen (`2.5–3.0 m` und `5.0 m`).
*   **When:** Der Bediener nimmt im Snapshot-Modus von `halo-stereo` (bei laufendem `rpi.sync`-Stream) statische Bildserien über `[d_min, 2.5 m]` sowie `≥ 6` Kipp-/Roll-Posen (`≥ 20°` Pitch & Roll) auf und startet offline `Kalibrierung/calibrate_geom.py`.
*   **Then:** Das Skript liest die CAD-Referenzwerte direkt aus `3D-Modellierung/V5/HALO_V5_Parameter.json`, berechnet Stereo-RGB, RGB$\leftrightarrow$LWIR und $R_{\text{left}\leftarrow\text{imu}}$, prüft alle Geometrie-Gates (`< 0.5 px` RMS, Baseline `90.0 ± 1.0 mm`, Laser-Tiefe `< 2 %`/`< 5 %`, LWIR-Reprojektion `< 1.0 Thermal-px` RMS, IMU-RMS `< 0.5°`), exportiert 1–2 Alpha-Blend-Overlay-PNGs für den visuellen `< 1.5 Thermal-px`-Check und schreibt die Geometrie-Sektion samt `qa_status_geom` in `Kalibrierung/calibration_v5.yaml`.

### CUJ 3: Radiometrische Verifikation & Endabnahme für PACE/SENSE

*   **Given:** Stage 1 ist mit `qa_status_geom: "PASS"` abgeschlossen, HALO läuft im geschlossenen PETG-Gehäuse unter voller `halo-stereo`-Streaming-Last, und Labor-Referenzen (`10–45 °C`, `ε ≈ 0.98`, mattschwarze Platte / gerührtes abgedecktes Wasserbad + Kontaktthermometer `≤ ±0.2 °C`) sind aufgebaut und in `lab_inputs.yaml` protokolliert.
*   **When:** Der Bediener zeichnet Aufwärmkurve, Flat-Field-Sequenz und 2–3 Referenztemperaturen auf und startet offline `Kalibrierung/calibrate_radio.py`.
*   **Then:** Das Skript prüft Aufwärm-Drift, Flat-Field und Referenzabweichung (inkl. `FFC`-Freeze- und Post-FFC-Filterung), ergänzt `Kalibrierung/calibration_v5.yaml` um Radiometrie- und `BH1750`-Felder, verknüpft `qa_status_geom` und `qa_status_radio` per logischem UND zum finalen `qa_status` (`PASS`/`FAIL`) und beendet bei `PASS` mit Exit-Code `0`.

## Technical Plan (Architecture)

Die Architektur trennt drei Verantwortlichkeiten:
1. **Mechanische Voraussetzung (extern in `3D-Modellierung/V5/`):** Die V5.1-Anpassungen (`P2 Pro`-Klemmbrücke `< 0.05 mm` + Stativ-Jig in PETG) laufen als eigenes CAD-Arbeitspaket (`halo_v5_1_calibration_hardware_design.md`); `HALO_V5_Parameter.json` (`V5.1`) ist die einzige Quelle für physische CAD- und Optik-Geometriedaten (keine Software-Auflösung OQ2 im CAD-JSON).
2. **Datenerfassung auf dem Raspberry Pi 5 (extern in `halo-stereo`):** Es wird kein separater Kalibrier-Capture-Stack gebaut. Die erforderlichen Erweiterungen an `halo-stereo` (`rpi.sync` im kontinuierlichen Stream mit `SyncReady`, nativer `256×192` 16-Bit-LWIR-Stream im High-Gain-Modus, `BNO085`-Gravitations- und `BH1750`-Logging, `--snapshot`/`--duration`-Modus) sind als **externe Stage-0-Vorbedingung** ausgewiesen, damit Kalibrierung und Feldeinsatz denselben Erfassungspfad nutzen.
3. **Offline-Kalibrierung auf dem PC (`Kalibrierung/`):** Zwei Python-Skripte (`calibrate_geom.py` und `calibrate_radio.py`) verarbeiten unveränderliche Labor-Rohdaten (`Kalibrierung/raw/<session>/`) mit OpenCV und SciPy, prüfen alle Stage-4-Gates per Assertion-Logik und schreiben sequenziell `Kalibrierung/calibration_v5.yaml`.

### 1. System- & Datenfluss-Architektur

```mermaid
flowchart TD
    subgraph Prereq["Externe Stage-0-Vorbedingungen (entkoppelt)"]
        CAD["3D-Modellierung/V5/HALO_V5_Parameter.json (V5.1 Hardware-Geometrie)"]
        PROD["halo-stereo Pi-5 Capture (rpi.sync + 16-bit LWIR + BNO085 + BH1750 + --snapshot)"]
    end

    subgraph RawStore["Unveränderliche Labor-Rohdaten (Kalibrierung/raw/<session>/)"]
        LAB["lab_inputs.yaml (Target-Maße, Laser-Distanzen, Ref-Temps & ROIs)"]
        S1["stage1_geom/ (left/, right/, lwir/, gravity/imu.csv)"]
        S2["stage2_radio/ (warmup/, flatfield/, refs/)"]
        S4["stage4_val/ (laser/, overlay/)"]
    end

    PROD --> S1
    PROD --> S2
    PROD --> S4

    subgraph Offline["Offline Calibration Pipeline (Kalibrierung/ - PC / Python)"]
        G["calibrate_geom.py (OpenCV Stereo/LWIR + SciPy align_vectors + Laser Depth)"]
        R["calibrate_radio.py (FFC Filter + Warmup + Flat-Field + Offset Check + Merge)"]
    end

    CAD --> G
    LAB --> G
    S1 --> G
    S4 --> G
    G -->|"writes geom + qa_status_geom"| OUT["Kalibrierung/calibration_v5.yaml"]
    CAD --> R
    LAB --> R
    S2 --> R
    OUT -->|"reads qa_status_geom"| R
    R -->|"merges radio + final qa_status"| OUT
```

### 2. Minimaler Rohdaten-Kontrakt (`Kalibrierung/raw/<session>/`)

| Pfad | Format / Schema | Inhalt & Zweck |
| :--- | :--- | :--- |
| `lab_inputs.yaml` | Flaches YAML (manuell gepflegt) | Target-Typ/Raster (`mm`, OQ3), Laser-Referenzdistanzen (`m`) inkl. CAD-Bezugskante, Stage-2-Referenztemperaturen (`°C`) + ROI-Boxen (`[x, y, w, h]`), `P2 Pro` `raw_to_c` Parameter |
| `stage1_geom/left/*.png`, `right/*.png` | 8-Bit RGB/Gray PNG (identische Stammnamen) | Statische Stereo- & RGB$\leftrightarrow$LWIR-Target-Posen |
| `stage1_geom/lwir/*.npy` (oder 16-Bit `.tiff`) | `uint16`, `256×192` nativ (High-Gain `-20..120 °C`) | Synchrone Roh-Thermalbilder (`T_c = raw_u16 / 64.0 - 273.15`) |
| `stage1_geom/gravity/` | `left_*.png` + `imu.csv` (`pose_id,timestamp_ns,gx,gy,gz`) | `≥ 6` statische Posen (`≥ 20°` Pitch/Roll) + `BNO085`-Gravitationsvektoren (`m/s²`, magnetometerfrei) |
| `stage2_radio/{warmup,flatfield,refs}/*.npy` | `uint16`, `256×192` + `timestamps.csv` | Aufwärmzeitreihe, 30+ Flat-Field-Frames, Referenz-Frames (`10–45 °C`) |
| `stage4_val/laser/`, `stage4_val/overlay/` | Synchronisierte `left`/`right`/`lwir`-Paare | Ziel-Triangulation bei `2.5–3.0 m` & `5.0 m` sowie `3–10 m` Szenen für visuelle Overlay-PNGs |

### 3. Koordinatensysteme & Transformationskette

Master-Referenz ist das **rechtshändige optische Koordinatensystem der linken RGB-Kamera (`cam_left`)** in OpenCV-Konvention (`+X` rechts, `+Y` unten, `+Z` entlang der optischen Achse nach vorn, Einheit `m`). **Einheitliche Punkt-Transformationsgleichung** für alle Tabellen- und YAML-Einträge:

$$\mathbf{p}_{\text{cam\_left}} = R_{\text{left}\leftarrow\text{sensor}}\,\mathbf{p}_{\text{sensor}} + \mathbf{t}_{\text{left}\leftarrow\text{sensor}}$$

**Rechtshändige CAD$\rightarrow$OpenCV-Rotation ($\det = +1$):** In `HALO_V5_Parameter.json` liegt die optische Achse auf `-Y_cad` (`+Z_cv`) und oben auf `+Z_cad` (`-Y_cv`). Daraus folgt zwingend `+X_cv = (+Y_cv) × (+Z_cv) = (-Z_cad) × (-Y_cad) = -X_cad`:

$$R_{\text{cv}\leftarrow\text{cad}} = \begin{pmatrix} -1 & 0 & 0 \\ 0 & 0 & -1 \\ 0 & -1 & 0 \end{pmatrix}, \quad \det(R_{\text{cv}\leftarrow\text{cad}}) = +1$$

*Wichtige Stage-0-Chiralitätsprüfung:* Unter `+X_cv = -X_cad` liegt `stereo_rgb_reference.left_camera_xyz_mm = [-45, 0, 35]` auf `+X_cv = +45 mm` (optisch rechts = Front-Betrachtersicht), während `right_camera_xyz_mm = [+45, 0, 35]` auf `-X_cv = -45 mm` (optisch links = Trägersicht) liegt. In Stage 0 wird einmalig verifiziert, welche physikalische Kamera an `cam0` (`cam_left`) hängt; die CAD-Translation ergibt sich allgemein über $\mathbf{t}_{\text{left}\leftarrow\text{sensor}}^{\text{cad}} = R_{\text{cv}\leftarrow\text{cad}} \cdot (\mathbf{p}_{\text{sensor}}^{\text{cad}} - \mathbf{p}_{\text{cam\_left}}^{\text{cad}}) / 1000$.

| Transformation | Quelle $\rightarrow$ Ziel | Bestimmungsverfahren | CAD-Plausibilitätsanker (bei `cam_left` = Trägersicht links `[+45, 0, 35]`) |
| :--- | :--- | :--- | :--- |
| $T_{\text{left}\leftarrow\text{right}}$ | `cam_right` $\rightarrow$ `cam_left` | Stereo-Bündelausgleich (OpenCV `stereoCalibrate`, invertiert) | Baseline $\|\mathbf{t}\| = 90.0 \pm 1.0\,\text{mm}$ (`[+90.0, 0.0, 0.0] mm`) |
| $T_{\text{left}\leftarrow\text{lwir}}$ | `p2_pro_lwir` $\rightarrow$ `cam_left` | Multi-Distanz-Extrinsik (`[d_min, 2.5 m]`) über duales Kreis-Target | $\approx [+45.25, -21.25, +6.45]\,\text{mm}$ |
| $T_{\text{left}\leftarrow\text{imu}}$ | `imu_bno085` $\rightarrow$ `cam_left` | Rotation $R_{\text{left}\leftarrow\text{imu}}$ via statischer Schwerkraft-Ausrichtung (`Rotation.align_vectors`); Translation aus CAD | $\approx [+45.0, +7.5, -1.3]\,\text{mm}$ |
| `bh1750` | `rig` $\rightarrow$ `bh1750` | Keine Kalibrierung; Metadaten aus `HALO_V5_Parameter.json` | `roof_tilt_deg: 21.0` |

### 4. Ablauf je Stage

#### Stage 0: Vorab-Checkliste (Mechanik, Fokus, Sync, Dekodierung)
* **V5.1-Mechanik & Druck-QA:** Prüfung, dass das Rig in PETG gedruckt ist und die `P2 Pro` unter angezogener Klemmbrücke (`HALO_V5_1_P2_Pro_Klemme`) spielfrei (`< 0.05 mm` Fühlerlehre) am 3-Achs-Anschlag der Tasche anliegt.
* **Parameter-Freeze & Fokus:** OQ1 (M12-Objektiv) wird in `HALO_V5_Parameter.json` (`V5.1`) eingetragen; OQ3 (Target-Maße) in `lab_inputs.yaml`. Die M12-Kontermuttern werden auf Hyperfokaldistanz $H$ gesichert und die Schärfe bei der gekoppelten Mindest-Kalibrierdistanz $d_{\min} \ge H/2$ geprüft.
* **Sync-, LWIR- & I2C-Prüfung:** Der Bediener prüft bei laufendem `halo-stereo`-Stream nach `SyncReady == true` die `libcamera` `SensorTimestamp`-Deltas (`< 1 ms` über 20 Frames / 10 s; `XVS` als Hardware-Fallback), verifiziert die `P2 Pro` High-Gain-Dekodierung (`raw_u16 / 64.0 - 273.15`) an Eiswasser/Raumtemperatur und protokolliert `0` I2C-Lesefehler über `60 s` (OQ4).

#### Stage 1: Statische Geometriekalibrierung (`calibrate_geom.py`)
* **Rolling-Shutter-Schutz:** Alle Aufnahmen erfolgen statisch auf dem Stativ-Jig (`≥ 1 s` Ausschwingzeit) aus dem laufenden `rpi.sync`-Stream heraus.
* **Stereo-RGB:** 25–35 Posen über das gesamte Bildfeld (`[d_min, 2.5 m]`). Verzeichnungsmodell (`plumb_bob`, `rational_model` oder `kannala_brandt`) wird per CLI-Flag gewählt. Epipolarfehler wird als rektifizierter RMS $|y'_L - y'_R|$ geprüft (`< 0.5 px`).
* **Laser-Tiefenprüfung (`stage4_val/laser/`):** Spärliche Eckpunkt-Triangulation eines ChArUco-/Schachbrett-Targets bei `2.5–3.0 m` (`< 2 %`) und `5.0 m` (`< 5 %`). Die Laser-Messung erfolgt ab einer definierten CAD-Bezugsfläche (`front_bezel_y_mm = -6.8 mm`) zuzüglich des bekannten CAD-Offsets zum optischen Zentrum von `cam_left`.
* **RGB $\leftrightarrow$ LWIR:** 20–30 synchrone statische Posen über `[d_min, 2.5 m]` mit starker Roll/Pitch/Yaw-Variation auf nativen `256×192` 16-Bit-Rohdaten (dünne asymmetrische Kreismaske `≤ 1.5 mm` oder Vinyl-auf-Aluminium-Target nach OQ3). Validierung über `< 1.0 Thermal-px` RMS auf zurückgehaltenen Target-Posen; zusätzlich Export von 1–2 Alpha-Blend-Overlay-PNGs (`stage4_val/overlay/`, `3–10 m`) für die visuelle `< 1.5 Thermal-px`-Abnahme.
* **Statische Kamera $\leftrightarrow$ IMU-Schwerkraftausrichtung:** `≥ 6` statische Posen (`≥ 20°` in Pitch und Roll, Rang-/Kollinearitätsprüfung) vor einem per 2-Achs-Wasserwaage (Pitch & Roll) nivellierten Target. `BNO085` liefert magnetometerfreie Gravitationsvektoren (`SH2_ACCELEROMETER` statisch oder `SH2_GAME_ROTATION_VECTOR`, Kalibrierstatus `≥ 2`, über `2 s` gemittelt). `Rotation.align_vectors` berechnet $R_{\text{left}\leftarrow\text{imu}}$; Gate: Winkel-RMS `< 0.5°`.

#### Stage 2: Radiometrische Verifikation & Offset-Abgleich (`calibrate_radio.py`)
* **FFC-Freeze- & Transienten-Filterung:** Identische Folgeframes (`array_equal`) sowie die darauffolgenden `k = 3` Einschwing-Frames werden verworfen; eine Assertion sichert eine Mindestanzahl gültiger Frames ab.
* **Aufwärmkurve im geschlossenen Rig:** Läuft unter voller `halo-stereo`-Streaming-Last vor konstanter Fläche, bis die maximale Schwankung (`max - min`) des Zentrum-ROI-Mittelwerts über ein gleitendes `300 s`-Fenster unter `0.2 °C` fällt (`warmup_minutes`).
* **Flat-Field-Prüfung:** Gemittelte Aufnahme (30 gültige Frames) gegen homogene Warmfläche (`~30–35 °C`) nach `warmup_minutes`; Vergleich eines `20×20 px` Zentrum-ROIs gegen vier `20×20 px` Eck-ROIs (`10 %` Randabstand), Gate: `max(|mean_center - mean_corner_i|) < 0.5 °C`.
* **Referenz-Verifikation & begrenzter Offset $b$:** Messung an 2–3 Labor-Referenzen (`10–45 °C`, `ε ≈ 0.98`, mattschwarze Metallplatte oder gerührtes abgedecktes Bad + Kontaktthermometer `≤ ±0.2 °C`). Entscheidungsregel:
  * Falls `max(|T_raw - T_ref|) ≤ 1.5 °C`: Werkskalibrierung bleibt unverändert (`scalar_offset_b_celsius = 0.0`, `PASS`).
  * Sonst (bei konstantem Bias mit `--apply-offset`): `b = mean(T_ref - T_raw)`. `PASS` gilt nur bei `|b| ≤ 3.0 °C` **und** `max(|T_raw + b - T_ref|) ≤ 1.0 °C`; andernfalls `FAIL` (Hinweis auf fehlerhafte Dekodierung oder Hardware-Defekt).

#### Stage 3: `BH1750` (Synchrones Logging)
* Kein eigener Kalibrierschritt; `lux_raw` wird im produktiven `halo-stereo`-Capture mit monotonem Zeitstempel mitgeloggt, `roof_tilt_deg` wird aus `HALO_V5_Parameter.json` übernommen.

#### Stage 4: Zwei-Skript-Übergabe & Beispielschema (`calibration_v5.yaml`)
`calibrate_geom.py` schreibt `Kalibrierung/calibration_v5.yaml` inkl. `qa_status_geom` (`PASS`/`FAIL`; bei `FAIL` Exit-Code `1`). `calibrate_radio.py` liest die bestehende `calibration_v5.yaml` ein, ergänzt Radiometrie + `bh1750`, setzt `qa_status_radio` (`PASS`/`FAIL`) und berechnet den Gesamtstatus strikt als `qa_status = "PASS"` genau dann, wenn `qa_status_geom == "PASS"` **und** `qa_status_radio == "PASS"` (bei jedem `FAIL` Exit-Code `1`).

```yaml
# Beispielwerte (keine gemessenen Laborwerte)
rig_version: "HALO_V5.1"
filament_material: "PETG"
created_at_utc: "2026-11-19T12:00:00Z"
qa_status: "PASS"       # PASS iff qa_status_geom == PASS and qa_status_radio == PASS
qa_status_geom: "PASS"  # PASS | FAIL
qa_status_radio: "PASS" # PASS | FAIL
cad_reference: "3D-Modellierung/V5/HALO_V5_Parameter.json"

raw_data_refs:
  session_dir: "Kalibrierung/raw/2026-11-19_lab01"
  lab_inputs: "Kalibrierung/raw/2026-11-19_lab01/lab_inputs.yaml"

sync:
  method: "rpi.sync" # rpi.sync | xvs_hardware
  verified_under_1ms: true

cameras:
  cam_left:
    sensor: "IMX477"
    resolution_px: [2028, 1520] # aus img.shape gelesen
    lens_model: "TBD"           # aus HALO_V5_Parameter.json (OQ1)
    distortion_model: "plumb_bob" # plumb_bob | rational_model | kannala_brandt
    camera_matrix: [[fx, 0, cx], [0, fy, cy], [0, 0, 1]]
    distortion_coefficients: [...] # Laenge je nach Modell (4, 5, 8, 12, 14)
  cam_right:
    sensor: "IMX477"
    resolution_px: [2028, 1520]
    lens_model: "TBD"
    distortion_model: "plumb_bob"
    camera_matrix: [[fx, 0, cx], [0, fy, cy], [0, 0, 1]]
    distortion_coefficients: [...]
    R_left_from_right: [[...], [...], [...]]
    t_left_from_right_m: [0.090, 0.0, 0.0]
  p2_pro_lwir:
    sensor: "P2_PRO_VOX"
    resolution_px: [256, 192] # strikt nativ
    lens_model: "3.6mm_f1.1_Ge"
    distortion_model: "plumb_bob"
    camera_matrix: [[fx, 0, cx], [0, fy, cy], [0, 0, 1]]
    distortion_coefficients: [...]
    R_left_from_lwir: [[...], [...], [...]]
    t_left_from_lwir_m: [0.04525, -0.02125, 0.00645]
    radiometry:
      gain_mode: "high_gain_-20_120C"
      raw_to_celsius_formula: "raw_u16 / 64.0 - 273.15"
      warmup_minutes: 15
      scalar_offset_b_celsius: 0.0
      flat_field_max_delta_c: 0.35
      lab_max_error_celsius: 0.85

imu_bno085:
  R_left_from_imu: [[...], [...], [...]]
  t_left_from_imu_m_cad: [0.045, 0.0075, -0.0013]
  calibration_method: "static_gravity_align_vectors"
  report_mode: "SH2_ACCELEROMETER"

bh1750:
  calibrated: false
  roof_tilt_deg: 21.0

qa_metrics:
  cam_left_reproj_rms_px: 0.29
  cam_right_reproj_rms_px: 0.30
  stereo_reproj_rms_px: 0.31
  epipolar_error_px: 0.28
  baseline_mm: 90.2
  depth_error_pct_3m: 1.1
  depth_error_pct_5m: 3.4
  lwir_reproj_rms_px: 0.72
  imu_gravity_rms_deg: 0.24
  warmup_drift_c_per_5min: 0.14
```

## Alternatives Considered

### Alternative A: Sofortiges `XVS`-Hardware-Sync-Löten statt Pi-5 `libcamera` `rpi.sync`

*   **Pros:** Deterministische, rein elektrische Frame-Synchronisation auf Hardware-Ebene ohne Abhängigkeit von OS-Scheduling oder `libcamera`-Regelkreisen.
*   **Cons:** Erfordert Lötarbeiten an feinen `XVS`-Pads auf beiden `IMX477`-Platinen (Beschädigungsrisiko) und zusätzliche 2-adrige Verkabelung (`XVS` + `GND`) im engen V5-Monocoque.
*   **Reason for Rejection:** Raspberry Pi 5 `libcamera` `rpi.sync` ist softwareseitig auf `< 100 µs` Synchronität ausgelegt und wird für HALO zunächst über `SensorTimestamp`-Deltas (`< 1 ms`) ohne Hardware-Eingriff verifiziert; `XVS` bleibt lediglich als Fallback dokumentiert.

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
*   **Cons:** Verdoppelt die Sensor-Erfassungslogik neben `halo-stereo` („calibrate X, fly Y“-Risiko) und erzeugt unverhältnismäßigen Entwicklungs- und Wartungsaufwand für ein einzelnes Forschungs-Rig.
*   **Reason for Rejection:** Entkopplung in die produktive Pi-5-Erfassung (`halo-stereo`), manuelle Stage-0-Checkliste und genau zwei Offline-Skripte (`calibrate_geom.py`, `calibrate_radio.py`) mit Python-Assertions.

## Risks & Mitigations

| Risiko / Systemgrenze | Auswirkung | Gegenmaßnahme / Zuständigkeit |
| :--- | :--- | :--- |
| **RGB$\leftrightarrow$LWIR-Zeitversatz im Feld:** `P2 Pro` streamt asynchron über USB-C (~25 Hz, `40 ms` Periode, `~8–12 ms` Bolometer-Trägheit) ohne Hardware-Sync zu `rpi.sync`. | Bei `100 °/s` Kopfdrehung erzeugen `20 ms` Versatz `~9 Thermal-px` Projektionsfehler. | Bekannte Systemgrenze der Labor-Kalibrierung; nachgelagerte Laufzeit-Mitigation in PACE/SENSE bzw. `halo-stereo` über `BNO085`-Gyro-Winkelgeschwindigkeits-Gating (Projektion nur unterhalb $|\omega_{\max}|$). |
| **`90 mm` Stereo-Baseline bei `15–20 m` Fassaden:** $\sigma_Z \approx \frac{Z^2}{f B}\sigma_d$. | Einzelbild-Tiefenfehler steigt auf `~1.0–1.7 m` bei `15–20 m`. | Einzelbild-Stereo dient als metrischer Nahbereichs-Anker (`2–5 m`); Fassadentiefe entsteht über Stereo-gestütztes Multi-View-SfM. |
| **`rpi.sync`-Drift unter Volllast:** Software-PLL verliert unter Pi-5-CPU/USB-Last die `< 1 ms`-Synchronität. | Disparitätsfehler in Bewegung. | Verifikation über `SensorTimestamp`-Deltas in Stage 0; dokumentierter Hardware-Fallback über 2-adrige `XVS`/`GND`-Brücke. |
| **Mechanische Drift & Rekalibrier-Auslöser:** PETG-Kriechen durch Pi-5-Wärme, Stoß/Sturz, Berührung der M12-Linsen oder Pi-5-Demontage. | Schleichender Baseline- oder Extrinsik-Fehler. | Pflicht-Rekalibrierung nach Sturz, Objektivkontakt, Demontage oder saisonalem Umgebungstemperatur-Sprung `> 20 °C`. |
| **I2C-Bus-Konflikt (`BNO085` + `BH1750`):** Clock-Stretching am Raspberry Pi führt zu Polling-Hängern. | Fehlende IMU- oder Lux-Samples. | 60-Sekunden-Stresstest in Stage 0 (`0` Lesefehler); bei Konflikten Trennung auf zweiten Pi-5-I2C-Bus (OQ4). |

## Non-Functional Requirements

*   **Rohdaten-Unveränderlichkeit:** Alle Labor-Rohaufnahmen unter `Kalibrierung/raw/` werden niemals überschrieben.
*   **Offline-Fähigkeit:** Erfassung auf dem Pi 5 und Auswertung auf dem PC laufen vollständig lokal ohne Internetverbindung.
*   **Thermische Realitätsnähe:** Die radiometrische Prüfung (Stage 2) läuft im geschlossenen PETG-Gehäuse unter voller `halo-stereo`-Streaming-Last nach vollständiger Aufwärmzeit (typ. 10–20 min).
*   **Explizites Fail-Signal:** Verletzt ein Wert die Stage-4-Abnahmegrenzen, markiert das jeweilige Skript `calibration_v5.yaml` mit `qa_status: "FAIL"` und beendet mit Exit-Code `1`.

## Additional Resources

*   Hardware-Geometrie & CAD-Referenz: [HALO_V5_Parameter.json](../3D-Modellierung/V5/HALO_V5_Parameter.json)
*   V5-Dokumentation: [README.md](../3D-Modellierung/V5/README.md)
*   Vorgelagerter Brainstorm-RFC: [halo_calibration_plan.md](../docs/designs/halo_calibration_plan.md)
*   Systemkontext PACE/SENSE: [AGENTS.md](../AGENTS.md)

## Future Improvements

*   **Hardware-Revision mit SPI-IMU & Hardware-Trigger:** Ermöglicht später eine voll-dynamische VIO-Kalibrierung (*Kalibr*).
*   **Nachgelagerte Emissionsgrad-Korrektur (PACE/SENSE):** Verknüpfung der semantischen Segmentierungsmasken (Asphalt, Fassade, Glas, Vegetation) mit materialspezifischen Emissionsgraden zur Ableitung echter Oberflächentemperaturen.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

Alle Pfade sind relativ zum Workspace-Wurzelverzeichnis `03_HALO/`. Zwei vorgelagerte Arbeitspakete liegen außerhalb dieser Dateiliste: (1) die mechanischen V5.1-Änderungen (`P2 Pro`-Klemmbrücke `< 0.05 mm` + Stativ-Jig in PETG) unter `3D-Modellierung/V5/` via `halo-cad-workflow` (`halo_v5_1_calibration_hardware_design.md`), sowie (2) die Erweiterung der produktiven Pi-5-Erfassung `halo-stereo` (`rpi.sync` mit `SyncReady`, `256×192` 16-Bit-LWIR, `BNO085`/`BH1750`-Logging, `--snapshot`/`--duration`-Modus).

### Implementation Phases & Target Files to Create/Modify

#### Phase 1: Hardware-Parameter & Python-Projektstruktur

##### 1. `3D-Modellierung/V5/HALO_V5_Parameter.json` (Modify — Schnittstelle zu CAD)

*   **Type / Scope:** Single Source of Truth für physische Hardware- & Optik-Geometrie (JSON).
*   **Proposed Changes:**
    *   Root-Level: `"filament_material": "PETG"`.
    *   Unter `bh1750_ambient_light_sensor_mount`: numerisches Feld `"roof_tilt_deg": 21.0`.
    *   Unter `stereo_rgb_reference`: OQ1-Platzhalter `"m12_lens_model": null`, `"focal_length_mm": null`, `"hyperfocal_distance_m": null`, `"optical_left_cad_key": "right_camera_xyz_mm"` *(in Stage 0 per Chiralitätscheck zu bestätigen)*.
    *   `resolution_px` (OQ2) wird **nicht** in diesem CAD-JSON gespeichert, sondern von `calibrate_geom.py` direkt aus `img.shape` gelesen.

##### 2. `Kalibrierung/pyproject.toml` (Create)

*   **Type / Scope:** `uv`-Projektkonfiguration (TOML).
*   **Proposed Changes:** Abhängigkeiten (`python >= 3.11`, `opencv-python-headless`, `numpy`, `scipy`, `pyyaml`; Dev: `pytest`, `ruff`) sowie `[tool.pytest.ini_options]` mit `pythonpath = ["."]` und `testpaths = ["tests"]`.

#### Phase 2: Offline-Kalibrierungs-Solver

##### 3. `Kalibrierung/calibrate_geom.py` (Create)

*   **Type / Scope:** Offline Stage-1 & Stage-4 Geometrie-Solver (Python CLI).
*   **CLI-Signatur (`argparse`):** `--session-dir <path> --cad-params <path> --output <path> --distortion-model {plumb_bob,rational_model,kannala_brandt}`.
*   **Proposed Changes:**
    *   Liest `HALO_V5_Parameter.json` (`stereo_rgb_reference.{left,right}_camera_xyz_mm`, `imu_center_xyz_mm`, `v5a_sensor_bridge_cradle.optical_center_xyz_mm`, `front_bezel_y_mm`), rechnet CAD-Offsets per rechtshändiger Matrix $R_{\text{cv}\leftarrow\text{cad}}$ (`[-dx, -dz, -dy] / 1000.0`) um, und liest Target-/Laser-Vorgaben aus `<session-dir>/lab_inputs.yaml`.
    *   **Stereo-RGB:** `cv2.calibrateCamera` / `cv2.stereoCalibrate` (bzw. `cv2.fisheye.*` bei `kannala_brandt`), invertiert OpenCVs Ausgabe (`R_left_from_right = R.T`, `t_left_from_right_m = -R.T @ t`), berechnet Einzel- und Stereo-RMS (`< 0.5 px`), rektifizierten Epipolar-RMS $|y'_L - y'_R|$ (`< 0.5 px`) und Baseline vs. CAD (`90.0 ± 1.0 mm`).
    *   **Laser-Tiefe (`stage4_val/laser/`):** Spärliche Eckpunkt-Triangulation (`cv2.triangulatePoints`) mit CAD-Datum-Offset ab `front_bezel_y_mm = -6.8 mm` gegen Laser-Referenzen (`< 2 %` bei `2.5–3.0 m`, `< 5 %` bei `5.0 m`).
    *   **RGB$\leftrightarrow$LWIR:** 16-Bit$\rightarrow$8-Bit-Kontrastnormierung für `cv2.findCirclesGrid`, `CALIB_FIX_INTRINSIC` für `cam_left`, Invertierung in `R_left_from_lwir`/`t_left_from_lwir_m`, Validierung `< 1.0 Thermal-px` RMS auf zurückgehaltenen Posen sowie Export von 1–2 Alpha-Blend-Overlay-PNGs aus `stage4_val/overlay/` für die visuelle `< 1.5 Thermal-px`-Prüfung.
    *   **Statische IMU-Ausrichtung:** `cv2.solvePnP` vor 2-achsig nivelliertem Target + `scipy.spatial.transform.Rotation.align_vectors` gegen gemittelte `BNO085`-Gravitationsvektoren (`gravity/imu.csv`), inkl. Rang-/Kollinearitätsprüfung (`≥ 6` Posen, `≥ 20°` Pitch & Roll) und QA-Gate `< 0.5°` RMS.
    *   **Assertions & Output:** Prüft `K.shape == (3, 3)`, `R.shape == (3, 3)`, `R.T @ R ≈ I` (`atol=1e-5`), `det(R) ≈ +1.0` (`atol=1e-5`), `len(t) == 3`, `len(D) in {4, 5, 8, 12, 14}` passend zu `distortion_model`; schreibt `calibration_v5.yaml` mit `qa_status_geom` (`PASS`|`FAIL`) und `qa_status: "FAIL"` + Exit-Code `1` bei Grenzwertverletzung.

##### 4. `Kalibrierung/calibrate_radio.py` (Create)

*   **Type / Scope:** Offline Stage-2 & Stage-4 Radiometrie-Solver & Merge-CLI (Python CLI).
*   **CLI-Signatur (`argparse`):** `--session-dir <path> --cad-params <path> --calib-yaml <path> [--apply-offset]`.
*   **Proposed Changes:**
    *   Liest bestehende `calibration_v5.yaml` (Abbruch mit Exit-Code `1`, falls fehlend), `HALO_V5_Parameter.json` (`bh1750_ambient_light_sensor_mount.roof_tilt_deg`) und `lab_inputs.yaml` (Referenztemperaturen, ROI-Boxen, `raw_u16 / 64.0 - 273.15`).
    *   **FFC-Filter:** Verwirft identische Folgeframes (`np.array_equal`) sowie `k = 3` Nachfolge-Frames; Assertion auf Mindestanzahl gültiger Frames.
    *   **Aufwärmkurve:** Rollendes `300 s`-Fenster über Zentrum-ROI-Mittelwert bis `max - min < 0.2 °C` (`FAIL`, falls nicht erreicht).
    *   **Flat-Field:** 30 gültige Frames, `20×20 px` Zentrum-ROI vs. vier `20×20 px` Eck-ROIs (`10 %` Randabstand), Gate `max(|mean_center - mean_corner_i|) < 0.5 °C`.
    *   **Referenz-Verifikation & Offset $b$:** Verifikation an 2–3 Labor-Referenzen (`10–45 °C`, `ε ≈ 0.98`) mit Toleranz `±1.5 °C` (`scalar_offset_b_celsius = 0.0`). Bei `--apply-offset`: `b = mean(T_ref - T_raw)` mit hartem Cap `|b| ≤ 3.0 °C` und Residuum `max(|T_raw + b - T_ref|) ≤ 1.0 °C`.
    *   **Merge & Exit:** Ergänzt `p2_pro_lwir.radiometry`, `bh1750`, `qa_status_radio` und setzt `qa_status = "PASS"` ausschließlich wenn `qa_status_geom == "PASS"` **und** `qa_status_radio == "PASS"`; beendet bei `FAIL` mit Exit-Code `1`.

#### Phase 3: Tests & Dokumentation

##### 5. `Kalibrierung/tests/test_calibration.py` (Create)

*   **Type / Scope:** Synthetische Genauigkeits- & Gate-Tests (`pytest`).
*   **Proposed Changes:** Prüft numerische Korrektheit und QA-Gates an synthetischen Ground-Truth-Daten:
    *   Stereo-Baseline-Rückgewinnung (`90.0 ± 0.1 mm`), Reprojektions-/Epipolar-Fail-Gate und CAD-Baseline-Abbruch.
    *   RGB$\leftrightarrow$LWIR-Extrinsik-Rückgewinnung und `< 1.0 Thermal-px` Validierungs-Gate.
    *   Laser-Tiefenfehler-Gate (`< 2 %` bei `2.5–3.0 m`, `< 5 %` bei `5.0 m`).
    *   Rückgewinnung einer bekannten Ground-Truth-Rotation $R_{\text{left}\leftarrow\text{imu}}$ via `Rotation.align_vectors` (`< 0.01°` Fehler) sowie Abbruch bei kollinearen/degenerierten Posen.
    *   Parsing von `HALO_V5_Parameter.json` inkl. rechtshändiger CAD$\rightarrow$OpenCV-Transformation ($\det = +1$).
    *   FFC-Freeze- + `k = 3`-Filterung, Aufwärm-Konvergenz, Flat-Field-ROI-Gate, begrenzter skalarer Offset $b$ (`|b| > 3.0 °C` $\rightarrow$ `FAIL`) sowie Zwei-Skript-YAML-Merge (Geometrie-`FAIL` bleibt auch bei Radiometrie-`PASS` als Gesamt-`FAIL` mit Exit-Code `1` erhalten).

##### 6. `Kalibrierung/README.md` (Create)

*   **Type / Scope:** Labor-SOP & Stage-0-Checkliste (Markdown).
*   **Proposed Changes:** Schritt-für-Schritt-Anleitung für Stage 0 bis Stage 4 inkl. Stage-0-Checkliste (`SensorTimestamp`-Delta `< 1 ms`, M12-Fokus bei $d_{\min} \ge H/2$, Chiralitätscheck, `P2 Pro`-High-Gain-Test, spielfreier Sitz `< 0.05 mm`, `0` I2C-Lesefehler über `60 s`, Eintragung von OQ1/OQ3), Aufbau von `lab_inputs.yaml` und CLI-Aufrufen für beide Skripte.

##### 7. `AGENTS.md` (Modify)

*   **Type / Scope:** Projekt-Leitfaden (Markdown).
*   **Proposed Changes:** Ergänzung eines Abschnitts `Kalibrierung (Kalibrierung/)` mit Verweis auf `calibration_v5.yaml`, das entkoppelte Stage-0–4-Prinzip und das Test-Gate `uv run --project Kalibrierung pytest -v`.

### Verification Plan

*   **Phase 1–3 Umgebung & Linting (PC):**
    *   `uv sync --project Kalibrierung`
    *   `uv run --project Kalibrierung ruff check Kalibrierung`
*   **Synthetische Genauigkeits- & Gate-Tests (Offline, ohne Hardware):**
    *   `uv run --project Kalibrierung pytest -v` (100 % Pass auf Stereo-Baseline, RGB$\leftrightarrow$LWIR-Extrinsik, Laser-Tiefengate, `Rotation.align_vectors` `< 0.01°`, CAD$\rightarrow$OpenCV-Parsing, FFC-Filterung, Radiometrie-Offset und Zwei-Skript-`PASS`/`FAIL`-Merge).
*   **Vorgelagerte CAD-QA (separat in `3D-Modellierung/V5/` via Blender-CLI):**
    *   `blender --factory-startup -b --python 3D-Modellierung/V5/build_v5_1.py` (LWIR-FOV Raycast `blocked_rays == 0` + Mesh `audit()`),
    *   `blender --factory-startup -b --python 3D-Modellierung/V5/export_v5_stl.py` (STL-Roundtrip-Watertightness & `Z_min == 0.0 mm`),
    *   `blender --factory-startup -b --python 3D-Modellierung/V5/check_v5_qa.py` (Wandstärken-Sampling + Kollisionsmatrix `< 0.001 mm³` + Schraubenfreiraum + `25 mm` `P2 Pro`-Einschub).
*   **Physische Labor-Abnahme (End-to-End am gedruckten V5.1-PETG-Rig):**
    *   **Stage 0:** Checkliste in `Kalibrierung/README.md` vollständig abgehakt (`SensorTimestamp`-Delta `< 1 ms`, Fokus bei $d_{\min}$, Chiralität verifiziert, `P2 Pro`-Spiel `< 0.05 mm`, `0` I2C-Fehler/`60 s`, OQ1/OQ3 eingetragen).
    *   **Stage 4:** `calibrate_geom.py` und `calibrate_radio.py` beenden mit Exit-Code `0`; `calibrate_radio.py` schreibt `qa_status: "PASS"` in `Kalibrierung/calibration_v5.yaml`.

--------------------------------------------------------------------------------

*Drafted & Finalized with EGM*
