"""Decode news links (including Google News RSS), scrape story-specific photos/facts, and cut logo-free 1:1 B-roll clips."""
import hashlib
import io
import json
import re
import subprocess
import urllib.parse
from pathlib import Path

import httpx
from PIL import Image, ImageStat

import broll_fetcher
import hiffi_bridge as bridge

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
BAD_IMG_WORDS = (
    "logo", "banner", "wordmark", "favicon", "sprite", "avatar", "icon", "placeholder",
    "default", "promo", "newsletter", "subscribe", "ad_", "/ads/", "badge", "button",
    "share", "pixel", "1x1", ".svg", "getty", "shutterstock", "alamy", "watermark",
)
NAV_NOISE = (
    "click to expand", "open menu", "log out account", "manage account", "privacy policy",
    "terms of use", "blogherads", "share on facebook", "share on x", "more stories by",
    "print this article", "add us as a", "sign up for", "newsletter",
)


def decode_google_news_url(url: str) -> str:
    """Resolve Google News RSS wrapper URL into the real publisher URL."""
    if not url or "news.google.com" not in url:
        return url
    try:
        with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": UA}) as client:
            r = client.get(url)
            m_ts = re.search(r'data-n-a-ts="(\d+)"', r.text)
            m_sg = re.search(r'data-n-a-sg="([^"]+)"', r.text)
            m_id = re.search(r"/articles/([^/?]+)", str(r.url))
            if not (m_ts and m_sg and m_id):
                return str(r.url)
            art_id, ts, sg = m_id.group(1), m_ts.group(1), m_sg.group(1)
            payload = [
                "Fbv4je",
                f'["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{art_id}",{ts},"{sg}"]',
            ]
            body = "f.req=" + urllib.parse.quote(json.dumps([[payload]]))
            res = client.post(
                "https://news.google.com/_/DotsSplashUi/data/batchexecute",
                content=body,
                headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
            )
            for line in res.text.splitlines():
                if "garturlres" in line:
                    urls = re.findall(r'https?://[^"\\]+', line)
                    if urls:
                        return urls[0]
    except Exception:
        pass
    return url


def find_news_links_by_headline(title: str, artists: list[str]) -> list[str]:
    """Search Google News RSS when a news topic has no source_links yet and decode matching publisher URLs."""
    q_clean = re.sub(r"\s*[-|]\s*(Billboard|XXL|Complex|Vibe|HotNewHipHop|AllHipHop).*$", "", title or "", flags=re.I).strip()
    if not q_clean:
        return []
    rss_url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({
        "q": q_clean[:100], "hl": "en-US", "gl": "US", "ceid": "US:en",
    })
    try:
        r = httpx.get(rss_url, timeout=12, follow_redirects=True, headers={"User-Agent": UA})
        items = re.findall(r"<item>.*?<title>(.*?)</title>.*?<link>(.*?)</link>", r.text, flags=re.S)
        tokens = {t.lower() for t in re.findall(r"[A-Za-z0-9']{3,}", q_clean)} | {a.lower() for a in artists}
        scored = []
        for it_title, it_link in items[:10]:
            it_tokens = {t.lower() for t in re.findall(r"[A-Za-z0-9']{3,}", it_title)}
            overlap = len(tokens & it_tokens)
            if overlap >= 2:
                scored.append((overlap, it_link.strip()))
        scored.sort(reverse=True)
        out = []
        for _, lk in scored[:2]:
            dec = decode_google_news_url(lk)
            if dec and "news.google.com" not in dec:
                out.append(dec)
        return out
    except Exception:
        return []


