"""Nimithi web app: the risk map, a replay of past days, and the model's test results.

    python -m pip install flask        (once)
    python web_app.py                  then open http://127.0.0.1:5000

Uses the models saved by train_divisions.py. Train again and the app picks up the new models by itself."""
import json, os, threading, time, webbrowser
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import requests
from flask import Flask, jsonify, request
import divisions_common as D
import live_sources as live
from step3_train import logit
from train_divisions import make_split

WEB, MODELS = Path("web"), Path("models_divisions")
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CACHE = WEB / "live_weather.csv"          # last forecast, so the app still works if the internet drops
CACHE_HOURS = 3
BEFORE = 35                               # days of weather needed before the chosen day
app = Flask(__name__, static_folder=str(WEB.resolve()), static_url_path="/web")
lock = threading.Lock()
_models = {}


class Problem(Exception):
    """Something the user can fix. The message is shown on the page."""


print("Loading data ...")
div, events, points = D.load()
saved = pd.read_csv(D.DATA / "weather_points_daily.csv", parse_dates=["date"])
_days = pd.date_range("2002-11-15", D.END)
answers = {h: D.labels(events, div, _days, h) for h in D.HAZARDS}          # 1 starts within 3 days, 0 not, blank unknown
part_of = dict(zip(_days, make_split(_days, answers)[:, 0])) if D.SPLIT != "random_rows" else {}
usual = {h: float(np.nanmean(answers[h])) for h in D.HAZARDS}              # chance on an average day
FIRST, LAST = pd.Timestamp(D.START), saved["date"].max() - pd.Timedelta(days=D.LEAD)


def load_model(hazard):
    """The saved model. Loaded again when the file changes, for example after new training."""
    f = MODELS / f"{hazard}_with_forecast.joblib"
    if not f.exists():
        raise Problem("No trained model found. Run: python train_divisions.py")
    t = f.stat().st_mtime
    if _models.get(hazard, (0,))[0] != t:
        _models[hazard] = (t, joblib.load(f))
    return _models[hazard][1]


def download_forecast():
    """40 past days and 5 coming days for all weather points, in one request."""
    r = requests.get(FORECAST_URL, timeout=60, params={
        "latitude": ",".join(map(str, points["latitude"])), "longitude": ",".join(map(str, points["longitude"])),
        "daily": ",".join(D.VARS), "past_days": 40, "forecast_days": 5, "timezone": "Asia/Colombo"})
    r.raise_for_status()
    places = r.json()
    if len(places) != len(points):
        raise ValueError("unexpected answer from Open-Meteo")
    out = pd.concat([pd.DataFrame(p["daily"]).rename(columns={"time": "date"}).assign(point_id=i)
                     for i, p in zip(points["point_id"], places)], ignore_index=True)
    out.to_csv(CACHE, index=False)


def live_weather():
    """Returns the weather and a note when it is not fresh."""
    note = ""
    with lock:
        age = (time.time() - CACHE.stat().st_mtime) / 3600 if CACHE.exists() else None
        if age is None or age > CACHE_HOURS:
            try:
                download_forecast(); age = 0
            except (requests.RequestException, ValueError, KeyError):
                if age is None or age > 24:
                    raise Problem("The live forecast could not be downloaded. Check the internet connection and try again. Past days still work.")
                note = f"No connection. Using the forecast downloaded {age:.0f} hours ago."
        return pd.read_csv(CACHE, parse_dates=["date"]), note


def predict(weather, day):
    """The same steps as predict_divisions.py: weather -> 21 inputs -> chance -> level."""
    dates = pd.date_range(day - pd.Timedelta(days=BEFORE), day + pd.Timedelta(days=D.LEAD)); k = BEFORE
    w = D.to_divisions(D.cube(weather, points, dates), points, div, dates); out = {}
    for h in D.HAZARDS:
        b = load_model(h); f = D.features(w, div, dates, D.past_rates(events, div, dates, h))
        raw = b["model"].predict_proba(np.column_stack([f[n][k] for n in b["features"]]))[:, 1]
        p = b["calibrator"].predict_proba(logit(raw))[:, 1]; L = b["levels"]
        missing = np.isnan(f["rain_30d"][k]) | np.isnan(f["fc_rain_next_3d"][k])
        if h == "landslide":
            covered = div["district"].isin(D.LANDSLIDE_DISTRICTS).values
        else:
            covered = np.ones(len(div), bool)
        level = np.select([~covered, missing, p >= L["red"], p >= L["amber"], p >= L["yellow"]],
                          ["not covered", "no data", "red", "amber", "yellow"], "none")
        out[h] = {"chance": np.where(missing | ~covered, np.nan, p), "level": level}
    return out, w[k - 29:, :, 0]          # and rain: 30 days up to the chosen day, then the next 3


