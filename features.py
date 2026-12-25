"""Reading the workbook and turning daily weather into model features.
Training (step 2) and live prediction (step 4) both use this file, so the
features are always calculated the same way."""
import numpy as np
import pandas as pd
import config as C


def load_locations(workbook):
    loc = pd.read_excel(workbook, sheet_name="locations", header=3).dropna(subset=["location_id"])
    if loc["location_id"].duplicated().any():
        raise SystemExit("locations sheet: every location_id must be unique.")
    return loc.reset_index(drop=True)


def load_events(workbook, locations):
    ev = pd.read_excel(workbook, sheet_name="disaster_events", header=3)
    ev = ev.dropna(subset=["location_id", "hazard", "start_date"], how="all").copy()
    ev["hazard"] = ev["hazard"].astype("string").str.strip().str.lower()
    ev["location_id"] = ev["location_id"].astype("string").str.strip()
    raw = ev["start_date"]
    ev["start_date"] = pd.to_datetime(raw, errors="coerce")
    ev["end_date"] = pd.to_datetime(ev["end_date"], errors="coerce").fillna(ev["start_date"])
    bad = (ev["start_date"].isna() | (ev["end_date"] < ev["start_date"])
           | ~ev["hazard"].isin(C.HAZARDS).fillna(False)
           | ~ev["location_id"].isin(locations["location_id"]).fillna(False))
    if bad.any():
        rows = ", ".join(str(i + 5) for i in ev.index[bad][:15])
        raise SystemExit(f"disaster_events sheet: fix {int(bad.sum())} row(s) (Excel rows {rows}). "
                         "Check the date, hazard name and location_id.")
    if "quality" not in ev:
        ev["quality"] = "good"
    ev["quality"] = ev["quality"].astype("string").str.strip().str.lower().fillna("good")
    return ev.drop_duplicates(["location_id", "hazard", "start_date"]).reset_index(drop=True)


def add_features(weather, locations):
    """weather: one row per location per day. Returns the same rows plus features."""
    out = []
    for loc_id, g in weather.groupby("location_id"):
        g = g.drop_duplicates("date").set_index("date").sort_index().asfreq("D")
        g["location_id"] = loc_id
        r = g["precipitation_sum"]
        g["rain_1d"] = r
        for n in (3, 7, 14, 30):
            g[f"rain_{n}d"] = r.rolling(n, min_periods=n).sum()
        g["rain_max_7d"] = r.rolling(7, min_periods=7).max()
        # Antecedent precipitation index: a stand-in for how wet the soil is.
        # Fixed 30-day window so training and live values match.
        w = 0.9 ** np.arange(29, -1, -1)
        g["wetness_index"] = r.rolling(30, min_periods=30).apply(lambda x: float(x @ w), raw=True)
        g["rain_hours"] = g["precipitation_hours"]
        g["temp_max"], g["temp_min"] = g["temperature_2m_max"], g["temperature_2m_min"]
        g["wind_gust"] = g["wind_gusts_10m_max"]
        if "river_discharge" not in g:
            g["river_discharge"] = np.nan
        g["river_rise_3d"] = g["river_discharge"] - g["river_discharge"].shift(3)
        nxt = pd.concat([r.shift(-k) for k in range(1, 4)], axis=1)
        g["fc_rain_next_1d"] = nxt.iloc[:, 0]
        g["fc_rain_next_3d"] = nxt.sum(axis=1, min_count=3)
        g["fc_rain_max_1d"] = nxt.max(axis=1).where(nxt.notna().all(axis=1))
        ang = 2 * np.pi * (g.index.month - 1) / 12
        g["month_sin"], g["month_cos"] = np.sin(ang), np.cos(ang)
        out.append(g.reset_index())
    df = pd.concat(out, ignore_index=True)
    static = ["location_id", "elevation_m", "relief_m", "slope_deg", "clay_pct", "sand_pct"]
    s = locations[static].copy()
    s[static[1:]] = s[static[1:]].apply(pd.to_numeric, errors="coerce")
    return df.merge(s, on="location_id", how="left")


def past_event_rate(df, events, hazard, record_start):
    """Events per year at this place up to and including each day. Never looks ahead.
    After END_DATE it stays at its last value: no records is not the same as no disasters."""
    rate = pd.Series(np.nan, index=df.index)
    record_start = pd.Timestamp(record_start)
    ev = events[(events["hazard"] == hazard) & (events["quality"] != "uncertain")]
    for loc_id, idx in df.groupby("location_id").groups.items():
        starts = np.sort(ev.loc[ev["location_id"] == loc_id, "start_date"].values)
        d = df.loc[idx, "date"].clip(upper=pd.Timestamp(C.END_DATE))
        n = np.searchsorted(starts, d.values, side="right") - np.searchsorted(
            starts, np.datetime64(record_start), side="left")
        covered = (d - record_start).dt.days
        for a, b in C.RECORD_GAPS:       # do not count years without records
            a, b = pd.Timestamp(a), pd.Timestamp(b)
            covered = covered - (d.clip(lower=a, upper=b) - a).dt.days
        years = (covered + 365) / 365.25
        rate.loc[idx] = np.maximum(n, 0) / years.clip(lower=1)
    return rate