def _extract_clean_article(html_text: str) -> tuple[str, list[str], list[str]]:
    """Extract clean article text, story-only image URLs (before sidebar/related), and embedded YouTube IDs."""
    # Strip nav/aside/footer widgets so sidebar promo thumbnails (unrelated stories) never leak in
    stripped = re.sub(r"<(?:aside|nav|footer|script|style)[^>]*>.*?</(?:aside|nav|footer|script|style)>", " ", html_text, flags=re.S | re.I)
    body_cut = stripped
    for marker in ("Recommended For You", "You Might Also Like", "pmc-related", "article-bottom-related", 'id="comments"'):
        pos = body_cut.find(marker)
        if pos > 1500:
            body_cut = body_cut[:pos]

    raw_imgs = []
    raw_imgs += re.findall(r'property=["\'](?:og|twitter):image["\'][^>]*content=["\'](https?://[^"\']+)["\']', html_text, flags=re.I)
    raw_imgs += re.findall(r'content=["\'](https?://[^"\']+)["\'][^>]*property=["\'](?:og|twitter):image["\']', html_text, flags=re.I)

    art_m = re.search(r"<(?:article|main)[^>]*>.*?</(?:article|main)>", body_cut, flags=re.S | re.I)
    story_chunk = art_m.group(0) if art_m else body_cut
    # Only extract explicit featured/figure/gallery/content imgs inside story_chunk
    fig_chunks = re.findall(r"<(?:figure|picture)[^>]*>.*?</(?:figure|picture)>", story_chunk, flags=re.S | re.I)
    for fc in fig_chunks:
        raw_imgs += re.findall(r'(?:src|data-src|data-lazy-src)=["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp)(?:\?[^"\']*)?)["\']', fc, flags=re.I)
    raw_imgs += re.findall(r'(?:src|data-src|data-lazy-src)=["\'](https?://[^"\']+/wp-content/uploads/[^"\']+\.(?:jpg|jpeg|png|webp)(?:\?[^"\']*)?)["\']', story_chunk, flags=re.I)
    raw_imgs += re.findall(r'class=["\'][^"\']*(?:featured|hero|wp-image)[^"\']*["\'][^>]*src=["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp)(?:\?[^"\']*)?)["\']', story_chunk, flags=re.I)

    # Embedded YouTube IDs inside story_chunk
    yt_ids = re.findall(r"https?://(?:www\.)?(?:youtube\.com/(?:embed/|watch\?v=)|youtu\.be/)([A-Za-z0-9_-]{11})", story_chunk)

    # Clean story paragraphs
    paras = re.findall(r"<p[^>]*>(.*?)</p>", story_chunk, flags=re.S | re.I)
    kept = []
    for p in paras:
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", p)).strip()
        txt = txt.replace("&#8216;", "'").replace("&#8217;", "'").replace("&#x201C;", '"').replace("&#x201D;", '"').replace("&amp;", "&").replace("&nbsp;", " ")
        low = txt.lower()
        if len(txt) < 42 or any(noise in low for noise in NAV_NOISE):
            continue
        kept.append(txt)

    clean_imgs = []
    seen_base = set()
    for iu in raw_imgs:
        low = iu.lower()
        if any(bad in low for bad in BAD_IMG_WORDS):
            continue
        base = iu.split("?")[0]
        if base in seen_base:
            continue
        seen_base.add(base)
        clean_imgs.append(iu)

    return " ".join(kept)[:4500], clean_imgs, list(dict.fromkeys(yt_ids))


def _save_clean_image(raw_bytes: bytes, dest: Path, seen_hashes: set[str], trim_edges: float = 0.05) -> bool:
    try:
        hsh = hashlib.sha256(raw_bytes).hexdigest()
        if hsh in seen_hashes:
            return False
        im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        w, h = im.size
        if w < 380 or h < 260:
            return False
        if trim_edges > 0:
            dx, dy = int(w * trim_edges), int(h * trim_edges)
            if w - dx * 2 >= 300 and h - dy * 2 >= 240:
                im = im.crop((dx, dy, w - dx, h - dy))
        mean_lum = sum(ImageStat.Stat(im).mean[:3]) / 3.0
        if mean_lum < 12 or mean_lum > 244:
            return False
        seen_hashes.add(hsh)
        im.save(dest, quality=92)
        return True
    except Exception:
        return False


