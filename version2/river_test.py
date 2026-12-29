"""Version 2, test 5: does river flow help the flood model? Run get_river.py first.

    python version2/river_test.py           about 5 minutes

Only divisions within NEAR km of one of the rivers get river inputs, so the scores are for those divisions.
Decided on 2003-2020, where each block of years is predicted by a model that did not see it. 2021-2026 is used once, at the end.
Both versions use the same rows and the average of the same random seeds. The version 1 models are not changed."""
import json
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
import common2 as C
from common2 import D

NEAR = 25                   # km
FOLDS = [(2003, 2006), (2007, 2010), (2011, 2014), (2015, 2017), (2018, 2020)]
SAFE = 0.1                  # share of safe days used for training, each counted 10 times (saves memory)
SEEDS = (1, 2, 3)
RIVER_PAST = ["river_now", "river_rise_3d"]
RIVER_NEXT = ["river_next_max", "river_next_rise"]
SETS = {"with forecast": (D.PAST + D.FORECAST, RIVER_PAST + RIVER_NEXT), "past only": (D.PAST, RIVER_PAST)}


def river_inputs(div):
    """Flow of the nearest river, as log of (flow / usual flow), so big and small rivers can be compared."""
    q = pd.read_csv(C.HERE / "river_flow.csv", parse_dates=["date"]).set_index("date").reindex(C.DATES)
    s = pd.read_csv(C.HERE / "river_sites.csv").set_index("gauge").loc[q.columns]
    km = 111 * np.hypot(div["latitude"].values[:, None] - s["latitude"].values, (div["longitude"].values[:, None] - s["longitude"].values) * 0.99)
    near = km.min(1) <= NEAR; pick = km.argmin(1)
    r = np.log((q + 0.1) / (q.median() + 0.1)); nxt = pd.concat([r.shift(-k) for k in (1, 2, 3)]).groupby(level=0).max().where(r.shift(-3).notna())
    out = {}
    for n, v in {"river_now": r, "river_rise_3d": r - r.shift(3), "river_next_max": nxt, "river_next_rise": nxt - r}.items():
        a = v.to_numpy("float32")[:, pick]; a[:, ~near] = np.nan; out[n] = a
    return out, near, s.index.values[pick]


def fit_predict(f, y, tr, te, names):
    up = C.params(names); up["monotonic_cst"] = [int(c or n in ("river_now", "river_next_max")) for c, n in zip(up["monotonic_cst"], names)]
    t = y[tr]; w = C.disaster_weight(np.where(t == 1, 1.0, 1 / SAFE), t)
    X, Z = (np.column_stack([f[n][m] for n in names]) for m in (tr, te)); p = np.zeros(len(Z))
    for seed in SEEDS:
        p += HistGradientBoostingClassifier(**{**up, "random_state": seed}).fit(X, t, sample_weight=w).predict_proba(Z)[:, 1] / len(SEEDS)
    return p


def main():
    if not (C.HERE / "river_flow.csv").exists():
        raise SystemExit("version2/river_flow.csv is missing. Run: python version2/get_river.py")
    div, ev, y, rates, base = C.load(); y = y["flood"]; f = {**base, **rates["flood"]}
    river, near, pick = river_inputs(div); f.update(river); ok = ~np.isnan(y)
    use = ok & ((y == 1) | (np.random.default_rng(0).random(y.shape) < SAFE)); out = {"divisions near a river": int(near.sum())}
    print(f"{near.sum()} of {len(div)} divisions are within {NEAR} km:", pd.Series(pick[near]).value_counts().to_dict(), flush=True)
    for title, (old, extra) in SETS.items():
        res = out[title] = {"blocks": []}; keep = []
        print(f"\n{title.upper()}: flood days near rivers found in the riskiest 5%, and PR-AUC\n             flood days     now  with river        now  with river", flush=True)
        for test in FOLDS + [(2021, 2026)]:
            last = test == (2021, 2026)
            day = C.by_years({"train": [(2003, 2020)] if last else [b for b in FOLDS if b != test], "test": test})
            tr = (day == "train")[:, None] & use; te = (day == "test")[:, None] & ok & near[None]
            v = y[te]; a, b = fit_predict(f, y, tr, te, old), fit_predict(f, y, tr, te, old + extra); when = np.where(te)[0]
            r = [C.top_share(v, a), C.top_share(v, b), float(average_precision_score(v, a)), float(average_precision_score(v, b))]
            row = {"years": f"{test[0]}-{test[1]}", "flood_days": int(v.sum()), "scores": r}
            if last:
                m = np.mean([x["scores"] for x in res["blocks"]], 0); print(f"average                  {m[0]:5.1%}     {m[1]:5.1%}      {m[2]:.4f}     {m[3]:.4f}")
                # blocks joined: ranks inside each block, because each block has its own model
                g = [np.concatenate([k[i] for k in keep]) for i in range(4)]
                res["blocks_change_95"] = C.ranges(g[0], g[3], {"model": g[2], "rule": g[1]})["difference"]
                res["final"] = {**row, "change_95": C.ranges(v, when, {"model": b, "rule": a})["difference"]}
            else:
                rank = lambda p: np.argsort(np.argsort(p, kind="stable"), kind="stable") / len(p)
                keep.append((v, rank(a), rank(b), when)); res["blocks"].append(row)
            print(f"{'FINAL ' if last else '      '}{row['years']}   {row['flood_days']:5}   {r[0]:5.1%}     {r[1]:5.1%}      {r[2]:.4f}     {r[3]:.4f}", flush=True)
        for n, g in (("blocks 2003-2020", res["blocks_change_95"]), ("final 2021-2026", res["final"]["change_95"])):
            print(f"95% range of the change, {n}: riskiest 5% {g['top5'][0]:+.1%} to {g['top5'][1]:+.1%}, PR-AUC {g['pr_auc'][0]:+.4f} to {g['pr_auc'][1]:+.4f}")
        print(f"PR-AUC was better in {sum(x['scores'][3] > x['scores'][2] for x in res['blocks'])} of 5 blocks, riskiest 5% in {sum(x['scores'][1] > x['scores'][0] for x in res['blocks'])} of 5.")
    (C.OUT / "river_test.json").write_text(json.dumps(out, indent=1)); print("\nSaved", C.OUT / "river_test.json")


if __name__ == "__main__":
    main()
