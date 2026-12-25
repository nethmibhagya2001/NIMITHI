"""STEP 0b - add floods and landslides from DMC situation reports (2018 onwards).

    pip install pdfplumber          (also install Git: https://git-scm.com)
    python step0b_import_dmc_reports.py

Downloads only the reports that mention floods or landslides (about 1 GB of disk space)
from the unofficial copy at https://github.com/nuuuwan/lk_dmc, reads the tables in the
PDFs, and adds the disasters to disaster_events. The first run takes a while; later runs
only read new reports. Rows added earlier by this script are replaced, others are kept."""
import argparse, csv, logging, re, subprocess
from multiprocessing import Pool
from pathlib import Path
import pandas as pd
import config as C
from features import load_locations

URL = "https://github.com/nuuuwan/lk_dmc"
BRANCH = "data_lk_dmc_situation_reports"
SUB = "data/lk_dmc_situation_reports"
SOURCE = "DMC situation reports, github.com/nuuuwan/lk_dmc"
MENTION = re.compile(r"flood|land\s*sl|slide|inundat|ගංවතුර|නාය", re.I)
DATE = re.compile(r"20[12]\d\s*[./:-]\s*\d{1,2}")
KEYS = ["district", "ds", "hazard", "date"]
MERGED = "<M>"               # a cell that belongs to a merged cell above it

# During Cyclone Ditwah DMC listed districts without saying flood or landslide.
# These come from UN, ECHO and ReliefWeb reports; the date is the landfall date.
_UN = "https://srilanka.un.org/en/node/306259"
_KEG = "https://reliefweb.int/report/sri-lanka/sri-lanka-cyclone-ditwah-assessment-report-kegalle-district-april-2026"
_ECHO = ("https://reliefweb.int/report/sri-lanka/sri-lanka-india-tropical-cyclone-ditwah-and-floods-gdacs-dmc-"
         "un-ocha-national-meteorological-centre-sri-lanka-echo-daily-flash-2-december-2025")
DITWAH = [("Kandy", "landslide", _UN), ("Badulla", "landslide", _UN), ("Matale", "landslide", _UN),
          ("Kegalle", "landslide", _KEG), ("Kegalle", "flood", _KEG),
          ("Gampaha", "flood", _ECHO), ("Colombo", "flood", _ECHO), ("Puttalam", "flood", _ECHO)]

# District names as they appear in English, Sinhala and the old Tamil fonts
NAMES = {'Colombo':r'colombo|nfhOk;|කොළඹ|ළඹ','Gampaha':r'gampaha|fk;g|ගම්පහ','Kalutara':r'kalut|fSj;Jiw|කළුතර','Kandy':r'kandy|fz;b|මහනුවර','Matale':r'matale|khj;jis|මාතලේ',
'Nuwara Eliya':r'nuwara\s*eliya|nuwaraeliya|Etnuypah|නුවරඑළිය|නුවරඑලිය','Galle':r'\bgalle|fhyp','Matara':r'matara|khj;jiw|මාතර','Hambantota':r'hamban|k;ghe;Njhl|හම්බන්','Jaffna':r'jaffna|aho;g|යාපනය',
'Kilinochchi':r'kil+inoch|fpspnehr|කිලින','Mannar':r'mannar|kd;dhH|මන්නාරම','Vavuniya':r'vavuni|tTdpah|වව්නියාව','Mullaitivu':r'mull?ai?t|Ky;iyj|මුලතිව්','Batticaloa':r'bat+ical|kl;lf;fsg|මඩකලපුව','Ampara':r'ampara|mk;ghiw|අම්පාර',
'Trincomalee':r'trinco|jp\.kiy|jpU.*kiy','Kurunegala':r'kurun|FUdhfy|කුරුණෑගල','Puttalam':r'put+al|Gj;jsk|පුත්තලම','Anuradhapura':r'anurad|m\.Guk|අනුරාධ','Polonnaruwa':r'polon|nghyd|nghy|පොළොන්','Badulla':r'badul|gJs;is|බදුල්ල',
'Monaragala':r'mon[ae]?ra?gala|nkhduh|nkhzuh|මොණරාගල','Ratnapura':r'rat?h?napura|,uj;jp|රත්නපුර','Kegalle':r'kegal|Nffhiy|කෑගල්ල'}


