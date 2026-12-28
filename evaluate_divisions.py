"""Is the model well trained? Makes training_report.html: open it in a browser.

    python evaluate_divisions.py         (run after train_divisions.py; takes a few minutes)

Each run also adds a line to models_divisions/history.csv, so you can see whether a change helped."""
import html, json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score as ap, roc_auc_score as auc, precision_recall_curve
import divisions_common as D
from step3_train import logit
from train_divisions import prepare, disaster_weight, error_scores, level_table, params, PARAMS, OUT

NAMES = {"fc_rain_next_3d": "Rain in next 3 days", "fc_rain_next_1d": "Rain tomorrow", "fc_rain_max_1d": "Wettest of next 3 days",
         "rain_1d": "Rain today", "rain_3d": "Rain, last 3 days", "rain_7d": "Rain, last 7 days", "rain_14d": "Rain, last 14 days",
         "rain_30d": "Rain, last 30 days", "rain_max_7d": "Wettest day of last 7", "wetness_index": "Soil wetness index",
         "rain_hours": "Hours of rain today", "temp_max": "Daily high", "temp_min": "Daily low", "wind_gust": "Wind gust",
         "month_sin": "Season (1)", "month_cos": "Season (2)", "latitude": "Latitude", "longitude": "Longitude", "area_km2": "Division size",
         "past_rate_division": "Past disasters, division", "past_rate_district": "Past disasters, district"}