def _search_and_cut_yt_brolls(
    clean_title: str,
    track_name: str,
    artists: list[str],
    embedded_ids: list[str],
    out_dir: Path,
    seen_hashes: set[str],
    max_clips: int = 2,
    max_thumbs: int = 2,
) -> tuple[list[Path], list[Path]]:
    """Search YouTube for exact song/story videos, cut 1:1 logo-safe MP4 clips + extract clean frames."""
    main_artist = artists[0] if artists else ""
    search_artist = {
        "ye": "Kanye West", "kanye": "Kanye West", "hov": "Jay-Z", "drizzy": "Drake"
    }.get(main_artist.lower(), main_artist)

    candidates: list[dict] = [{"id": vid, "title": clean_title, "duration": 180} for vid in embedded_ids]
    queries = []
    if track_name and search_artist:
        queries.append(f"{search_artist} {track_name}")
    queries.append(clean_title)
    if search_artist:
        queries.append(f"{search_artist} official 2026")

    seen_vid_ids = {c["id"] for c in candidates}
    for q in queries[:2]:
        try:
            res = subprocess.run(
                ["yt-dlp", "--flat-playlist", "--dump-single-json", f"ytsearch4:{q}"],
                capture_output=True, text=True, timeout=20,
            )
            if res.returncode == 0 and res.stdout.strip():
                entries = json.loads(res.stdout).get("entries", [])
                for e in entries:
                    vid = e.get("id")
                    dur = e.get("duration") or 0
                    v_title = (e.get("title") or "").lower()
                    v_chan = (e.get("channel") or "").lower()
                    if not vid or vid in seen_vid_ids or dur > 600:
                        continue
                    # Must match artist or track name to avoid random unrelated videos
                    check_terms = [t.lower() for t in (main_artist, search_artist, track_name) if t and len(t) >= 2]
                    if check_terms and not any(t in v_title or t in v_chan for t in check_terms):
                        continue
                    seen_vid_ids.add(vid)
                    thumbs = e.get("thumbnails") or []
                    t_url = thumbs[-1].get("url", "") if thumbs else f"https://i.ytimg.com/vi/{vid}/hq720.jpg"
                    candidates.append({"id": vid, "title": e.get("title", ""), "duration": dur, "thumb": t_url})
        except Exception:
            continue

    clips_saved: list[Path] = []
    thumbs_saved: list[Path] = []
    out_dir.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=12, follow_redirects=True, headers={"User-Agent": UA}) as client:
        for idx, cand in enumerate(candidates[:4]):
            vid = cand["id"]
            # 1) Cut clean 5-second logo-cropped 1:1 MP4 clip
            if len(clips_saved) < max_clips:
                raw_mp4 = out_dir / f"yt_raw_{idx}.mp4"
                sq_mp4 = out_dir / f"clip_{len(clips_saved):02d}.mp4"
                try:
                    dur = float(cand.get("duration") or 60)
                    s_t = 6 if dur > 25 else 2
                    e_t = s_t + 6
                    subprocess.run(
                        [
                            "yt-dlp", "-q", "--no-warnings",
                            "--download-sections", f"*{s_t}-{e_t}",
                            "-f", "bv*[height<=720][ext=mp4]/b[ext=mp4]/b",
                            "-o", str(raw_mp4), f"https://www.youtube.com/watch?v={vid}",
                        ],
                        capture_output=True, timeout=30,
                    )
                    if raw_mp4.exists() and raw_mp4.stat().st_size > 15_000:
                        # Crop 9% off every edge to strip any third-party corner/channel watermarks, then center-crop 1:1 1080x1080
                        subprocess.run(
                            [
                                "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_mp4),
                                "-an", "-t", "5.0",
                                "-vf", "crop=iw*0.82:ih*0.82:(iw-iw*0.82)/2:(ih-ih*0.82)/2,crop='min(iw,ih)':'min(iw,ih)',scale=1080:1080,setsar=1",
                                "-c:v", "libx264", "-preset", "fast", "-crf", "21",
                                "-r", "30", "-g", "30", "-keyint_min", "30", "-movflags", "+faststart",
                                str(sq_mp4),
                            ],
                            check=True, capture_output=True, timeout=30,
                        )
                        raw_mp4.unlink(missing_ok=True)
                        # Check mean brightness of midpoint frame
                        probe_png = out_dir / f"_chk_{idx}.png"
                        subprocess.run(
                            ["ffmpeg", "-y", "-loglevel", "error", "-ss", "2.0", "-i", str(sq_mp4), "-frames:v", "1", str(probe_png)],
                            capture_output=True, timeout=10,
                        )
                        if probe_png.exists():
                            lum = sum(ImageStat.Stat(Image.open(probe_png).convert("RGB")).mean[:3]) / 3.0
                            probe_png.unlink(missing_ok=True)
                            if 10 <= lum <= 245:
                                clips_saved.append(sq_mp4)
                            else:
                                sq_mp4.unlink(missing_ok=True)
                except Exception:
                    raw_mp4.unlink(missing_ok=True)

            # 2) Grab high-res thumbnail only if NOT a custom clickbait YT thumbnail (hq720_custom has big channel text overlays)
            if len(thumbs_saved) < max_thumbs:
                t_url = cand.get("thumb") or f"https://i.ytimg.com/vi/{vid}/hq720.jpg"
                if "custom" not in t_url.lower():
                    try:
                        raw_img = client.get(t_url).content
                        # Center-crop 16:9 YouTube official audio / video thumbs inward 16% horizontally to avoid pillarboxes/corner badges
                        im_chk = Image.open(io.BytesIO(raw_img)).convert("RGB")
                        tw, th = im_chk.size
                        if tw / max(1, th) > 1.5:
                            side_x = int((tw - th) * 0.5) if tw > th else 0
                            if side_x > 20:
                                im_chk = im_chk.crop((side_x + 12, 12, tw - side_x - 12, th - 12))
                                buf = io.BytesIO()
                                im_chk.save(buf, format="JPEG", quality=92)
                                raw_img = buf.getvalue()
                        t_dest = out_dir / f"yt_thumb_{len(thumbs_saved):02d}.jpg"
                        if _save_clean_image(raw_img, t_dest, seen_hashes, trim_edges=0.04):
                            thumbs_saved.append(t_dest)
                    except Exception:
                        pass

    return clips_saved, thumbs_saved


