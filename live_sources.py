"""Live weather and official readings for the web app. Nothing here changes the model or its predictions.

weather   Open-Meteo forecast for one division (CC BY 4.0)
rivers    latest water levels of the Irrigation Department's gauges
warnings  latest landslide bulletin of the DMC, read by github.com/nuuuwan/lk_dmc_landslides (MIT)"""
import json, threading, time
from pathlib import Path
import numpy as np
import pandas as pd
import requests

FORECAST = "https://api.open-meteo.com/v1/forecast"
GAUGES = "https://services3.arcgis.com/J7ZFXmR8rSmQ3FGf/arcgis/rest/services/gauges_2_view/FeatureServer/0/query"
BULLETIN = "https://raw.githubusercontent.com/nuuuwan/lk_dmc_landslides/main/data/latest.json"
CODES = Path("web/dsd_codes.json")            # official division code -> Nimithi division
OLD_READING_HOURS = 24
_kept, _lock = {}, threading.Lock()


def keep(key, minutes, load):
    """The answer of load(), asked again only after some minutes. If the source fails, an answer up to 3 hours old is used."""
    with _lock:
        lock = _kept.setdefault(key, {"lock": threading.Lock()})
    with lock["lock"]:
        age = (time.time() - lock["time"]) / 60 if "time" in lock else None
        if age is not None and age < minutes:
            return lock["value"]
        try:
            lock["value"] = load(); lock["time"] = time.time()
        except (requests.RequestException, ValueError, KeyError, TypeError):
            if age is None or age > 180:
                return None
        return lock["value"]


def ask(url, **params):
    r = requests.get(url, params=params, timeout=20); r.raise_for_status(); d = r.json()
    if isinstance(d, dict) and d.get("error"):
        raise ValueError(str(d["error"]))
    return d


def weather(name, lat, lon):
    return keep(("weather", name), 10, lambda: ask(FORECAST, latitude=round(float(lat), 3), longitude=round(float(lon), 3), timezone="Asia/Colombo", forecast_days=7,
        current="temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,cloud_cover,pressure_msl,wind_speed_10m,wind_direction_10m,wind_gusts_10m,visibility,uv_index",
        hourly="temperature_2m,precipitation,precipitation_probability,weather_code",
        daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_gusts_10m_max,uv_index_max,sunrise,sunset"))


def _rivers():
    d = ask(GAUGES, where="1=1", outFields="gauge,basin,water_level,CreationDate,alertpull,minorpull,majorpull", orderByFields="CreationDate DESC", resultRecordCount=600, outSR=4326, f="json")
    out = {}
    for x in d["features"]:
        a, g = x["attributes"], x.get("geometry") or {}
        if a["gauge"] in out or a["water_level"] is None or "x" not in g:
            continue
        lv, lim = float(a["water_level"]), [a.get(k) for k in ("alertpull", "minorpull", "majorpull")]
        state = "unknown" if not all(lim) else ("major flood" if lv >= lim[2] else "minor flood" if lv >= lim[1] else "alert" if lv >= lim[0] else "normal")
        hours = (time.time() - a["CreationDate"] / 1000) / 3600
        out[a["gauge"]] = {"gauge": a["gauge"], "basin": a["basin"], "level": round(lv, 2), "alert": lim[0], "minor": lim[1], "major": lim[2], "state": state,
                           "time": int(a["CreationDate"]), "old": hours > OLD_READING_HOURS, "lat": g["y"], "lon": g["x"]}
    if not out:
        raise ValueError("no gauges")
    return list(out.values())


def rivers():
    return keep("rivers", 10, _rivers)


def nearest_gauge(lat, lon, limit=30):
    """The closest gauge within `limit` km. It may be on another river, so the page always names the gauge and the distance."""
    best = None
    for g in rivers() or []:
        km = 111 * float(np.hypot(g["lat"] - lat, (g["lon"] - lon) * 0.99))
        if km <= limit and (best is None or km < best["km"]):
            best = {**g, "km": round(km, 1)}
    return best


def warnings():
    """{"date", "days", "levels": {division: 1 to 3}} from the newest bulletin."""
    def load():
        b, codes = ask(BULLETIN), json.loads(CODES.read_text(encoding="utf8")); out = {}
        for level, areas in b["level_to_district_to_dsds"].items():
            for place in (c for v in areas.values() for c in v):
                if place in codes:
                    out[codes[place]] = max(int(level), out.get(codes[place], 0))
        return {"date": b["date_id"], "levels": out}
    w = keep("warnings", 30, load)
    if w is None:
        return None
    today = pd.Timestamp.now(tz="Asia/Colombo").tz_localize(None).normalize()
    return {**w, "days": int((today - pd.Timestamp(w["date"])).days)}
