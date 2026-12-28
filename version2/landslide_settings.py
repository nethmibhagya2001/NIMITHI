"""Version 2, test 3: do fewer rounds or simpler trees help the landslide model?

    python version2/landslide_settings.py

Settings and rounds are chosen only on 2003-2020: each block of years is predicted by a model that did not see it,
and the best round is the one with the highest PR-AUC (not the lowest error). 2021-2026 is used once, at the end."""
import json
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
import common2 as C
from common2 import D

H = "landslide"; NAMES = D.PAST + D.FORECAST; MAX = 300; ROUNDS = [5, 10, 20, 30, 40, 50, 75, 100, 150, 200, 250, 300]
FOLDS = [(2003, 2006), (2007, 2010), (2011, 2014), (2015, 2017), (2018, 2020)]
SETS = {"current": {},
        "simpler trees": dict(max_leaf_nodes=4, min_samples_leaf=2000, l2_regularization=100),
        "very simple trees": dict(max_leaf_nodes=3, min_samples_leaf=4000, l2_regularization=300),
        "one split per tree": dict(max_leaf_nodes=2, min_samples_leaf=2000, l2_regularization=100),
        "slower learning": dict(learning_rate=0.02),
        "simpler and slower": dict(learning_rate=0.02, max_leaf_nodes=4, min_samples_leaf=4000, l2_regularization=300)}


def train(f, y, rows, extra, rounds):
    X = np.column_stack([f[n][rows] for n in NAMES]); t = y[rows]
    return HistGradientBoostingClassifier(**{**C.params(NAMES), **extra, "max_iter": rounds}).fit(X, t, sample_weight=C.disaster_weight(np.ones(len(t)), t))


def main():
    div, ev, y, rates, base = C.load(); y = y[H]; f = {**base, **rates[H]}; ok = ~np.isnan(y); year = C.DATES.year.values
    got = {s: np.zeros((len(FOLDS), len(ROUNDS), 2)) for s in SETS}; rule = np.zeros((len(FOLDS), 2)); n = []
    for k, test in enumerate(FOLDS):
        day = C.by_years({"train": [b for b in FOLDS if b != test], "test": test}); tr, te = (((day == s)[:, None] & ok) for s in ("train", "test"))
        t = y[te]; X = np.column_stack([f[c][te] for c in NAMES]); n.append(int(t.sum())); v = f["fc_rain_next_3d"][te]; rule[k] = average_precision_score(t, v), C.top_share(t, v)
        for s, extra in SETS.items():
            m = train(f, y, tr, extra, MAX)
            for i, p in enumerate(m.staged_predict_proba(X), 1):
                if i in ROUNDS: got[s][k, ROUNDS.index(i)] = average_precision_score(t, p[:, 1]), C.top_share(t, p[:, 1])
        print(f"{test[0]}-{test[1]}: {n[-1]} landslide days done", flush=True)
    print("\nAverage of the five blocks, 2003-2020     PR-AUC at round:"); print(" " * 20 + "".join(f"{r:8d}" for r in ROUNDS))
    for s, a in got.items(): print(f"{s:20}" + "".join(f"{v:8.4f}" for v in a[:, :, 0].mean(0)))
    print(f"rain rule: {rule[:, 0].mean():.4f}\n\nLandslide days found in the riskiest 5%")
    for s, a in got.items(): print(f"{s:20}" + "".join(f"{v:8.1%}" for v in a[:, :, 1].mean(0)))
    print(f"rain rule: {rule[:, 1].mean():.1%}")
    mean = {s: a[:, :, 0].mean(0) for s, a in got.items()}; best = max(mean, key=lambda s: mean[s].max()); rounds = ROUNDS[int(mean[best].argmax())]
    print(f"\nChosen on 2003-2020: {best}, {rounds} rounds")
    np.savez(C.OUT / "landslide_settings.npz", rule=rule, n=n, **{s.replace(" ", "_"): a for s, a in got.items()})

    day = C.by_years({"train": (2003, 2020), "test": (2021, 2026)}); tr, te = (((day == s)[:, None] & ok) for s in ("train", "test")); t = y[te]; X = np.column_stack([f[c][te] for c in NAMES])
    now = train(f, y, tr, {}, 250).predict_proba(X)[:, 1]; new = train(f, y, tr, SETS[best], rounds).predict_proba(X)[:, 1]; r = f["fc_rain_next_3d"][te]
    g = C.ranges(t, np.where(te)[0], {"model": new, "rule": now}); out = {"chosen": best, "rounds": rounds, "disaster_days": int(t.sum()), "change_95": g["difference"]}
    for name, p in (("current model", now), ("chosen model", new), ("rain rule", r)):
        s = {"pr_auc": float(average_precision_score(t, p)), "top5": C.top_share(t, p)}; out[name] = s; print(f"2021-2026, {name:14} PR-AUC {s['pr_auc']:.4f}   riskiest 5% finds {s['top5']:.1%}")
    d = g["difference"]; print(f"95% range of the change: PR-AUC {d['pr_auc'][0]:+.4f} to {d['pr_auc'][1]:+.4f}, riskiest 5% {d['top5'][0]:+.1%} to {d['top5'][1]:+.1%}")
    out["averages"] = {s: {"rounds": ROUNDS, "pr_auc": list(a[:, :, 0].mean(0)), "top5": list(a[:, :, 1].mean(0))} for s, a in got.items()}
    (C.OUT / "landslide_settings.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
