import pandas as pd

def fetch_cdaw_month(year:int, month:int) -> pd.DataFrame:
    url = f"https://cdaw.gsfc.nasa.gov/CME_list/UNIVERSAL_ver2/text_ver/univ{year}_{month:02d}.txt"
    cols = ["Date", "Time", "Central_PA", "Width", "Linear_Speed"]

    cdaw_df = pd.read_csv(url, sep=r"\s+", skiprows=4, usecols=[0, 1, 2, 3, 4], names=cols)
    cdaw_df["cdaw_time"] = pd.to_datetime(
        cdaw_df["Date"] + " " + cdaw_df["Time"],
        format="%Y/%m/%d %H:%M:%S",
        utc=True,
        errors="coerce",
    )

    cdaw_df["Linear_Speed"] = pd.to_numeric(cdaw_df["Linear_Speed"], errors="coerce")
    return cdaw_df.dropna(subset=["cdaw_time"])

def match_cdaw_event(donki_time: pd.Timestamp, cdaw_df: pd.DataFrame, tolerance_hours: int = 2):
    time_diff = (cdaw_df["cdaw_time"] - donki_time).abs()
    within_window = time_diff <= pd.Timedelta(hours=tolerance_hours)

    if not within_window.any():
        return None

    closest_idx = time_diff[within_window].idxmin()
    best_match = cdaw_df.loc[closest_idx].copy()
    best_match["time_diff_mins"] = round(time_diff.loc[closest_idx].total_seconds() / 60, 1)
    return best_match