"""STEP 3 - train, calibrate and test one model per hazard.
Two versions of each are tested:
  past_only     - today's and earlier weather only
  with_forecast - adds rain for the next 3 days. In this test that is the rain that really
                  fell, so its score is a best case. Live scores should land between the two."""
import argparse, json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, precision_recall_curve
import config as C
from features import load_locations, load_events


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def best_threshold(y, score, beta=2):
    """Beta=2 counts a missed disaster as worse than a false alarm."""
    pr, rc, th = precision_recall_curve(y, score)
    f = (1 + beta**2) * pr * rc / np.maximum(beta**2 * pr + rc, 1e-9)
    return float(th[int(np.argmax(f[:-1]))])


def risk_levels(y, p):
    """yellow catches ~90% of positive days, amber balances, red is right ~50% of the time."""
    pr, rc, th = precision_recall_curve(y, p)
    amber = best_threshold(y, p)
    yellow = min(float(th[np.where(rc[:-1] >= 0.90)[0][-1]]), amber)
    ok = np.where((pr[:-1] >= 0.50) & (th >= amber))[0]
    red = float(th[ok[0]]) if len(ok) else float(max(th[-1], amber))
    return {"yellow": yellow, "amber": amber, "red": red}


def scores(d, y, alert, score, events):
    tp = int((alert & (y == 1)).sum()); fp = int((alert & (y == 0)).sum()); fn = int((~alert & (y == 1)).sum())
    on = set(zip(d.location_id[alert], d.date[alert]))
    have = set(zip(d.location_id, d.date))
    total = hit = 0
    for l, s in zip(events.location_id, events.start_date):
        days = [(l, s - pd.Timedelta(days=k)) for k in range(1, C.LEAD_DAYS + 1)]
        if any(x in have for x in days):
            total += 1; hit += any(x in on for x in days)
    return {"pr_auc": round(float(average_precision_score(y, score)), 3),
            "events_warned": f"{hit}/{total}", "event_recall": round(hit / max(total, 1), 3),
            "day_recall": round(tp / max(tp + fn, 1), 3),
            "false_alarm_ratio": round(fp / max(tp + fp, 1), 3),
            "csi": round(tp / max(tp + fp + fn, 1), 3)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workbook", default=C.WORKBOOK); p.add_argument("--data", default=C.DATA_DIR)
    p.add_argument("--models", default=C.MODEL_DIR)
    a = p.parse_args()
    Path(a.models).mkdir(parents=True, exist_ok=True)
    full = pd.read_csv(Path(a.data) / "training_data.csv", parse_dates=["date"])
    events = load_events(a.workbook, load_locations(a.workbook))
    t0, t1 = full.date.min(), full.date.max()
    labels = [f"{h}_next_{C.LEAD_DAYS}d" for h in C.HAZARDS]      # split on days that have labels
    days = np.sort(full.loc[full[labels].notna().any(axis=1), "date"].unique())
    cut1, cut2 = (pd.Timestamp(days[int(len(days) * s)]) for s in (C.TRAIN_SHARE, C.TRAIN_SHARE + C.VAL_SHARE))
    gap = pd.Timedelta(days=C.LEAD_DAYS)     # labels look ahead, so keep the periods apart
    report = {"periods": {"train": [str(t0.date()), str((cut1 - gap).date())],
                          "tune": [str(cut1.date()), str((cut2 - gap).date())],
                          "test": [str(cut2.date()), str(t1.date())]}}
    for h in C.HAZARDS:
        label = f"{h}_next_{C.LEAD_DAYS}d"
        df = full.dropna(subset=[label]).rename(columns={f"past_event_rate_{h}": "past_event_rate"})
        tr = df[df.date <= cut1 - gap]; va = df[(df.date > cut1) & (df.date <= cut2 - gap)]; te = df[df.date > cut2]
        n = [int(x[label].sum()) for x in (tr, va, te)]
        if min(n) < 10:
            print(f"\n{h.upper()}: SKIPPED. Positive rows in train/tune/test = {n}; each needs at least 10. Add more events.")
            report[h] = {"skipped": n}; (Path(a.models) / f"{h}.joblib").unlink(missing_ok=True); continue
        ev = events[(events.hazard == h) & (events.quality != "uncertain")]
        res = {"positive_rows": dict(zip(["train", "tune", "test"], n))}
        for version, feats in (("past_only", C.PAST_FEATURES),
                               ("with_forecast", C.PAST_FEATURES + C.FORECAST_FEATURES)):
            feats = [f for f in feats if f in tr and tr[f].notna().any()]    # ignore columns you left empty
            m = HistGradientBoostingClassifier(
                learning_rate=0.05, max_iter=250, max_leaf_nodes=15, min_samples_leaf=40,
                l2_regularization=1.0, class_weight="balanced", early_stopping=False, random_state=42)
            m.fit(tr[feats], tr[label])
            cal = LogisticRegression().fit(logit(m.predict_proba(va[feats])[:, 1]), va[label])
            prob = lambda d: cal.predict_proba(logit(m.predict_proba(d[feats])[:, 1]))[:, 1]
            levels = risk_levels(va[label], prob(va)); pt = prob(te)
            r = scores(te, te[label], pd.Series(pt >= levels["amber"], index=te.index), pt, ev)
            r["brier"] = round(float(brier_score_loss(te[label], pt)), 5)
            rule = "rain_3d" if version == "past_only" else "fc_rain_next_3d"
            vr = va.dropna(subset=[rule]); tr_ = te.dropna(subset=[rule])
            cut = best_threshold(vr[label], vr[rule])
            b = scores(tr_, tr_[label], tr_[rule] >= cut, tr_[rule], ev)
            res[version] = {"model": r, "simple_rule": {"rule": f"{rule} >= {cut:.0f} mm", **b}, "risk_levels": levels}
            if version == "with_forecast":
                sub = pd.concat([te[te[label] == 1], te[te[label] == 0].sample(min(8000, int((te[label] == 0).sum())), random_state=1)])
                imp = permutation_importance(m, sub[feats], sub[label], scoring="average_precision", n_repeats=3, random_state=1)
                res["top_features"] = pd.Series(imp.importances_mean, feats).sort_values(ascending=False).head(8).round(4).to_dict()
                joblib.dump({"model": m, "calibrator": cal, "features": feats, "levels": levels, "hazard": h,
                             "lead_days": C.LEAD_DAYS, "trained_to": str(tr.date.max().date())}, Path(a.models) / f"{h}.joblib")
        report[h] = res
        print(f"\n{h.upper()}  (test period {report['periods']['test'][0]} to {report['periods']['test'][1]}, amber level or higher)")
        rows = {f"{v} / {k}": {x: res[v][k][x] for x in ("pr_auc", "events_warned", "false_alarm_ratio", "csi")}
                for v in ("past_only", "with_forecast") for k in ("model", "simple_rule")}
        print(pd.DataFrame(rows).T.to_string())
        print("  most useful features:", ", ".join(list(res["top_features"])[:5]))
    Path(a.models, "report.json").write_text(json.dumps(report, indent=2))
    print(f"\nFull results: {a.models}/report.json")


if __name__ == "__main__":
    main()
