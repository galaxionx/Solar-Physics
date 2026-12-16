# 2024 CME Data Quality Audit

## a. Data
This audit examines **1,512** Coronal Mass Ejection (CME) events from NASA's DONKI database (`/DONKI/CME` and `/DONKI/CMEAnalysis`) spanning **2024-01-01 to 2024-12-31**, alongside SOHO LASCO CDAW monthly catalogues (1996–2026) for cross-validation.

## b. Method
Records were fetched in 30-day chunks via `SolarFetch.py` and deduplicated by `event_id` inside SQLite (`cme_catalogue.db`). Missing values were preserved as `NaN` rather than `0` to avoid corrupting averages, and DONKI storms were cross-matched to CDAW events within a **±2-hour** window (`cdaw_matcher.py`).

## c. Results

| Field | Missing (%) |
| :--- | :---: |
| `event_id`, `start_time`, `data_source` | 0.00% |
| `speed`, `half_angle`, `latitude`, `longitude`, `full_width` | 19.05% |

* **Halo Classification (Calibrated for 3D Cone Width):** Full Halo (`≥90°`): **114 (7.54%)** | Partial Halo (`60°–89°`): **378 (25.00%)** | Normal (`<60°`): **732 (48.41%)** | Unmeasured (`NaN`): **288 (19.05%)**.
* `cme_2024_distributions.png`: *2024 DONKI CME speeds cluster heavily between 300 and 600 km/s with a long right-skewed tail past 3,000 km/s, while full widths spike near 90°.*
* `cme_2024_bin_comparison.png`: *Switching from 10 coarse bins to 60 fine bins resolves the sharp 320–520 km/s peak and exposes individual extreme storms.*
* `cme_2024_speed_comparison.png`: *Across 706 matched 2024 storms, DONKI's 3D radial speeds sit predominantly above the $y = x$ equal-speed line compared to CDAW's 2D speeds.*
* `solar_cycle_1996_2026.png`: *Monthly CDAW counts clearly trace three ~11-year solar maxima (2000–2002, 2012–2014, 2024–2025) separated by deep minima (2008–2009, 2018–2020).*

## d. Findings
1. **Synchronized Missingness:** Exactly 288 events (19.05%) lack all four physical parameters together because faint eruptions often lack a `/CMEAnalysis` entry.
2. **3D vs. 2D Halo Geometry:** Applying a 2D `360°` cutoff to DONKI yields zero Full Halos because DONKI measures 3D cone opening angles rather than 2D sky-plane circles.

## e. Limitations & Cross-Catalogue Divergence
The field I trust least is **`half_angle` / `full_width`** because 3D cone definitions differ from 2D coronagraph conventions and show human rounding spikes at `90°`. Similarly, DONKI and CDAW speeds diverge from the $y = x$ line because human analysts fit 3D radial speeds using multi-spacecraft views in DONKI, whereas CDAW tracks 2D plane-of-sky motion from SOHO LASCO alone, foreshortening Earth-directed storms.