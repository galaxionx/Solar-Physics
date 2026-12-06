# NASA DONKI CME Data Pipeline
A Python Data Engineering Pipeline that fetches , cleans and stores Coronal Mass Ejection (CME) event data and kinetic parameters from NASA's Space Weather Database (DONKI) using API Access.

# Selected Storm : May 2024, Gannon Storm
* **Event ID :** '2024-05-10T07:12:00-CME-001'
* **Start Time :** '2024-05-10 07:12:00 UTC"
* **Speed :** '1332.0 km/s'
* **Half Angle :** '45.0 degrees'
* **Source Coordinates :** Latitude '-10.0 degree', Longitude '15.0 degree'

# Features
* **30-Day Chunking :** Automatically splits large data ranges into safe 30-day windows.
* **Best Analysis Filtering :** Joins 'DONKI/CME' data records with 'DONKI/CMEAnalysis' where 'isMostAccurate == True'.
* **Deduplicated Storage :** Exports to both 'cme_catalogue.csv' and a local SQLite database, skipping any 'event_id' already stored.