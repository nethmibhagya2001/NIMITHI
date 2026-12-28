"""Version 2: height and slope of each division. Needs the internet. Run once.

    python version2/get_terrain.py          a few minutes; saves version2/terrain.csv

Source: Terrain Tiles (Mapzen, open data on AWS), about 76 m per point. Name it in the report:
"Terrain Tiles was accessed on [date] from https://registry.opendata.aws/terrain-tiles"."""
import io, json, math, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd
import requests
from matplotlib.path import Path as Shape
from PIL import Image

HERE = Path(__file__).resolve().parent; ZOOM = 11; STEEP = 15          # degrees
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
WEST, EAST, SOUTH, NORTH = 79.45, 81.95, 5.85, 9.9


def pixel(lon, lat):
    """Longitude and latitude to a position on the tile map, in pixels."""
    n = 256 * 2 ** ZOOM; s = np.sin(np.radians(lat))
    return (np.asarray(lon) + 180) / 360 * n, (0.5 - np.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def tile(xy):
    for attempt in range(4):
        try:
            r = requests.get(URL.format(z=ZOOM, x=xy[0], y=xy[1]), timeout=60); r.raise_for_status()
            p = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"), "float32")
            return xy, p[:, :, 0] * 256 + p[:, :, 1] + p[:, :, 2] / 256 - 32768
        except requests.RequestException:
            time.sleep(3 * (attempt + 1))
    raise SystemExit("The terrain data could not be downloaded. Check the internet connection and run this again.")


def main():
    (x0, x1), (y0, y1) = (pixel([WEST, EAST], [NORTH, SOUTH]))
    tx, ty = range(int(x0 // 256), int(x1 // 256) + 1), range(int(y0 // 256), int(y1 // 256) + 1); jobs = [(x, y) for x in tx for y in ty]
    height = np.zeros((len(ty) * 256, len(tx) * 256), "float32"); print(f"Downloading {len(jobs)} map tiles ...")
    with ThreadPoolExecutor(8) as pool:
        for i, ((x, y), h) in enumerate(pool.map(tile, jobs), 1):
            r, c = (y - ty[0]) * 256, (x - tx[0]) * 256; height[r:r + 256, c:c + 256] = h
            if i % 60 == 0: print(f"  {i} of {len(jobs)}", flush=True)
    bad = (height > 2600) | (height < -50); height[bad] = 0              # a few points in the map tiles are wrong; the highest mountain is 2,524 m
    row = np.arange(height.shape[0]) + ty[0] * 256 + .5; lat = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * row / (256 * 2 ** ZOOM)))))
    size = (40075016.7 * np.cos(np.radians(lat)) / (256 * 2 ** ZOOM))[:, None]          # metres per pixel
    dy, dx = np.gradient(height); slope = np.degrees(np.arctan(np.hypot(dx / size, dy / size))); out = []
    for f in json.loads((HERE.parent / "web" / "divisions.geojson").read_text(encoding="utf8"))["features"]:
        g = f["geometry"]; hs, ss = [], []
        for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            ring = np.array(poly[0], float); px, py = pixel(ring[:, 0], ring[:, 1]); px, py = px - tx[0] * 256, py - ty[0] * 256
            a, b, c, d = int(px.min()), int(px.max()) + 1, int(py.min()), int(py.max()) + 1
            X, Y = np.meshgrid(np.arange(a, b), np.arange(c, d)); m = Shape(np.column_stack([px, py])).contains_points(np.column_stack([X.ravel() + .5, Y.ravel() + .5])).reshape(X.shape)
            hs.append(height[c:d, a:b][m]); ss.append(slope[c:d, a:b][m])
        hs, ss = np.concatenate(hs), np.concatenate(ss); lo, hi = np.percentile(hs, [5, 95])
        out.append({"division_id": f["properties"]["id"], "height_mean": round(float(hs.mean()), 1), "height_range": round(float(hi - lo), 1),
                    "slope_mean": round(float(ss.mean()), 2), "steep_share": round(float((ss > STEEP).mean()), 4)})
    out = pd.DataFrame(out); out.to_csv(HERE / "terrain.csv", index=False)
    print(f"\nHighest point found: {height.max():.0f} m (Pidurutalagala is 2,524 m)\nSteepest divisions:")
    print(out.sort_values("slope_mean", ascending=False).head(8).to_string(index=False)); print("\nSaved", HERE / "terrain.csv", "\nNext: python version2/terrain_test.py")


if __name__ == "__main__":
    main()
