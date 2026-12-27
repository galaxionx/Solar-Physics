import os
from PIL import Image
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