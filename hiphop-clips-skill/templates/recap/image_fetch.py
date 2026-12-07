import json, re, sys, time, urllib.parse, urllib.request, urllib.error
from pathlib import Path
UA = {"User-Agent": "HiffiRecapBuilder/1.0 (image license check)"}
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
meta = json.loads((out / "meta.json").read_text()) if (out / "meta.json").exists() else {}
def fetch(u):
    for wait in (0, 20, 45, 90):
        time.sleep(wait)
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
    raise SystemExit("rate limited: " + u)
for spec in sys.argv[2:]:
    if spec.split("|")[0] in meta: continue
    key, query, idx = spec.split("|")
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": query + " filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 10,
        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 1280})
    pages = sorted(json.loads(fetch(url))["query"]["pages"].values(), key=lambda p: p["index"])
    p = pages[int(idx)]; ii = p["imageinfo"][0]; m = ii["extmetadata"]
    clean = lambda k: re.sub(r"\s+", " ", re.sub("<[^>]+>", "", m.get(k, {}).get("value", ""))).strip()
    ext = ".png" if ii["thumburl"].lower().endswith(".png") else ".jpg"
    data = fetch(ii["thumburl"])
    (out / f"{key}{ext}").write_bytes(data)
    meta[key] = {"file": f"{key}{ext}", "title": p["title"], "page": ii["descriptionurl"], "author": clean("Artist"),
                 "license": clean("LicenseShortName"), "license_url": m.get("LicenseUrl", {}).get("value", ""),
                 "attribution_required": clean("AttributionRequired")}
    print(key, "|", p["title"], "|", meta[key]["license"], "|", meta[key]["author"][:50])
    (out / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    time.sleep(8)
(out / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
