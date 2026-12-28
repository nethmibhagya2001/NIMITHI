"""Version 2, test 1: the same model, tested by years, with better scores.

    python version2/year_test.py          about 15 minutes; open version2/results/year_test.html

later years   trained on 2003-2020, limits set on 2021-2022, tested on 2023-2026 (closest to real use)
year blocks   every block of about four years is tested by a model that never saw it (more disasters, steadier result)"""
import base64, io, json
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import precision_recall_curve
import common2 as C
from common2 import D

NAMES = {"with_forecast": D.PAST + D.FORECAST, "past_only": D.PAST}
RULE = {"with_forecast": "fc_rain_next_3d", "past_only": "rain_3d"}


def join(parts):
    return {k: np.concatenate([p[k] for p in parts]) for k in ("y", "p", "day", "div", "rule", "yellow", "amber", "red")}


def one(f, y, day, version):
    r = C.fit_predict(f, y, day, NAMES[version]); r["rule"] = f[RULE[version]][r["day"], r["div"]]
    for k, cut in r["levels"].items():
        r[k] = r["p"] >= cut
    return r


def summary(r, hazard):
    y, p = r["y"], r["p"]; out = {"cases": len(y), "disaster_days": int(y.sum()), "model": C.scores(y, p), "ranges": C.ranges(y, r["day"], {"model": p, "rule": r["rule"]})}
    out["rule"] = {"pr_auc": float(C.average_precision_score(y, r["rule"])), "top5": C.top_share(y, r["rule"])}
    out["levels"] = {k: {"alerts": int(r[k].sum()), "precision": float(y[r[k]].mean()) if r[k].any() else None, "recall": float(y[r[k]].sum() / y.sum())}
                     for k in ("yellow", "amber", "red") if not (k == "red" and hazard in D.NO_RED)}
    edges = np.unique(np.quantile(p, [0, .5, .8, .9, .95, .975, .99, .995, .998, 1])); b = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, len(edges) - 2)
    out["calibration"] = [{"cases": int((b == k).sum()), "said": float(p[b == k].mean()), "happened": float(y[b == k].mean())} for k in range(len(edges) - 1)]
    return out


def picture(draw):
    fig, ax = plt.subplots(1, 2, figsize=(9.2, 3.7), facecolor="white")
    for a, h in zip(ax, D.HAZARDS):
        draw(a, h); a.set_title(h.capitalize() + "s", loc="left", fontsize=11); a.grid(color="#E3E8E8", lw=.7); a.set_axisbelow(True)
        for s in ("top", "right"): a.spines[s].set_visible(False)
    fig.tight_layout(); b = io.BytesIO(); fig.savefig(b, dpi=140); plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def main():
    div, ev, y, rates, base = C.load(); res, keep = {}, {}
    for h in D.HAZARDS:
        f = {**base, **rates[h]}; res[h] = {}
        for v in NAMES:
            later = one(f, y[h], C.by_years(C.LATER), v); res[h][f"later_{v}"] = {**summary(later, h), "auc_train": later["auc_train"], "auc_test": later["auc_test"]}
            turns = [one(f, y[h], C.by_years(C.block_parts(k)), v) for k in range(len(C.BLOCKS))]
            allp = join(turns); res[h][f"blocks_{v}"] = {**summary(allp, h), "each": [
                {"years": f"{a}-{b}", "disaster_days": int(t["y"].sum()), "top5": C.top_share(t["y"], t["p"]), "rule_top5": C.top_share(t["y"], t["rule"]),
                 "pr_auc": C.scores(t["y"], t["p"])["pr_auc"]} for (a, b), t in zip(C.BLOCKS, turns)]}
            if v == "with_forecast": keep[h] = allp
            for t in ("later", "blocks"):
                s = res[h][f"{t}_{v}"]; print(f"{h:9} {t:6} {v:13} riskiest 5% finds {s['model']['top5']:.0%} (rain rule {s['rule']['top5']:.0%})   PR-AUC {s['model']['pr_auc']:.3f} (rule {s['rule']['pr_auc']:.3f})   Brier {s['model']['brier']:.5f}", flush=True)
    (C.OUT / "year_test.json").write_text(json.dumps(res, indent=1))

    def pr(a, h):
        k = keep[h]
        for p, c, n in ((k["rule"], "#8A9A9E", "Rain rule"), (k["p"], "#0E5A6B", "Nimithi")):
            q, r, _ = precision_recall_curve(k["y"], p); m = r > .01; a.plot(r[m] * 100, q[m] * 100, color=c, lw=2, label=n)
        a.set_xlabel("Disaster days caught (%)"); a.set_ylabel("Alerts that are right (%)"); a.set_ylim(0); a.legend(frameon=False)

    def cal(a, h):
        c = res[h]["blocks_with_forecast"]["calibration"]; s = [x["said"] * 100 for x in c]; o = [x["happened"] * 100 for x in c]; top = max(s + o) * 1.08
        a.plot([0, top], [0, top], color="#8A9A9E", lw=1.2, ls="--", label="Perfect"); a.plot(s, o, color="#0E5A6B", marker="o", lw=2, label="Nimithi")
        a.set_xlabel("Chance the model gave (%)"); a.set_ylabel("How often it happened (%)"); a.legend(frameon=False)

    write_page(res, picture(pr), picture(cal))


