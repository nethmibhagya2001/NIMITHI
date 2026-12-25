"""Today's flood and landslide risk for 330 divisions, from the live Open-Meteo forecast.
Writes risk_divisions_today.csv and .geojson. Run train_divisions.py once first."""
import argparse, json, time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import divisions_common as D
from step1_download_weather import get, daily_frame
from step3_train import logit

URL = "https://api.open-meteo.com/v1/forecast"


def live(pts):
    parts = []
    for r in pts.itertuples():
        d = daily_frame(get(URL, {"latitude": r.latitude, "longitude": r.longitude, "past_days": 40, "forecast_days": 5,
                                  "daily": ",".join(D.VARS), "timezone": "Asia/Colombo"}))
        d["point_id"] = r.point_id; parts.append(d); time.sleep(0.3)
    return pd.concat(parts, ignore_index=True)


def main():
    p = argparse.ArgumentParser(); p.add_argument("--date", help="a past day, using the saved weather (YYYY-MM-DD)"); a = p.parse_args()
    div, ev, pts = D.load()
    today = pd.Timestamp(a.date) if a.date else pd.Timestamp.now(tz="Asia/Colombo").tz_localize(None).normalize()
    daily = pd.read_csv(D.DATA / "weather_points_daily.csv", parse_dates=["date"]) if a.date else live(pts)
    dates = pd.date_range(today - pd.Timedelta(days=35), today + pd.Timedelta(days=D.LEAD)); k = 35
    w = D.to_divisions(D.cube(daily, pts, dates), pts, div, dates); out = []
    for h in D.HAZARDS:
        b = joblib.load(Path("models_divisions") / f"{h}_with_forecast.joblib")
        f = D.features(w, div, dates, D.past_rates(ev, div, dates, h))
        pr = b["calibrator"].predict_proba(logit(b["model"].predict_proba(np.column_stack([f[n][k] for n in b["features"]]))[:, 1]))[:, 1]
        L = b["levels"]; missing = np.isnan(f["rain_30d"][k]) | np.isnan(f["fc_rain_next_3d"][k])
        lev = np.select([missing, pr >= L["red"], pr >= L["amber"], pr >= L["yellow"]], ["no data", "red", "amber", "yellow"], "green")
        o = div.assign(date=str(today.date()), hazard=h, probability=np.where(missing, np.nan, pr.round(4)), level=lev,
                       rain_last_3d_mm=f["rain_3d"][k].astype(float).round(1), forecast_rain_3d_mm=f["fc_rain_next_3d"][k].astype(float).round(1))
        out.append(o[o["district"].isin(D.LANDSLIDE_DISTRICTS)] if h == "landslide" else o)
    out = pd.concat(out).sort_values("probability", ascending=False)
    out.to_csv("risk_divisions_today.csv", index=False)
    Path("risk_divisions_today.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}, "properties": r}
        for r in json.loads(out.to_json(orient="records"))]}))
    print(out[["division_id", "hazard", "probability", "level", "rain_last_3d_mm", "forecast_rain_3d_mm"]].head(15).to_string(index=False))
    print(out.groupby(["hazard", "level"]).size().to_string())


if __name__ == "__main__":
    main()
