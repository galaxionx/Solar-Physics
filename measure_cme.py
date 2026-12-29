import csv
import os
import warnings
from datetime import datetime

import matplotlib.pyplot as plt
import numpy as np
import sunpy.map
from matplotlib.backend_bases import MouseButton
from PIL import Image
from sunpy.io._jp2 import get_header
from sunpy.util.exceptions import SunpyMetadataWarning

warnings.filterwarnings("ignore", category=SunpyMetadataWarning)
warnings.filterwarnings("ignore", message=".*solar radius.*")

# --- 1. Settings (edit these if you re-run for the 3-direction test) ---
DIRECTION_LABEL = "nw_300"
PA_DEG = 300                  # 0=North(up), 90=East(left), 180=South(down), 270=West(right)
DIFF_MODE = "run"              # "run" (running-diff) or "base" (subtract 06:00 UTC)
DIFF_CLIP = 35                 # grayscale contrast clamp (-35 to +35)
OUTPUT_CSV = "cme_measurements.csv"

# Candidate frames spanning the CME's flight across C2 and C3
TARGET_FRAMES = [
    ("lasco_c2", datetime(2024, 5, 10, 7, 12)),
    ("lasco_c2", datetime(2024, 5, 10, 7, 24)),
    ("lasco_c2", datetime(2024, 5, 10, 7, 48)),
    ("lasco_c2", datetime(2024, 5, 10, 8, 0)),
    ("lasco_c3", datetime(2024, 5, 10, 7, 42)),
    ("lasco_c3", datetime(2024, 5, 10, 7, 54)),
    ("lasco_c3", datetime(2024, 5, 10, 8, 18)),
    ("lasco_c3", datetime(2024, 5, 10, 8, 30)),
    ("lasco_c3", datetime(2024, 5, 10, 8, 42)),
    ("lasco_c3", datetime(2024, 5, 10, 9, 6)),
    ("lasco_c3", datetime(2024, 5, 10, 9, 18)),
    ("lasco_c3", datetime(2024, 5, 10, 9, 30)),
]


def load_sunpy_map(filepath: str):
    """Load Helioviewer .jp2 using Pillow for pixels and SunPy for solar metadata."""
    data = np.asarray(Image.open(filepath).convert("L"), dtype=np.float32)[::-1]
    header = get_header(filepath)[0]
    return sunpy.map.Map(data, header)


def list_frames(instrument: str):
    """Return sorted list of (filepath, datetime_obj)."""
    folder = os.path.join("frames", instrument)
    entries = []
    for fname in sorted(os.listdir(folder)):
        if fname.endswith(".jp2"):
            dt = datetime.strptime(fname.replace(".jp2", ""), "%Y-%m-%d_%H-%M-%S")
            entries.append((os.path.join(folder, fname), dt))
    return entries


def find_closest_idx(entries, target_dt: datetime) -> int:
    return min(range(len(entries)), key=lambda i: abs((entries[i][1] - target_dt).total_seconds()))


# Cache sorted file lists per instrument
catalog = {
    "lasco_c2": list_frames("lasco_c2"),
    "lasco_c3": list_frames("lasco_c3"),
}

# Unit vector along the locked Position Angle (0=N/up, 90=E/left, 180=S/down, 270=W/right)
theta = np.radians(PA_DEG)
dir_x = -np.sin(theta)
dir_y = np.cos(theta)

print(f"=== Measuring CME along PA = {PA_DEG}° ({DIRECTION_LABEL}, mode={DIFF_MODE}) ===")
print("Left-click the OUTERMOST bright leading edge where it crosses the cyan dashed line.")
print("Press ENTER (without clicking) to skip a frame if the front is off-screen or unclear.\n")

rows = []