def write_page(res, pr, cal):
    pc = lambda v, d=0: "–" if v is None else f"{v * 100:.{d}f}%"; rg = lambda q: f"{q[0] * 100:.0f} to {q[1] * 100:.0f}%"; H = {"flood": "Floods", "landslide": "Landslides"}
    tab = lambda head, rows: "<div class=s><table><tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>"
    T = {"later": "Later years, 2023–2026", "blocks": "Year blocks, 2003–2026"}; main_, sc, lev, each = [], [], [], []
    for h in D.HAZARDS:
        for t in T:
            r = res[h][f"{t}_with_forecast"]; m, u, g = r["model"], r["rule"], r["ranges"]
            main_.append([H[h], T[t], f"{r['disaster_days']:,}", f"<b>{pc(m['top5'])}</b> ({rg(g['model']['top5'])})", pc(u["top5"]), "Yes" if g["difference"]["top5"][0] > 0 else "Not certain", pc(res[h][f"{t}_past_only"]["model"]["top5"])])
            sc.append([H[h], T[t], f"{m['pr_auc']:.3f}", f"{u['pr_auc']:.3f}", f"{m['by_chance']:.4f}", f"{m['brier']:.5f}", f"{m['brier_skill']:.3f}", f"{m['roc_auc']:.3f}", "Yes" if g["difference"]["pr_auc"][0] > 0 else "Not certain"])
            lev += [[H[h], T[t], k, f"{x['alerts']:,}", pc(x["precision"], 1), pc(x["recall"], 1)] for k, x in r["levels"].items()]
        each += [[H[h], e["years"], f"{e['disaster_days']:,}", pc(e["top5"]), pc(e["rule_top5"]), f"{e['pr_auc']:.3f}"] for e in res[h]["blocks_with_forecast"]["each"]]
    css = "body{font:16px/1.55 'Segoe UI',sans-serif;color:#14303A;max-width:920px;margin:32px auto;padding:0 18px}h2{margin-top:38px}table{border-collapse:collapse;width:100%;font-size:14.5px;font-variant-numeric:tabular-nums}td,th{padding:7px 12px 7px 0;border-bottom:1px solid #C3D1D5;text-align:left;vertical-align:top}.s{overflow-x:auto}img{width:100%}p{max-width:70ch}"
    (C.OUT / "year_test.html").write_text(f"""<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Nimithi: test by years</title><style>{css}</style>
<h1>Nimithi: test by years</h1><p>The same model as version 1, trained again without the years it is tested on. {C.GAP} days are left out where two parts meet, so one storm cannot be in both.</p>
<h2>Disaster days found in the riskiest 5%</h2>{tab(["Hazard", "Test", "Disaster days", "Nimithi (95% range)", "Rain rule", "Better than the rule?", "Without future rain"], main_)}
<p>The range shows how much the result could change with other storms. A wide range means few disasters in the test. “Not certain” means that the difference could be luck.</p><p>Year blocks join the results of six separately trained models, whose risk scales differ a little. This makes the joined result lower than most single blocks, which are listed at the end.</p>
<h2>Main scores</h2>{tab(["Hazard", "Test", "PR-AUC", "PR-AUC, rain rule", "PR-AUC, by chance", "Brier", "Brier skill", "ROC-AUC", "PR-AUC better than the rule?"], sc)}
<p>PR-AUC is the main score: higher is better. Compare it only inside one row, because it also rises when disasters are more common in the test years. A lower Brier score is better. Brier skill compares it with always giving the average chance: 0 is no better, 1 is perfect. It is calculated in the same way as R².</p><img alt="Precision-recall curves, year blocks" src="{pr}">
<h2>Alert levels</h2>{tab(["Hazard", "Test", "Level or higher", "Alerts", "Were right", "Disaster days caught"], lev)}
<h2>Can the chance be trusted?</h2><p>Points on the dashed line mean that the chance matches what happened. Above the line, the model is too careful; below it, too alarmed.</p><img alt="Calibration curves, year blocks" src="{cal}">
<h2>Each block of years</h2>{tab(["Hazard", "Years tested", "Disaster days", "Nimithi, riskiest 5%", "Rain rule, riskiest 5%", "PR-AUC"], each)}
<p>All tests use rain that really fell in place of a forecast. “Without future rain” uses only past rain. Real use should fall between the two. The model settings were chosen earlier with months from all years, so these tests are strict about the training data but not about the settings.</p></html>""", encoding="utf8")
    print("Saved", C.OUT / "year_test.html")


if __name__ == "__main__":
    main()
