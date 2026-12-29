"""Pictures of the training and the tests for the report. Uses the saved models in models_divisions/.

    python report_plots.py        about 3 minutes; saves 5 pictures in results/

roc_curves.png            how well the models rank risky days, training and test months
precision_recall_both.png our models against the rain limit
confusion_matrices.png    amber alerts, right and wrong
calibration.png           the chance the models gave against what really happened
overfitting_curves.png    learning curves of a model that memorises and of the final model"""
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve
from experiments import ALL, BLUE, GREY, INK, ORANGE, OUT, Data
from train_divisions import disaster_weight, params

plt.rcParams.update({"font.size": 13, "axes.titlesize": 14, "axes.titleweight": "bold", "axes.titlelocation": "left"})
NAME = {"flood": "Floods", "landslide": "Landslides"}


def panels(h=4.6):
    fig, ax = plt.subplots(1, 2, figsize=(11, h), facecolor="white")
    for a in ax:
        a.spines[["top", "right"]].set_visible(False); a.grid(color="#E3EAEB", lw=.8); a.set_axisbelow(True)
    return fig, ax


def save(fig, name):
    fig.tight_layout(w_pad=3); fig.savefig(OUT / name, dpi=200); plt.close(fig); print("saved", OUT / name, flush=True)


def loss(y, p, w):
    p = np.clip(p, 1e-7, 1 - 1e-7); return float(np.average(-(y * np.log(p) + (1 - y) * np.log(1 - p)), weights=w))


