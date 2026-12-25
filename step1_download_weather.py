"""STEP 1 - download daily weather, river flow and terrain for every location.
Source: Open-Meteo (ERA5 reanalysis, GloFAS river flow, 90 m elevation model). No API key.
Safe to stop and re-run: finished pieces are kept in data/raw and skipped."""
import argparse, time
from pathlib import Path
import numpy as np
import pandas as pd
import requests
from openpyxl import load_workbook
import config as C
from features import load_locations

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FLOOD = "https://flood-api.open-meteo.com/v1/flood"
ELEVATION = "https://api.open-meteo.com/v1/elevation"


class RateLimit(Exception):
    pass


def get(url, params):
    """Ask once; wait out an hourly limit; stop cleanly at the daily one."""
    while True:
        try:
            return _get(url, params)
        except RateLimit as e:
            if e.args[0] == "daily":
                raise SystemExit(f"Free daily limit reached: {e.args[1]}\n"
                                 "Run this step again tomorrow; it continues where it stopped.")
            print("   hourly free limit reached, waiting 20 minutes"); time.sleep(1200)


def _get(url, params):
    for attempt in range(5):
        try:
            r = requests.get(url, params=params, timeout=90)
        except requests.RequestException as e:
            print(f"   connection problem ({type(e).__name__}), retrying"); time.sleep(10); continue
        if r.status_code == 200:
            return r.json()
        reason = r.text[:200]
        if r.status_code == 429:
            if "hourly" in reason.lower():
                raise RateLimit("hourly", reason)
            if "daily" in reason.lower():
                raise RateLimit("daily", reason)
            time.sleep(65); continue
        if r.status_code >= 500:
            time.sleep(10); continue
        raise SystemExit(f"Request refused ({r.status_code}): {reason}")
    raise SystemExit("Could not reach the server after 5 tries. Run this step again later.")


def daily_frame(js):
    d = pd.DataFrame(js["daily"]).rename(columns={"time": "date"})
    d["date"] = pd.to_datetime(d["date"])
    return d


def terrain(lat, lon):
    """Mean height and height range over a 10 x 10 grid (about 9 km wide)."""
    o = (np.arange(10) - 4.5) * 0.009
    la, lo = np.meshgrid(lat + o, lon + o)
    js = get(ELEVATION, {"latitude": ",".join(f"{v:.4f}" for v in la.ravel()),
                         "longitude": ",".join(f"{v:.4f}" for v in lo.ravel())})
    z = np.array(js["elevation"], float)
    return round(float(np.nanmean(z)), 1), round(float(np.nanmax(z) - np.nanmin(z)), 1)


def fill_terrain(workbook, locations):
    wb = load_workbook(workbook)
    ws = wb["locations"]
    col = {c.value: c.column for c in ws[4]}
    changed = False
    for row in range(5, ws.max_row + 1):
        if not ws.cell(row, col["location_id"]).value:
            continue
        cells = [ws.cell(row, col[k]) for k in ("elevation_m", "relief_m")]
        if all(c.value is not None for c in cells):
            continue
        vals = terrain(float(ws.cell(row, col["latitude"]).value), float(ws.cell(row, col["longitude"]).value))
        for c, v in zip(cells, vals):
            if c.value is None:
                c.value = v
        changed = True
        time.sleep(1)
    if changed:
        try:
            wb.save(workbook)
        except PermissionError:
            raise SystemExit("Close the workbook in Excel, then run this step again.")
        print("Terrain columns filled in the locations sheet.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workbook", default=C.WORKBOOK); p.add_argument("--data", default=C.DATA_DIR)
    a = p.parse_args()
    raw = Path(a.data) / "raw"; raw.mkdir(parents=True, exist_ok=True)
    loc = load_locations(a.workbook)
    fill_terrain(a.workbook, loc)
    y0, y1 = int(C.START_DATE[:4]), int(C.END_DATE[:4])
    parts = []
    for i, L in loc.iterrows():
        for y in range(y0, y1 + 1):
            if any(a <= f"{y}-01-01" and b >= f"{y}-12-31" for a, b in C.RECORD_GAPS):
                continue                 # a whole year without records: no need for its weather
            s, e = max(C.START_DATE, f"{y}-01-01"), min(C.END_DATE, f"{y}-12-31")
            f = raw / f"{L.location_id.replace(' ', '_')}_{s}_{e}.csv"
            if not f.exists():
                base = {"latitude": L.latitude, "longitude": L.longitude, "start_date": s, "end_date": e}
                w = daily_frame(get(ARCHIVE, {**base, "daily": ",".join(C.WEATHER_VARS), "timezone": C.TIMEZONE}))
                q = daily_frame(get(FLOOD, {**base, "daily": "river_discharge"}))
                w = w.merge(q, on="date", how="left")
                w.insert(0, "location_id", L.location_id)
                w.to_csv(f, index=False)
                time.sleep(5)
            parts.append(pd.read_csv(f, parse_dates=["date"]))
        print(f"{i + 1}/{len(loc)} {L.location_id} done")
    out = pd.concat(parts, ignore_index=True)
    out.to_csv(Path(a.data) / "weather_daily.csv", index=False)
    print(f"Saved {len(out):,} rows to {a.data}/weather_daily.csv")


if __name__ == "__main__":
    main()
