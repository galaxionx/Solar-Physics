import os
import warnings
from datetime import datetime

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sunpy.map
from PIL import Image
from sunpy.io._jp2 import get_header
from sunpy.util.exceptions import SunpyMetadataWarning

warnings.filterwarnings("ignore", category=SunpyMetadataWarning)
warnings.filterwarnings("ignore", message=".*solar radius.*")

# --- 1. Settings ---
INPUT_CSV = "cme_measurements.csv"
TARGET_DIRECTION = "west_270"   # cleanest manual run (R^2 = 0.996)
THRESHOLD_SIGMA = 3.0           # signal must exceed median + 3.0 * robust background noise
R_STEP = 0.05                   # radial sampling spacing in solar radii (R_sun)
SMOOTH_SAMPLES = 5              # tiny moving average to soften pixel speckle
MIN_RUN_SAMPLES = 3             # require 3 consecutive samples (~0.15 R_sun) above threshold
HALF_WIDTH_PX = 2               # average across a ±2 px strip centered on the ray
R_SUN_KM = 695_700.0
KM_PER_RSUN_HR_TO_KMS = R_SUN_KM / 3600.0


def load_sunpy_map(filepath: str):
    data = np.asarray(Image.open(filepath).convert("L"), dtype=np.float32)[::-1]
    header = get_header(filepath)[0]
    return sunpy.map.Map(data, header)


def list_frames(instrument: str):
    folder = os.path.join("frames", instrument)
    entries = []
    for fname in sorted(os.listdir(folder)):
        if fname.endswith(".jp2"):
            dt = datetime.strptime(fname.replace(".jp2", ""), "%Y-%m-%d_%H-%M-%S")
            entries.append((os.path.join(folder, fname), dt))
    return entries


def find_closest_idx(entries, target_dt: datetime) -> int:
    return min(range(len(entries)), key=lambda i: abs((entries[i][1] - target_dt).total_seconds()))


def detect_front_along_ray(diff_data, cx, cy, rsun_px, pa_deg, r_min, r_max):
    """Extract radial brightness profile along pa_deg and return outermost point above threshold."""
    h, w = diff_data.shape
    theta = np.radians(pa_deg)
    dir_x, dir_y = -np.sin(theta), np.cos(theta)
    perp_x, perp_y = -dir_y, dir_x

    # Robust background noise estimate (MAD ignores bright CME pixels)
    yy, xx = np.indices((h, w))
    rr = np.hypot(xx - cx, yy - cy) / rsun_px
    fov_vals = diff_data[(rr >= r_min) & (rr <= r_max)]
    bg_median = float(np.median(fov_vals))
    bg_sigma = max(1.4826 * float(np.median(np.abs(fov_vals - bg_median))), 1.0)
    threshold = bg_median + THRESHOLD_SIGMA * bg_sigma

    # Sample brightness along a narrow strip centered on the ray
    r_grid = np.arange(r_min, r_max, R_STEP)
    strip_vals = []
    for off in range(-HALF_WIDTH_PX, HALF_WIDTH_PX + 1):
        xs = cx + r_grid * rsun_px * dir_x + off * perp_x
        ys = cy + r_grid * rsun_px * dir_y + off * perp_y
        in_bounds = (xs >= 0) & (xs <= w - 1) & (ys >= 0) & (ys <= h - 1)
        xi = np.clip(np.round(xs).astype(int), 0, w - 1)
        yi = np.clip(np.round(ys).astype(int), 0, h - 1)
        vals = np.where(in_bounds, diff_data[yi, xi], np.nan)
        strip_vals.append(vals)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        profile = np.nanmean(np.vstack(strip_vals), axis=0)

    # Keep only radii that stayed inside the image frame
    valid = ~np.isnan(profile)
    r_grid = r_grid[valid]
    profile = profile[valid]

    # Smooth slightly with edge padding so boundaries don't sag toward zero
    pad = SMOOTH_SAMPLES // 2
    padded = np.pad(profile, (pad, pad), mode="edge")
    kernel = np.ones(SMOOTH_SAMPLES) / SMOOTH_SAMPLES
    prof_smooth = np.convolve(padded, kernel, mode="valid")

    # Scan from the OUTSIDE inward to find the outermost sustained rise above threshold
    auto_r = np.nan
    for i in range(len(r_grid) - MIN_RUN_SAMPLES, -1, -1):
        if np.all(prof_smooth[i : i + MIN_RUN_SAMPLES] > threshold):
            auto_r = float(r_grid[i + MIN_RUN_SAMPLES - 1])
            break

    return r_grid, prof_smooth, threshold, bg_sigma, auto_r


