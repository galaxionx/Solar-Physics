import os
from datetime import datetime, timedelta
import numpy as np
import matplotlib.pyplot as plt
import sunpy.map
import sunpy.visualization.colormaps 
from PIL import Image
from sunpy.io._jp2 import get_header
import sqlite3
import pandas as pd
import streamlit as st
from cdaw_matcher import fetch_cdaw_month, match_cdaw_event

@st.cache_data
def get_cdaw_data(year: int, month: int):
    return fetch_cdaw_month(year, month)

st.set_page_config(page_title="CME Catalogue", page_icon=":bar_chart:", layout="wide")
st.title("NASA DONKI CME Catalogue")

conn = sqlite3.connect('cme_catalogue.db')
df = pd.read_sql("SELECT * FROM cmes", conn)
conn.close()

df['start_time'] = pd.to_datetime(df['start_time'])
df['full_width'] = df["half_angle"] * 2

st.sidebar.header("Filter Catalogue")
search_id = st.sidebar.text_input("Search Event ID (e.g 2024-05-10)")
min_speed = st.sidebar.slider("Minimum Speed (km/s)", min_value=0, max_value=2500, value=0)
halo_choice = st.sidebar.selectbox("Halo Status", ["ALL", "Full Halo (360°)", "Partial Halo (120°-359°)", "Normal (<120°)"])
min_width = st.sidebar.slider("Minimum Full Width (°)", min_value=0, max_value=360, value=0)
min_date = df['start_time'].min().date()
max_date = df['start_time'].max().date()
date_range = st.sidebar.date_input("Date Range", value=(min_date, max_date), min_value=min_date, max_value=max_date)

filtered_df = df.copy()

if search_id:
    filtered_df = filtered_df[filtered_df['event_id'].str.contains(search_id, case=False, na=False)]

if min_speed > 0:
    filtered_df = filtered_df[filtered_df['speed'] >= min_speed]

# DONKI records 3D cone opening angles (2 * half_angle) rather than 2D sky-plane spans,
# so >=90° and 60°-89° map 3D eruptions onto standard Full (360°) and Partial (120°-359°) halo labels.
if halo_choice == "Full Halo (360°)":
    filtered_df = filtered_df[filtered_df['full_width'] >= 90]
elif halo_choice == "Partial Halo (120°-359°)":
    filtered_df = filtered_df[(filtered_df['full_width'] >= 60) & (filtered_df['full_width'] < 90)]
elif halo_choice == "Normal (<120°)":
    filtered_df = filtered_df[filtered_df['full_width'] < 60]

if min_width > 0:
    filtered_df = filtered_df[filtered_df['full_width'] >= min_width]

if len(date_range) == 2:
    start_d, end_d = date_range
    filtered_df = filtered_df[(filtered_df["start_time"].dt.date >= start_d) & (filtered_df["start_time"].dt.date <= end_d)] 

st.write(f"Total recorded storms in catalogue: {len(filtered_df)}")
st.dataframe(filtered_df, use_container_width=True)

st.divider()
st.subheader("Event Details Inspector")

event_ids = filtered_df['event_id'].tolist()
if event_ids:
    default_id = "2024-05-10T07:12:00-CME-001"
    default_index = event_ids.index(default_id) if default_id in event_ids else 0
    selected_id = st.selectbox("Select an Event ID to inspect:", event_ids, index=default_index)

    event_row = filtered_df[filtered_df['event_id'] == selected_id].iloc[0]
    st.write(event_row)

    missing_cols = event_row[event_row.isna()].index.tolist()

    if len(missing_cols) > 0:
        st.warning(f"Missing fields for this event: {', '.join(missing_cols)}")
    else:
        st.success("All measurements are complete for this event.")

    meas_cols = ['speed', 'full_width', 'latitude', 'longitude']
    filled_count = event_row[meas_cols].notna().sum()
    completeness = int((filled_count / len(meas_cols)) * 100)

    speed_val = f"{event_row['speed']:.0f} km/s" if pd.notna(event_row['speed']) else "N/A"
    width_val = f"{event_row['full_width']:.0f}°" if pd.notna(event_row['full_width']) else "N/A"

    if pd.notna(event_row['latitude']) and pd.notna(event_row['longitude']):
        loc_val = f"{event_row['latitude']}°, {event_row['longitude']}°"
    else:
        loc_val = "N/A"

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Speed", speed_val)
    c2.metric("Full Width", width_val)
    c4.metric("Source Location", loc_val)
    c3.metric("Completeness", f"{completeness}%")

    st.markdown("### SOHO LASCO (CDAW) Cross Match")
    yr = event_row['start_time'].year
    mo = event_row['start_time'].month

    try:
        cdaw_df = get_cdaw_data(yr, mo)
        cdaw_match = match_cdaw_event(event_row['start_time'], cdaw_df, tolerance_hours=2)

        if cdaw_match is not None:
            m1, m2, m3 = st.columns(3)
            cdaw_speed = f"{cdaw_match['Linear_Speed']:.0f} km/s" if pd.notna(cdaw_match['Linear_Speed']) else "N/A"
            m1.metric("CDAW Speed", cdaw_speed)
            m2.metric("CDAW Width", f"{cdaw_match['Width']}°")
            m3.metric("Time Offset", f"{cdaw_match['time_diff_mins']} mins")

        else:
            st.warning("No CDAW match found within the 2-hour window.")

    except Exception as e:
        st.warning(f"Couldn not load CDAW data for {yr}-{mo:02d}: {e}")