def clean(v, digits=4):
    return None if v is None or np.isnan(v) else round(float(v), digits)


@app.get("/")
def home():
    """The React page, built from frontend/. Without a build, the older plain page."""
    return app.send_static_file("ui/index.html" if (WEB / "ui/index.html").exists() else "index.html")


@app.get("/api/info")
def info():
    return jsonify(first=str(FIRST.date()), last=str(LAST.date()), usual=usual, records_until=D.END)


@app.get("/api/risk")
def risk():
    text = request.args.get("date", ""); note, part = "", None
    if text:
        day = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
        if pd.isna(day) or not FIRST <= day <= LAST:
            raise Problem(f"Choose a day from {FIRST:%d %B %Y} to {LAST:%d %B %Y}.")
        weather = saved[saved["date"].between(day - pd.Timedelta(days=BEFORE), day + pd.Timedelta(days=D.LEAD))]
        part = part_of.get(day) or None
    else:
        day = pd.Timestamp.now(tz="Asia/Colombo").tz_localize(None).normalize()
        weather, note = live_weather()
    result, rain = predict(weather, day)
    i = _days.get_indexer([day])[0] if text else -1
    past = events[(events["quality"] == "good") & (events["start_date"] <= day)]
    count = {h: past[past["hazard"] == h].groupby("division_id").size() for h in D.HAZARDS}
    rows = []
    for j, name in enumerate(div["division_id"]):
        row = {"id": name, "name": div["division"][j], "district": div["district"][j],
               "lat": float(div["latitude"][j]), "lon": float(div["longitude"][j]), "rain": [clean(v, 1) for v in rain[:, j]]}
        for h in D.HAZARDS:
            row[h] = {"chance": clean(result[h]["chance"][j]), "level": str(result[h]["level"][j]),
                      "happened": clean(answers[h][i, j], 0) if i >= 0 else None, "past": int(count[h].get(name, 0))}
        rows.append(row)
    return jsonify(date=str(day.date()), live=not text, part=part, note=note, divisions=rows)


@app.get("/api/weather")
def weather_now():
    """Live weather, the nearest river gauge and the official landslide warning for one division."""
    j = np.where(div["division_id"].values == request.args.get("division", ""))[0]
    if not len(j):
        raise Problem("This division was not found.")
    r = div.iloc[int(j[0])]; w = live.weather(r["division_id"], r["latitude"], r["longitude"]); b = live.warnings()
    return jsonify(weather=w, gauge=live.nearest_gauge(float(r["latitude"]), float(r["longitude"])), rivers_ok=live.rivers() is not None,
                   warning=b and {"date": b["date"], "days": b["days"], "level": b["levels"].get(r["division_id"], 0)})


@app.get("/api/official")
def official():
    """All river gauges and the newest landslide bulletin, for the map."""
    return jsonify(rivers=live.rivers(), warnings=live.warnings())


@app.get("/api/results")
def results():
    f = MODELS / "report.json"
    if not f.exists():
        raise Problem("No test results found. Run: python train_divisions.py")
    r = json.loads(f.read_text()); out = {h: {"rows": r[h]["positive_rows"], **r[h]["with_forecast"]} for h in D.HAZARDS}
    years = Path("version2/results/year_test.json")           # written by version2/year_test.py
    if years.exists():
        y = json.loads(years.read_text())
        out["years"] = {h: {t: {"model": y[h][f"{t}_with_forecast"]["model"]["top5"], "rule": y[h][f"{t}_with_forecast"]["rule"]["top5"]} for t in ("later", "blocks")} for h in D.HAZARDS}
    return jsonify(out)


@app.errorhandler(Problem)
def problem(e):
    return jsonify(error=str(e)), 400


if __name__ == "__main__":
    print("Nimithi is ready: http://127.0.0.1:5000   (press Ctrl+C here to stop)")
    if not os.environ.get("NIMITHI_NO_BROWSER"):
        threading.Timer(1, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000, threaded=True)
