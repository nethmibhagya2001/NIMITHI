"""Version 2: CHIRPS v3 rain for each division, in 5-day periods. Needs the internet and `pip install rasterio`. Run once.

    python version2/get_chirps.py          about 10 minutes; saves version2/chirps_pentads.csv

Source: CHIRPS v3.0, Climate Hazards Center, UC Santa Barbara (5 km grid, satellites and rain gauges).
The daily CHIRPS files are not used: each daily value is made from the total of its 5-day period, so it
already knows about rain on later days. Only the 5-day totals are read, and only the part over Sri Lanka."""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="3", GDAL_HTTP_TIMEOUT="60", GDAL_CACHEMAX="64")
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds

HERE = Path(__file__).resolve().parent; OUT = HERE / "chirps_pentads.csv"; RAW = HERE / "chirps_raw"
URL = "/vsicurl/https://data.chc.ucsb.edu/products/CHIRPS/v3.0/pentads/global/cogs/chirps-v3.0.{y}.{m:02d}.{p}.cog"
BOX = (79.4, 5.8, 82.1, 10.0)


def read(job):
    y, m, p = job; f = RAW / f"{y}-{m:02d}-{p}.npy"
    if not f.exists():
        for attempt in range(3):
            try:
                with rasterio.open(URL.format(y=y, m=m, p=p)) as s:
                    w = from_bounds(*BOX, s.transform).round_offsets().round_lengths(); a = s.read(1, window=w).astype("float32")
                    np.save(RAW / "transform.npy", np.array(s.window_transform(w))[:6])
                np.save(f, a); break
            except rasterio.errors.RasterioError as e:
                if attempt == 2: raise SystemExit(f"{y}-{m:02d} period {p} could not be read: {e}. Run this again to continue.")
                time.sleep(5)
    return np.load(f)


def main():
    RAW.mkdir(exist_ok=True)
    jobs = [(y, m, p) for y in range(2002, 2027) for m in range(1, 13) for p in range(1, 7) if (2002, 10) <= (y, m) <= (2026, 7)]
    got = []
    with ThreadPoolExecutor(8) as pool:
        for i, a in enumerate(pool.map(read, jobs), 1):
            got.append(a)
            if i % 200 == 0: print(f"  {i} of {len(jobs)}", flush=True)
    x = np.stack(got); x[x < 0] = np.nan; t = rasterio.Affine(*np.load(RAW / "transform.npy")); land = ~np.isnan(x).all(0); out = {}
    r, c = np.mgrid[:x.shape[1], :x.shape[2]]; lon, lat = t.c + (c + .5) * t.a, t.f + (r + .5) * t.e
    for f in json.loads((HERE.parent / "web" / "divisions.geojson").read_text(encoding="utf8"))["features"]:
        m = geometry_mask([f["geometry"]], x.shape[1:], t, all_touched=True, invert=True) & land
        if not m.any():                    # tiny coast divisions: the nearest land cell
            ring = f["geometry"]["coordinates"][0]; ring = np.array(ring[0] if f["geometry"]["type"] == "MultiPolygon" else ring, float)
            d = np.where(land, (lon - ring[:, 0].mean()) ** 2 + (lat - ring[:, 1].mean()) ** 2, np.inf); m = d == d.min()
        out[f["properties"]["id"]] = np.nanmean(x[:, m], 1).round(1)
    d = pd.DataFrame(out); d.insert(0, "start", [f"{y}-{m:02d}-{(p - 1) * 5 + 1:02d}" for y, m, p in jobs]); d.to_csv(OUT, index=False)
    print("Saved", OUT, d.shape, "empty values:", int(d.isna().sum().sum()), "wettest period:", d.iloc[:, 1:].max().max(), "mm")


if __name__ == "__main__":
    main()