st.divider()
st.subheader("CME Imagery Timeline")

instrument = st.selectbox(
    "Select Telescope",
    ["lasco_c2", "lasco_c3", "aia_304"],
    format_func=lambda x: {
        "aia_304": "SDO / AIA 304 Å",
        "lasco_c2": "SOHO / LASCO C2",
        "lasco_c3": "SOHO / LASCO C3",
    }[x],
)

folder_path = os.path.join("frames", instrument)

if os.path.exists(folder_path):
    files = sorted([f for f in os.listdir(folder_path) if f.endswith(".jp2")])

    if files:
        frame_idx = st.slider(
            "Scrub through time",
            min_value=0,
            max_value=len(files) - 1,
            value=0,
        )

        selected_file = files[frame_idx]
        # Turn "2024-05-10_07-12-07.jp2" into "2024-05-10 07:12:07 UTC"
        date_part, time_part = selected_file.replace(".jp2", "").split("_")
        timestamp_label = f"{date_part} {time_part.replace('-', ':')} UTC"

        img_path = os.path.join(folder_path, selected_file)
        img = Image.open(img_path)

        st.markdown(f"**Frame {frame_idx + 1} of {len(files)} — {timestamp_label}**")
        st.image(img, caption=f"{instrument.upper()} | {timestamp_label}", width=650)
    else:
        st.warning(f"No .jp2 files found in `{folder_path}`.")
else:
    st.warning(f"Folder `{folder_path}` does not exist yet. Run `fetch_frames.py` first.")

st.divider()
st.subheader("CME Imagery & SunPy Analysis (May 10, 2024)")

INSTRUMENTS = {
    "aia_304": {"label": "SDO / AIA 304 Å", "cmap": "sdoaia304"},
    "lasco_c2": {"label": "SOHO / LASCO C2", "cmap": "soholasco2"},
    "lasco_c3": {"label": "SOHO / LASCO C3", "cmap": "soholasco3"},
    "stereo_cor2": {"label": "STEREO-A / COR2", "cmap": "stereocor2"},
}


@st.cache_resource
def load_sunpy_map(filepath: str):
    """Load a Helioviewer .jp2 file into a SunPy Map using Pillow for pixels and SunPy for metadata."""
    data = np.asarray(Image.open(filepath).convert("L"), dtype=np.float32)[::-1]
    header = get_header(filepath)[0]
    return sunpy.map.Map(data, header)


def list_instrument_frames(instrument_key: str):
    """Return sorted list of (filepath, datetime_obj, formatted_utc_str) for one instrument."""
    folder = os.path.join("frames", instrument_key)
    if not os.path.exists(folder):
        return []
    entries = []
    for fname in sorted(os.listdir(folder)):
        if fname.endswith(".jp2"):
            dt = datetime.strptime(fname.replace(".jp2", ""), "%Y-%m-%d_%H-%M-%S")
            entries.append((os.path.join(folder, fname), dt, dt.strftime("%Y-%m-%d %H:%M:%S UTC")))
    return entries


def find_closest_idx(entries, target_dt: datetime) -> int:
    """Find the index of the frame closest in time to target_dt."""
    return min(range(len(entries)), key=lambda i: abs((entries[i][1] - target_dt).total_seconds()))


def make_diff_map(curr_map, ref_map):
    """Subtract a reference SunPy Map from the current SunPy Map."""
    diff_data = curr_map.data.astype(np.float32) - ref_map.data.astype(np.float32)
    return sunpy.map.Map(diff_data, curr_map.meta)