for step_num, (inst, target_dt) in enumerate(TARGET_FRAMES, start=1):
    entries = catalog[inst]
    idx = find_closest_idx(entries, target_dt)
    curr_path, _ = entries[idx]

    if DIFF_MODE == "run":
        ref_idx = max(0, idx - 1)
    else:
        ref_idx = find_closest_idx(entries, datetime(2024, 5, 10, 6, 0))
    ref_path, _ = entries[ref_idx]

    curr_map = load_sunpy_map(curr_path)
    ref_map = load_sunpy_map(ref_path)
    diff_data = curr_map.data - ref_map.data

    # Read Sun center, pixel scale, and solar radius directly from this image's metadata
    cx = float(curr_map.reference_pixel.x.value)
    cy = float(curr_map.reference_pixel.y.value)
    scale_arcsec_px = float(curr_map.scale.axis1.value)
    rsun_arcsec = float(curr_map.rsun_obs.value)
    rsun_px = rsun_arcsec / scale_arcsec_px
    obs_iso = curr_map.date.isot

    # Draw image with locked direction guide line and range circles
    fig, ax = plt.subplots(figsize=(7.5, 7.5))
    ax.imshow(diff_data, origin="lower", cmap="gray", vmin=-DIFF_CLIP, vmax=DIFF_CLIP)

    # Mark Sun center and dashed guide ray
    ax.plot(cx, cy, marker="+", color="yellow", markersize=12, markeredgewidth=1.5)
    ray_len = 520
    ax.plot(
        [cx, cx + dir_x * ray_len],
        [cy, cy + dir_y * ray_len],
        linestyle="--",
        color="cyan",
        linewidth=1.3,
        label=f"PA = {PA_DEG}°",
    )

    # Faint solar-radius rings for visual scale check
    ring_radii = [2, 3, 4, 5, 6] if inst == "lasco_c2" else [5, 10, 15, 20, 25, 30]
    phi = np.linspace(0, 2 * np.pi, 360)
    for r_sun in ring_radii:
        ax.plot(
            cx + r_sun * rsun_px * np.cos(phi),
            cy + r_sun * rsun_px * np.sin(phi),
            color="cyan",
            alpha=0.22,
            linewidth=0.7,
        )

    ax.set_xlim(0, diff_data.shape[1])
    ax.set_ylim(0, diff_data.shape[0])
    ax.set_title(
        f"[{step_num}/{len(TARGET_FRAMES)}] {inst.upper()} | {obs_iso} UTC | PA={PA_DEG}°\n"
        "Left-click leading edge on cyan line  •  Press ENTER to skip",
        fontsize=10.5,
    )
    ax.legend(loc="upper right")
    plt.tight_layout()

    clicks = plt.ginput(1, timeout=-1, show_clicks=True, mouse_add=MouseButton.LEFT)
    plt.close(fig)

    if not clicks:
        print(f"  [SKIP] {inst} @ {obs_iso}")
        continue

    x_click, y_click = clicks[0]
    dx = x_click - cx
    dy = y_click - cy

    # Project distance onto the locked direction ray (and also check radial distance)
    r_px = float(np.hypot(dx, dy))
    height_rsun = r_px / rsun_px
    clicked_pa = float((np.degrees(np.arctan2(-dx, dy))) % 360)

    print(
        f"  [OK] {inst} @ {obs_iso} | click=({x_click:.1f}, {y_click:.1f}) | "
        f"r={r_px:.1f} px = {height_rsun:.2f} R_sun | clicked PA={clicked_pa:.1f}°"
    )

    rows.append(
        {
            "direction": DIRECTION_LABEL,
            "pa_deg": PA_DEG,
            "instrument": inst,
            "timestamp_utc": obs_iso,
            "x_px": round(x_click, 2),
            "y_px": round(y_click, 2),
            "cx_px": round(cx, 2),
            "cy_px": round(cy, 2),
            "scale_arcsec_px": round(scale_arcsec_px, 3),
            "rsun_arcsec": round(rsun_arcsec, 3),
            "rsun_px": round(rsun_px, 3),
            "r_px": round(r_px, 2),
            "height_rsun": round(height_rsun, 4),
            "clicked_pa_deg": round(clicked_pa, 1),
        }
    )

# Append new rows if the CSV already exists (handy for the 3-direction test)
file_exists = os.path.exists(OUTPUT_CSV)
with open(OUTPUT_CSV, "a", newline="", encoding="utf-8") as f:
    if rows:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if not file_exists:
            writer.writeheader()
        writer.writerows(rows)
        print(f"\nSaved {len(rows)} measurements to {OUTPUT_CSV}.")
    else:
        print("\nNo points recorded.")