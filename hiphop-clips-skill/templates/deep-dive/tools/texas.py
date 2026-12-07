"""Project a GeoJSON state outline (Natural Earth) to an SVG path + city points for scenes.py.

usage: texas.py <post-dir>   (reads source/texas-source.json, writes source/texas-map.json)
"""
import json, math, sys
from pathlib import Path
if len(sys.argv) < 2:
    raise SystemExit(__doc__)
SRC = Path(sys.argv[1]).expanduser().resolve() / "source"
tx = json.load(open(SRC / "texas-source.json"))
polys = tx["geometry"]["coordinates"]
k = math.cos(math.radians(31))
pts = [(lon * k, -lat) for poly in polys for ring in poly for lon, lat in ring]
minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts)
miny, maxy = min(p[1] for p in pts), max(p[1] for p in pts)
W = 900; s = W / (maxx - minx); H = (maxy - miny) * s
def proj(lon, lat): return ((lon * k - minx) * s, (-lat - miny) * s)
d = ""
for poly in polys:
    for ring in poly:
        d += "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in (proj(*p) for p in ring)) + "Z"
cities = {"dallas": (-96.80, 32.78), "lewisville": (-96.99, 33.05), "houston": (-95.37, 29.76)}
out = {"w": W, "h": round(H, 1), "d": d, "cities": {n: [round(v, 1) for v in proj(*c)] for n, c in cities.items()}}
json.dump(out, open(SRC / "texas-map.json", "w"))
print(out["w"], out["h"], out["cities"])