def render_solar_map(smap, title: str, cmap_name: str = "gray", vmin=None, vmax=None):
    """Render a SunPy Map to a clean Matplotlib figure."""
    fig, ax = plt.subplots(figsize=(4.5, 4.5), facecolor="black")
    cmap = plt.colormaps.get(cmap_name, plt.colormaps["gray"])
    ax.imshow(smap.data, origin="lower", cmap=cmap, vmin=vmin, vmax=vmax)
    ax.set_title(title, color="white", fontsize=9.5, pad=6)
    ax.axis("off")
    plt.tight_layout(pad=0.3)
    return fig


master_times = [datetime(2024, 5, 10, 4, 0) + timedelta(minutes=15 * i) for i in range(49)]

view_mode = st.radio(
    "Select Analysis View",
    [
        "Multi-Instrument Synchronised Panel",
        "Running-Difference vs. Base-Difference",
        "Eruption-to-Detection Delay",
    ],
    horizontal=True,
)

# VIEW 1: Synchronised Multi-Instrument Panel + STEREO-A
if view_mode == "Multi-Instrument Synchronised Panel":
    c_ctrl1, c_ctrl2, c_ctrl3 = st.columns([2, 1, 1])
    display_style = c_ctrl1.radio(
        "Image Processing",
        ["Raw (NASA False Color)", "Running-Difference", "Base-Difference (06:00 UTC Base)"],
        horizontal=True,
    )
    show_stereo = c_ctrl2.checkbox("Include STEREO-A COR2", value=True)
    diff_clip = c_ctrl3.slider("Diff Contrast (±)", min_value=5, max_value=100, value=35)

    selected_dt = st.select_slider(
        "Master UTC Time Slider (Synchronises All Panels)",
        options=master_times,
        value=datetime(2024, 5, 10, 7, 15),
        format_func=lambda d: d.strftime("%H:%M UTC"),
    )

    active_keys = ["aia_304", "lasco_c2", "lasco_c3"] + (["stereo_cor2"] if show_stereo else [])
    cols = st.columns(len(active_keys))
    base_target_dt = datetime(2024, 5, 10, 6, 0)

    for col, key in zip(cols, active_keys):
        entries = list_instrument_frames(key)
        with col:
            if not entries:
                st.warning(f"No frames in `frames/{key}`.")
                continue

            idx = find_closest_idx(entries, selected_dt)
            fpath, frame_dt, ts_label = entries[idx]
            offset_min = (frame_dt - selected_dt).total_seconds() / 60.0
            curr_map = load_sunpy_map(fpath)

            if display_style == "Raw (NASA False Color)":
                fig = render_solar_map(
                    curr_map,
                    f"{INSTRUMENTS[key]['label']}\n{ts_label}",
                    cmap_name=INSTRUMENTS[key]["cmap"],
                )
            elif display_style == "Running-Difference":
                prev_idx = max(0, idx - 1)
                prev_map = load_sunpy_map(entries[prev_idx][0])
                diff_map = make_diff_map(curr_map, prev_map)
                fig = render_solar_map(
                    diff_map,
                    f"{INSTRUMENTS[key]['label']} (Run-Diff)\n{ts_label}",
                    cmap_name="gray",
                    vmin=-diff_clip,
                    vmax=diff_clip,
                )
            else:
                base_idx = find_closest_idx(entries, base_target_dt)
                base_map = load_sunpy_map(entries[base_idx][0])
                diff_map = make_diff_map(curr_map, base_map)
                fig = render_solar_map(
                    diff_map,
                    f"{INSTRUMENTS[key]['label']} (Base-Diff)\n{ts_label}",
                    cmap_name="gray",
                    vmin=-diff_clip,
                    vmax=diff_clip,
                )

            st.pyplot(fig, use_container_width=True)
            plt.close(fig)

            if abs(offset_min) > 35:
                st.caption(f"Data gap: nearest frame is {offset_min:+.0f} min from slider")
            else:
                st.caption(f"Offset from slider: {offset_min:+.1f} min")

