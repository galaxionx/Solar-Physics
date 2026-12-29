import os
import time
import socket
import requests
from datetime import datetime, timedelta
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import urllib3.util.connection as urllib3_cn

urllib3_cn.allowed_gai_family = lambda: socket.AF_INET

BASE_URL = "https://api.helioviewer.org/v2"

SOURCES = {
    "aia_304": 13,
    "lasco_c2": 4,
    "lasco_c3": 5,
    "stereo_cor2": 29,
}

START_TIME = datetime(2024, 5, 10, 4, 0)   # 2024-05-10 04:00 UTC
END_TIME = datetime(2024, 5, 10, 16, 0)    # 2024-05-10 16:00 UTC
CADENCE = timedelta(minutes=15)            # 15-minute steps

# IMP : Hardened with GEMINI for NASA's servers: retry on 5xx errors, with exponential backoff
session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})
retries = Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
session.mount("https://", HTTPAdapter(max_retries=retries))

timestamps = []
current = START_TIME
while current <= END_TIME:
    timestamps.append(current.strftime("%Y-%m-%dT%H:%M:%SZ"))
    current += CADENCE

print(f"Prepared {len(timestamps)} timestamps from {timestamps[0]} to {timestamps[-1]}.")

for folder_name, source_id in SOURCES.items():
    out_dir = os.path.join("frames", folder_name)
    os.makedirs(out_dir, exist_ok=True)
    print(f"\n=== Fetching {folder_name} (sourceId={source_id}) ===")

    for ts in timestamps:
        try:
            meta_resp = session.get(
                f"{BASE_URL}/getClosestImage/",
                params={"date": ts, "sourceId": source_id},
                timeout=20,
            )
            meta_resp.raise_for_status()
            meta = meta_resp.json()

            image_id = meta["id"]
            actual_date = meta["date"]

            safe_name = actual_date.replace(":", "-").replace(" ", "_") + ".jp2"
            filepath = os.path.join(out_dir, safe_name)

            if os.path.exists(filepath):
                print(f"  [SKIP] {safe_name} (already exists)")
                continue

            img_resp = session.get(
                f"{BASE_URL}/getJP2Image/",
                params={"id": image_id},
                timeout=30,
            )
            img_resp.raise_for_status()

            with open(filepath, "wb") as f:
                f.write(img_resp.content)

            print(f"  [SAVED] {safe_name}")
            time.sleep(0.2) 

        except Exception as e:
            print(f"  [ERROR] {folder_name} @ {ts}: {e}")

print("\nDone! All available frames are saved in the 'frames' folder.")