def git(*a, cwd=None, text=None):
    subprocess.run(["git", *a], cwd=cwd, input=text, text=True, encoding="utf-8", check=True)


def download(repo):
    texts, pdfs = f"/{SUB}/20*/**/doc.txt", []
    if not (repo / ".git").exists():
        git("clone", "--depth", "1", "--filter=blob:none", "--no-checkout", "-b", BRANCH, URL, str(repo))
        git("sparse-checkout", "set", "--no-cone", texts, cwd=repo)
        git("checkout", cwd=repo)
    else:
        git("fetch", "--depth", "1", "origin", BRANCH, cwd=repo)
        git("reset", "-q", "--hard", "FETCH_HEAD", cwd=repo)
    for f in sorted((repo / SUB).glob("20*/20*/*/doc.txt")):
        if MENTION.search(f.read_text(encoding="utf-8", errors="ignore")):
            pdfs.append("/" + f.with_name("doc.pdf").relative_to(repo).as_posix())
    print(f"{len(pdfs):,} reports mention floods or landslides; downloading any that are new")
    git("sparse-checkout", "set", "--no-cone", "--stdin", cwd=repo, text="\n".join([texts, *pdfs]) + "\n")


def read_pdf(path):
    """Rows of (district, area, hazard, date) from every table that has a date column."""
    import pdfplumber
    logging.disable(logging.CRITICAL)
    path = Path(path); rows = []
    try:
        with pdfplumber.open(path) as pdf:
            for pi, page in enumerate(pdf.pages[:14]):
                for t in page.extract_tables():
                    n = len(t[0])
                    if n < 8:
                        continue
                    t = [[None if c is None else re.sub(r"\s+", " ", c).strip() for c in r] for r in t if len(r) == n]
                    count = [sum(1 for r in t if r[i] and len(r[i]) < 70 and DATE.search(r[i])) for i in range(min(n, 9))]
                    k = count.index(max(count))
                    if max(count) == 0 or k < 3:
                        continue
                    for ri, r in enumerate(t):
                        rows.append([path.parent.name, pi, ri] + [MERGED if x is None else x for x in r[k-3:k+1]])
                page.close()
    except Exception:
        pass                 # a few files are damaged or scanned
    return rows or [[path.parent.name, -1, -1, "", "", "", ""]]


def read_all(repo, cache):
    head = ["report", "page", "row"] + KEYS
    done = set(pd.read_csv(cache, usecols=["report"], dtype=str)["report"]) if cache.exists() else set()
    todo = [str(p) for p in sorted((repo / SUB).glob("20*/20*/*/doc.pdf")) if p.parent.name not in done]
    print(f"Reading {len(todo):,} new reports")
    new = not cache.exists()
    with open(cache, "a", newline="", encoding="utf-8") as f, Pool() as pool:
        w = csv.writer(f)
        if new:
            w.writerow(head)
        for i, rows in enumerate(pool.imap_unordered(read_pdf, todo, chunksize=4), 1):
            w.writerows(rows)
            if i % 200 == 0:
                print(f"  {i:,} of {len(todo):,}"); f.flush()
    return pd.read_csv(cache, dtype=str, keep_default_na=False)


def district(text):
    hit = [k for k, p in NAMES.items() if re.search(p, text, re.I)]
    return hit[0] if len(hit) == 1 else None


RISK = re.compile(r"(land\s*-?\s*slide?s?|flood\w*|earth\s*slip)\s*(risk|warning|threat|danger)\w*"
                  r"|(risk|warning|threat)\s*(of|for)\s*(land\s*slid\w*|flood\w*)|නාය[^/]*(අවදානම|අනතුරු)[^/]*", re.I)


def hazards(text):
    text = RISK.sub(" ", text)          # "landslide risk" is a warning, not a landslide
    out = []
    if re.search(r"fl?ood|flod|inundat|ගංවතුර|ගංලතුර", text, re.I): out.append("flood")
    if re.search(r"land\s*-?\s*sl|earth\s*slip|නාය", text, re.I): out.append("landslide")
    return out


