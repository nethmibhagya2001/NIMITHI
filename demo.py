"""Try the whole pipeline without internet, using INVENTED weather and disasters.
The scores it prints say nothing about Sri Lanka; it only proves the code runs.
Everything goes in demo/, so your real data is not touched."""
import subprocess, sys
from pathlib import Path
import numpy as np
import pandas as pd
from openpyxl import load_workbook
import config as C
from features import load_locations

rng = np.random.default_rng(7)
D = Path("demo"); D.mkdir(exist_ok=True)
loc = load_locations(C.WORKBOOK)
dates = pd.date_range(C.START_DATE, C.END_DATE)
wx, ev = [], []
for i, L in loc.iterrows():
    wet = 0.35 + 0.25 * np.sin(2 * np.pi * (dates.dayofyear - 200) / 365.25)
    storm = np.convolve(rng.random(len(dates)) < 0.012, np.ones(3))[:len(dates)] > 0
    rain = np.where(rng.random(len(dates)) < wet, rng.gamma(0.8, 11, len(dates)), 0) + storm * rng.gamma(2, 28, len(dates))
    s = pd.Series(rain); soak = s.rolling(14, min_periods=1).sum()
    q = 20 + s.ewm(span=5).mean() * 4
    wx.append(pd.DataFrame({"location_id": L.location_id, "date": dates, "precipitation_sum": rain.round(1),
        "precipitation_hours": np.minimum(24, rain / 4).round(), "temperature_2m_max": rng.normal(30, 1.5, len(dates)).round(1),
        "temperature_2m_min": rng.normal(23, 1.2, len(dates)).round(1), "wind_gusts_10m_max": rng.normal(35, 8, len(dates)).round(1),
        "river_discharge": q.round(1).values}))
    for h, z in (("flood", -10.5 + 0.045 * s.rolling(3, min_periods=1).sum() + 0.008 * soak),
                 ("landslide", -11.5 + 0.05 * s + 0.018 * soak)):
        if h == "landslide" and L.landslide_prone != 1: continue
        last = None
        for d in dates[rng.random(len(dates)) < 1 / (1 + np.exp(-z.values))]:
            if last is None or (d - last).days > 7:
                ev.append((L.location_id, h, d.to_pydatetime(), d.to_pydatetime())); last = d
pd.concat(wx).to_csv(D / "weather_daily.csv", index=False)
wb = load_workbook(C.WORKBOOK); ws = wb["disaster_events"]
for r in range(5, ws.max_row + 1):
    for c in range(1, 11): ws.cell(r, c).value = None
for r, e in enumerate(ev, 5):
    for c, v in enumerate(e, 2): ws.cell(r, c).value = v
wb.save(D / "demo.xlsx")
run = lambda *x: subprocess.run([sys.executable, *x], check=True)
run("step2_build_dataset.py", "--workbook", "demo/demo.xlsx", "--data", "demo")
run("step3_train.py", "--workbook", "demo/demo.xlsx", "--data", "demo", "--models", "demo/models")
run("step4_predict.py", "--workbook", "demo/demo.xlsx", "--models", "demo/models", "--out", "demo", "--weather", "demo/weather_daily.csv", "--date", str((pd.Timestamp(C.END_DATE) - pd.Timedelta(days=40)).date()))
print("\nDemo finished. These numbers come from invented data.")
