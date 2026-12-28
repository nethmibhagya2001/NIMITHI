"""Train and test the division-level models (330 areas).

    python train_divisions.py           trains, tests, saves models_divisions/
    python train_divisions.py --live    the same, with learning curves drawn while it trains
    python train_divisions.py --csv     also rebuilds training_data_divisions.csv

Trains on every usable day by default (SAFE_SHARE in divisions_common.py).
Tuning and testing always use every day."""
import argparse, json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
import divisions_common as D
from step3_train import logit, scores, best_threshold

OUT = Path("models_divisions")


# Chosen by 4-fold cross-validation on the train and tune months: small trees, strong smoothing and
# only 40% of the inputs per split keep it from memorising.
PARAMS = dict(learning_rate=0.05, max_iter=250, max_leaf_nodes=6, min_samples_leaf=800, l2_regularization=50,
              max_features=0.4, early_stopping=False, random_state=1)
# More of any of these can never lower the risk, so the model cannot learn odd exceptions
RISK_UP = {"rain_1d", "rain_3d", "rain_7d", "rain_14d", "rain_30d", "rain_max_7d", "wetness_index",
           "past_rate_division", "past_rate_district", *D.FORECAST}


def params(names):
    return {**PARAMS, "monotonic_cst": [int(n in RISK_UP) for n in names]}


def alert_levels(p):
    """Chance needed for each level, so that only ALERT_SHARE of days reach it."""
    return {k: float(np.quantile(p, 1 - v)) for k, v in D.ALERT_SHARE.items()}


def level_table(yt, p, levels, district_day):
    """For each level or higher: alerts, how many were right, and how many disaster days were caught."""
    hot = set(district_day[yt == 1]); out = {}
    for k, cut in levels.items():
        a = p >= cut; n = int(a.sum()); near = np.fromiter((d in hot for d in district_day[a]), bool, n)
        out[k] = {"alerts": n, "right": round(float(yt[a].mean()), 4) if n else None, "right_in_district": round(float(near.mean()), 4) if n else None,
                  "caught": round(float(yt[a].sum() / yt.sum()), 4)}
    return out


def make_split(dates, y):
    """Marks every division-day as train, tune or test. See SPLIT in divisions_common.py."""
    shape = y["flood"].shape; rng = np.random.default_rng(D.SPLIT_SEED)
    if D.SPLIT == "random_rows":
        r = rng.random(shape)
        return np.where(r < 0.70, "train", np.where(r < 0.85, "tune", "test"))
    if D.SPLIT == "time":
        day = np.where(dates <= D.TRAIN_END, "train", np.where(dates <= D.TUNE_END, "tune", "test")).astype(object)
    elif D.SPLIT == "random_months":
        # Sort months by how many disasters they had, then share each group of 20 out at random
        # (14 / 3 / 3), so quiet and stormy months land in all three parts.
        month = np.asarray(dates.year * 12 + dates.month); names = np.unique(month)
        size = [np.nansum(y["landslide"][month == m]) * 3 + np.nansum(y["flood"][month == m]) for m in names]
        order = names[np.argsort(size, kind="stable")[::-1]]; to = {}
        for k in range(0, len(order), 20):
            tags = np.array(["train"] * 14 + ["tune"] * 3 + ["test"] * 3); rng.shuffle(tags)
            to.update(zip(order[k:k + 20], tags))
        day = np.array([to[m] for m in month], dtype=object)
    else:
        raise SystemExit("divisions_common.py: SPLIT must be random_months, random_rows or time")
    # Answers look 3 days ahead, so drop the last 3 days before a different part begins
    out = day.copy()
    for k in range(1, D.LEAD + 1):
        out[:-k][day[:-k] != day[k:]] = ""
    return np.repeat(out.astype("U5")[:, None], shape[1], 1)


def error_scores(y, p, w=None):
    """MAE, RMSE and R2 of the chance (0 to 1) against what happened (0 or 1)."""
    mse = float(np.average((y - p) ** 2, weights=w)); mean = float(np.average(y, weights=w))
    return {"mae": float(np.average(np.abs(y - p), weights=w)), "rmse": mse ** 0.5, "r2": 1 - mse / (mean * (1 - mean))}


def prepare():
    """Weather, labels and the train/tune/test split. Also used by evaluate_divisions.py."""
    div, ev, pts = D.load()
    dates = pd.date_range("2002-11-15", D.END)
    daily = pd.read_csv(D.DATA / "weather_points_daily.csv", parse_dates=["date"])
    w = D.to_divisions(D.cube(daily, pts, dates), pts, div, dates)
    y = {h: D.labels(ev, div, dates, h) for h in D.HAZARDS}
    rates = {h: D.past_rates(ev, div, dates, h) for h in D.HAZARDS}
    base = D.features(w, div, dates, {})
    split = make_split(dates, y)
    any_pos = (y["flood"] == 1) | (y["landslide"] == 1)
    sampled = any_pos | (np.random.default_rng(0).random(any_pos.shape) < D.SAFE_SHARE)
    weight = np.where(any_pos, 1.0, 1 / D.SAFE_SHARE)
    return div, ev, dates, y, rates, base, split, sampled, weight


def disaster_weight(weight, y):
    """Give the rare disasters more say in training."""
    w = weight.copy(); one = y == 1
    w[one] *= np.sqrt(w[~one].sum() / w[one].sum())
    return w


