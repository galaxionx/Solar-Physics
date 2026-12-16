# NASA DONKI CME Data Pipeline
A Python data engineering pipeline, interactive Streamlit catalogue, and statistical audit tool that fetches, cleans, and analyzes Coronal Mass Ejection (CME) event data and kinetic parameters from NASA's Space Weather Database (DONKI) and SOHO LASCO (CDAW).

## Selected Storm: May 2024, Gannon Storm
- **Event ID:** `2024-05-10T07:12:00-CME-001`
- **Start Time:** `2024-05-10 07:12:00 UTC`
- **Speed:** `1332.0 km/s`
- **Half Angle:** `45.0 degrees` (Full 3D Cone Width: `90.0 degrees`)
- **Source Coordinates:** Latitude `-10.0 degrees`, Longitude `15.0 degrees`

## Features & Project Structure
- **30-Day Chunking (`SolarFetch.py`):** Automatically splits large date ranges into safe 30-day API windows.
- **Best Analysis Filtering (`SolarFetch.py`):** Joins `DONKI/CME` records with `DONKI/CMEAnalysis` where `isMostAccurate == True`.
- **Deduplicated Storage (`cme_catalogue.db` & `cme_catalogue.csv`):** Exports to both CSV and a local SQLite database, skipping any `event_id` already stored.
- **Interactive CME Catalogue (`app.py` & `cdaw_matcher.py`):** Streamlit interface with speed, date, and calibrated Halo filters, event completeness scores, and ±2-hour SOHO LASCO (CDAW) cross-matching.
- **2024 Data Quality Audit (`AUDIT.md`, `audit.py`, `plots.py`, `solar_cycle.py`):** Missing-data analysis across 1,512 events, calibrated Halo counts, speed/width distributions, DONKI vs. CDAW speed comparison (`n = 706`), and a 1996–2026 solar cycle timeline.

## Instructions to Run
1. **Install dependencies:**
   ```powershell
   pip install requests pandas streamlit matplotlib
   ```
2. **Add your NASA API key:**
   Create a local `.env` file in the project root with your key from `api.nasa.gov` (excluded from Git via `.gitignore`).
3. **Launch the Streamlit CME Catalogue:**
   ```powershell
   streamlit run app.py
   ```
4. **Run the Data Quality Audit and generate plots:**
   ```powershell
   python audit.py; python plots.py; python solar_cycle.py
   ```

## Acknowledgments
Developed as part of the Perihelion Winter Projects Initiative (Module 2: Chasing Solar Storms) with guided learning, debugging, and code-review assistance from Google Gemini.