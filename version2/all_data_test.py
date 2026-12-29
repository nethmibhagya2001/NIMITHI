"""Version 2, test 6: the old models against new models with river flow, CHIRPS rain and official warnings.
Run get_river.py, get_chirps.py and get_warnings.py first.

    python version2/all_data_test.py       about 20-40 minutes; can be stopped, finished parts are kept

blocks   each block of years is predicted by a model trained on the other years
later    trained on 2003-2022, tested on 2023-2026 (closest to real use)
Every version uses the same rows and the same random seeds. The version 1 models are not changed.
    old      the 21 inputs in use today        all      old + the three new sources
    river / chirps / warnings                  old + only that source"""
import json, sys
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
import common2 as C
from common2 import D
from river_test import river_inputs, RIVER_PAST, RIVER_NEXT

SAFE, SEEDS = 0.1, (1, 2)
OLD = D.PAST + D.FORECAST; CHIRPS, WARN = ["chirps_5d", "chirps_30d"], ["warning_level"]
SETS = {"old": [], "all": RIVER_PAST + RIVER_NEXT + CHIRPS + WARN, "river": RIVER_PAST + RIVER_NEXT, "chirps": CHIRPS, "warnings": WARN}
UP = {"river_now", "river_next_max", *CHIRPS, *WARN}
TESTS = [(f"{a}-{b}", {"train": [x for x in C.BLOCKS if x != (a, b)], "test": (a, b)}) for a, b in C.BLOCKS] + [("later", {"train": [(2003, 2022)], "test": (2023, 2026)})]
KEEP = C.OUT / "all_data_parts"


def chirps_inputs(div):
    """Only 5-day periods that ended at least 2 days ago, so nothing about later days can leak in."""
    c = pd.read_csv(C.HERE / "chirps_pentads.csv", parse_dates=["start"]).set_index("start")[div["division_id"]]
    end = c.index[1:].append(pd.DatetimeIndex([c.index[-1] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=1)])) - pd.Timedelta(days=1)
    days = ((end - c.index).days + 1).to_numpy()[:, None]
    k = np.searchsorted((end + pd.Timedelta(days=2)).values, C.DATES.values, side="right") - 1
    old = (C.DATES - end[k]).days.values > 12              # no fresh period: leave empty
    out = {"chirps_5d": (c.to_numpy() / days * 5)[k], "chirps_30d": c.rolling(6).sum().to_numpy()[k]}
    for v in out.values(): v[old] = np.nan
    return {n: v.astype("float32") for n, v in out.items()}


def warning_inputs(div):
    """Highest official landslide level in the bulletins of today and yesterday. Unknown before 2020."""
    w = pd.read_csv(C.HERE / "landslide_warnings.csv", parse_dates=["date"]).dropna()
    a = w.pivot(index="date", columns="division_id", values="level").reindex(index=C.DATES, columns=div["division_id"]).fillna(0).to_numpy("float32", copy=True)
    a[1:] = np.maximum(a[1:], a[:-1].copy()); a[C.DATES < "2020-01-01"] = np.nan
    return {"warning_level": a}


def main():
    KEEP.mkdir(exist_ok=True); div, ev, y, rates, base = C.load(); new = {**river_inputs(div)[0], **chirps_inputs(div), **warning_inputs(div)}
    rng = np.random.default_rng(0).random(y["flood"].shape) < SAFE; res = {}
    for h in D.HAZARDS:
        f = {**base, **rates[h], **new}; q = y[h]; ok = ~np.isnan(q); use = ok & ((q == 1) | rng); res[h] = {}
        for test, parts in TESTS:
            day = C.by_years(parts); tr, te = (day == "train")[:, None] & use, (day == "test")[:, None] & ok; t, v = q[tr], q[te]
            w = C.disaster_weight(np.where(t == 1, 1.0, 1 / SAFE), t)
            for s, extra in SETS.items():
                file = KEEP / f"{h}_{test}_{s}.npy"
                if not file.exists():
                    names = OLD + extra; par = C.params(names); par["monotonic_cst"] = [int(c or n in UP) for c, n in zip(par["monotonic_cst"], names)]
                    X, Z = (np.column_stack([f[n][m] for n in names]) for m in (tr, te)); p = np.zeros(len(Z))
                    for seed in SEEDS:
                        p += HistGradientBoostingClassifier(**{**par, "random_state": seed}).fit(X, t, sample_weight=w).predict_proba(Z)[:, 1] / len(SEEDS)
                    np.save(file, p)
            p = {s: np.load(KEEP / f"{h}_{test}_{s}.npy") for s in SETS}; rule = f["fc_rain_next_3d"][te]
            res[h][test] = {"disaster_days": int(v.sum()), "rule_top5": C.top_share(v, rule),
                            **{s: {"top5": C.top_share(v, a), "pr_auc": float(average_precision_score(v, a)), "roc_auc": float(roc_auc_score(v, a))} for s, a in p.items()}}
            if test == "later":
                res[h][test]["change_95"] = {s: C.ranges(v, np.where(te)[0], {"model": p[s], "rule": p["old"]})["difference"] for s in SETS if s != "old"}
            r = res[h][test]; print(f"{h:9} {test:9} days {r['disaster_days']:5}  top 5%: rain rule {r['rule_top5']:.1%} " + " ".join(f"{s} {r[s]['top5']:.1%}" for s in SETS) + "   PR-AUC: " + " ".join(f"{s} {r[s]['pr_auc']:.4f}" for s in SETS), flush=True)
        # the six blocks together. Ranks inside each block, because each block has its own model
        g = {s: [] for s in SETS}; vv, dd = [], []
        for test, parts in TESTS[:-1]:
            te = (C.by_years(parts) == "test")[:, None] & ok; vv.append(q[te]); dd.append(np.where(te)[0])
            for s in SETS:
                a = np.load(KEEP / f"{h}_{test}_{s}.npy"); g[s].append(np.argsort(np.argsort(a, kind="stable"), kind="stable") / len(a))
        vv, dd = np.concatenate(vv), np.concatenate(dd); g = {s: np.concatenate(a) for s, a in g.items()}
        r = res[h]["all blocks"] = {s: {"top5": C.top_share(vv, a), "pr_auc": float(average_precision_score(vv, a))} for s, a in g.items()}
        r["change_95"] = {s: C.ranges(vv, dd, {"model": g[s], "rule": g["old"]})["difference"] for s in SETS if s != "old"}
        for t in ("all blocks", "later"):
            print(f"\n{h.upper()}, {t}: change against the old model (95% range)")
            for s in ("all", "river", "chirps", "warnings"):
                x, c = res[h][t], res[h][t]["change_95"][s]
                print(f"  {s:9} top 5% {x['old']['top5']:.1%} -> {x[s]['top5']:.1%} ({c['top5'][0]:+.1%} to {c['top5'][1]:+.1%})   PR-AUC {x['old']['pr_auc']:.4f} -> {x[s]['pr_auc']:.4f} ({c['pr_auc'][0]:+.4f} to {c['pr_auc'][1]:+.4f})", flush=True)
        (C.OUT / "all_data_test.json").write_text(json.dumps(res, indent=1)); print(flush=True)


if __name__ == "__main__":
    main()