# --- 2. Load manual measurements and run automatic detector on those exact frames ---
df_all = pd.read_csv(INPUT_CSV)
df_m = df_all[df_all["direction"] == TARGET_DIRECTION].copy()
df_m["timestamp"] = pd.to_datetime(df_m["timestamp_utc"])
df_m = df_m.sort_values("timestamp").reset_index(drop=True)

catalog = {
    "lasco_c2": list_frames("lasco_c2"),
    "lasco_c3": list_frames("lasco_c3"),
}

records = []
profiles = {}

for _, row in df_m.iterrows():
    inst = row["instrument"]
    target_dt = row["timestamp"].to_pydatetime()
    entries = catalog[inst]
    idx = find_closest_idx(entries, target_dt)
    curr_path, _ = entries[idx]
    ref_path, _ = entries[max(0, idx - 1)]

    curr_map = load_sunpy_map(curr_path)
    ref_map = load_sunpy_map(ref_path)
    diff_data = curr_map.data - ref_map.data

    cx = float(curr_map.reference_pixel.x.value)
    cy = float(curr_map.reference_pixel.y.value)
    rsun_px = float(curr_map.rsun_obs.value) / float(curr_map.scale.axis1.value)

    # Stay clear of the occulter edge and outer frame border
    r_min, r_max = (2.4, 6.1) if inst == "lasco_c2" else (4.2, 26.0)

    r_grid, prof_smooth, thresh, bg_sig, auto_r = detect_front_along_ray(
        diff_data, cx, cy, rsun_px, float(row["pa_deg"]), r_min, r_max
    )

    ts_short = row["timestamp"].strftime("%H:%M:%S")
    diff_rsun = auto_r - row["height_rsun"] if np.isfinite(auto_r) else np.nan
    records.append({
        "timestamp": row["timestamp"],
        "ts_short": ts_short,
        "instrument": inst,
        "manual_rsun": float(row["height_rsun"]),
        "auto_rsun": auto_r,
        "diff_rsun": diff_rsun,
        "bg_sigma": bg_sig,
        "threshold": thresh,
    })
    profiles[ts_short + "_" + inst] = (r_grid, prof_smooth, thresh, float(row["height_rsun"]), auto_r, inst, ts_short)

res = pd.DataFrame(records)
res.to_csv(f"cme_auto_vs_manual_{TARGET_DIRECTION}.csv", index=False)

# --- 3. Print comparison table & linear-fit speeds ---
t0 = res["timestamp"].min()
res["t_hr"] = (res["timestamp"] - t0).dt.total_seconds() / 3600.0

print(f"=== Semi-Automatic Front Detection vs. Manual ({TARGET_DIRECTION}, thresh={THRESHOLD_SIGMA}σ) ===\n")
print(f"{'UTC Time':<10} {'Inst':<9} {'Manual':>8} {'Auto':>8} {'Auto-Man':>10} {'BG σ':>7} {'Thresh':>8}")
print("-" * 68)
for _, r in res.iterrows():
    auto_str = f"{r['auto_rsun']:.2f}" if np.isfinite(r["auto_rsun"]) else "MISS"
    diff_str = f"{r['diff_rsun']:+.2f}" if np.isfinite(r["diff_rsun"]) else "—"
    print(
        f"{r['ts_short']:<10} {r['instrument']:<9} {r['manual_rsun']:>8.2f} "
        f"{auto_str:>8} {diff_str:>10} {r['bg_sigma']:>7.2f} {r['threshold']:>8.2f}"
    )

m_man, c_man = np.polyfit(res["t_hr"], res["manual_rsun"], 1)
v_man = m_man * KM_PER_RSUN_HR_TO_KMS
print(f"\nManual speed: {v_man:.0f} km/s (n={len(res)})")

