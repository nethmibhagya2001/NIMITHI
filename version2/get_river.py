"""Version 2: daily river flow for the main flood rivers. Needs the internet. Run once.

    python version2/get_river.py            about 20 minutes; saves version2/river_flow.csv

Source: GloFAS river flow from the Open-Meteo Flood API (simulated flow, not measured levels).
One river with 23 years counts as about 616 calls, and the free service allows 5,000 an hour and
10,000 a day, so only the main rivers are used. Finished rivers are kept: run it again to continue."""
import sys, time
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from step1_download_weather import get

URL = "https://flood-api.open-meteo.com/v1/flood"
FLOW, SITES = HERE / "river_flow.csv", HERE / "river_sites.csv"
START, END = "2002-11-15", "2026-08-04"
STEP = 0.05                 # size of a GloFAS cell in degrees
# Irrigation Department gauges, positions from github.com/nuuuwan/lk_irrigation (MIT)
GAUGES = [("Putupaula", "Kalu Ganga", 6.6116, 80.0597), ("Hanwella", "Kelani Ganga", 6.9105, 80.0813),
          ("Baddegama", "Gin Ganga", 6.1775, 80.1805), ("Panadugama", "Nilwala Ganga", 6.1101, 80.4807),
          ("Badalgama", "Maha Oya", 7.2931, 79.9777), ("Moragaswewa", "Deduru Oya", 7.7319, 80.2430),
          ("Manampitiya", "Mahaweli Ganga", 7.9133, 81.0890), ("Rathnapura", "Kalu Ganga", 6.6899, 80.3803),
          ("Dunamale", "Aththanagalu Oya", 7.1130, 80.0790), ("Ampara", "Gal Oya", 7.2912, 81.6724),
          ("Padiyathalawa", "Maduru Oya", 7.3827, 81.1948), ("Galgamuwa", "Mee Oya", 7.9684, 80.2614),
          ("Thanthirimale", "Malwathu Oya", 8.5808, 80.2840), ("Horowpothana", "Yan Oya", 8.5771, 80.8812)]


def find_cell(lat, lon):
    """The cell with the most water among the 9 around the gauge. The cell on the gauge itself can miss the river."""
    around = [(lat + a * STEP, lon + b * STEP) for a in (-1, 0, 1) for b in (-1, 0, 1)]
    got = get(URL, {"latitude": ",".join(f"{a:.4f}" for a, _ in around), "longitude": ",".join(f"{b:.4f}" for _, b in around),
                    "daily": "river_discharge", "start_date": "2017-05-22", "end_date": "2017-05-31"})
    flow = [sum(v or 0 for v in g["daily"]["river_discharge"]) / 10 for g in got]
    k = flow.index(max(flow))
    return around[k], flow[k], flow[4]


def main():
    done = pd.read_csv(FLOW) if FLOW.exists() else pd.DataFrame()
    sites = pd.read_csv(SITES).to_dict("records") if SITES.exists() else []
    for name, river, lat, lon in GAUGES:
        if name in done.columns:
            continue
        (a, b), best, own = find_cell(lat, lon)
        d = get(URL, {"latitude": f"{a:.4f}", "longitude": f"{b:.4f}", "daily": "river_discharge", "start_date": START, "end_date": END})["daily"]
        if done.empty:
            done = pd.DataFrame({"date": d["time"]})
        assert list(done["date"]) == d["time"], "the days do not match"
        done[name] = d["river_discharge"]
        sites.append({"gauge": name, "river": river, "latitude": lat, "longitude": lon, "cell_latitude": round(a, 4), "cell_longitude": round(b, 4)})
        done.to_csv(FLOW, index=False); pd.DataFrame(sites).to_csv(SITES, index=False)
        print(f"{name:12} {river:15} flow in late May 2017: {best:6.0f} m3/s (cell on the gauge {own:.0f}), empty days {done[name].isna().sum()}", flush=True)
        time.sleep(62)              # the free service also has a limit for each minute
    print("Saved", FLOW, "\nNext: python version2/river_test.py")


if __name__ == "__main__":
    main()