def main():
    p = argparse.ArgumentParser(); p.add_argument("--csv", action="store_true"); p.add_argument("--live", action="store_true"); a = p.parse_args()
    OUT.mkdir(exist_ok=True)
    div, ev, dates, y, rates, base, split, sampled, weight = prepare()

    if a.csv:
        any_pos = (y["flood"] == 1) | (y["landslide"] == 1)         # the CSV keeps 1 in 10 safe days, to stay a usable size
        csv_rows = any_pos | (np.random.default_rng(0).random(any_pos.shape) < 0.1); csv_weight = np.where(any_pos, 1, 10)
        k = csv_rows & (split != "") & (~np.isnan(y["flood"]) | ~np.isnan(y["landslide"]))
        i, j = np.where(k)
        out = pd.DataFrame({"date": dates[i].strftime("%Y-%m-%d"), "division_id": div["division_id"].values[j],
                            "district": div["district"].values[j], "split": split[k], "weight": csv_weight[k]})
        for n, v in base.items(): out[n] = v[k].astype(float).round(3)
        for h in D.HAZARDS:
            for n, v in rates[h].items(): out[f"{n}_{h}"] = v[k].astype(float).round(4)
        for h in D.HAZARDS: out[f"{h}_next_3d"] = pd.array(np.where(np.isnan(y[h][k]), -1, y[h][k]).astype(int), dtype="Int64")
        out = out.replace({f"{h}_next_3d": {-1: pd.NA} for h in D.HAZARDS})
        out.to_csv("training_data_divisions.csv", index=False)
        print(f"training_data_divisions.csv: {len(out):,} rows")

    live = None
    if a.live:
        from live_curves import LiveCurves
        live = LiveCurves(D.HAZARDS, PARAMS["max_iter"])
    print(D.SPLIT_TEXT[D.SPLIT])
    report = {}
    for h in D.HAZARDS:
        f = {**base, **rates[h]}; ok = ~np.isnan(y[h])
        part = {s: ok & (split == s) for s in ("train", "tune", "test")}; part["train"] &= sampled
        yy = {s: y[h][m] for s, m in part.items()}
        i, j = np.where(part["test"]); dd = i * 100 + div["district"].astype("category").cat.codes.values[j]; frame = pd.DataFrame({"location_id": div["division_id"].values[j], "date": dates[i]})
        e = ev[(ev["hazard"] == h) & (ev["quality"] == "good")].rename(columns={"division_id": "location_id"})
        sw = disaster_weight(weight[part["train"]], yy["train"])
        report[h] = {"positive_rows": {s: int(v.sum()) for s, v in yy.items()}}
        for version, names in (("past_only", D.PAST), ("with_forecast", D.PAST + D.FORECAST)):
            X = lambda s: np.column_stack([f[n][part[s]] for n in names])
            if live and version == "with_forecast":
                m = live.fit(h, params(names), X("train"), yy["train"], sw, X("tune"), yy["tune"], sw[yy["train"] == 1][0])
            else:
                m = HistGradientBoostingClassifier(**params(names)).fit(X("train"), yy["train"], sample_weight=sw)
            raw = {s: m.predict_proba(X(s))[:, 1] for s in ("train", "tune", "test")}
            cal = LogisticRegression().fit(logit(raw["tune"]), yy["tune"])
            q = {s: cal.predict_proba(logit(v))[:, 1] for s, v in raw.items()}
            levels = alert_levels(q["tune"])
            if h in D.NO_RED:
                levels["red"] = 2.0          # a chance can never reach 2, so never red
            r = scores(frame, pd.Series(yy["test"]), pd.Series(q["test"] >= levels["amber"]), q["test"], e)
            err = {s: error_scores(yy[s], q[s], weight[part[s]] if s == "train" else None) for s in q}
            top = np.argsort(-q["test"])[: int(0.05 * len(q["test"]))]
            r["caught_in_top_5pct"] = round(float(yy["test"][top].sum() / yy["test"].sum()), 3)
            rule = "rain_3d" if version == "past_only" else "fc_rain_next_3d"
            cut = best_threshold(yy["tune"], f[rule][part["tune"]]); v = f[rule][part["test"]]
            b = scores(frame, pd.Series(yy["test"]), pd.Series(v >= cut), v, e)
            top = np.argsort(-v)[: int(0.05 * len(v))]; b["caught_in_top_5pct"] = round(float(yy["test"][top].sum() / yy["test"].sum()), 3)
            report[h][version] = {"model": r, "simple_rule": {"rule": f"{rule} >= {cut:.0f} mm", **b}, "risk_levels": levels, "errors": err, "by_level": level_table(yy["test"], q["test"], levels, dd)}
            joblib.dump({"model": m, "calibrator": cal, "features": names, "levels": levels, "hazard": h, "split": D.SPLIT}, OUT / f"{h}_{version}.joblib")
        print(f"\n{h.upper()}  positive rows {report[h]['positive_rows']}")
        print(pd.DataFrame({f"{v} / {k}": {c: report[h][v][k][c] for c in ("pr_auc", "caught_in_top_5pct", "events_warned", "false_alarm_ratio")}
                            for v in ("past_only", "with_forecast") for k in ("model", "simple_rule")}).T.to_string())
        print("\nAlert levels (with_forecast model, test data)")
        print(pd.DataFrame(report[h]["with_forecast"]["by_level"]).T.to_string())
        print("\nMAE, RMSE, R2 (with_forecast model)")
        print(pd.DataFrame(report[h]["with_forecast"]["errors"]).T.round(4).to_string())
    (OUT / "report.json").write_text(json.dumps({"split": D.SPLIT, **report}, indent=2))
    if live:
        live.finish()


if __name__ == "__main__":
    main()