valid_auto = res.dropna(subset=["auto_rsun"])
if len(valid_auto) >= 2:
    m_auto, c_auto = np.polyfit(valid_auto["t_hr"], valid_auto["auto_rsun"], 1)
    v_auto = m_auto * KM_PER_RSUN_HR_TO_KMS
    mae = float(np.mean(np.abs(valid_auto["diff_rsun"])))
    bias = float(np.mean(valid_auto["diff_rsun"]))
    print(f"Auto speed:   {v_auto:.0f} km/s (n={len(valid_auto)}/{len(res)} detected)")
    print(f"Height diff:  mean bias = {bias:+.2f} R_sun | MAE = {mae:.2f} R_sun")
else:
    m_auto = c_auto = v_auto = None
    print("Not enough auto-detected points for a line fit.")

# --- 4. Plot: Height-Time (left) + two sample radial brightness profiles (right) ---
fig = plt.figure(figsize=(12.6, 5.8))
gs = fig.add_gridspec(2, 2, width_ratios=[1.35, 1])
ax1 = fig.add_subplot(gs[:, 0])
ax2 = fig.add_subplot(gs[0, 1])
ax3 = fig.add_subplot(gs[1, 1])

t_line = np.linspace(0, res["t_hr"].max(), 100)
ax1.scatter(res["t_hr"], res["manual_rsun"], color="#1f77b4", s=55, zorder=4, label=f"Manual clicks ({v_man:.0f} km/s)")
ax1.plot(t_line, m_man * t_line + c_man, "--", color="#1f77b4", linewidth=1.7)

if m_auto is not None:
    ax1.scatter(
        valid_auto["t_hr"], valid_auto["auto_rsun"],
        color="#d62728", marker="x", s=70, linewidths=2, zorder=5,
        label=f"Auto-detected ({v_auto:.0f} km/s)",
    )
    ax1.plot(t_line, m_auto * t_line + c_auto, ":", color="#d62728", linewidth=1.8)

ax1.set_xlabel(f"Hours since {t0.strftime('%H:%M:%S')} UTC (May 10, 2024)")
ax1.set_ylabel("Distance from Sun center (R☉)")
ax1.set_title(f"Manual vs. Semi-Automatic Heights ({TARGET_DIRECTION}, {THRESHOLD_SIGMA}σ)")
ax1.grid(True, alpha=0.3)
ax1.legend(loc="upper left")

# Pick one representative C2 profile (2nd frame) and the C3 frame with the largest |diff|
c2_rows = res[res["instrument"] == "lasco_c2"]
c3_rows = res[res["instrument"] == "lasco_c3"]

def draw_profile(ax, key):
    r_g, p_sm, thr, h_m, h_a, inst_name, ts_lbl = profiles[key]
    ax.plot(r_g, p_sm, color="black", linewidth=1.3, label="Smoothed brightness")
    ax.axhline(thr, color="orange", linestyle="--", linewidth=1.2, label=f"Threshold ({thr:.1f})")
    ax.axvline(h_m, color="#1f77b4", linestyle="-", linewidth=1.6, label=f"Manual ({h_m:.2f} R☉)")
    if np.isfinite(h_a):
        ax.axvline(h_a, color="#d62728", linestyle=":", linewidth=1.8, label=f"Auto ({h_a:.2f} R☉)")
    ax.set_title(f"{inst_name.upper()} Profile @ {ts_lbl} UTC", fontsize=10)
    ax.set_ylabel("Diff Intensity")
    ax.set_xlabel("Distance (R☉)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8, loc="upper right")

if not c2_rows.empty:
    pick_c2 = c2_rows.iloc[min(1, len(c2_rows) - 1)]
    draw_profile(ax2, pick_c2["ts_short"] + "_lasco_c2")

if not c3_rows.empty:
    c3_finite = c3_rows.dropna(subset=["diff_rsun"])
    if not c3_finite.empty:
        pick_c3 = c3_finite.loc[c3_finite["diff_rsun"].abs().idxmax()]
    else:
        pick_c3 = c3_rows.iloc[len(c3_rows) // 2]
    draw_profile(ax3, pick_c3["ts_short"] + "_lasco_c3")

plt.tight_layout()
out_png = f"cme_auto_vs_manual_{TARGET_DIRECTION}.png"
plt.savefig(out_png, dpi=150)
print(f"\nSaved plot to {out_png}")
plt.show()