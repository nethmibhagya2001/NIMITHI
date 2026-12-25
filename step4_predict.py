"""STEP 4 - today's risk for every location, from the live weather forecast.
Writes risk_today.csv and risk_today.geojson (for the dashboard map)."""
import argparse, json, time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import config as C
from features import load_locations, load_events, add_features, past_event_rate
from step1_download_weather import get, daily_frame, FLOOD
from step3_train import logit

FORECAST = "https://api.open-meteo.com/v1/forecast"


def live_weather(loc):
    parts = []
    for L in loc.itertuples():
        base = {"latitude": L.latitude, "longitude": L.longitude, "past_days": 40}
        w = daily_frame(get(FORECAST, {**base, "forecast_days": 5, "daily": ",".join(C.WEATHER_VARS), "timezone": C.TIMEZONE}))
        q = daily_frame(get(FLOOD, {**base, "forecast_days": 5, "daily": "river_discharge"}))
        w = w.merge(q, on="date", how="left"); w["location_id"] = L.location_id
        parts.append(w); time.sleep(0.3)
    return pd.concat(parts, ignore_index=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workbook", default=C.WORKBOOK); p.add_argument("--models", default=C.MODEL_DIR)
    p.add_argument("--out", default="."); p.add_argument("--weather", help="use a saved weather CSV instead of the live forecast")
    p.add_argument("--date", help="day to predict from, YYYY-MM-DD (default: today)")
    a = p.parse_args()
    loc = load_locations(a.workbook); events = load_events(a.workbook, loc)
    today = pd.Timestamp(a.date) if a.date else pd.Timestamp.now(tz=C.TIMEZONE).tz_localize(None).normalize()
    w = pd.read_csv(a.weather, parse_dates=["date"]) if a.weather else live_weather(loc)
    w = w[w.date.between(today - pd.Timedelta(days=40), today + pd.Timedelta(days=C.LEAD_DAYS))]
    df = add_features(w, loc); df = df[df.date == today].reset_index(drop=True)
    known = events[events.start_date <= today]
    prone = set(loc.loc[loc["landslide_prone"] == 1, "location_id"])
    rows, used = [], 0
    for h in C.HAZARDS:
        f = Path(a.models) / f"{h}.joblib"
        if not f.exists():
            print(f"No {h} model yet, skipped."); continue
        used += 1
        b = joblib.load(f)
        d = df.copy(); d["past_event_rate"] = past_event_rate(d, known, h, C.START_DATE)
        if h == "landslide":
            d = d[d.location_id.isin(prone)]
        if d.empty:
            continue
        pr = b["calibrator"].predict_proba(logit(b["model"].predict_proba(d[b["features"]])[:, 1]))[:, 1]
        L = b["levels"]
        # Missing rain data must never look like "safe"
        missing = d[["rain_30d", "fc_rain_next_3d"]].isna().any(axis=1).values
        lev = np.select([missing, pr >= L["red"], pr >= L["amber"], pr >= L["yellow"]], ["no data", "red", "amber", "yellow"], "green")
        rows.append(pd.DataFrame({"date": today.date(), "location_id": d.location_id.values, "hazard": h,
                                  "probability": np.where(missing, np.nan, pr.round(4)), "level": lev,
                                  "rain_last_24h_mm": d.rain_1d.round(1).values,
                                  "forecast_rain_3d_mm": d.fc_rain_next_3d.round(1).values}))
    if not used or not rows:
        raise SystemExit("No predictions made. Train a model first (step 3) and check the date has weather data.")
    out = pd.concat(rows).sort_values("probability", ascending=False)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    out.to_csv(Path(a.out) / "risk_today.csv", index=False)
    xy = loc.set_index("location_id")[["latitude", "longitude"]]
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(xy.longitude[r["location_id"]]), float(xy.latitude[r["location_id"]])]},
              "properties": r} for r in json.loads(out.assign(date=str(today.date())).to_json(orient="records"))]
    Path(a.out, "risk_today.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    print(out.head(12).to_string(index=False))


if __name__ == "__main__":
    main()
