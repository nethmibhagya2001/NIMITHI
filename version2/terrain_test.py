"""Version 2, test 4: do height and slope help the landslide model? Run get_terrain.py first.

    python version2/terrain_test.py         about 5 minutes

Decided on 2003-2020, where each block of years is predicted by a model that did not see it. 2021-2026 is used once, at the end."""
import json
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
import common2 as C
from common2 import D
from landslide_settings import FOLDS, H, NAMES

NEW = ["height_mean", "height_range", "slope_mean", "steep_share"]


def predict(f, y, tr, te, names):
    t = y[tr]; m = HistGradientBoostingClassifier(**C.params(names)).fit(np.column_stack([f[n][tr] for n in names]), t, sample_weight=C.disaster_weight(np.ones(len(t)), t))
    return m.predict_proba(np.column_stack([f[n][te] for n in names]))[:, 1]


def main():
    if not (C.HERE / "terrain.csv").exists():
        raise SystemExit("version2/terrain.csv is missing. Run: python version2/get_terrain.py")
    div, ev, y, rates, base = C.load(); y = y[H]; ok = ~np.isnan(y); f = {**base, **rates[H]}
    t = pd.read_csv(C.HERE / "terrain.csv").set_index("division_id").loc[div["division_id"]]
    for n in NEW: f[n] = np.repeat(t[n].values.astype("float32")[None], len(C.DATES), 0)
    out = {"blocks": []}; print("Landslide days found in the riskiest 5%     PR-AUC\n            now   with terrain          now   with terrain")
    for test in FOLDS + [(2021, 2026)]:
        last = test == (2021, 2026); day = C.by_years({"train": [(2003, 2020)] if last else [b for b in FOLDS if b != test], "test": test})
        tr, te = (((day == s)[:, None] & ok) for s in ("train", "test")); v = y[te]; a, b = (predict(f, y, tr, te, n) for n in (NAMES, NAMES + NEW))
        r = [C.top_share(v, a), C.top_share(v, b), float(average_precision_score(v, a)), float(average_precision_score(v, b))]
        if last:
            m = np.mean([x["scores"] for x in out["blocks"]], 0); print(f"average   {m[0]:5.1%}   {m[1]:5.1%}              {m[2]:.4f}   {m[3]:.4f}\n\nFinal check")
            g = C.ranges(v, np.where(te)[0], {"model": b, "rule": a})["difference"]
            out["final"] = {"years": "2021-2026", "scores": r, "change_95": g}
        else:
            out["blocks"].append({"years": f"{test[0]}-{test[1]}", "scores": r})
        print(f"{test[0]}-{test[1]} {r[0]:5.1%}   {r[1]:5.1%}              {r[2]:.4f}   {r[3]:.4f}", flush=True)
    print(f"95% range of the change: riskiest 5% {g['top5'][0]:+.1%} to {g['top5'][1]:+.1%}, PR-AUC {g['pr_auc'][0]:+.4f} to {g['pr_auc'][1]:+.4f}")
    better = sum(x["scores"][3] > x["scores"][2] for x in out["blocks"]); print(f"PR-AUC was better in {better} of 5 blocks. Keep terrain only if most blocks and the final check are better.")
    (C.OUT / "terrain_test.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
