import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# --- 1. Settings ---
INPUT_CSV = "cme_measurements.csv"
TARGET_DIRECTION = "west_270"   # change or pass another label later
CATALOGUE_SPEED_KMS = 1332.0    # DONKI speed for 2024-05-10T07:12:00-CME-001
R_SUN_KM = 695_700.0            # ~696,000 km (IAU nominal solar radius)
KM_PER_RSUN_HR_TO_KMS = R_SUN_KM / 3600.0  # ~193.25 km/s per (R_sun/hr)

# --- 2. Load & sort measurements by time ---
df = pd.read_csv(INPUT_CSV)
df = df[df["direction"] == TARGET_DIRECTION].copy()
df["timestamp"] = pd.to_datetime(df["timestamp_utc"])
df = df.sort_values("timestamp").reset_index(drop=True)

if len(df) < 3:
    raise ValueError(f"Need at least 3 points for '{TARGET_DIRECTION}', found {len(df)}.")

# Elapsed time in HOURS since the first measured frame
t0 = df["timestamp"].iloc[0]
t_hr = (df["timestamp"] - t0).dt.total_seconds().to_numpy() / 3600.0
h_rsun = df["height_rsun"].to_numpy()

# --- 3. Straight-line fit: h(t) = m*t + c ---
m_lin, c_lin = np.polyfit(t_hr, h_rsun, deg=1)
h_lin = m_lin * t_hr + c_lin
resid_lin = h_rsun - h_lin

speed_kms = m_lin * KM_PER_RSUN_HR_TO_KMS
rms_lin = float(np.sqrt(np.mean(resid_lin ** 2)))
ss_res_lin = float(np.sum(resid_lin ** 2))
ss_tot = float(np.sum((h_rsun - np.mean(h_rsun)) ** 2))
r2_lin = 1.0 - ss_res_lin / ss_tot

# --- 4. Quadratic fit: h(t) = a*t^2 + b*t + c ---
a_q, b_q, c_q = np.polyfit(t_hr, h_rsun, deg=2)
h_quad = a_q * t_hr**2 + b_q * t_hr + c_q
resid_quad = h_rsun - h_quad
rms_quad = float(np.sqrt(np.mean(resid_quad ** 2)))

# Acceleration = second derivative = 2 * a (in R_sun / hr^2) -> convert to m/s^2
accel_ms2 = (2.0 * a_q) * (R_SUN_KM * 1000.0) / (3600.0 ** 2)
v_start_kms = b_q * KM_PER_RSUN_HR_TO_KMS
v_end_kms = (2.0 * a_q * t_hr[-1] + b_q) * KM_PER_RSUN_HR_TO_KMS

# --- 5. Print results ---
diff_kms = speed_kms - CATALOGUE_SPEED_KMS
pct_diff = (diff_kms / CATALOGUE_SPEED_KMS) * 100.0

print(f"=== CME Height-Time Fit ({TARGET_DIRECTION}, n={len(df)} points) ===")
print(f"Time span: {t0.strftime('%H:%M:%S')} to {df['timestamp'].iloc[-1].strftime('%H:%M:%S')} UTC ({t_hr[-1]:.2f} hr)")
print(f"\n[Linear Fit]")
print(f"  Slope: {m_lin:.3f} R_sun/hr  ->  Speed = {speed_kms:.0f} km/s")
print(f"  R^2: {r2_lin:.4f}  |  RMS residual: {rms_lin:.3f} R_sun")
print(f"\n[Catalogue Comparison]")
print(f"  You measured {speed_kms:.0f} km/s. The catalogue says {CATALOGUE_SPEED_KMS:.0f} km/s "
      f"({diff_kms:+.0f} km/s, {pct_diff:+.1f}%).")
print(f"\n[Quadratic Fit]")
print(f"  Implied acceleration: {accel_ms2:+.1f} m/s^2")
print(f"  Speed goes from {v_start_kms:.0f} km/s (t=0) to {v_end_kms:.0f} km/s (t={t_hr[-1]:.2f} hr)")
print(f"  RMS residual: {rms_quad:.3f} R_sun  (change vs linear: {rms_quad - rms_lin:+.3f} R_sun)")

# --- 6. Plot height-time curve + residuals ---
t_smooth = np.linspace(t_hr.min(), t_hr.max(), 200)
fig, (ax1, ax2) = plt.subplots(
    2, 1, figsize=(8.5, 7.2), sharex=True, gridspec_kw={"height_ratios": [2.4, 1]}
)

# Color-code C2 vs C3 points so you can spot the telescope handoff
for inst, color, marker, label in [
    ("lasco_c2", "#ff7f0e", "o", "LASCO C2"),
    ("lasco_c3", "#1f77b4", "s", "LASCO C3"),
]:
    sub = df[df["instrument"] == inst]
    if not sub.empty:
        sub_t = (sub["timestamp"] - t0).dt.total_seconds().to_numpy() / 3600.0
        ax1.scatter(sub_t, sub["height_rsun"], s=55, color=color, marker=marker, zorder=4, label=label)

ax1.plot(
    t_smooth, m_lin * t_smooth + c_lin,
    "--", color="black", linewidth=1.6,
    label=f"Linear fit: {speed_kms:.0f} km/s (R²={r2_lin:.3f})",
)
ax1.plot(
    t_smooth, a_q * t_smooth**2 + b_q * t_smooth + c_q,
    ":", color="#d62728", linewidth=1.8,
    label=f"Quadratic fit: a = {accel_ms2:+.1f} m/s²",
)

ax1.set_ylabel("Distance from Sun center (R☉)")
ax1.set_title(
    f"May 10, 2024 CME — Height vs. Time ({TARGET_DIRECTION})\n"
    f"Measured: {speed_kms:.0f} km/s  vs.  DONKI Catalogue: {CATALOGUE_SPEED_KMS:.0f} km/s"
)
ax1.grid(True, alpha=0.3)
ax1.legend(loc="upper left")

# Bottom panel: residuals (observed - model)
ax2.axhline(0, color="gray", linewidth=1)
ax2.plot(t_hr, resid_lin, "o--", color="black", markersize=5, label=f"Linear residuals (RMS={rms_lin:.2f} R☉)")
ax2.plot(t_hr, resid_quad, "s:", color="#d62728", markersize=5, label=f"Quadratic residuals (RMS={rms_quad:.2f} R☉)")
ax2.set_xlabel(f"Hours since {t0.strftime('%H:%M:%S')} UTC (May 10, 2024)")
ax2.set_ylabel("Residual (R☉)")
ax2.grid(True, alpha=0.3)
ax2.legend(loc="best")

plt.tight_layout()
out_png = f"cme_height_time_{TARGET_DIRECTION}.png"
plt.savefig(out_png, dpi=150)
print(f"\nSaved plot to {out_png}")
plt.show()