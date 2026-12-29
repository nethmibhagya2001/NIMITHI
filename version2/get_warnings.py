"""Version 2: official landslide warnings for each division and day. Needs the internet. Run once.

    python version2/get_warnings.py        a few seconds; saves version2/landslide_warnings.csv

Source: Disaster Management Centre bulletins, read by github.com/nuuuwan/lk_dmc_landslides (MIT), September 2019 onwards.
A warning is not a landslide. It is only an input (what was already known that day), never an answer."""
import re
from pathlib import Path
import numpy as np
import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
BULLETINS = "https://raw.githubusercontent.com/nuuuwan/lk_dmc_landslides/main/data/all.json"
PLACES = "https://raw.githubusercontent.com/nuuuwan/gig-data/master/ents/dsd.tsv"


def main():
    div = pd.read_csv(HERE.parent / "data_divisions" / "divisions.csv")
    r = requests.get(PLACES, timeout=60); r.raise_for_status()
    rows = [x.split("\t") for x in r.text.splitlines()]; col = {n: i for i, n in enumerate(rows[0])}
    plain = lambda s: re.sub("[^a-z]", "", s.lower()); names = div["division"].map(plain); to = {}
    for x in rows[1:]:
        lat, lon = map(float, x[col["centroid"]].strip("[]").split(","))
        km = 111 * np.hypot(div["latitude"] - lat, div["longitude"] - lon); same = km[(names == plain(x[col["name"]])) & (km < 40)]
        j = same.idxmin() if len(same) else km.idxmin()
        if km[j] < 40: to[x[col["id"]]] = div["division_id"][j]
    def place(code):                       # a division created later belongs to the older one with the nearest code
        if code in to: return to[code]
        old = [c for c in to if c[:5] == code[:5]]; return to[min(old, key=lambda c: (abs(int(c[3:]) - int(code[3:])), c))]
    b = requests.get(BULLETINS, timeout=120); b.raise_for_status(); out = []; new = {}
    for day in b.json():
        out.append((day["date_id"], "", 0))                    # a bulletin was read this day
        for level, areas in day["level_to_district_to_dsds"].items():
            for codes in areas.values():
                for c in codes:
                    if c not in to: new[c] = place(c)
                    out.append((day["date_id"], place(c), int(level)))
    d = pd.DataFrame(out, columns=["date", "division_id", "level"]).groupby(["date", "division_id"], as_index=False)["level"].max()
    d.to_csv(HERE / "landslide_warnings.csv", index=False)
    print("newer divisions joined to:", new, "\nSaved", len(d), "rows,", d["date"].nunique(), "bulletin days,", d["date"].min(), "to", d["date"].max())


if __name__ == "__main__":
    main()
