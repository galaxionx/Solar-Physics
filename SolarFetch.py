import os
import requests
import pandas as pd
from dotenv import load_dotenv
import sqlite3

load_dotenv()
def fetch_cme(start_date, end_date):
 API_KEY = os.getenv("NASA_API_KEY")

 url1 = "https://api.nasa.gov/DONKI/CME"
 url2 = "https://api.nasa.gov/DONKI/CMEAnalysis"
 params = {
    "startDate" : start_date,
    "endDate" : end_date,
    "api_key" : API_KEY
 }

 cme_response = requests.get(url1, params=params)
 analysis_response = requests.get(url2, params=params)

 if cme_response.status_code == 200 and analysis_response.status_code == 200:
    cme_data = cme_response.json()
    analysis_data = analysis_response.json()
    print(f"Fetched {len(cme_data)} CME events and {len(analysis_data)} CME analysis events.")
 else:
    print(f"Failed with status code: CME {cme_response.status_code}, Analysis {analysis_response.status_code}")
    exit()

 best_analysis = {}
 for record in analysis_data:
    if record.get("isMostAccurate") == True:
        event_id = record.get("associatedCMEID")
        best_analysis[event_id] = record

 clean_storms = []
 for cme in cme_data:
    event_id = cme.get("activityID")
    analysis = best_analysis.get(event_id, {})

    clean_storms.append({
        "event_id": event_id,
        "start_time": cme.get("startTime"),
        "speed": analysis.get("speed"),
        "half_angle": analysis.get("halfAngle"),
        "latitude": analysis.get("latitude"),
        "longitude": analysis.get("longitude"),
        "data_source": "DONKI"
    })

 df = pd.DataFrame(clean_storms)
 if not df.empty:
  df["start_time"] = pd.to_datetime(df["start_time"])
 return df

def fetch_all_cmes(start_date, end_date):
   chunk_starts = pd.date_range(start=start_date, end=end_date, freq="30D")
   all_chunks = []

   for start in chunk_starts:
      end = min(start + pd.Timedelta(days=29), pd.to_datetime(end_date))
      chunk_df = fetch_cme(start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
      all_chunks.append(chunk_df)

   return pd.concat(all_chunks, ignore_index=True)

cme_df = fetch_all_cmes("2024-05-01", "2024-06-15")

cme_df.to_csv("cme_catalogue.csv", index=False)
print(cme_df[cme_df["event_id"] == "2024-05-10T07:12:00-CME-001"])

conn = sqlite3.connect("cme_catalogue.db")

try:
   existing_df = pd.read_sql("SELECT event_id FROM cmes", conn)
   new_storms_df = cme_df[~cme_df["event_id"].isin(existing_df["event_id"])]
except Exception:
   new_storms_df = cme_df

new_storms_df.to_sql("cmes", conn, if_exists="append", index=False)
print(f"Saved {len(new_storms_df)} new CME events to the database.")
conn.close()