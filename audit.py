import sqlite3
import pandas as pd

conn = sqlite3.connect('cme_catalogue.db')
df = pd.read_sql("SELECT * FROM cmes", conn)
conn.close()

df['start_time'] = pd.to_datetime(df['start_time'])
df = df[df['start_time'].dt.year == 2024].copy()
df['full_width'] = df["half_angle"] * 2

print(f"Total 2024 CME events: {len(df)}\n")
print("--- Missing Data (%) ---")
missing_pct = (df.isna().mean() * 100).round(2)
print(missing_pct)

# DONKI records 3D cone opening angles (2 * half_angle) rather than 2D sky-plane spans,
# so >=90° and 60°-89° map 3D eruptions onto standard Full (360°) and Partial (120°-359°) halo labels.
full_halo = (df["full_width"] >= 90).sum()
partial_halo = ((df["full_width"] >= 60) & (df["full_width"] < 90)).sum()
normal = (df["full_width"] < 60).sum()
unmeasured = df["full_width"].isna().sum()

total = len(df)
print("\n--- 2024 Halo Classification ---")
print(f"Full Halo (360°):        {full_halo} ({full_halo / total * 100:.2f}%)")
print(f"Partial Halo (120-359°): {partial_halo} ({partial_halo / total * 100:.2f}%)")
print(f"Normal (<120°):          {normal} ({normal / total * 100:.2f}%)")
print(f"Unmeasured (NaN):        {unmeasured} ({unmeasured / total * 100:.2f}%)")