"""Version 2, test 2: are the disaster dates recorded late?

    python version2/date_check.py          about 5 minutes; open version2/results/date_check.html

1. Looks at the rain around each recorded date. If records were a day late, the rain would peak a day before them.
2. Moves the DesInventar landslides one day earlier, trains again, and checks if the model gets better."""
import base64, io, json
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import common2 as C
from common2 import D

NAMES = D.PAST + D.FORECAST; OFF = range(-7, 5)


def earlier(ev):
    m = (ev["hazard"] == "landslide") & (ev["source"] == "DesInventar")
    for c in ("start_date", "end_date"):
        ev.loc[m, c] -= pd.Timedelta(days=1)
    return ev


def rain_around(ev, div, rain):
    normal = pd.DataFrame(rain).groupby(C.DATES.month).transform("mean").to_numpy(); pos = {d: i for i, d in enumerate(div["division_id"])}; out = {}
    e = ev[ev["quality"] == "good"].assign(group=lambda x: np.where(x["source"] == "DesInventar", "DesInventar", "DMC"))
    for (h, s), g in e.groupby(["hazard", "group"]):
        i = (g["start_date"] - C.DATES[0]).dt.days.values; j = g["division_id"].map(pos).values; ok = (i > 10) & (i < len(rain) - 6); i, j = i[ok], j[ok]
        extra = np.stack([rain[i + k, j] - normal[i + k, j] for k in OFF]); day = np.unique(i, return_inverse=True)[1]; rng = np.random.default_rng(1)
        # one storm hits many divisions on one day, so draw whole days again and again
        n = day.max() + 1; tot = np.stack([np.bincount(day, weights=x, minlength=n) for x in extra]); cnt = np.bincount(day, minlength=n)
        w = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(1000)]); best = (tot @ w.T / (cnt @ w.T)).argmax(0)
        out[f"{h}, {s}"] = {"records": len(i), "dates": int(n), "extra_rain": [float(v) for v in extra.mean(1)], "peak_day": int(OFF[int(extra.mean(1).argmax())]),
                            "peak_sure": {int(OFF[k]): float((best == k).mean()) for k in np.unique(best)}}
    return out


def predictions(change):
    """Year-block predictions on a days x divisions grid, and the answers used."""
    div, ev, y, rates, base = C.load(change); f = {**base, **rates["landslide"]}; grid = np.full(y["landslide"].shape, np.nan)
    for k in range(len(C.BLOCKS)):
        r = C.fit_predict(f, y["landslide"], C.by_years(C.block_parts(k)), NAMES); grid[r["day"], r["div"]] = r["p"]
    return grid, y["landslide"], div, ev, base["rain_1d"]


def main():
    now, y_now, div, ev, rain = predictions(None); res = {"rain": rain_around(ev, div, rain), "shift": {}}
    new, y_new, *_ = predictions(earlier); both = ~np.isnan(now) & ~np.isnan(new) & ~np.isnan(y_now) & ~np.isnan(y_new); day = np.where(both)[0]
    for name, y in (("recorded dates", y_now[both]), ("dates one day earlier", y_new[both])):
        g = C.ranges(y, day, {"model": new[both], "rule": now[both]})
        res["shift"][name] = {"now": C.scores(y, now[both]), "earlier": C.scores(y, new[both]), "difference": g["difference"]}
    (C.OUT / "date_check.json").write_text(json.dumps(res, indent=1))
    for k, v in res["rain"].items(): print(f"{k:24} {v['records']:5} records, rain peaks on day {v['peak_day']:+d}   {v['peak_sure']}")
    for k, v in res["shift"].items(): print(f"scored on {k}: riskiest 5% {v['now']['top5']:.1%} -> {v['earlier']['top5']:.1%}  range of change {np.round(v['difference']['top5'], 3)}; PR-AUC {v['now']['pr_auc']:.4f} -> {v['earlier']['pr_auc']:.4f} {np.round(v['difference']['pr_auc'], 4)}")

    fig, ax = plt.subplots(2, 2, figsize=(9.2, 5.6), sharex=True, facecolor="white")
    for a, (k, v) in zip(ax.ravel(), sorted(res["rain"].items())):
        a.bar(list(OFF), v["extra_rain"], width=.8, color=["#0E5A6B" if o == v["peak_day"] else "#A9BFC6" for o in OFF]); a.axhline(0, color="#8A9A9E", lw=1)
        a.set_title(f"{k[0].upper()}{k[1:]} ({v['records']:,} records)", loc="left", fontsize=10.5); a.set_xticks(list(OFF)); a.tick_params(labelbottom=True); a.set_ylabel("mm above normal")
        for s in ("top", "right"): a.spines[s].set_visible(False)
    for a in ax[1]: a.set_xlabel("Days from the recorded date (0 = that day)")
    fig.tight_layout(); b = io.BytesIO(); fig.savefig(b, dpi=140); img = base64.b64encode(b.getvalue()).decode()
    pc = lambda v: f"{v * 100:.1f}%"; sg = lambda q: f"{q[0] * 100:+.1f} to {q[1] * 100:+.1f} points"
    rows = "".join(f"<tr><td>{k.capitalize()}<td>{pc(v['now']['top5'])}<td>{pc(v['earlier']['top5'])}<td>{sg(v['difference']['top5'])}<td>{v['now']['pr_auc']:.4f}<td>{v['earlier']['pr_auc']:.4f}</tr>" for k, v in res["shift"].items())
    css = "body{font:16px/1.55 'Segoe UI',sans-serif;color:#14303A;max-width:920px;margin:32px auto;padding:0 18px}table{border-collapse:collapse;width:100%;font-size:14.5px}td,th{padding:7px 12px 7px 0;border-bottom:1px solid #C3D1D5;text-align:left}img{width:100%}p{max-width:70ch}"
    (C.OUT / "date_check.html").write_text(f"""<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Nimithi: date check</title><style>{css}</style>
<h1>Nimithi: are the disaster dates late?</h1><h2>Rain around the recorded dates</h2><p>If records were usually one day late, the darkest bar would be at −1. Rain is the average above the normal for that month.</p><img alt="Rain around the recorded dates" src="data:image/png;base64,{img}">
<h2>Moving DesInventar landslides one day earlier</h2><table><tr><th>Scored on<th>Found in riskiest 5%, now<th>After moving<th>95% range of the change<th>PR-AUC, now<th>After moving</tr>{rows}</table>
<p>The change is worth keeping only if the range is above zero for both ways of scoring. Landslides can also happen a day after heavy rain, so a peak at −1 does not prove a late record.</p></html>""", encoding="utf8")
    print("Saved", C.OUT / "date_check.html")


if __name__ == "__main__":
    main()
