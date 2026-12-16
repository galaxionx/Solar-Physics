import requests
import pandas as pd
import matplotlib.pyplot as plt

session = requests.Session()
records = []

for year in range(1996, 2027):
    print(f"Fetching {year}...")
    for month in range(1, 13):
        url = f"https://cdaw.gsfc.nasa.gov/CME_list/UNIVERSAL_ver2/text_ver/univ{year}_{month:02d}.txt"
        try:
            resp = session.get(url, timeout=10)
            if resp.status_code == 200:
                rows = [line for line in resp.text.splitlines()[4:] if line.strip()]
                records.append({"date": pd.Timestamp(year, month, 1), "count": len(rows)})
        except Exception:
            pass

cycle_df = pd.DataFrame(records)

plt.figure(figsize=(12, 5))
plt.plot(cycle_df["date"], cycle_df["count"], color="#d62728", linewidth=1.2)
plt.title("Monthly SOHO LASCO CME Counts (1996–2026)")
plt.xlabel("Year")
plt.ylabel("CMEs per Month")
plt.grid(alpha=0.3)
plt.tight_layout()
plt.savefig("solar_cycle_1996_2026.png", dpi=150)
plt.show()