def gather_story_package(
    title: str,
    artists: list[str],
    source_links: list[str],
    out_dir: Path,
    target_media: int = 6,
    include_clips: bool = True,
) -> dict:
    """Gather real article facts, story photos (logo-trimmed), and 1:1 logo-cropped YouTube B-roll clips."""
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_title = re.sub(r"\s*[-|]\s*(Billboard|XXL|Complex|Vibe|HotNewHipHop|AllHipHop|ABC News).*$", "", title or "", flags=re.I)
    clean_title = re.sub(r":\s*(Stream It Here|Listen Now|Listen Here|Watch Now|Watch).*$", "", clean_title, flags=re.I).strip(" -:")
    m_song = re.search(r"[‘'\"“]([^’'\"”]{2,40})[’'\"”]", clean_title)
    track_name = m_song.group(1) if m_song else ""

    urls_to_try = [decode_google_news_url(u) for u in (source_links or []) if u and "youtube.com" not in u and "youtu.be" not in u]
    if not urls_to_try:
        urls_to_try = find_news_links_by_headline(title, artists)

    article_texts = []
    article_img_urls = []
    embedded_yt_ids = []
    with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": UA}) as client:
        for u in urls_to_try[:2]:
            try:
                r = client.get(u)
                if r.status_code == 200:
                    txt, imgs, yts = _extract_clean_article(r.text)
                    if txt:
                        article_texts.append(f"SOURCE ({u}):\n{txt}")
                    article_img_urls.extend(imgs)
                    embedded_yt_ids.extend(yts)
            except Exception:
                continue

    seen_hashes: set[str] = set()
    images: list[Path] = []
    with httpx.Client(timeout=12, follow_redirects=True, headers={"User-Agent": UA}) as client:
        for iu in article_img_urls[:8]:
            if len(images) >= 4:
                break
            try:
                raw = client.get(iu).content
                dest = out_dir / f"story_img_{len(images):02d}.jpg"
                if _save_clean_image(raw, dest, seen_hashes, trim_edges=0.05):
                    images.append(dest)
            except Exception:
                continue

    clips: list[Path] = []
    if include_clips or len(images) < target_media:
        yt_clips, yt_thumbs = _search_and_cut_yt_brolls(
            clean_title, track_name, artists, embedded_yt_ids, out_dir, seen_hashes,
            max_clips=2 if include_clips else 0,
            max_thumbs=max(1, target_media - len(images)),
        )
        clips.extend(yt_clips)
        images.extend(yt_thumbs)

    # Top up remaining photo slots ONLY if real news sources + YouTube gave fewer than target_media
    total_assets = len(clips) + len(images)
    if total_assets < target_media:
        main_artist = artists[0] if artists else (clean_title.split()[0] if clean_title else "Hip Hop")
        search_artist = {"ye": "Kanye West", "kanye": "Kanye West", "hov": "Jay-Z", "drizzy": "Drake"}.get(main_artist.lower(), main_artist)
        fallback = broll_fetcher.fetch_broll_batch(
            out_dir / "_fallback",
            [(search_artist, main_artist.upper()), (f"{search_artist} concert", "LIVE")],
            target_count=target_media - total_assets,
        )
        for it in fallback:
            p = Path(it["image"])
            if p.exists():
                images.append(p)

    return {
        "article_text": "\n\n".join(article_texts)[:4500],
        "article_urls": urls_to_try,
        "images": images,
        "clips": clips,
    }
