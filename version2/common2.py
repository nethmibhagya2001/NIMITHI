"""Shared by the version 2 tests. Reads the version 1 code and data, and never changes them."""
import os, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); os.chdir(HERE.parent)
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
import divisions_common as D
from step3_train import logit
from train_divisions import params, alert_levels, disaster_weight

OUT = HERE / "results"; OUT.mkdir(exist_ok=True)
DATES = pd.date_range("2002-11-15", D.END)
GAP = 33      # days left out where two parts meet: 30 days of past rain + 3 days ahead, so no storm is in two parts

# The strict test: learn from the past, test on later years
LATER = {"train": (2003, 2020), "tune": (2021, 2022), "test": (2023, 2026)}
# The wider test: every block of years takes one turn as the test, and the model never sees that block
BLOCKS = [(2003, 2006), (2007, 2010), (2011, 2014), (2015, 2018), (2019, 2022), (2023, 2026)]


def load(change=None):
    """Weather, inputs and answers. `change` may edit the disaster records first (used by date_check.py)."""
    div, ev, pts = D.load()
    if change:
        ev = change(ev.copy())
    daily = pd.read_csv(D.DATA / "weather_points_daily.csv", parse_dates=["date"])
    w = D.to_divisions(D.cube(daily, pts, DATES), pts, div, DATES)
    y = {h: D.labels(ev, div, DATES, h) for h in D.HAZARDS}
    rates = {h: D.past_rates(ev, div, DATES, h) for h in D.HAZARDS}
    return div, ev, y, rates, D.features(w, div, DATES, {})


def by_years(parts):
    """The part (train / tune / test) of each day. Days near a border get none."""
    year = DATES.year.values; day = np.full(len(DATES), "", dtype=object)
    for name, spans in parts.items():
        for a, b in (spans if isinstance(spans, list) else [spans]):
            day[(year >= a) & (year <= b)] = name
    out = day.copy()
    for c in np.where(day[1:] != day[:-1])[0] + 1:
        if day[c] and day[c - 1]:
            out[max(c - GAP, 0):c] = ""
    return out


def block_parts(k):
    """Block k tests, the next block tunes, the other four train."""
    t = (k + 1) % len(BLOCKS)
    return {"train": [b for i, b in enumerate(BLOCKS) if i not in (k, t)], "tune": BLOCKS[t], "test": BLOCKS[k]}


def fit_predict(f, y, day, names, model=None):
    """Trains on the train days, calibrates and sets alert limits on the tune days, predicts the test days."""
    rows = {s: (day == s)[:, None] & ~np.isnan(y) for s in ("train", "tune", "test")}
    X = lambda s: np.column_stack([f[n][rows[s]] for n in names]); yy = {s: y[m] for s, m in rows.items()}
    m = model or HistGradientBoostingClassifier(**params(names))
    m.fit(X("train"), yy["train"], sample_weight=disaster_weight(np.ones(len(yy["train"])), yy["train"]))
    raw = {s: m.predict_proba(X(s))[:, 1] for s in rows}
    cal = LogisticRegression().fit(logit(raw["tune"]), yy["tune"])
    p = {s: cal.predict_proba(logit(v))[:, 1] for s, v in raw.items()}
    i, j = np.where(rows["test"])
    return {"y": yy["test"], "p": p["test"], "day": i, "div": j, "levels": alert_levels(p["tune"]),
            "auc_train": roc_auc_score(yy["train"], raw["train"]), "auc_test": roc_auc_score(yy["test"], raw["test"])}


def top_share(y, p, share=0.05):
    """Share of disaster days inside the riskiest 5% of cases."""
    top = np.argsort(-p, kind="stable")[:int(share * len(p))]
    return float(y[top].sum() / y.sum())


def scores(y, p):
    brier = float(np.mean((p - y) ** 2)); base = float(y.mean())
    return {"pr_auc": float(average_precision_score(y, p)), "by_chance": base, "roc_auc": float(roc_auc_score(y, p)),
            "top5": top_share(y, p), "brier": brier, "brier_skill": 1 - brier / (base * (1 - base))}


def level_scores(y, p, levels, hazard):
    """Precision (alerts that were right) and recall (disaster days caught) at each level or higher."""
    out = {}
    for k, cut in levels.items():
        if k == "red" and hazard in D.NO_RED:
            continue
        a = p >= cut; out[k] = {"alerts": int(a.sum()), "precision": float(y[a].mean()) if a.any() else None, "recall": float(y[a].sum() / y.sum())}
    return out


def ranges(y, day, ps, runs=1000, bins=1500):
    """95% ranges. Draws whole months again and again, because days of one storm are not independent.
    ps = {"model": p, "rule": p}. Also gives the range of model minus rule."""
    month = pd.factorize(DATES.year.values[day] * 12 + DATES.month.values[day])[0]; n = month.max() + 1
    rng = np.random.default_rng(1); w = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(runs)]).astype(float); got = {}
    for name, p in ps.items():
        cuts = np.unique(np.concatenate([np.quantile(p, np.linspace(0, .9, 100)), np.quantile(p, np.linspace(.9, 1, bins))]))
        b = len(cuts) - np.searchsorted(cuts, p, side="right")            # 0 = highest risk
        size = b.max() + 1; code = month * size + b
        pos = w @ np.bincount(code, weights=y, minlength=n * size).reshape(n, size); al = w @ np.bincount(code, minlength=n * size).reshape(n, size).astype(float)
        cp, ca = pos.cumsum(1), al.cumsum(1); tot = cp[:, -1:]
        got[name] = {"pr_auc": (pos / tot * cp / np.maximum(ca, 1)).sum(1),
                     "top5": np.array([np.interp(.05 * a[-1], a, c) / c[-1] for a, c in zip(ca, cp)])}
    q = lambda v: [float(x) for x in np.percentile(v, [2.5, 97.5])]
    out = {n: {k: q(v) for k, v in d.items()} for n, d in got.items()}
    if "rule" in got:
        out["difference"] = {k: q(got["model"][k] - got["rule"][k]) for k in ("pr_auc", "top5")}
    return out
