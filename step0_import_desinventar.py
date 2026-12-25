"""STEP 0 - turn a DesInventar Sri Lanka export (DI_report....xls) into the
disaster_events sheet. The file is tab-separated text even though it ends in .xls.

    python step0_import_desinventar.py DI_report101056.xls

It REPLACES everything in disaster_events, so run step0b and step0c afterwards."""
import argparse, re
import pandas as pd
from openpyxl import load_workbook
import config as C

HAZARD = {"FLOOD": "flood", "FLASH FLOOD": "flood", "URBAN FLOOD": "flood", "CYCLONE & FLOOD": "flood",
          "LANDSLIDE": "landslide", "EARTH SLIP": "landslide"}
DISTRICT = {"lka001001": "Colombo", "lka001002": "Gampaha", "lka001003": "Kalutara",
            "lka002001": "Kandy", "lka002002": "Matale", "lka002003": "Nuwara Eliya",
            "lka003001": "Galle", "lka003002": "Matara", "lka003003": "Hambantota",
            "lka004001": "Jaffna", "lka004002": "Mannar", "lka004003": "Vavuniya",
            "lka004004": "Mullaitivu", "lka004005": "Kilinochchi",
            "lka005001": "Batticaloa", "lka005002": "Ampara", "lka005003": "Trincomalee",
            "lka006001": "Kurunegala", "lka006002": "Puttalam",
            "lka007001": "Anuradhapura", "lka007002": "Polonnaruwa",
            "lka008001": "Badulla", "lka008002": "Monaragala",
            "lka009001": "Ratnapura", "lka009002": "Kegalle"}
GAP_DAYS = C.LEAD_DAYS      # records this close together count as one disaster
MAX_DURATION = 30           # longer durations (up to 180 days) are treated as unknown


def read_export(path):
    """Reads both kinds of export: the HDX file (dates like 25/05/2003) and the one saved from
    the DesInventar website (dates like 2003/5/25, untidy serial numbers and line breaks)."""
    text = open(path, encoding="utf-8", errors="replace", newline="").read()
    if len(re.findall(r"\t\d{2}/\d{2}/\d{4}\t", text)) > len(re.findall(r"\t\d{4}/\d{1,2}/\d{1,2}\t", text)):
        d = pd.read_csv(path, sep="\t", dtype=str, encoding="latin-1", index_col=False, keep_default_na=False)
        d.columns = [c.strip() for c in d.columns]
        d["date"] = pd.to_datetime(d["Date (YMD)"].str.strip(), format="%d/%m/%Y", errors="coerce")
        return d
    # A record starts at: "serial" TAB event TAB date. Count columns from the district code,
    # because free-text columns before it sometimes contain extra tabs.
    starts = list(re.finditer(r'"[^"\t\n]*"?\s*\t([^\t\n]*)\t(\d{4}/\d{1,2}/\d{1,2})\t', text))
    rows = []
    for a, b in zip(starts, starts[1:] + [None]):
        f = text[a.start():b.start() if b else len(text)].split("\t")
        k = next((i for i, x in enumerate(f) if re.fullmatch(r"lka\d{6}", x.strip())), None)
        if k is None or k < 16:
            rows.append((a[1], a[2], "", "", "", "")); continue
        people = max(f[k - 11], f[k - 10], key=lambda x: float(x) if re.fullmatch(r"[\d.]+", x) else 0)
        rows.append((a[1], a[2], f[k], f[k - 16], people, f[k + 4] if len(f) > k + 4 else ""))
    d = pd.DataFrame(rows, columns=["Event", "raw", "Code District", "Deaths", "Affected", "Duration (d)"])
    d["date"] = pd.to_datetime(d["raw"], format="%Y/%m/%d", errors="coerce")
    # A few dates lie months after all others: typing mistakes in the year
    days = d["date"].dropna().sort_values()
    while len(days) > 1 and (days.iloc[-1] - days.iloc[-2]).days > 90:
        d.loc[days.index[-1], "date"] = pd.NaT; days = days.iloc[:-1]
    return d


def main():
    p = argparse.ArgumentParser()
    p.add_argument("export"); p.add_argument("--workbook", default=C.WORKBOOK)
    a = p.parse_args()
    d = read_export(a.export)
    total = len(d)
    d["hazard"] = d["Event"].str.strip().map(HAZARD)
    d = d.dropna(subset=["hazard"]).copy()
    used = len(d)
    d["place"] = d["Code District"].str.strip().map(DISTRICT)
    d["start"] = d["date"]
    bad = d["start"].isna() | d["place"].isna()
    d = d[~bad]
    num = lambda c: pd.to_numeric(d[c], errors="coerce").fillna(0)
    dur = num("Duration (d)")
    d["end"] = d["start"] + pd.to_timedelta(dur.where(dur <= MAX_DURATION, 0).clip(lower=0), unit="D")
    d["deaths"], d["affected"] = num("Deaths"), num("Affected")
    d = d.sort_values(["place", "hazard", "start"])
    new = d.groupby(["place", "hazard"])["start"].diff().dt.days.fillna(9999) > GAP_DAYS
    d["group"] = new.cumsum()
    ev = d.groupby("group").agg(place=("place", "first"), hazard=("hazard", "first"), start=("start", "min"),
                                end=("end", "max"), deaths=("deaths", "sum"), affected=("affected", "sum"),
                                n=("start", "size")).sort_values(["start", "place"])
    wb = load_workbook(a.workbook); ws = wb["disaster_events"]
    if len(ev) + 4 > ws.max_row:
        print("Note: more events than prepared rows; the checks sheet may not count them all.")
    for r in range(5, ws.max_row + 1):
        for c in range(1, 11):
            ws.cell(r, c).value = None
    for i, e in enumerate(ev.itertuples(), 1):
        vals = [i, e.place, e.hazard, e.start.to_pydatetime(), e.end.to_pydatetime(), int(e.deaths), int(e.affected),
                "DesInventar Sri Lanka (DMC/UNDRR)", f"{e.n} record(s) merged"]
        for c, v in enumerate(vals, 1):
            ws.cell(i + 4, c).value = v
    wb.save(a.workbook)
    print(f"{total:,} rows read, {used:,} floods and landslides, {int(bad.sum())} skipped for a bad date or place")
    print(f"{len(ev):,} separate disasters written: {ev.hazard.value_counts().to_dict()}, {ev.start.min().date()} to {ev.start.max().date()}")
    t = ev[ev.start.between(C.START_DATE, C.END_DATE)]
    print(f"In the training period {C.START_DATE} to {C.END_DATE}: {t.hazard.value_counts().to_dict()}")
    print("Longest merged disaster:", int((ev.end - ev.start).dt.days.max()), "days")


if __name__ == "__main__":
    main()
