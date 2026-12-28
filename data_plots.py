"""Pictures of the data for the README and the report.

    python data_plots.py          a few seconds; saves results/disasters_per_year.png and results/data_maps.png"""
import json
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap
import divisions_common as D

OUT = Path("results"); OUT.mkdir(exist_ok=True); INK, QUIET, LINE = "#12263A", "#465768", "#E3EAEB"
FLOOD, SLIDE = "#1C66A8", "#C9731A"
plt.rcParams.update({"font.size": 12, "text.color": INK, "axes.labelcolor": INK, "xtick.color": QUIET, "ytick.color": QUIET, "axes.edgecolor": "#8FA3B0"})
div = pd.read_csv(D.DATA / "divisions.csv"); pts = pd.read_csv(D.DATA / "weather_points.csv")
ev = pd.read_csv(D.DATA / "division_events.csv", parse_dates=["start_date"]); ev = ev[ev["quality"] == "good"]


def per_year():
    fig, axes = plt.subplots(2, 1, figsize=(10, 5.4), sharex=True, facecolor="white", height_ratios=[1.5, 1]); years = np.arange(2003, 2027)
    for a, h, c in zip(axes, D.HAZARDS, (FLOOD, SLIDE)):
        n = ev[ev["hazard"] == h].groupby(ev["start_date"].dt.year).size().reindex(years, fill_value=0)
        a.bar(years, n, color=c, width=.72); a.set_title(f"{h.capitalize()}s: {n.sum():,} records", loc="left", fontsize=13, weight="bold")
        a.grid(axis="y", color=LINE); a.set_axisbelow(True); a.spines[["top", "right"]].set_visible(False)
        top = n.idxmax(); a.text(top, n.max(), f"{n.max()}", ha="center", va="bottom", fontsize=11); a.margins(y=.14)
    axes[1].set_xticks(years[::2]); axes[1].set_xlim(2002.4, 2026.6); fig.supylabel("Divisions affected, counted per disaster", fontsize=12); fig.tight_layout(); fig.savefig(OUT / "disasters_per_year.png", dpi=150); plt.close(fig)


def maps():
    shapes, ids = [], []
    for f in json.loads(Path("web/divisions.geojson").read_text(encoding="utf8"))["features"]:
        g = f["geometry"]
        for p in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]): shapes.append(np.array(p[0])); ids.append(f["properties"]["id"])
    fig = plt.figure(figsize=(11, 6.6), facecolor="white"); axes = [fig.add_axes([.01 + i * .333, .13, .313, .79]) for i in range(3)]
    for i, (a, h, c) in enumerate(zip(axes, D.HAZARDS, (FLOOD, SLIDE))):
        n = ev[ev["hazard"] == h].groupby("division_id").size().reindex(div["division_id"], fill_value=0); cm = LinearSegmentedColormap.from_list("one", ["#F1F4F5", c, "#12263A"] if h == "flood" else ["#F1F4F5", c, "#4A2406"])
        top = int(np.ceil(n.quantile(.99) / 5) * 5); s = PolyCollection(shapes, array=n.reindex(ids).to_numpy(float), cmap=cm, clim=(0, top), edgecolors="#B9C6CB", linewidths=.35); a.add_collection(s)
        b = fig.colorbar(s, cax=fig.add_axes([.05 + i * .333, .085, .23, .022]), orientation="horizontal", extend="max"); b.outline.set_visible(False); a.set_title(f"{h.capitalize()} records, 2003 to 2026", fontsize=13, weight="bold")
    a = axes[2]; a.add_collection(PolyCollection(shapes, facecolors="#E3EAEC", edgecolors="white", linewidths=.4)); old = pts["from_year"] <= 2003
    a.scatter(pts.loc[old, "longitude"], pts.loc[old, "latitude"], s=42, color=INK, edgecolors="white", zorder=3, label="From 2003 (25)"); a.scatter(pts.loc[~old, "longitude"], pts.loc[~old, "latitude"], s=42, color="#4C93CC", edgecolors="white", zorder=3, label="Added in 2014 (41)")
    a.set_title("Weather points", fontsize=13, weight="bold"); a.legend(frameon=False, loc="upper center", bbox_to_anchor=(.5, .01), fontsize=11, handletextpad=.2)
    for a in axes: a.set_xlim(79.45, 81.95); a.set_ylim(5.85, 9.9); a.set_aspect(1.01); a.axis("off")
    fig.savefig(OUT / "data_maps.png", dpi=150); plt.close(fig)


if __name__ == "__main__":
    per_year(); maps(); print("Saved", OUT / "disasters_per_year.png", "and", OUT / "data_maps.png")
