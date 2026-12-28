"""Shared by train_divisions.py and predict_divisions.py: weather, features and labels
for 330 divisional secretariat areas."""
from pathlib import Path
import numpy as np
import pandas as pd

DATA = Path("data_divisions")
START, END = "2003-01-01", "2026-08-04"        # later DMC reports rarely name the division
# How the data is divided into 70% train, 15% tune, 15% test:
#   random_months  whole months picked at random from 2003-2026 (default)
#   random_rows    single division-days picked at random. Scores come out too high, because one
#                  flood covers many days and divisions, so the test holds near-copies of training rows
#   time           oldest years train, newest years test: closest to real forecasting
SPLIT = "random_months"
SPLIT_SEED = 42
# Share of safe days used for training. 1.0 = all of them (about 1.8 million rows for floods).
# On a PC with little memory use 0.1: each safe day then counts 10 times, and scores are almost the same.
SAFE_SHARE = 1.0
TRAIN_END, TUNE_END = "2020-12-31", "2022-12-31"      # only for "time"
SPLIT_TEXT = {"random_months": "Months were picked at random from 2003-2026: about 70% to train, 15% to tune, 15% to test.",
              "random_rows": "Single division-days were picked at random: 70% train, 15% tune, 15% test. These scores are too high, because days from the same flood appear in training and test.",
              "time": "Trained on 2003-2020, tuned on 2021-2022, tested on 2023-2026."}
LEAD = 3
HAZARDS = ["flood", "landslide"]
GAPS = [("2016-06-01", "2016-10-31"), ("2021-06-05", "2021-08-10"), ("2022-10-30", "2022-11-16"),
        ("2023-09-27", "2023-11-16"), ("2025-11-24", "2026-03-06")]   # records missing or vague
LANDSLIDE_DISTRICTS = ["Badulla", "Colombo", "Galle", "Gampaha", "Hambantota", "Kalutara", "Kandy", "Kegalle",
                       "Kurunegala", "Matale", "Matara", "Monaragala", "Nuwara Eliya", "Ratnapura"]
# Alert levels: the share of division-days allowed to reach each level. Smaller = fewer false
# alarms, but more disasters missed. 0.01 means about 3 divisions out of 330 on an average day.
ALERT_SHARE = {"yellow": 0.05, "amber": 0.01, "red": 0.002}
NO_RED = ["landslide"]      # its red alerts were right less often than amber, so red is switched off
VARS = ["precipitation_sum", "precipitation_hours", "temperature_2m_max", "temperature_2m_min", "wind_gusts_10m_max"]
FORECAST = ["fc_rain_next_1d", "fc_rain_next_3d", "fc_rain_max_1d"]
PAST = ["rain_1d", "rain_3d", "rain_7d", "rain_14d", "rain_30d", "rain_max_7d", "wetness_index", "rain_hours",
        "temp_max", "temp_min", "wind_gust", "month_sin", "month_cos", "latitude", "longitude", "area_km2",
        "past_rate_division", "past_rate_district"]


def load():
    div = pd.read_csv(DATA / "divisions.csv")
    ev = pd.read_csv(DATA / "division_events.csv", parse_dates=["start_date", "end_date"])
    pts = pd.read_csv(DATA / "weather_points.csv")
    known = set(div["division_id"]) | {f"{d} / *" for d in div["district"]}
    bad = set(ev["division_id"]) - known
    if bad:
        raise SystemExit(f"division_events.csv: unknown division_id {sorted(bad)[:5]}. Copy names from divisions.csv.")
    return div, ev, pts


def cube(daily, pts, dates):
    """days x points x variables"""
    return np.stack([daily.pivot(index="date", columns="point_id", values=v).reindex(index=dates, columns=pts["point_id"])
                     .to_numpy("float32") for v in VARS], axis=2)


def to_divisions(x, pts, div, dates):
    """Each division gets a distance-weighted average of its 4 nearest weather points in use that day."""
    out = np.full((len(dates), len(div), x.shape[2]), np.nan, "float32")
    late = np.asarray(dates >= pd.Timestamp("2014-02-01"))
    for days, use in ((~late, (pts["from_year"] <= 2003).values), (late, np.ones(len(pts), bool))):
        if not days.any():
            continue
        p = pts[use]
        d2 = ((div["latitude"].values[:, None] - p["latitude"].values) ** 2
              + ((div["longitude"].values[:, None] - p["longitude"].values) * 0.99) ** 2 + 0.02 ** 2)
        w = 1 / d2
        w[np.argsort(np.argsort(d2, 1), 1) >= 4] = 0
        w = (w / w.sum(1, keepdims=True)).astype("float32")
        out[days] = np.einsum("tpv,dp->tdv", x[days][:, use], w)
    return out