# ---------- drawing ----------
def line_chart(x, series, xlab, fmt, xfmt=lambda v: f"{v:g}", zero=False, mark=None):
    W, H, L, R, T, B = 520, 270, 52, 92, 14, 40
    vals = np.concatenate([np.asarray(v, float) for _, v in series]); lo, hi = (0 if zero else vals.min()), vals.max()
    pad = (hi - lo) * 0.08 or 0.01; hi += pad; lo = 0 if zero else lo - pad
    X = lambda v: L + (v - x[0]) / (x[-1] - x[0]) * (W - L - R); Y = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)
    s = [f'<svg viewBox="0 0 {W} {H}" role="img">']
    for t in np.linspace(lo, hi - pad, 4):
        s.append(f'<line x1="{L}" x2="{W-R}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="grid"/><text x="{L-7}" y="{Y(t)+4:.1f}" text-anchor="end">{fmt(t)}</text>')
    ticks = x if len(x) <= 6 else [x[0], *[x[int(len(x) * k)] for k in (.25, .5, .75)], x[-1]]
    s += [f'<text x="{X(t):.1f}" y="{H-B+18}" text-anchor="middle">{xfmt(t)}</text>' for t in ticks]
    s.append(f'<text x="{(L+W-R)/2}" y="{H-4}" text-anchor="middle">{xlab}</text><line x1="{L}" x2="{W-R}" y1="{H-B}" y2="{H-B}" class="base"/>')
    if mark is not None:
        s.append(f'<line x1="{X(mark):.1f}" x2="{X(mark):.1f}" y1="{T}" y2="{H-B}" class="mark"/>')
    ends = []
    for k, (name, v) in enumerate(series, 1):
        s.append(f'<polyline class="l s{k}" points="{" ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in zip(x, v))}"/>')
        step = max(1, len(x) // 25)
        for a, b in list(zip(x, v))[::step]:
            dot = "" if len(x) <= 10 else ' class="hit"'
            s.append(f'<circle cx="{X(a):.1f}" cy="{Y(b):.1f}" r="{4 if len(x) <= 10 else 9}"{dot or f" class=d{k}"}><title>{name}, {xfmt(a)}: {fmt(b)}</title></circle>')
        ends.append([Y(v[-1]), name, k])
    ends.sort()
    for i in range(1, len(ends)): ends[i][0] = max(ends[i][0], ends[i-1][0] + 15)
    s += [f'<circle cx="{W-R+9}" cy="{y:.1f}" r="4" class="d{k}"/><text x="{W-R+17}" y="{y+4:.1f}" class="ink">{n}</text>' for y, n, k in ends]
    return "".join(s) + "</svg>"


def bar_chart(items, fmt):
    W, row, L = 520, 26, 185; hi = max(v for _, v in items) or 1
    s = [f'<svg viewBox="0 0 {W} {row*len(items)+6}" role="img">']
    for i, (n, v) in enumerate(items):
        w = max(v, 0) / hi * (W - L - 62); y = i * row + 5
        s.append(f'<text x="{L-8}" y="{y+13}" text-anchor="end" class="ink">{n}</text><rect x="{L}" y="{y}" width="{max(w,1):.1f}" height="17" rx="3" class="b1"><title>{n}: {fmt(v)}</title></rect><text x="{L+w+7:.1f}" y="{y+13}">{fmt(v)}</text>')
    return "".join(s) + "</svg>"


def card(title, text, body):
    return f'<section class="card"><h3>{title}</h3><p>{text}</p>{body}</section>'


def top5(y, p):
    k = np.argsort(-p)[: int(0.05 * len(p))]
    return float(y[k].sum() / y.sum())


def main():
    div, ev, dates, y, rates, base, split, sampled, weight = prepare()
    pages, summary = [], []; stamp = pd.Timestamp.now()
    for h in D.HAZARDS:
        print(f"{h}: checking"); b = joblib.load(OUT / f"{h}_with_forecast.joblib"); names = b["features"]
        if b.get("split") != D.SPLIT:
            raise SystemExit("The saved model used a different data split. Run train_divisions.py again first.")
        f = {**base, **rates[h]}; ok = ~np.isnan(y[h])
        part = {"train": ok & sampled & (split == "train"), "tune": ok & (split == "tune"), "test": ok & (split == "test")}
        X = {s: np.column_stack([f[n][m] for n in names]) for s, m in part.items()}; Y = {s: y[h][m] for s, m in part.items()}
        sw = {"train": disaster_weight(weight[part["train"]], Y["train"])}
        boost = sw["train"][Y["train"] == 1][0]
        for s in ("tune", "test"): sw[s] = np.where(Y[s] == 1, boost, 1.0)
        # tuning and test curves use every day, so their safe days have weight 1; training safe days stand for 10
        m = b["model"]
        # 1. loss after each round
        def losses(s):
            out = []
            for q in m.staged_predict_proba(X[s]):
                q = np.clip(q[:, 1], 1e-7, 1 - 1e-7); out.append(np.average(-(Y[s] * np.log(q) + (1 - Y[s]) * np.log(1 - q)), weights=sw[s]))
            return np.array(out)
        rng = np.random.default_rng(0)
        curve = {s: losses(s) for s in ("train", "tune")}; rounds = np.arange(1, len(curve["train"]) + 1); best = int(curve["tune"].argmin()) + 1
        rel = {s: v / v[0] * 100 for s, v in curve.items()}           # % of starting error, so periods are comparable
        raw = {s: m.predict_proba(X[s])[:, 1] for s in X}
        p = b["calibrator"].predict_proba(logit(raw["test"]))[:, 1]; yt = Y["test"]; rate = yt.mean()
        E = {s: error_scores(Y[s], b["calibrator"].predict_proba(logit(raw[s]))[:, 1], weight[part[s]] if s == "train" else None) for s in raw}
        ti, tj = np.where(part["test"]); LV = level_table(yt, p, b["levels"], ti * 100 + div["district"].astype("category").cat.codes.values[tj])
        plain = error_scores(yt, np.full(len(yt), rate))
        A = {"train": auc(Y["train"], raw["train"], sample_weight=weight[part["train"]]), "tune": auc(Y["tune"], raw["tune"]), "test": auc(yt, raw["test"])}
        # 2. more data
        month = (dates.year.values * 12 + dates.month.values)[np.where(part["train"])[0]]; months = np.unique(month); shares = [0.1, 0.25, 0.5, 0.75, 1.0]; got = []
        for sh in shares:
            r = []
            for seed in range(1 if sh == 1 else 3):
                keep = np.isin(month, np.random.default_rng(seed).choice(months, max(3, int(len(months) * sh)), replace=False))
                q = raw["test"] if sh == 1 else HistGradientBoostingClassifier(**params(names)).fit(X["train"][keep], Y["train"][keep], sample_weight=sw["train"][keep]).predict_proba(X["test"])[:, 1]
                r.append(top5(yt, q))
            got.append(float(np.mean(r)))
        # 3. alerts
        al = p >= b["levels"]["amber"]; tp, fp = int((al & (yt == 1)).sum()), int((al & (yt == 0)).sum()); fn, tn = int((~al & (yt == 1)).sum()), int((~al & (yt == 0)).sum())
        rec, prec = tp / (tp + fn), tp / max(tp + fp, 1); acc = (tp + tn) / len(yt); f1 = 2 * tp / max(2 * tp + fp + fn, 1); bal = (rec + tn / (tn + fp)) / 2
        AP = float(ap(yt, p)); rule = f["fc_rain_next_3d"][part["test"]]; T5, R5 = top5(yt, p), top5(yt, rule)
        # 4. what it relies on: how much the test score falls when one input is shuffled
        idx = np.concatenate([np.where(yt == 1)[0], rng.choice(np.where(yt == 0)[0], 40000, replace=False)]); full = auc(yt[idx], raw["test"][idx]); imp = []
        for k, n in enumerate(names):
            Z = X["test"][idx].copy(); Z[:, k] = rng.permutation(Z[:, k]); imp.append((NAMES.get(n, n), full - auc(yt[idx], m.predict_proba(Z)[:, 1])))
        imp.sort(key=lambda t: -t[1])
        # 5. honest chances, by equal groups of risk
        q = pd.qcut(pd.Series(p).rank(method="first"), [0, .5, .8, .9, .95, .99, 1], labels=["Lowest half", "50-80%", "80-90%", "90-95%", "95-99%", "Top 1%"])
        cal = pd.DataFrame({"g": q, "p": p, "y": yt}).groupby("g", observed=True).agg(said=("p", "mean"), real=("y", "mean"), days=("y", "size")); ratio = p.mean() / rate
        yr = pd.DataFrame({"yr": dates.year.values[np.where(part["test"])[0]], "y": yt, "p": p})
        years = [(int(k), int(g.y.sum()), auc(g.y, g.p), top5(g.y.values, g.p.values)) for k, g in yr.groupby("yr") if g.y.sum() >= 10]
        # verdicts
        worse = rel["tune"][-1] - rel["tune"].min(); gain = got[-1] - got[2]; gapA = A["train"] - A["test"]
        V = [("good" if T5 > R5 * 1.15 else "warn" if T5 > R5 else "bad", "Has it learned?", f"It finds {T5:.0%} of disaster days in its riskiest 5%. A simple rain limit finds {R5:.0%}, and guessing finds 5%."),
             ("good" if gapA < .04 else "warn" if gapA < .1 else "bad", "Is it memorising (overfitting)?", f"Ranking score: {A['train']:.3f} on training data, {A['test']:.3f} on the test data. A gap under 0.04 is healthy; over 0.10 means memorising."),
             ("good" if worse < 1.5 else "warn" if worse < 6 else "bad", "Was it trained for the right time?", f"Error on the tuning data was lowest at round {best} of {len(rounds)}" + (" and stayed about level after that." if worse < 1.5 else f", then rose by {worse:.1f} points. Fewer rounds may be better.")),
             ("warn" if gain > .02 else "good", "Would more data help?", f"Going from half to all of the training data changed the result by {gain*100:+.0f} points" + (", so more records should still help." if gain > .02 else ". It has levelled off, so better inputs matter more than more of the same rows.")),
             ("good" if .67 < ratio < 1.5 else "warn" if .4 < ratio < 2.5 else "bad", "Are its chances honest?", f"Its average chance is {p.mean():.2%}; the real rate was {rate:.2%}."),
             ("good" if rec > .6 and prec > .3 else "warn" if rec > .4 and prec > .08 else "bad", "Are its alerts good enough?", f"Alerts catch {rec:.0%} of disaster days, and {prec:.1%} of alerts are right.")]
        icon = {"good": "✓ Good", "warn": "! Watch", "bad": "✕ Weak"}
        verdict = "".join(f'<tr><td><span class="tag {c}">{icon[c]}</span></td><th>{t}</th><td>{x}</td></tr>' for c, t, x in V)
        tile = lambda v, l, n: f'<div class="tile"><b>{v}</b><span>{l}</span><small>{n}</small></div>'
        P0 = lambda v: f"{v:.0f}%"; Pc = lambda v: f"{v:.0%}"
        few = f'<p class="note">Only {int(yt.sum())} disaster days in the test data, so these results can shift a lot with a few events.</p>' if yt.sum() < 300 else ""
        pages.append(f'''<article><h2>{h.capitalize()}s</h2>{few}<table class="verdict">{verdict}</table>
<div class="tiles">{tile(f"{acc:.2%}", "Accuracy", f"Always saying safe scores {1-rate:.2%}")}{tile(f"{rec:.0%}", "Caught (recall)", "Disaster days with an alert")}{tile(f"{prec:.1%}", "Right alerts (precision)", "Alerts followed by a disaster")}{tile(f"{A['test']:.3f}", "Ranking score (AUC)", "0.5 is guessing, 1 is perfect")}{tile(f"{f1:.3f}", "F1", "Balance of the two before it")}{tile(f"{AP:.3f}", "PR-AUC", f"Guessing scores {rate:.4f}")}</div>
<div class="grid2">{card("Learning curve: training rounds", "Error as % of its starting value; lower is better. If tuning rises while training falls, the model is memorising. The dashed line is the best round.", line_chart(rounds, [("Training", rel["train"]), ("Tuning", rel["tune"])], "Training round", P0, mark=best))}
{card("Learning curve: amount of data", "Disaster days found in the riskiest 5% of test days. Still climbing at the right means more data would help.", line_chart([s*100 for s in shares], [("Found", got)], "Share of training months used", Pc, lambda v: f"{v:.0f}%", zero=True))}
{card("Alerts on the test data", "Each cell counts division-days at amber level or higher.", f'<table class="cm"><tr><td></td><th>Disaster came</th><th>No disaster</th></tr><tr><th>Alert</th><td><b>{tp:,}</b>caught</td><td><b>{fp:,}</b>false alarms</td></tr><tr><th>No alert</th><td><b>{fn:,}</b>missed</td><td><b>{tn:,}</b>correctly quiet</td></tr></table>')}
{card("MAE, RMSE and R²", "Error of the predicted chance (0 to 1) against what happened (0 or 1). Lower MAE and RMSE are better; R² of 1 is perfect and 0 is no better than always giving the average. Because disasters are rare, MAE and RMSE are always small here, so R² tells you more.", '<table class="t"><tr><th>Data</th><th>MAE</th><th>RMSE</th><th>R²</th></tr>' + "".join(f"<tr><td>{n}</td><td>{e['mae']:.4f}</td><td>{e['rmse']:.4f}</td><td>{round(e['r2'], 3) + 0.0:.3f}</td></tr>" for n, e in (("Training", E["train"]), ("Tuning", E["tune"]), ("Test", E["test"]), ("Test, always the average", plain))) + "</table>")}
{card("Alert levels", "Counting that level or higher. A stricter level gives fewer false alarms but misses more. The third column also accepts a disaster elsewhere in the same district.", '<table class="t"><tr><th>Level</th><th>Alerts</th><th>Right</th><th>Right for district</th><th>Caught</th></tr>' + "".join(f"<tr><td>{k.capitalize()}</td><td>{v['alerts']:,}</td><td>{v['right'] or 0:.1%}</td><td>{v['right_in_district'] or 0:.1%}</td><td>{v['caught']:.0%}</td></tr>" for k, v in LV.items() if v["alerts"]) + "</table>")}
{card("What it relies on", "How much the ranking score falls when one input is scrambled.", bar_chart(imp[:8], lambda v: f"{v:.3f}"))}
{card("Are the chances honest?", "The two numbers in each row should be close.", '<table class="t"><tr><th>Risk group</th><th>Model said</th><th>Really happened</th></tr>' + "".join(f"<tr><td>{i}</td><td>{r.said:.2%}</td><td>{r.real:.2%}</td></tr>" for i, r in cal.iterrows()) + "</table>")}
{card("Year by year", "Test days only. A steady score means it holds up over time. Years with fewer than 10 disaster days are left out.", '<table class="t"><tr><th>Year</th><th>Disaster days</th><th>AUC</th><th>Found in top 5%</th></tr>' + "".join(f"<tr><td>{a}</td><td>{n:,}</td><td>{u:.3f}</td><td>{t:.0%}</td></tr>" for a, n, u, t in years) + "</table>")}</div></article>''')
        summary.append({"time": stamp.strftime("%Y-%m-%d %H:%M"), "hazard": h, "split": D.SPLIT, "mae": E["test"]["mae"], "rmse": E["test"]["rmse"], "r2": E["test"]["r2"], "accuracy": acc, "recall": rec, "precision": prec, "f1": f1, "auc_train": A["train"], "auc_test": A["test"], "pr_auc": AP, "found_top5pct": T5, "simple_rule_top5pct": R5, "best_round": best, "tune_error_rise": worse, "balanced_accuracy": bal})
        print("  " + "\n  ".join(f"[{icon[c]}] {t} {x}" for c, t, x in V)); print("  more data:", dict(zip(shares, np.round(got, 3))), "years:", [(a, n, round(u, 3), round(t, 2)) for a, n, u, t in years])
    css = """:root{--p:#f9f9f9;--s:#fff;--i:#191919;--m:#666;--g:#e7e7e7;--b:#c2c2c2;--c1:#257de0;--c2:#f47230}@media(prefers-color-scheme:dark){:root{--p:#0b0b0b;--s:#191919;--i:#efefef;--m:#9c9c9c;--g:#303030;--b:#474747;--c1:#338ced;--c2:#e76624}}
*{box-sizing:border-box}body{margin:0;background:var(--p);color:var(--i);font:16px/1.5 system-ui,sans-serif}main{max-width:1120px;margin:auto;padding:32px 20px 60px}h1{font-size:28px;margin:0 0 4px}h2{font-size:23px;margin:44px 0 12px}h3{font-size:16px;margin:0}p{color:var(--m);margin:4px 0 12px;font-size:14px;max-width:75ch}
.card,.tile,.verdict{background:var(--s);border:1px solid var(--g);border-radius:10px}.card{padding:18px;min-width:0}.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,430px),1fr));gap:16px}.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:16px 0}.tile{padding:14px}.tile b{display:block;font-size:26px;font-weight:600}.tile span{display:block;font-size:14px}.tile small{color:var(--m);font-size:12.5px}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}.verdict{border-collapse:separate;border-spacing:0;overflow:hidden}.verdict td,.verdict th{padding:10px 14px;text-align:left;vertical-align:top;border-bottom:1px solid var(--g)}.verdict th{width:27%}.verdict tr:last-child>*{border:0}.verdict td:first-child{width:96px}.t td,.t th{padding:7px 4px;border-bottom:1px solid var(--g);text-align:right}.t :first-child{text-align:left}.cm td,.cm th{padding:14px 10px;border:1px solid var(--g);text-align:center;font-size:13px}.cm b{display:block;font-size:20px}
.tag{white-space:nowrap;font-weight:600;font-size:13px;border-left:4px solid;padding-left:8px}.good{border-color:#0aac23}.warn{border-color:#fbb315}.bad{border-color:#dc3c3d}
svg{width:100%;height:auto;display:block}text{fill:var(--m);font-size:12.5px}.ink{fill:var(--i)}.grid{stroke:var(--g)}.base{stroke:var(--b)}.mark{stroke:var(--m);stroke-dasharray:4 4}.l{fill:none;stroke-width:2;stroke-linejoin:round}.s1{stroke:var(--c1)}.s2{stroke:var(--c2)}.d1,.b1{fill:var(--c1)}.d2{fill:var(--c2)}.hit{fill:transparent}@media(max-width:600px){.verdict th,.verdict td{display:block;width:auto!important;border:0;padding:4px 14px}.verdict td:last-child{padding-bottom:12px;border-bottom:1px solid var(--g)}}"""
    Path("training_report.html").write_text(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nimithi training report</title><style>{css}</style></head><body><main><h1>Nimithi training report</h1><p>330 divisions. {D.SPLIT_TEXT[D.SPLIT]} The test uses the rain that really fell, so live scores will be lower.</p>' + "".join(pages) + "</main></body></html>", encoding="utf-8")
    hist = OUT / "history.csv"; pd.DataFrame(summary).round(4).to_csv(hist, mode="a", header=not hist.exists(), index=False)
    print("\nOpen training_report.html in your browser. History: models_divisions/history.csv")


if __name__ == "__main__":
    main()
