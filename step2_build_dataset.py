"""STEP 2 - join weather + terrain + disaster records into one training table.
Label = 1 when a disaster STARTS there within the next LEAD_DAYS days."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import config as C
from features import load_locations, load_events, add_features, past_event_rate


def make_label(df, events, hazard):
    y = pd.Series(0.0, index=df.index)
    ev = events[events["hazard"] == hazard]
    for loc_id, idx in df.groupby("location_id").groups.items():
        e = ev[ev["location_id"] == loc_id]
        d = df.loc[idx, "date"]
        sure = e["quality"] != "uncertain"
        during, before = pd.Series(False, index=idx), pd.Series(False, index=idx)
        for s, f in zip(e.loc[~sure, "start_date"], e.loc[~sure, "end_date"]):   # leave these days out
            y.loc[idx[(d >= s - pd.Timedelta(days=C.LEAD_DAYS)) & (d <= f)]] = np.nan
        for s, f in zip(e.loc[sure, "start_date"], e.loc[sure, "end_date"]):
            during |= (d >= s) & (d <= f)
            before |= (d >= s - pd.Timedelta(days=C.LEAD_DAYS)) & (d < s)
        y.loc[idx[during]] = np.nan      # already happening: not a forecast, so leave out
        y.loc[idx[before]] = 1.0
    lead = pd.Timedelta(days=C.LEAD_DAYS)
    for a, b in C.RECORD_GAPS:           # no record here does not mean safe
        y[df["date"].between(pd.Timestamp(a) - lead, pd.Timestamp(b)) & (y == 0)] = np.nan
    y[df["date"] > df["date"].max() - pd.Timedelta(days=C.LEAD_DAYS)] = np.nan
    return y


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workbook", default=C.WORKBOOK); p.add_argument("--data", default=C.DATA_DIR)
    p.add_argument("--excel", action="store_true", help="also write training_data.xlsx (slow)")
    a = p.parse_args()
    loc = load_locations(a.workbook); events = load_events(a.workbook, loc)
    weather = pd.read_csv(Path(a.data) / "weather_daily.csv", parse_dates=["date"])
    df = add_features(weather, loc)
    prone = set(loc.loc[loc["landslide_prone"] == 1, "location_id"])
    for h in C.HAZARDS:
        df[f"past_event_rate_{h}"] = past_event_rate(df, events, h, C.START_DATE)
        df[f"{h}_next_{C.LEAD_DAYS}d"] = make_label(df, events, h)
    df.loc[~df["location_id"].isin(prone), f"landslide_next_{C.LEAD_DAYS}d"] = np.nan
    df = df[df["date"] >= C.START_DATE].dropna(subset=["rain_30d"])
    feats = [f for f in C.PAST_FEATURES if f != "past_event_rate"] + C.FORECAST_FEATURES
    rates = [f"past_event_rate_{h}" for h in C.HAZARDS]
    labels = [f"{h}_next_{C.LEAD_DAYS}d" for h in C.HAZARDS]
    df = df[["date", "location_id"] + feats + rates + labels].sort_values(["date", "location_id"])
    df = df.dropna(subset=labels, how="all")               # days nobody can learn from
    empty = [c for c in feats if df[c].isna().all()]
    if empty:
        print("Left out, because they are empty:", ", ".join(empty))
    df = df.drop(columns=empty)
    df[labels] = df[labels].astype("Int64")
    num = df.select_dtypes("float").columns
    df[num] = df[num].round(3)
    df.to_csv(Path(a.data) / "training_data.csv", index=False)
    if a.excel:
        if len(df) > 1_000_000:
            raise SystemExit("Too many rows for Excel. Use training_data.csv.")
        df.to_excel(Path(a.data) / "training_data.xlsx", index=False)
    print(f"Saved {len(df):,} rows to {a.data}/training_data.csv")
    for h, l in zip(C.HAZARDS, labels):
        n = int(((events.hazard == h) & (events.quality != "uncertain") & events.start_date.between(C.START_DATE, C.END_DATE)).sum())
        print(f"  {h}: {n} events in period, {int(df[l].sum()):,} positive rows of {int(df[l].notna().sum()):,}")


if __name__ == "__main__":
    main()
