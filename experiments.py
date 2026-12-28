"""All small experiments of the project, on the same data and test months as the final model.

    python experiments.py                  everything, about 20 minutes
    python experiments.py flood            flood model settings
    python experiments.py landslide        landslide model settings and a new 5-day rain input
    python experiments.py inputs           remove groups of inputs and train again
    python experiments.py importance       which inputs matter most to the final flood model
    python experiments.py splits           three ways to divide the data
    python experiments.py methods          logistic regression and random forest
    python experiments.py alerts           other alert limits, confusion matrix, precision-recall curve

Results go to results/experiments.json and results/*.png. The final models in models_divisions/ are only read, never changed."""
import json, sys, time
from pathlib import Path
import joblib
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import divisions_common as D
from step3_train import logit
from train_divisions import params, prepare, disaster_weight, make_split, alert_levels

OUT = Path("results"); OUT.mkdir(exist_ok=True); FILE = OUT / "experiments.json"
ALL = D.PAST + D.FORECAST; BLUE, GREY, ORANGE, INK = "#1C66A8", "#8FA3B0", "#D06A14", "#12263A"
plt.rcParams.update({"font.size": 18, "axes.edgecolor": "#93A5AB", "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK})


def top5(y, p):
    k = np.argsort(-p, kind="stable")[:int(.05 * len(p))]
    return float(y[k].sum() / y.sum())


class Data:
    def __init__(self):
        self.div, self.ev, self.dates, self.y, self.rates, self.base, self.split, _, _ = prepare()

    def inputs(self, h):
        return {**self.base, **self.rates[h]}

    def rows(self, h, split=None):
        s = self.split if split is None else split; ok = ~np.isnan(self.y[h])
        return {k: ok & (s == k) for k in ("train", "tune", "test")}

    def matrix(self, h, rows, names, extra=None):
        f = {**self.inputs(h), **(extra or {})}
        return np.column_stack([f[n][rows] for n in names])

    def run(self, h, model=None, names=ALL, split=None, extra=None, **change):
        """Trains one model and scores it on the test months."""
        r = self.rows(h, split); X, y = self.matrix(h, r["train"], names, extra), self.y[h][r["train"]]; w = disaster_weight(np.ones(len(y)), y)
        m = model if model is not None else HistGradientBoostingClassifier(**{**params(names), **change}); t = time.time()
        m.fit(X, y, **({"logisticregression__sample_weight": w} if hasattr(m, "steps") else {"sample_weight": w})); t = time.time() - t
        a = roc_auc_score(y, m.predict_proba(X)[:, 1]); yt = self.y[h][r["test"]]; p = m.predict_proba(self.matrix(h, r["test"], names, extra))[:, 1]
        out = {"auc_train": float(a), "auc_test": float(roc_auc_score(yt, p)), "top5": top5(yt, p), "pr_auc": float(average_precision_score(yt, p)), "seconds": round(t)}
        out["gap"] = out["auc_train"] - out["auc_test"]; return out

    def final(self, h, part):
        """Chances from the saved final model."""
        b = joblib.load(f"models_divisions/{h}_with_forecast.joblib"); r = self.rows(h)[part]
        return self.y[h][r], b["calibrator"].predict_proba(logit(b["model"].predict_proba(self.matrix(h, r, b["features"]))[:, 1]))[:, 1], b


def show(title, table):
    print(f"\n{title}\n{'':34} AUC train  AUC test    gap   riskiest 5%  PR-AUC  seconds")
    for k, v in table.items():
        print(f"{k:34} {v['auc_train']:9.3f} {v['auc_test']:9.3f} {v['gap']:6.3f} {v['top5']:12.1%} {v['pr_auc']:7.4f} {v['seconds']:8d}", flush=True)


def save(name, value):
    old = json.loads(FILE.read_text()) if FILE.exists() else {}; old[name] = value; FILE.write_text(json.dumps(old, indent=1))


def axes(w=7.2, h=5.4):
    fig, a = plt.subplots(figsize=(w, h), facecolor="white"); a.spines[["top", "right"]].set_visible(False); a.grid(color="#E3EAEB", lw=.8); a.set_axisbelow(True); return fig, a


def curve(d, h):
    """Learning curve of the final settings."""
    def loss(y, p, w): p = np.clip(p, 1e-7, 1 - 1e-7); return float(np.average(-(y * np.log(p) + (1 - y) * np.log(1 - p)), weights=w))
    r = d.rows(h); X, y = d.matrix(h, r["train"], ALL), d.y[h][r["train"]]; w = disaster_weight(np.ones(len(y)), y); m = HistGradientBoostingClassifier(**params(ALL)).fit(X, y, sample_weight=w)
    k = np.random.default_rng(0).choice(len(y), min(150000, len(y)), replace=False); Xt, yt = d.matrix(h, r["tune"], ALL), d.y[h][r["tune"]]; wt = np.where(yt == 1, w[y == 1][0], 1.0); got = []
    for name, A, t, v in (("Training months", X[k], y[k], w[k]), ("Tuning months", Xt, yt, wt)):
        start = loss(t, np.full(len(t), np.average(y, weights=w)), v); got.append((name, [100.0] + [loss(t, p[:, 1], v) / start * 100 for i, p in enumerate(m.staged_predict_proba(A), 1) if i % 5 == 0]))
    fig, a = axes(); x = np.arange(0, 251, 5)
    for (n, v), c in zip(got, (GREY, BLUE)): a.plot(x, v, color=c, lw=2.8, label=n)
    a.set_xlabel("Training round"); a.set_ylabel("Error (% of the start)"); a.set_xlim(0, 250); a.legend(frameon=False); fig.tight_layout(); fig.savefig(OUT / f"learning_curve_{h}.png", dpi=200); plt.close(fig)
    save(f"curve_{h}", {n: v[-1] for n, v in got}); print(f"{h}: error at round 250", {n: round(v[-1], 1) for n, v in got})


def flood(d):
    t = {"Final settings": d.run("flood"), "Bigger trees (31 leaves)": d.run("flood", max_leaf_nodes=31, min_samples_leaf=200, l2_regularization=1),
         "Fewer rounds (50)": d.run("flood", max_iter=50), "More rounds (600)": d.run("flood", max_iter=600)}
    show("Flood model settings", t); save("flood", t); curve(d, "flood")


def landslide(d):
    r = d.base["rain_1d"]; five = np.full(r.shape, np.nan, "float32"); c = np.cumsum(np.nan_to_num(r), 0); five[5:] = c[5:] - c[:-5]
    n = ALL + ["rain_5d"]; cst = [*params(ALL)["monotonic_cst"], 1]
    t = {"Final settings": d.run("landslide"), "Simpler trees (3 leaves)": d.run("landslide", max_leaf_nodes=3, min_samples_leaf=4000, l2_regularization=300),
         "Fewer rounds (50)": d.run("landslide", max_iter=50), "New input: 5-day rain": d.run("landslide", names=n, extra={"rain_5d": five}, monotonic_cst=cst)}
    show("Landslide model settings", t); save("landslide", t); curve(d, "landslide")


def inputs(d):
    groups = {"All 21 inputs": [], "Without expected rain": D.FORECAST, "Without past disasters": ["past_rate_division", "past_rate_district"], "Without place": ["latitude", "longitude", "area_km2"]}
    for h in D.HAZARDS:
        t = {k: d.run(h, names=[n for n in ALL if n not in v]) for k, v in groups.items()}; show(f"Inputs, {h}", t); save(f"inputs_{h}", t)


def importance(d):
    """Mixes up one input at a time in the test data and sees how much worse the final flood model gets."""
    label = {"fc_rain_next_1d": "Expected rain, next day", "fc_rain_next_3d": "Expected rain, 3 days", "fc_rain_max_1d": "Expected rain, wettest day", "past_rate_division": "Past floods in the division", "past_rate_district": "Past floods in the district",
             "rain_1d": "Rain today", "rain_3d": "Rain, last 3 days", "rain_7d": "Rain, last 7 days", "rain_14d": "Rain, last 14 days", "rain_30d": "Rain, last 30 days", "rain_max_7d": "Wettest day in 7", "wetness_index": "Wetness index", "rain_hours": "Hours of rain today",
             "temp_max": "Highest temperature", "temp_min": "Lowest temperature", "wind_gust": "Wind gust", "month_sin": "Season (1)", "month_cos": "Season (2)", "latitude": "Latitude", "longitude": "Longitude", "area_km2": "Area"}
    y, _, b = d.final("flood", "test"); X = d.matrix("flood", d.rows("flood")["test"], b["features"]); full = top5(y, b["model"].predict_proba(X)[:, 1]); rng = np.random.default_rng(0); drop = {}
    for i, n in enumerate(b["features"]):
        keep = X[:, i].copy(); X[:, i] = rng.permutation(keep); drop[n] = (full - top5(y, b["model"].predict_proba(X)[:, 1])) * 100; X[:, i] = keep
    best = sorted(drop, key=drop.get, reverse=True)[:6][::-1]; fig, a = axes(7.2, 5.0); a.grid(axis="y", visible=False); a.barh([label[n] for n in best], [drop[n] for n in best], color=BLUE, height=.62)
    for i, n in enumerate(best): a.text(drop[n] + .15, i, f"{drop[n]:.1f}", va="center")
    a.set_xlabel("Points lost when mixed up"); a.set_xlim(0, max(drop.values()) * 1.14); fig.tight_layout(); fig.savefig(OUT / "input_importance.png", dpi=200); plt.close(fig)
    save("importance", drop); print({label[k]: round(v, 1) for k, v in sorted(drop.items(), key=lambda x: -x[1])[:8]})


def splits(d):
    D.SPLIT = "random_rows"; rows = make_split(d.dates, d.y); D.SPLIT = "random_months"
    year = d.dates.year.values; g = np.where(year <= 2020, "train", np.where(year <= 2022, "tune", "test")).astype("U5"); full = g.copy()
    for c in np.where(full[1:] != full[:-1])[0] + 1: g[c - 33:c] = ""           # no storm in two parts
    g[year < 2003] = ""; years = np.repeat(g[:, None], len(d.div), 1)
    for h in D.HAZARDS:
        t = {"Random months (used)": d.run(h), "Random rows": d.run(h, split=rows), "By year (test 2023-2026)": d.run(h, split=years)}; show(f"Splits, {h}", t); save(f"splits_{h}", t)


def methods(d):
    for h in D.HAZARDS:
        t = {"Gradient boosting (used)": d.run(h), "Logistic regression": d.run(h, make_pipeline(StandardScaler(), LogisticRegression(max_iter=500))),
             "Random forest": d.run(h, RandomForestClassifier(100, max_depth=14, min_samples_leaf=50, max_samples=.15, n_jobs=-1, random_state=1))}
        show(f"Methods, {h}", t); save(f"methods_{h}", t)


def alerts(d):
    y0, p0, _ = d.final("flood", "tune"); y, p, b = d.final("flood", "test"); t = {}
    for share in (.005, .01, .02):
        a = p >= np.quantile(p0, 1 - share); t[f"{share:.1%}"] = {"alerts": int(a.sum()), "right": float(y[a].mean()), "caught": float(y[a].sum() / y.sum())}
        print(f"amber for the riskiest {share:.1%}: {t[f'{share:.1%}']}")
    a = p >= b["levels"]["amber"]; c = {"hit": int((a & (y == 1)).sum()), "false_alarm": int((a & (y == 0)).sum()), "missed": int((~a & (y == 1)).sum()), "correct_safe": int((~a & (y == 0)).sum())}
    save("alerts", {"amber_share": t, "confusion": c}); print(c)
    fig, x = plt.subplots(figsize=(7.2, 5.4), facecolor="white"); x.set_xlim(0, 2); x.set_ylim(0, 2); x.axis("off")
    for (i, j, k, n, col, ink) in ((0, 1, "hit", "Flood found", BLUE, "white"), (1, 1, "false_alarm", "False alarm", "#F3D9C2", INK), (0, 0, "missed", "Flood missed", "#F3D9C2", INK), (1, 0, "correct_safe", "Correctly safe", "#DCE7E9", INK)):
        x.add_patch(plt.Rectangle((i + .02, j + .02), .96, .96, color=col)); x.text(i + .5, j + .56, f"{c[k]:,}", ha="center", va="center", fontsize=32, color=ink, weight="bold"); x.text(i + .5, j + .28, n, ha="center", va="center", fontsize=20, color=ink)
    for i, s in enumerate(("Flood", "No flood")): x.text(i + .5, 2.05, s, ha="center", fontsize=20, weight="bold")
    for j, s in enumerate(("No alert", "Alert")): x.text(-.05, j + .5, s, ha="center", va="center", rotation=90, fontsize=20, weight="bold")
    fig.tight_layout(); fig.savefig(OUT / "confusion_matrix.png", dpi=200, bbox_inches="tight"); plt.close(fig)
    v = d.inputs("flood")["fc_rain_next_3d"][d.rows("flood")["test"]]; fig, x = axes()
    for s, col, n in ((v, GREY, "Rain rule"), (p, BLUE, "Nimithi")):
        q, r, _ = precision_recall_curve(y, s); m = r > .02; x.plot(r[m] * 100, q[m] * 100, color=col, lw=2.8, label=n)
    for n, col in (("yellow", "#F0C54A"), ("amber", ORANGE), ("red", "#8E1B1B")):
        a = p >= b["levels"][n]; x.plot(y[a].sum() / y.sum() * 100, y[a].mean() * 100, "o", ms=11, color=col, mec="white", mew=1.5, label=f"{n.capitalize()} level", zorder=4)
    x.set_xlabel("Flood days caught (%)"); x.set_ylabel("Alerts that were right (%)"); x.set_ylim(0); x.legend(frameon=False); fig.tight_layout(); fig.savefig(OUT / "precision_recall.png", dpi=200); plt.close(fig)


if __name__ == "__main__":
    parts = {"flood": flood, "landslide": landslide, "inputs": inputs, "importance": importance, "splits": splits, "methods": methods, "alerts": alerts}; ask = sys.argv[1:] or list(parts)
    if set(ask) - set(parts): raise SystemExit("Choose from: " + ", ".join(parts))
    data = Data()
    for a in ask: parts[a](data)
    print(f"\nSaved in {OUT.resolve()}")
