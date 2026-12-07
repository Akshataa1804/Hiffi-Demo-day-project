import json, sys, urllib.parse, urllib.request, re
UA = {"User-Agent": "HiffiRecapBuilder/1.0 (image license check)"}
def get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
def search(q, n=8):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": q + " filetype:bitmap", "gsrnamespace": 6, "gsrlimit": n,
        "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 1280})
    pages = get(url).get("query", {}).get("pages", {})
    for p in sorted(pages.values(), key=lambda p: p.get("index", 0)):
        ii = p["imageinfo"][0]; m = ii.get("extmetadata", {})
        artist = re.sub("<[^>]+>", "", m.get("Artist", {}).get("value", ""))[:60]
        print(f'{p["title"][:70]} | {m.get("LicenseShortName",{}).get("value")} | {artist} | {ii["width"]}x{ii["height"]} | {ii.get("thumburl")}')
for q in sys.argv[1:]:
    print("==", q); search(q)
