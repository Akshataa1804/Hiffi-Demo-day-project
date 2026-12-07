"""Fast, deduplicated B-roll image fetcher (Wikimedia Commons + Openverse) for X and YouTube Shorts."""
import hashlib
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image

UA = {"User-Agent": "HiffiStudioBot/1.0 (contact@hiffi.local)"}
BAD_TITLE_TERMS = ("logo", "signature", "sig.", "autograph", "wordmark", "icon", "emblem", "flag", "seal", ".svg", "coat_of_arms")
BLOCKED_DOMAINS = ("gettyimages", "shutterstock", "alamy", "istockphoto", "dreamstime", "123rf", "depositphotos")


def _http_get(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    for wait in (0.0, 1.5):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(3.0)
                continue
            raise
    raise RuntimeError(f"HTTP fetch failed: {url}")


def _search_wikimedia(query: str, limit: int = 12) -> list[dict]:
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": 6,
        "gsrlimit": limit,
        "prop": "imageinfo",
        "iiprop": "url|size|extmetadata",
        "iiurlwidth": 1080,
    })
    try:
        data = json.loads(_http_get(url))
    except Exception:
        return []
    pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 999))
    out = []
    for p in pages:
        title = p.get("title", "")
        low = title.lower()
        if any(b in low for b in BAD_TITLE_TERMS):
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        w, h = ii.get("width", 0), ii.get("height", 0)
        thumb = ii.get("thumburl") or ii.get("url") or ""
        if not thumb or w < 380 or h < 280:
            continue
        label = re.sub(r"^File:", "", title)
        label = re.sub(r"\.[a-zA-Z0-9]+$", "", label).replace("_", " ")[:42].strip()
        out.append({"url": thumb, "title": title, "label": label or query})
    return out


def _search_openverse(query: str, limit: int = 10) -> list[dict]:
    url = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({
        "q": query,
        "page_size": limit,
    })
    try:
        data = json.loads(_http_get(url))
    except Exception:
        return []
    out = []
    for r in data.get("results", []):
        img_url = r.get("url") or ""
        low = img_url.lower()
        title = (r.get("title") or query).strip()
        if not img_url or any(b in low for b in BLOCKED_DOMAINS) or any(b in title.lower() for b in BAD_TITLE_TERMS):
            continue
        w, h = r.get("width") or 0, r.get("height") or 0
        if (w and w < 400) or (h and h < 300):
            continue
        out.append({"url": img_url, "title": title, "label": title[:42]})
    return out


def fetch_broll_batch(out_dir: Path, queries: list[tuple[str, str]], target_count: int = 8) -> list[dict]:
    """Fetch up to `target_count` unique verified B-roll images.
    `queries` is [(query_str, default_label), ...].
    Returns [{image: Path, label: str}, ...].
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    if manifest_path.exists():
        cached = json.loads(manifest_path.read_text())
        valid = [c for c in cached if Path(c["image"]).exists()]
        if len(valid) >= target_count:
            return valid[:target_count]

    buckets: list[list[dict]] = []
    for q_str, q_label in queries:
        wm = _search_wikimedia(q_str, limit=12)
        buckets.append([{**item, "label": q_label or item["label"]} for item in wm])
    for idx_q, (q_str, q_label) in enumerate(queries):
        if len(buckets[idx_q]) < 4:
            ov = _search_openverse(q_str, limit=8)
            if ov:
                buckets[idx_q].extend([{**item, "label": q_label or item["label"]} for item in ov])

    candidates = []
    max_len = max((len(b) for b in buckets), default=0)
    for i in range(max_len):
        for b in buckets:
            if i < len(b):
                candidates.append(b[i])

    saved = []
    seen_hashes = set()
    seen_urls = set()
    idx = 0
    for cand in candidates:
        if len(saved) >= target_count:
            break
        u = cand["url"]
        if u in seen_urls:
            continue
        seen_urls.add(u)
        try:
            raw = _http_get(u, timeout=15)
            hsh = hashlib.sha256(raw).hexdigest()
            if hsh in seen_hashes:
                continue
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            if min(im.size) < 300:
                continue
            seen_hashes.add(hsh)
            dest = out_dir / f"broll_{idx:02d}.jpg"
            im.save(dest, quality=92)
            saved.append({"image": str(dest), "label": cand["label"]})
            idx += 1
            time.sleep(0.35)
        except Exception:
            continue

    manifest_path.write_text(json.dumps(saved, indent=2))
    return saved
