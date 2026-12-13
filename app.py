import sqlite3
import pandas as pd
import streamlit as st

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

if halo_choice == "Full Halo (360°)":
    filtered_df = filtered_df[filtered_df['full_width'] == 360]
elif halo_choice == "Partial Halo (120°-359°)":
    filtered_df = filtered_df[(filtered_df['full_width'] >= 120) & (filtered_df['full_width'] < 360)]
elif halo_choice == "Normal (<120°)":
    filtered_df = filtered_df[filtered_df['full_width'] < 120]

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