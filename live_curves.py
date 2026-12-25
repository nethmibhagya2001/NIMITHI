"""Live learning curves for: python train_divisions.py --live
Opens a window that updates every few rounds, prints the same numbers in the terminal,
and saves learning_curves_live.png. If no window can open, the PNG is still updated."""
import numpy as np
import matplotlib
import matplotlib.pyplot as plt
from sklearn.ensemble import HistGradientBoostingClassifier

STEP = 10                    # update the picture every 10 rounds
BLUE, ORANGE, INK, GRID = "#257de0", "#f47230", "#666666", "#e7e7e7"


def loss(y, p, w):
    p = np.clip(p, 1e-7, 1 - 1e-7)
    return float(np.average(-(y * np.log(p) + (1 - y) * np.log(1 - p)), weights=w))


def top5(y, p):
    k = np.argsort(-p)[: int(0.05 * len(p))]
    return float(y[k].sum() / y.sum() * 100)


class LiveCurves:
    def __init__(self, hazards, rounds, file="learning_curves_live.png"):
        self.file, self.rounds, self.closed = file, rounds, False
        try:
            self.fig, ax = plt.subplots(len(hazards), 2, figsize=(11, 3.7 * len(hazards)), squeeze=False)
        except Exception:                       # no screen available
            plt.switch_backend("Agg")
            self.fig, ax = plt.subplots(len(hazards), 2, figsize=(11, 3.7 * len(hazards)), squeeze=False)
        self.window = matplotlib.get_backend().lower() not in ("agg", "module://matplotlib_inline.backend_inline")
        if not self.window:
            print(f"No window available here. Open {file} to follow the curves.")
        self.fig.canvas.mpl_connect("close_event", lambda e: setattr(self, "closed", True))
        self.ax = dict(zip(hazards, ax)); self.line = {}
        for h, (a, b) in self.ax.items():
            a.set_title(f"{h.capitalize()}: error (lower is better)", loc="left"); b.set_title(f"{h.capitalize()}: disaster days found in riskiest 5%", loc="left")
            self.line[h] = (a.plot([], [], color=BLUE, lw=2, label="Training")[0], a.plot([], [], color=ORANGE, lw=2, label="Tuning")[0],
                            b.plot([], [], color=ORANGE, lw=2)[0], a.axvline(1, color=INK, ls="--", lw=1, label="Best round"))
            a.legend(frameon=False, loc="upper right"); a.set_ylabel("% of starting error"); b.set_ylabel("% found, tuning data"); b.set_ylim(0, 100)
            for x in (a, b):
                x.set_xlim(0, rounds); x.set_xlabel("Training round"); x.grid(color=GRID, lw=0.8); x.set_axisbelow(True); x.spines[["top", "right"]].set_visible(False)
        self.fig.tight_layout()
        if self.window:
            plt.show(block=False)
        self.refresh()

    def refresh(self):
        if self.window and not self.closed:
            self.fig.canvas.draw_idle(); self.fig.canvas.flush_events()
        else:
            self.fig.savefig(self.file, dpi=90)

    def fit(self, hazard, params, X, y, w, Xt, yt, boost):
        """One normal training run. scikit-learn calls watch() after every round; it only looks,
        so the finished model is the same as without --live."""
        k = np.random.default_rng(0).choice(len(y), min(60000, len(y)), replace=False); nt = len(yt)   # enough to draw the training line
        ys, ws, wt = y[k], w[k], np.where(yt == 1, boost, 1.0)
        base = float(np.average(y, weights=w)); s0 = loss(ys, np.full(len(ys), base), ws); t0 = loss(yt, np.full(nt, base), wt)
        R, tr, tu, fo = [0], [100.0], [100.0], [np.nan]; calls = [0]
        print(f"\n{hazard.upper()}\n round   training   tuning   found in top 5%", flush=True)

        def watch(model, data, truth, **_):
            if len(truth) != nt + len(k):            # scikit-learn's own small training sample
                return 0.0
            n = calls[0]; calls[0] += 1
            if n and (n % STEP == 0 or n == params["max_iter"]):
                p = model.predict_proba(data)[:, 1]; q = p[:nt]
                R.append(n); tr.append(loss(ys, p[nt:], ws) / s0 * 100); tu.append(loss(yt, q, wt) / t0 * 100); fo.append(top5(yt, q))
                print(f"{n:6d}   {tr[-1]:7.1f}%  {tu[-1]:6.1f}%   {fo[-1]:6.1f}%", flush=True)
                self.draw(hazard, R, tr, tu, fo)
            return 0.0

        m = HistGradientBoostingClassifier(**{**params, "early_stopping": True, "scoring": watch, "n_iter_no_change": params["max_iter"] + 1})
        m.fit(X, y, sample_weight=w, X_val=np.vstack([Xt, X[k]]), y_val=np.concatenate([yt, ys]), sample_weight_val=np.ones(nt + len(k)))
        m.set_params(early_stopping=False, scoring="loss"); vars(m).pop("_scorer", None)      # so the model can be saved
        rise = tu[-1] - min(tu)
        print(f"Best round {R[int(np.argmin(tu))]}. " + ("Tuning error stayed level: healthy." if rise < 1.5 else f"Tuning error rose {rise:.1f} points after it: overfitting."))
        return m

    def draw(self, hazard, R, tr, tu, fo):
        a = self.ax[hazard][0]; l1, l2, l3, best = self.line[hazard]
        l1.set_data(R, tr); l2.set_data(R, tu); l3.set_data(R, fo); k = R[int(np.argmin(tu))]; best.set_xdata([k, k])
        a.set_ylim(max(0, min(tr + tu) - 5), max(tr + tu) + 3)
        self.fig.suptitle(f"Training {hazard}: round {R[-1]} of {self.rounds}", x=0.01, ha="left", fontweight="bold"); self.fig.tight_layout(); self.refresh()

    def finish(self):
        self.fig.suptitle("Training finished", x=0.01, ha="left", fontweight="bold"); self.refresh(); self.fig.savefig(self.file, dpi=90)
        print(f"\nCurves saved to {self.file}")
        if self.window and not self.closed:
            print("Close the window to end."); plt.show()