def main():
    d = Data(); got = {h: {s: d.final(h, s) for s in ("train", "test")} for h in NAME}

    fig, ax = panels()
    for a, h in zip(ax, NAME):
        for s, c, t in (("train", GREY, "Training months"), ("test", BLUE, "Test months")):
            y, p, _ = got[h][s]; x, v, _ = roc_curve(y, p); print(h, s, "AUC", round(roc_auc_score(y, p), 3)); a.plot(x * 100, v * 100, color=c, lw=2.4, label=f"{t}, AUC {roc_auc_score(y, p):.3f}")
        a.plot([0, 100], [0, 100], color=INK, lw=1, ls="--", label="Guessing, AUC 0.500"); a.set_title(NAME[h]); a.set_xlabel("Safe days marked as risky (%)"); a.set_ylabel("Disaster days found (%)"); a.legend(frameon=False, loc="lower right")
    save(fig, "roc_curves.png")

    fig, ax = panels()
    for a, h in zip(ax, NAME):
        y, p, b = got[h]["test"]; r = d.matrix(h, d.rows(h)["test"], ["fc_rain_next_3d"])[:, 0]; top = 0
        for v, c, t in ((r, GREY, "Rain limit"), (p, BLUE, "Our model")):
            pr, re, _ = precision_recall_curve(y, v); k = re > .02; a.plot(re[k] * 100, pr[k] * 100, color=c, lw=2.4, label=f"{t}, PR-AUC {average_precision_score(y, v):.3f}"); top = max(top, pr[k].max() * 100)
        for n, c in (("yellow", "#F2C230"), ("amber", "#D06A14"), ("red", "#A8201A")):
            z = p >= b["levels"][n]
            if z.any(): a.plot(y[z].sum() / y.sum() * 100, y[z].mean() * 100, "o", ms=9, color=c, mec="white", mew=1.5, label=f"{n.capitalize()} level")
        a.set_title(NAME[h]); a.set_xlabel("Disaster days found (%)"); a.set_ylabel("Alerts that were right (%)"); a.set_ylim(0, top * 1.08); a.legend(frameon=False)
    save(fig, "precision_recall_both.png")

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.4), facecolor="white")
    for a, h in zip(ax, NAME):
        y, p, b = got[h]["test"]; z = p >= b["levels"]["amber"]; m = [[(z & (y == 1)).sum(), (z & (y == 0)).sum()], [(~z & (y == 1)).sum(), (~z & (y == 0)).sum()]]; print(h, m)
        word = [["found", "false alarms"], ["missed", "correctly safe"]]; col = [[BLUE, "#F3D9C2"], ["#F3D9C2", "#DCE6E8"]]
        for i in (0, 1):
            for j in (0, 1):
                a.add_patch(plt.Rectangle((j + .02, 1 - i + .02), .96, .96, color=col[i][j])); c = "white" if (i, j) == (0, 0) else INK
                a.text(j + .5, 1 - i + .57, f"{m[i][j]:,}", ha="center", va="center", fontsize=21, fontweight="bold", color=c); a.text(j + .5, 1 - i + .32, word[i][j], ha="center", va="center", color=c)
        one = NAME[h][:-1].lower(); a.set_xlim(0, 2); a.set_ylim(0, 2); a.set_xticks([.5, 1.5], [f"{one.capitalize()} happened", f"No {one}"]); a.set_yticks([1.5, .5], ["Alert", "No alert"]); a.xaxis.tick_top(); a.tick_params(length=0); a.spines[:].set_visible(False); a.set_title(NAME[h], pad=12)
    save(fig, "confusion_matrices.png")

    fig, ax = panels()
    for a, h in zip(ax, NAME):
        y, p, _ = got[h]["test"]; o = np.argsort(p); n = len(p); cut = [0, .5, .8, .9, .95, .98, .99, .995, .998, 1]; s, r = [], []
        for u, v in zip(cut[:-1], cut[1:]):
            k = o[int(u * n):int(v * n)]; s.append(p[k].mean() * 100); r.append(y[k].mean() * 100)
        print(h, "said", np.round(s, 2), "happened", np.round(r, 2)); m = max(s + r) * 1.08; a.plot([0, m], [0, m], color=INK, lw=1, ls="--", label="Perfect"); a.plot(s, r, "o-", color=BLUE, lw=2.4, ms=7, mec="white", label="Our model")
        a.set_title(NAME[h]); a.set_xlabel("Chance the model gave (%)"); a.set_ylabel("How often it happened (%)"); a.set_xlim(0, m); a.set_ylim(0, m); a.legend(frameon=False, loc="upper left")
    save(fig, "calibration.png")

    h = "landslide"; r = d.rows(h); X, y = d.matrix(h, r["train"], ALL), d.y[h][r["train"]]; w = disaster_weight(np.ones(len(y)), y); Xt, yt = d.matrix(h, r["tune"], ALL), d.y[h][r["tune"]]; wt = np.where(yt == 1, w[y == 1][0], 1.0)
    fig, ax = panels(); x = np.arange(0, 251, 5); low, high = 100, 100
    for a, t, change in ((ax[0], "Bigger trees: memorises", dict(max_leaf_nodes=31, min_samples_leaf=200, l2_regularization=1)), (ax[1], "Final model", {})):
        m = HistGradientBoostingClassifier(**{**params(ALL), **change}).fit(X, y, sample_weight=w)
        for A, v, q, c, n in ((X, y, w, GREY, "Training months"), (Xt, yt, wt, BLUE, "Tuning months")):
            s = loss(v, np.full(len(v), np.average(y, weights=w)), q); e = [100.0] + [loss(v, k[:, 1], q) / s * 100 for i, k in enumerate(m.staged_predict_proba(A), 1) if i % 5 == 0]
            a.plot(x, e, color=c, lw=2.4, label=n); low, high = min(low, *e), max(high, *e); print(t, n, "round 250:", round(e[-1], 1), "lowest:", round(min(e), 1), "at round", x[int(np.argmin(e))])
        print(t, "AUC", [round(roc_auc_score(v, m.predict_proba(A)[:, 1]), 3) for A, v in ((X, y), (Xt, yt), (d.matrix(h, r["test"], ALL), d.y[h][r["test"]]))])
        a.set_title(t); a.set_xlabel("Training round"); a.set_ylabel("Error (% of the start)"); a.set_xlim(0, 250); a.legend(frameon=False)
    for a in ax: a.set_ylim(low - 4, high + 3)
    save(fig, "overfitting_curves.png")


if __name__ == "__main__":
    main()