FULL = re.compile(r"(20[12]\d)\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{1,2})((?:\s*(?:/|-|,|&|and)\s*\d{1,2}(?![\d.]))*)")


def start_days(text, report):
    """Dates in a cell such as 2024.11.26/27. Empty if unclear or a range over 7 days."""
    seen = pd.Timestamp(report[:10]); days = []
    text = re.sub(r"(20[12]\d):(\d{1,2}):(\d{1,2})", r"\1.\2.\3", text)
    for y, m, d, more in FULL.findall(text):
        for x in [d, *re.findall(r"\d+", more)]:
            try: days.append(pd.Timestamp(int(y), int(m), int(x)))
            except ValueError: pass
    days = [t for t in days if seen - pd.Timedelta(days=60) <= t <= seen]
    if re.search(r"\d\s*(?:-|to)\s*\d{1,2}\s*\.\s*\d{1,2}(?!\d)", text):   # 2026.09.18-10.15: too vague
        return []
    if days and ("-" in text or re.search(r"\bto\b|සිට", text)) and (max(days) - min(days)).days > 7:
        return []
    return sorted(set(days))


def to_records(raw):
    raw = raw[raw["page"] != "-1"]
    raw = raw[~raw["report"].str.contains("summary")]      # these mix all hazards and districts
    raw = raw[~(raw["date"].str.contains("commenced|Date|දිනය") | raw["ds"].str.contains("Administrative|gpuNjr|nra\\.gp"))]
    raw = raw.assign(page=raw["page"].astype(int), row=raw["row"].astype(int))
    out = []
    for rep, g in raw.groupby("report", sort=True):
        block, last = 0, dict.fromkeys(KEYS, "")
        for r in g.sort_values(["page", "row"], kind="stable").itertuples():
            v = [getattr(r, k) for k in KEYS]
            if v[1:] == [MERGED] * 3 or re.search("total|එකතු", v[0], re.I):   # a total line ends a district
                block += 1; last = dict.fromkeys(KEYS, ""); continue
            if all(x in (MERGED, "") for x in v):
                continue
            o = {}
            for k, x in zip(KEYS, v):
                if x == MERGED: x = last[k]
                elif x or k != "district": last[k] = x
                o[k] = x
            out.append((rep, block, district(o["district"]), o["ds"], o["hazard"], o["date"]))
    x = pd.DataFrame(out, columns=["report", "block", "named", "area", "hazard_text", "date_text"])
    x["key"] = x["area"].str.lower().str.replace("[^a-z]", "", regex=True)
    x.loc[x["area"].str.contains(r"^\s*\d+\s*(?:DS\b|Division)|DS\s*Division", case=False), "key"] = ""   # a count, not a name
    seen = x.dropna(subset=["named"]).groupby(["report", "block"])["named"].agg(["nunique", "first"])
    x = x.join(seen, on=["report", "block"])
    x = x[~(x["nunique"] > 1)]                             # several districts in one block: unclear
    # Learn which district each division belongs to, for blocks whose name is unreadable
    c = x[(x["key"] != "") & x["first"].notna()].groupby(["key", "first"]).size().rename("n").reset_index()
    c["share"] = c["n"] / c.groupby("key")["n"].transform("sum")
    known = c[(c["n"] >= 3) & (c["share"] >= 0.8)].set_index("key")["first"]
    x["place"] = x["key"].map(known).fillna(x["first"])
    x["hazard"] = x["hazard_text"].map(hazards)
    x = x[(x["hazard"].str.len() > 0) & x["place"].notna()].copy()
    x["vague"] = x["hazard_text"].str.count("/") >= 3         # e.g. flood / rain / wind / landslide / tree fallen
    x["day"] = [start_days(a, b) for a, b in zip(x["date_text"], x["report"])]
    return x.explode("hazard").explode("day").dropna(subset=["day"]).sort_values("vague", kind="stable").drop_duplicates(["place", "hazard", "day", "key"])


