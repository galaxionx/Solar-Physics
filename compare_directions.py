import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# --- 1. Settings ---
INPUT_CSV = "cme_measurements.csv"
CATALOGUE_SPEED_KMS = 1332.0
R_SUN_KM = 695_700.0
KM_PER_RSUN_HR_TO_KMS = R_SUN_KM / 3600.0  # ~193.25 km/s per (R_sun/hr)

DIRECTION_ORDER = ["sw_240", "west_270", "nw_300"]
STYLES = {
    "sw_240":   {"label": "SW Flank (PA 240°)", "color": "#d62728"},
    "west_270": {"label": "West Center (PA 270°)", "color": "#1f77b4"},
    "nw_300":   {"label": "NW Flank (PA 300°)", "color": "#2ca02c"},
}

# --- 2. Load CSV and align all directions to one shared t0 ---
df = pd.read_csv(INPUT_CSV)
df["timestamp"] = pd.to_datetime(df["timestamp_utc"])
t0 = df["timestamp"].min()

print(f"Loaded {len(df)} total measurements from {INPUT_CSV}")
print(f"Shared reference time t0 = {t0.strftime('%Y-%m-%d %H:%M:%S')} UTC\n")

# Preserve requested order, plus any extra directions if present
present = [d for d in DIRECTION_ORDER if d in df["direction"].unique()]
extras = [d for d in df["direction"].unique() if d not in present]
directions = present + extras

results = []

# --- 3. Plot: Height-Time lines (left) + Speed bars vs. Catalogue (right) ---
fig, (ax1, ax2) = plt.subplots(
    1, 2, figsize=(12.2, 5.4), gridspec_kw={"width_ratios": [1.55, 1]}
)

for d in directions:
    sub = df[df["direction"] == d].sort_values("timestamp").reset_index(drop=True)
    t_hr = (sub["timestamp"] - t0).dt.total_seconds().to_numpy() / 3600.0
    h = sub["height_rsun"].to_numpy()

    m, c = np.polyfit(t_hr, h, deg=1)
    h_fit = m * t_hr + c
    resid = h - h_fit

    speed_kms = m * KM_PER_RSUN_HR_TO_KMS
    rms = float(np.sqrt(np.mean(resid ** 2)))
    r2 = 1.0 - float(np.sum(resid ** 2)) / float(np.sum((h - np.mean(h)) ** 2))

    # Quadratic check too (quick sanity check on each flank)
    a_q, _, _ = np.polyfit(t_hr, h, deg=2)
    accel_ms2 = (2.0 * a_q) * (R_SUN_KM * 1000.0) / (3600.0 ** 2)

    pa_val = int(sub["pa_deg"].iloc[0])
    style = STYLES.get(d, {"label": f"{d} (PA {pa_val}°)", "color": "#555555"})

    # Separate marker shapes for C2 (circle) vs C3 (square)
    for inst, marker in [("lasco_c2", "o"), ("lasco_c3", "s")]:
        inst_sub = sub[sub["instrument"] == inst]
        if not inst_sub.empty:
            inst_t = (inst_sub["timestamp"] - t0).dt.total_seconds().to_numpy() / 3600.0
            ax1.scatter(
                inst_t, inst_sub["height_rsun"],
                color=style["color"], marker=marker, s=48, alpha=0.9, zorder=4
            )

    t_line = np.linspace(t_hr.min(), t_hr.max(), 100)
    ax1.plot(
        t_line, m * t_line + c,
        color=style["color"], linewidth=2.0,
        label=f"{style['label']}: {speed_kms:.0f} km/s (R²={r2:.3f})",
    )

    results.append({
        "direction": d,
        "pa_deg": pa_val,
        "n": len(sub),
        "speed_kms": speed_kms,
        "r2": r2,
        "rms_rsun": rms,
        "accel_ms2": accel_ms2,
        "vs_cat_pct": ((speed_kms - CATALOGUE_SPEED_KMS) / CATALOGUE_SPEED_KMS) * 100.0,
        "label": style["label"],
        "color": style["color"],
    })

ax1.set_xlabel(f"Hours since {t0.strftime('%H:%M:%S')} UTC (May 10, 2024)")
ax1.set_ylabel("Distance from Sun center (R☉)")
ax1.set_title("CME Height vs. Time Along Three Directions\n(circles = LASCO C2, squares = LASCO C3)")
ax1.grid(True, alpha=0.3)
ax1.legend(loc="upper left", fontsize=9.2)

# Right panel: Bar comparison vs. DONKI catalogue speed
labels = [r["label"].replace(" (", "\n(") for r in results]
speeds = [r["speed_kms"] for r in results]
colors = [r["color"] for r in results]

bars = ax2.bar(labels, speeds, color=colors, width=0.58, alpha=0.9, zorder=3)
ax2.axhline(
    CATALOGUE_SPEED_KMS, color="black", linestyle="--", linewidth=1.6, zorder=4,
    label=f"DONKI Catalogue: {CATALOGUE_SPEED_KMS:.0f} km/s",
)

for bar, spd in zip(bars, speeds):
    ax2.text(
        bar.get_x() + bar.get_width() / 2, spd + 25, f"{spd:.0f} km/s",
        ha="center", va="bottom", fontweight="bold", fontsize=9.5,
    )

ax2.set_ylim(0, max(max(speeds), CATALOGUE_SPEED_KMS) * 1.18)
ax2.set_ylabel("Measured Speed (km/s)")
ax2.set_title("Direction Test vs. Catalogue Speed")
ax2.grid(axis="y", alpha=0.3)
ax2.legend(loc="upper right", fontsize=9.2)

plt.tight_layout()
out_png = "cme_direction_comparison.png"
plt.savefig(out_png, dpi=150)

# --- 4. Print numeric summary ---
print(f"{'Direction':<12} {'PA':>5} {'n':>3} {'Speed (km/s)':>13} {'R^2':>7} {'RMS(R☉)':>9} {'Quad a(m/s²)':>13} {'vs Cat':>9}")
print("-" * 78)
for r in results:
    print(
        f"{r['direction']:<12} {r['pa_deg']:>4}° {r['n']:>3} "
        f"{r['speed_kms']:>13.0f} {r['r2']:>7.4f} {r['rms_rsun']:>9.3f} "
        f"{r['accel_ms2']:>+13.1f} {r['vs_cat_pct']:>+8.1f}%"
    )

min_s, max_s = min(speeds), max(speeds)
mean_s = float(np.mean(speeds))
print("\n[Direction Sensitivity]")
print(f"  Mean speed across {len(results)} directions: {mean_s:.0f} km/s")
print(f"  Spread (max - min): {max_s - min_s:.0f} km/s ({(max_s - min_s) / mean_s * 100:.1f}% of mean)")
print(f"Saved plot to {out_png}")

plt.show()