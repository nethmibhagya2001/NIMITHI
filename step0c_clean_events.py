"""STEP 0c - check and tidy disaster_events. Run it after step0, step0b or adding rows by hand.

* joins entries for the same place and hazard that overlap or are up to 3 days apart
* removes rows outside START_DATE..END_DATE and landslides where landslide_prone = 0
* sorts by date, renumbers, and fills the quality column:
    good              used for training
    date approximate  used, but the start date should be confirmed
    uncertain         left out: counted neither as a disaster nor as a safe day"""
import argparse
import pandas as pd
from openpyxl import load_workbook
import config as C
from features import load_locations, load_events

RANK = ["good", "date approximate", "uncertain"]


def clean(ev, loc):
    log = {"rows read": len(ev)}
    note = ev["notes"].astype("string").fillna("")
    q = ev["quality"].copy()
    q[note.str.contains("many hazards in one cell")] = "uncertain"
    q[note.str.contains("landfall date used")] = "date approximate"
    ev = ev.assign(quality=q, notes=note, source=ev["source"].astype("string").fillna(""))
    keep = ev["start_date"].between(C.START_DATE, C.END_DATE)
    log["removed, outside training period"] = int((~keep).sum()); ev = ev[keep]
    prone = set(loc.loc[loc["landslide_prone"] == 1, "location_id"])
    keep = (ev["hazard"] == "flood") | ev["location_id"].isin(prone)
    log["removed, landslide in a place the model does not cover"] = int((~keep).sum()); ev = ev[keep]
    out = []
    for _, g in ev.sort_values("start_date").groupby(["location_id", "hazard"]):
        cur = None
        for r in g.to_dict("records"):
            if cur and (r["start_date"] - cur["end_date"]).days <= C.LEAD_DAYS and (r["quality"] == "uncertain") == (cur["quality"] == "uncertain"):
                cur["end_date"] = max(cur["end_date"], r["end_date"])
                for c in ("deaths", "people_affected"):
                    v = [x for x in (cur[c], r[c]) if pd.notna(x)]
                    cur[c] = sum(v) if v else None
                cur["quality"] = min(cur["quality"], r["quality"], key=RANK.index)
                if r["source"] != cur["source"] and r["source"] not in cur["source"]:
                    cur["source"] += "; " + r["source"]
                cur["notes"] = "; ".join(dict.fromkeys(x for x in (cur["notes"], r["notes"]) if x))
            else:
                if cur: out.append(cur)
                cur = r
        out.append(cur)
    new = pd.DataFrame(out).sort_values(["start_date", "location_id", "hazard"]).reset_index(drop=True)
    log["joined with an overlapping entry"] = len(ev) - len(new)
    log["rows in the final data set"] = len(new)
    return new, log


def main():
    p = argparse.ArgumentParser(); p.add_argument("--workbook", default=C.WORKBOOK); a = p.parse_args()
    loc = load_locations(a.workbook)
    new, log = clean(load_events(a.workbook, loc), loc)
    wb = load_workbook(a.workbook); ws = wb["disaster_events"]
    cols = ["location_id", "hazard", "start_date", "end_date", "deaths", "people_affected", "source", "notes", "quality"]
    for r in range(5, max(ws.max_row, len(new) + 4) + 1):
        for c in range(1, 11):
            ws.cell(r, c).value = None
    for i, row in enumerate(new[cols].itertuples(index=False), 1):
        ws.cell(i + 4, 1).value = i
        for c, v in enumerate(row, 2):
            ws.cell(i + 4, c).value = None if pd.isna(v) or v == "" else v.to_pydatetime() if isinstance(v, pd.Timestamp) else v
    wb.save(a.workbook)
    for k, v in log.items(): print(f"{v:6,}  {k}")
    print(new.groupby(["quality", "hazard"]).size().to_string())


if __name__ == "__main__":
    main()