def features(w, div, dates, rates):
    r = w[:, :, 0]; df = pd.DataFrame(r); f = {"rain_1d": r}
    for n in (3, 7, 14, 30):
        f[f"rain_{n}d"] = df.rolling(n).sum().to_numpy("float32")
    f["rain_max_7d"] = df.rolling(7).max().to_numpy("float32")
    api = np.full(r.shape, np.nan, "float32")
    api[29:] = sum(0.9 ** k * r[29 - k:len(r) - k] for k in range(30))
    f["wetness_index"] = api
    f["rain_hours"], f["temp_max"], f["temp_min"], f["wind_gust"] = (w[:, :, i] for i in (1, 2, 3, 4))
    nxt = [np.vstack([r[k:], np.full((k, r.shape[1]), np.nan, "float32")]) for k in (1, 2, 3)]
    f["fc_rain_next_1d"] = nxt[0]; f["fc_rain_next_3d"] = sum(nxt)
    f["fc_rain_max_1d"] = np.maximum(np.maximum(nxt[0], nxt[1]), nxt[2])
    ang = 2 * np.pi * (dates.month.values - 1) / 12
    for name, v in (("month_sin", np.sin(ang)), ("month_cos", np.cos(ang))):
        f[name] = np.repeat(v.astype("float32")[:, None], len(div), 1)
    for c in ("latitude", "longitude", "area_km2"):
        f[c] = np.repeat(div[c].values.astype("float32")[None], len(dates), 0)
    f.update(rates)
    return f


def past_rates(ev, div, dates, hazard):
    """Disasters per recorded year in this division, and the average over its district. Never looks ahead."""
    e = ev[(ev["hazard"] == hazard) & (ev["quality"] == "good") & (ev["start_date"] >= START)]
    d = dates.where(dates <= pd.Timestamp(END), pd.Timestamp(END)).values
    count = np.zeros((len(dates), len(div)), "float32")
    groups = {k: np.sort(v.values) for k, v in e.groupby("division_id")["start_date"]}
    for j, name in enumerate(div["division_id"]):
        if name in groups:
            count[:, j] = np.searchsorted(groups[name], d, side="right")
    covered = (pd.DatetimeIndex(d) - pd.Timestamp(START)).days.values.astype(float)
    for a, b in GAPS:
        covered -= (np.clip(d, np.datetime64(a), np.datetime64(b)) - np.datetime64(a)) / np.timedelta64(1, "D")
    own = count / np.maximum((covered + 365) / 365.25, 1)[:, None].astype("float32")
    district = np.zeros_like(own)
    for name in div["district"].unique():
        m = (div["district"] == name).values
        district[:, m] = own[:, m].mean(1, keepdims=True)
    return {"past_rate_division": own, "past_rate_district": district}


def labels(ev, div, dates, hazard):
    """1 = starts here within 3 days, 0 = does not, blank = unknown or already happening."""
    y = np.zeros((len(dates), len(div)), "float32")
    pos = {d: i for i, d in enumerate(div["division_id"])}
    day = lambda t: (pd.Timestamp(t) - dates[0]).days
    e = ev[ev["hazard"] == hazard]; good = e[e["quality"] == "good"]
    for r in good.itertuples():
        y[max(day(r.start_date), 0):max(day(r.end_date) + 1, 0), pos[r.division_id]] = np.nan
    for r in good.itertuples():
        s = y[max(day(r.start_date) - LEAD, 0):max(day(r.start_date), 0), pos[r.division_id]]
        s[~np.isnan(s)] = 1
    for r in e[e["quality"] != "good"].itertuples():      # uncertain, or only the district is known
        cols = ([pos[r.division_id]] if r.division_id in pos
                else np.where(div["district"] == r.division_id.split(" / ")[0])[0])
        for j in cols:
            s = y[max(day(r.start_date) - LEAD, 0):max(day(r.end_date) + 1, 0), j]
            s[s == 0] = np.nan
    for a, b in GAPS:
        s = y[max(day(a) - LEAD, 0):day(b) + 1]
        s[s == 0] = np.nan
    y[-LEAD:] = np.nan
    y[np.asarray(dates < pd.Timestamp(START))] = np.nan
    if hazard == "landslide":
        y[:, ~div["district"].isin(LANDSLIDE_DISTRICTS).values] = np.nan
    return y