def to_events(rec, prone):
    rec = rec[(rec["hazard"] != "landslide") | rec["place"].isin(prone)].copy()
    rec["day"] = pd.to_datetime(rec["day"])
    d = rec.groupby(["place", "hazard", "day"])["key"].nunique().rename("areas").reset_index()
    d = d.sort_values(["place", "hazard", "day"])
    d["g"] = (d.groupby(["place", "hazard"])["day"].diff().dt.days.fillna(9999) > C.LEAD_DAYS).cumsum()
    e = d.groupby("g").agg(place=("place", "first"), hazard=("hazard", "first"), start=("day", "min"),
                           end=("day", "max"), areas=("areas", "max"))
    vague = rec.merge(d[["place", "hazard", "day", "g"]], on=["place", "hazard", "day"]).groupby("g")["vague"].all()
    e["source"] = SOURCE; e["note"] = e["areas"].map(lambda n: f"{n} division(s) listed on the worst day")
    e.loc[vague.reindex(e.index), "note"] += "; many hazards in one cell"
    land = pd.Timestamp("2025-11-28")
    extra = pd.DataFrame([(p, h, land, land, s, "Cyclone Ditwah; landfall date used, confirm local date") for p, h, s in DITWAH],
                         columns=["place", "hazard", "start", "end", "source", "note"])
    near = [((e["place"] == r.place) & (e["hazard"] == r.hazard) & ((e["start"] - land).abs().dt.days <= C.LEAD_DAYS)).any()
            for r in extra.itertuples()]
    return pd.concat([e, extra[[not n for n in near]]]).sort_values(["start", "place"])


def main():
    from openpyxl import load_workbook
    p = argparse.ArgumentParser()
    p.add_argument("--workbook", default=C.WORKBOOK); p.add_argument("--repo", default="dmc_reports")
    p.add_argument("--no-download", action="store_true")
    a = p.parse_args()
    repo = Path(a.repo)
    if not a.no_download:
        download(repo)
    cache = Path(C.DATA_DIR) / "cache"; cache.mkdir(parents=True, exist_ok=True)
    raw = read_all(repo, cache / "raw_table_rows_do_not_use.csv")
    loc = load_locations(a.workbook)
    rec = to_records(raw)
    ev = to_events(rec, set(loc.loc[loc["landslide_prone"] == 1, "location_id"]))
    rec[["report", "place", "area", "hazard", "day", "hazard_text", "date_text"]].to_csv(
        Path(C.DATA_DIR) / "dmc_records.csv", index=False, encoding="utf-8-sig")
    wb = load_workbook(a.workbook); ws = wb["disaster_events"]
    mine = {SOURCE, _UN, _KEG, _ECHO}
    keep = [r for r in ws.iter_rows(min_row=5, max_col=9, values_only=True) if (r[1] or r[2] or r[3]) and r[7] not in mine]
    # Both sources cover 2018 to early 2020: skip a DMC disaster already listed there
    near = pd.Timedelta(days=C.LEAD_DAYS)
    have = {}
    for r in keep:
        if r[3]:
            have.setdefault((r[1], r[2]), []).append((pd.Timestamp(r[3]), pd.Timestamp(r[4] or r[3])))
    dup = [any(s - near <= e.end and e.start <= f + near for s, f in have.get((e.place, e.hazard), [])) for e in ev.itertuples()]
    print(f"{sum(dup):,} DMC disasters were already in the sheet and are skipped")
    ev = ev[[not x for x in dup]]
    rows = keep + [(None, e.place, e.hazard, e.start.to_pydatetime(), e.end.to_pydatetime(), None, None, e.source, e.note)
                   for e in ev.itertuples()]
    if len(rows) + 4 > ws.max_row:
        print("Note: more events than prepared rows; the checks sheet may not count them all.")
    for i in range(max(len(rows), ws.max_row - 4)):
        v = rows[i] if i < len(rows) else (None,) * 9
        ws.cell(i + 5, 10).value = None
        for c in range(1, 10):
            ws.cell(i + 5, c).value = (i + 1 if c == 1 and i < len(rows) else v[c - 1])
    wb.save(a.workbook)
    print(f"Added {len(ev):,} disasters {ev['hazard'].value_counts().to_dict()}, {ev['start'].min().date()} to {ev['start'].max().date()}; {len(keep):,} other rows kept")


if __name__ == "__main__":
    main()
