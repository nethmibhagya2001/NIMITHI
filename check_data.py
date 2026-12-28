"""Checks the disaster data and the weather before training. It only reads the files.

    python check_data.py          a few seconds; saves results/data_check.json"""
import json
from pathlib import Path
import pandas as pd
import divisions_common as D

div = pd.read_csv(D.DATA / "divisions.csv"); ev = pd.read_csv(D.DATA / "division_events.csv", parse_dates=["start_date", "end_date"])
wx = pd.read_csv(D.DATA / "weather_points_daily.csv", parse_dates=["date"]); pts = pd.read_csv(D.DATA / "weather_points.csv")
good = ev[ev["quality"] == "good"].sort_values(["division_id", "hazard", "start_date"]); known = set(div["division_id"])
before = good.groupby(["division_id", "hazard"])["end_date"].shift()
have = wx[wx["date"].between("2003-01-01", D.END)].drop_duplicates(["date", "point_id"]); first = have.groupby("point_id")["date"].min()
need = sum(len(pd.date_range(d, D.END)) for d in first)          # every day from a point's first day to the end
out = {"disasters used": len(good), "floods": int((good["hazard"] == "flood").sum()), "landslides": int((good["hazard"] == "landslide").sum()),
       "left out, date or place unclear": int((ev["quality"] != "good").sum()),
       "exact duplicates": int(good.duplicated(["division_id", "hazard", "start_date"]).sum()),
       "disasters that overlap an earlier one in the same division": int((good["start_date"] <= before).sum()),
       "end date before start date": int((ev["end_date"] < ev["start_date"]).sum()),
       "dates outside 2003 to August 2026": int((~ev["start_date"].between(D.START, D.END)).sum()),
       "unknown divisions": int((~good["division_id"].isin(known)).sum()),
       "divisions with no flood recorded": len(known - set(good.loc[good["hazard"] == "flood", "division_id"])),
       "weather: rows missing for a point and day": int(need - len(have)),
       "weather: empty values": int(have[D.VARS].isna().sum().sum()), "weather: negative rain": int((have["precipitation_sum"] < 0).sum())}
if __name__ == "__main__":
    Path("results").mkdir(exist_ok=True); Path("results/data_check.json").write_text(json.dumps(out, indent=1))
    for k, v in out.items(): print(f"{k:62} {v:>8,}")
    wrong = sum(out[k] for k in ("exact duplicates", "disasters that overlap an earlier one in the same division", "end date before start date", "dates outside 2003 to August 2026", "unknown divisions", "weather: negative rain"))
    print("\nNo errors found." if not wrong else f"\n{wrong} problems found. Look at the lines above.")