# VIEW 2: Running-Difference vs. Base-Difference
elif view_mode == "Running-Difference vs. Base-Difference":
    c1, c2, c3 = st.columns([1.2, 1.2, 1])
    inst_key = c1.selectbox(
        "Instrument",
        list(INSTRUMENTS.keys()),
        index=1,  # default to LASCO C2
        format_func=lambda k: INSTRUMENTS[k]["label"],
    )
    entries = list_instrument_frames(inst_key)

    if len(entries) < 2:
        st.warning(f"Need at least 2 frames in `frames/{inst_key}`.")
    else:
        default_base = find_closest_idx(entries, datetime(2024, 5, 10, 6, 0))
        base_idx = c2.selectbox(
            "Fixed Pre-Eruption Base Frame",
            options=range(len(entries)),
            index=default_base,
            format_func=lambda i: entries[i][2],
        )
        clip_val = c3.slider("Difference Contrast (±)", min_value=5, max_value=100, value=35)

        default_curr = find_closest_idx(entries, datetime(2024, 5, 10, 7, 24))
        curr_idx = st.slider(
            "Target Frame",
            min_value=1,
            max_value=len(entries) - 1,
            value=max(1, default_curr),
        )

        curr_map = load_sunpy_map(entries[curr_idx][0])
        prev_map = load_sunpy_map(entries[curr_idx - 1][0])
        base_map = load_sunpy_map(entries[base_idx][0])

        run_diff_map = make_diff_map(curr_map, prev_map)
        base_diff_map = make_diff_map(curr_map, base_map)

        col_raw, col_run, col_base = st.columns(3)

        with col_raw:
            fig_raw = render_solar_map(
                curr_map,
                f"Raw Image\n{entries[curr_idx][2]}",
                cmap_name=INSTRUMENTS[inst_key]["cmap"],
            )
            st.pyplot(fig_raw, use_container_width=True)
            plt.close(fig_raw)

        with col_run:
            fig_run = render_solar_map(
                run_diff_map,
                f"Running-Difference\n{entries[curr_idx][1].strftime('%H:%M:%S')} − {entries[curr_idx - 1][1].strftime('%H:%M:%S')}",
                cmap_name="gray",
                vmin=-clip_val,
                vmax=clip_val,
            )
            st.pyplot(fig_run, use_container_width=True)
            plt.close(fig_run)

        with col_base:
            fig_base = render_solar_map(
                base_diff_map,
                f"Base-Difference\n{entries[curr_idx][1].strftime('%H:%M:%S')} − {entries[base_idx][1].strftime('%H:%M:%S')} (Base)",
                cmap_name="gray",
                vmin=-clip_val,
                vmax=clip_val,
            )
            st.pyplot(fig_base, use_container_width=True)
            plt.close(fig_base)

# VIEW 3: Eruption-to-Detection Delay Calculator
else:
    aia_entries = list_instrument_frames("aia_304")
    c2_entries = list_instrument_frames("lasco_c2")

    if not aia_entries or not c2_entries:
        st.warning("Need both `aia_304` and `lasco_c2` frames.")
    else:
        col_a, col_b = st.columns(2)
        with col_a:
            aia_idx = st.selectbox(
                "1. AIA 304 Eruption Onset Frame",
                options=range(len(aia_entries)),
                index=find_closest_idx(aia_entries, datetime(2024, 5, 10, 6, 30)),
                format_func=lambda i: aia_entries[i][2],
            )
            aia_map = load_sunpy_map(aia_entries[aia_idx][0])
            fig_a = render_solar_map(aia_map, f"AIA 304 Onset\n{aia_entries[aia_idx][2]}", cmap_name="sdoaia304")
            st.pyplot(fig_a, use_container_width=True)
            plt.close(fig_a)

        with col_b:
            c2_idx = st.selectbox(
                "2. LASCO C2 First CME Appearance Frame",
                options=range(len(c2_entries)),
                index=find_closest_idx(c2_entries, datetime(2024, 5, 10, 7, 12)),
                format_func=lambda i: c2_entries[i][2],
            )
            c2_map = load_sunpy_map(c2_entries[c2_idx][0])
            fig_b = render_solar_map(c2_map, f"LASCO C2 Detection\n{c2_entries[c2_idx][2]}", cmap_name="soholasco2")
            st.pyplot(fig_b, use_container_width=True)
            plt.close(fig_b)

        cme_speed_kms = st.number_input("Catalogue CME Speed (km/s)", min_value=100, max_value=4000, value=1200, step=50)
        observed_delay_min = (c2_entries[c2_idx][1] - aia_entries[aia_idx][1]).total_seconds() / 60.0

        # Distance from solar surface (1.0 R_sun) to LASCO C2 inner occulter edge (~2.2 R_sun)
        R_SUN_KM = 695_700
        travel_dist_km = 1.2 * R_SUN_KM
        expected_ballistic_min = (travel_dist_km / cme_speed_kms) / 60.0

        m1, m2, m3 = st.columns(3)
        m1.metric("Observed Delay", f"{observed_delay_min:.1f} mins")
        m2.metric("Ballistic Travel to C2 (2.2 R☉)", f"{expected_ballistic_min:.1f} mins")
        m3.metric("Difference (Accel. + Cadence)", f"{observed_delay_min - expected_ballistic_min:+.1f} mins")