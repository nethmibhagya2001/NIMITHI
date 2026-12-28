"""Version 2: learning curves of the year-based model, drawn while it trains.

    python version2/learning_curves.py          about 3 minutes; saves version2/results/learning_curves.png

Training line: 2003-2020, the years the model learns from. Tuning line: 2021-2022, years it does not learn from.
Healthy: both lines fall and then stay level. Overfitting: the tuning line turns up while the training line falls."""
import numpy as np
from sklearn.metrics import roc_auc_score
import common2 as C
from common2 import D
from live_curves import LiveCurves


def main():
    div, ev, y, rates, base = C.load(); day = C.by_years(C.LATER); names = D.PAST + D.FORECAST; p = C.params(names)
    live = LiveCurves(D.HAZARDS, p["max_iter"], str(C.OUT / "learning_curves.png")); table = []
    for h in D.HAZARDS:
        f = {**base, **rates[h]}; rows = {s: (day == s)[:, None] & ~np.isnan(y[h]) for s in ("train", "tune", "test")}
        X = {s: np.column_stack([f[n][m] for n in names]) for s, m in rows.items()}; yy = {s: y[h][m] for s, m in rows.items()}
        w = C.disaster_weight(np.ones(len(yy["train"])), yy["train"])
        m = live.fit(h, p, X["train"], yy["train"], w, X["tune"], yy["tune"], w[yy["train"] == 1][0])
        table.append((h, *[roc_auc_score(yy[s], m.predict_proba(X[s])[:, 1]) for s in rows]))
    print("\nROC-AUC (1.0 is perfect, 0.5 is guessing)\n            train 2003-20   tune 2021-22   test 2023-26")
    for h, a, b, c in table:
        print(f"{h:10}  {a:13.3f}   {b:12.3f}   {c:12.3f}")
    live.finish()


if __name__ == "__main__":
    main()
