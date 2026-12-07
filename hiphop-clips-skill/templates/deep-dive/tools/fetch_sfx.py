"""Add CC0 sound effects to the shared library (the skill's assets/sfx/) from Openverse/Freesound.

usage: fetch_sfx.py   (skips keys already in assets/sfx/meta.json; add a license row to LICENSES.md for each new file)
"""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path
OUT = Path(__file__).resolve().parents[3] / "assets/sfx"
OUT.mkdir(exist_ok=True)
QUERIES = {
    "paper-slide": "paper slide", "paper-rustle": "paper rustle", "page-flip": "page flip",
    "shutter": "camera shutter", "pen-scratch": "pen scratch paper", "typewriter": "typewriter key",
    "cash": "money bills counting", "clank": "metal door clank", "low-hit": "deep boom impact", "low-hit-2": "cinematic hit low",
}
meta = json.loads((OUT / "meta.json").read_text()) if (OUT / "meta.json").exists() else {}
for key, q in QUERIES.items():
    if key in meta:
        continue
    url = "https://api.openverse.org/v1/audio/?" + urllib.parse.urlencode({"q": q, "license": "cc0", "page_size": 20})
    res = None
    for attempt in range(4):
        try:
            res = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "HiffiVideo/1.0"}), timeout=30))["results"]
            break
        except Exception as e:
            print(key, "retry", e); time.sleep(4)
    if res is None:
        continue
    picks = [r for r in res if r.get("duration") and r["duration"] <= 6000 and r.get("url")]
    if not picks:
        print(key, "none"); continue
    r = picks[0]
    ext = r.get("filetype") or "mp3"
    dest = OUT / f"{key}.{ext}"
    urllib.request.urlretrieve(r["url"], dest)
    meta[key] = {"file": dest.name, "title": r["title"], "creator": r.get("creator"), "license": r["license"], "landing": r["foreign_landing_url"], "duration_ms": r["duration"],
                 "alts": [(x["title"], x["foreign_landing_url"], x["url"], x["duration"]) for x in picks[1:5]]}
    print(key, "|", r["title"], "|", r.get("creator"), "|", r["duration"], "ms")
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))
    time.sleep(1.5)
(OUT / "meta.json").write_text(json.dumps(meta, indent=1))
