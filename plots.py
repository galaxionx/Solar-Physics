import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
from cdaw_matcher import fetch_cdaw_month, match_cdaw_event

conn = sqlite3.connect("cme_catalogue.db")
df = pd.read_sql("SELECT * FROM cmes", conn)
conn.close()

df["start_time"] = pd.to_datetime(df["start_time"])
df = df[df["start_time"].dt.year == 2024].copy()
df["full_width"] = df["half_angle"] * 2

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

ax1.hist(df["speed"].dropna(), bins=30, color="#1f77b4", edgecolor="black")
ax1.set_title("2024 DONKI CME Speeds")
ax1.set_xlabel("Speed (km/s)")
ax1.set_ylabel("Number of Storms")

ax2.hist(df["full_width"].dropna(), bins=24, color="#ff7f0e", edgecolor="black")
ax2.set_title("2024 DONKI CME Full Angular Widths")
ax2.set_xlabel("Full Width (degrees)")
ax2.set_ylabel("Number of Storms")

plt.tight_layout()
plt.savefig("cme_2024_distributions.png", dpi=150)

cdaw_cache = {}
pairs = []

for _, row in df.dropna(subset=["speed"]).iterrows():
    ym = (row["start_time"].year, row["start_time"].month)
    if ym not in cdaw_cache:
        try:
            cdaw_cache[ym] = fetch_cdaw_month(*ym)
        except Exception:
            cdaw_cache[ym] = None

    if cdaw_cache[ym] is not None:
        match = match_cdaw_event(row["start_time"], cdaw_cache[ym], tolerance_hours=2)
        if match is not None and pd.notna(match["Linear_Speed"]):
            pairs.append((match["Linear_Speed"], row["speed"]))

cdaw_speeds, donki_speeds = zip(*pairs)

plt.figure(figsize=(6, 6))
plt.scatter(cdaw_speeds, donki_speeds, alpha=0.5, edgecolor="k")
limit = max(max(cdaw_speeds), max(donki_speeds)) + 100
plt.plot([0, limit], [0, limit], "r--", label="Equal Speed (y = x)")
plt.title(f"2024 DONKI vs. CDAW Speeds (n = {len(pairs)})")
plt.xlabel("CDAW 2D Plane-of-Sky Speed (km/s)")
plt.ylabel("DONKI 3D Radial Speed (km/s)")
plt.legend()
plt.tight_layout()
plt.savefig("cme_2024_speed_comparison.png", dpi=150)

fig_bins, (b1, b2) = plt.subplots(1, 2, figsize=(12, 4))
speeds = df["speed"].dropna()

b1.hist(speeds, bins=10, color="#2ca02c", edgecolor="black")
b1.set_title("2024 CME Speeds (10 Bins - Coarse)")
b1.set_xlabel("Speed (km/s)")
b1.set_ylabel("Number of Storms")

b2.hist(speeds, bins=60, color="#9467bd", edgecolor="black")
b2.set_title("2024 CME Speeds (60 Bins - Fine)")
b2.set_xlabel("Speed (km/s)")

plt.tight_layout()
plt.savefig("cme_2024_bin_comparison.png", dpi=150)
plt.show()