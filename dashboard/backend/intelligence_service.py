"""Instagram Competitor Research, Reel Analyzer, Hiffi Insights & Feedback Loop."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import httpx

import hiffi_bridge as bridge
import script_agent
from db import get_db

GRAPH_BASE = "https://graph.facebook.com/v21.0"
WHISPER_MODEL = Path.home() / ".cache/whisper/ggml-small.en.bin"
PATH_ENV = f"/opt/homebrew/bin:/usr/local/bin:{os.environ.get('PATH', '')}"


def _extract_username(url_or_handle: str) -> str:
    s = (url_or_handle or "").strip().lstrip("@")
    m = re.search(r"instagram\.com/([A-Za-z0-9._]+)", s)
    return m.group(1).strip("/") if m else s.split("/")[0]


def add_competitor_page(
    profile_url: str,
    category: str = "Hip-Hop Media",
    notes: str = "",
    followers_count: int | None = None,
    account_id: int | None = None,
):
    """Add or update a competitor Instagram reference page scoped to an account."""
    import account_service

    aid = account_service.resolve_account_id(account_id=account_id)
    username = _extract_username(profile_url)
    if not username:
        raise ValueError("Invalid Instagram profile URL or username")
    url = profile_url if profile_url.startswith("http") else f"https://www.instagram.com/{username}/"
    display_name = username
    metrics_source = "user_provided" if followers_count is not None else "unavailable"
    common_topics = []
    frequent_artists = []
    caption_patterns = ""

    # Try official Meta Business Discovery if an IG Professional account is connected
    with get_db() as conn:
        acc = conn.execute("SELECT ig_user_id, access_token FROM instagram_accounts ORDER BY is_default DESC, id ASC LIMIT 1").fetchone()
    if acc:
        try:
            with httpx.Client(timeout=20) as client:
                r = client.get(f"{GRAPH_BASE}/{acc['ig_user_id']}", params={
                    "fields": f"business_discovery.username({username}){{username,name,followers_count,media_count,media.limit(10){{caption,like_count,comments_count,media_type}}}}",
                    "access_token": acc["access_token"],
                })
                if r.status_code == 200 and "business_discovery" in r.json():
                    bd = r.json()["business_discovery"]
                    display_name = bd.get("name") or username
                    followers_count = bd.get("followers_count", followers_count)
                    metrics_source = "verified_api"
                    captions = [m.get("caption", "") for m in bd.get("media", {}).get("data", []) if m.get("caption")]
                    if captions:
                        artists_cfg = bridge.get_settings().get("research", {}).get("artists", [])
                        joined = " ".join(captions).lower()
                        frequent_artists = [a for a in artists_cfg if a.lower() in joined][:8]
                        caption_patterns = f"Analyzed {len(captions)} recent captions via Meta Business Discovery."
        except Exception:
            pass

    with get_db() as conn:
        conn.execute(
            """INSERT INTO competitor_pages
               (account_id, username, profile_url, display_name, category, followers_count, metrics_source,
                frequent_artists_json, common_topics_json, caption_patterns, notes, last_analyzed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(username) DO UPDATE SET
                 account_id=excluded.account_id,
                 profile_url=excluded.profile_url, display_name=excluded.display_name, category=excluded.category,
                 followers_count=COALESCE(excluded.followers_count, competitor_pages.followers_count),
                 metrics_source=excluded.metrics_source,
                 frequent_artists_json=excluded.frequent_artists_json,
                 caption_patterns=CASE WHEN excluded.caption_patterns != '' THEN excluded.caption_patterns ELSE competitor_pages.caption_patterns END,
                 notes=CASE WHEN excluded.notes != '' THEN excluded.notes ELSE competitor_pages.notes END,
                 last_analyzed_at=datetime('now')""",
            (aid, username, url, display_name, category, followers_count, metrics_source,
             json.dumps(frequent_artists), json.dumps(common_topics), caption_patterns, notes),
        )
    return list_competitor_pages(account_id=aid)


def list_competitor_pages(account_id: int | None = None):
    with get_db() as conn:
        if account_id is not None:
            rows = conn.execute("SELECT * FROM competitor_pages WHERE account_id = ? ORDER BY id DESC", (account_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM competitor_pages ORDER BY id DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("top_formats_json", "frequent_artists_json", "common_topics_json"):
            d[k.replace("_json", "")] = json.loads(d.pop(k, "[]"))
        out.append(d)
    return out


def delete_competitor_page(page_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM competitor_pages WHERE id = ?", (page_id,))
    return {"ok": True}


def _transcribe_local_mp4(mp4_path: Path) -> tuple[str, float]:
    """Transcribe a user-uploaded Reel MP4 using ffmpeg + whisper-cli and probe duration."""
    env = {**os.environ, "PATH": PATH_ENV}
    dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(mp4_path)],
        env=env, text=True,
    ).strip() or 0)
    workdir = Path(tempfile.mkdtemp(prefix="reel-analyze-"))
    wav = workdir / "audio.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4_path), "-ar", "16000", "-ac", "1", str(wav)], env=env, check=True)
    subprocess.run(
        ["whisper-cli", "-m", str(WHISPER_MODEL), "-f", str(wav), "-oj", "-of", str(workdir / "out"), "-np"],
        env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    segs = json.loads((workdir / "out.json").read_text()).get("transcription", [])
    transcript = " ".join(s.get("text", "").strip() for s in segs).strip()
    return transcript, round(dur, 2)


def analyze_reel(
    reel_url: str,
    account_name: str = "",
    topic: str = "",
    featured_artists: list[str] | None = None,
    views: int | None = None,
    likes: int | None = None,
    comments: int | None = None,
    shares: int | None = None,
    duration_sec: float | None = None,
    caption_text: str = "",
    local_mp4_path: Path | None = None,
    account_id: int | None = None,
):
    """Run structured 10-point Reel analysis from URL metadata + optional uploaded MP4."""
    import account_service

    aid = account_service.resolve_account_id(account_id=account_id)
    transcript = ""
    if local_mp4_path and local_mp4_path.exists():
        try:
            transcript, probed_dur = _transcribe_local_mp4(local_mp4_path)
            if not duration_sec:
                duration_sec = probed_dur
        except Exception:
            pass

    eng_rate = None
    if views and views > 0 and (likes is not None or comments is not None or shares is not None):
        total_eng = (likes or 0) + (comments or 0) + (shares or 0)
        eng_rate = round((total_eng / views) * 100, 2)

    metrics_source = "user_provided" if any(v is not None for v in (views, likes, comments, shares)) else "unavailable"
    artists = featured_artists or []

    prompt = f"""Analyze this hip-hop Instagram Reel and return ONLY a JSON object with these 10 keys:
1. "topic": concise central story/topic
2. "featured_artists": list of featured rapper/artist names
3. "hook": what is the opening hook?
4. "retention_mechanism": how does the video retain attention?
5. "storytelling_structure": what is the storytelling structure?
6. "reaction_moment": which moment makes people react?
7. "editing_techniques": what editing techniques are used?
8. "captions_style": what captions and on-screen text are used?
9. "broll_style": what background footage, podcast clips, or visual references are used?
10. "share_comment_triggers": what makes people comment or share it?
11. "why_performed": why might this Reel have performed well? (Note correlation vs causation carefully.)

Reel URL: {reel_url}
Account: {account_name or 'Unknown'}
Provided Topic: {topic}
Provided Caption: {caption_text}
Metrics ({metrics_source}): views={views}, likes={likes}, comments={comments}, shares={shares}, duration={duration_sec}s
Transcript from video: {transcript[:5000] if transcript else 'Not provided (no video file uploaded).'}
"""
    analysis = None
    try:
        analysis = script_agent.call_llm_json(prompt)
    except Exception:
        analysis = None

    if not analysis:
        analysis = {
            "topic": topic or "Hip-hop Reel",
            "featured_artists": artists,
            "hook": caption_text[:80] if caption_text else "Opening statement / visual hook (upload MP4 or add transcript for deeper analysis).",
            "retention_mechanism": "Fast pacing and direct subject focus.",
            "storytelling_structure": "Hook -> Core Claim -> Payoff",
            "reaction_moment": "Key claim or punchline.",
            "editing_techniques": "Vertical 9:16 crop with on-screen captions.",
            "captions_style": "Word-timed captions.",
            "broll_style": "Podcast clip / context visuals.",
            "share_comment_triggers": "Debatable take or breaking hip-hop update.",
            "why_performed": "Strong artist relevance and clear framing." if eng_rate else "Metrics unavailable; qualitative structure logged.",
        }

    final_artists = analysis.get("featured_artists") or artists
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO reel_analyses
               (account_id, reel_url, account_name, featured_artists_json, topic, views, likes, comments, shares,
                duration_sec, engagement_rate, metrics_source, transcript, hook, retention_mechanism,
                storytelling_structure, reaction_moment, editing_techniques, captions_style,
                broll_style, share_comment_triggers, why_performed, local_video_path)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                aid, reel_url, account_name, json.dumps(final_artists), analysis.get("topic") or topic,
                views, likes, comments, shares, duration_sec, eng_rate, metrics_source, transcript,
                analysis.get("hook", ""), analysis.get("retention_mechanism", ""),
                analysis.get("storytelling_structure", ""), analysis.get("reaction_moment", ""),
                analysis.get("editing_techniques", ""), analysis.get("captions_style", ""),
                analysis.get("broll_style", ""), analysis.get("share_comment_triggers", ""),
                analysis.get("why_performed", ""), str(local_mp4_path or ""),
            ),
        )
        rid = cur.lastrowid
    return next((r for r in list_reel_analyses(account_id=aid) if r["id"] == rid), None)


def list_reel_analyses(account_id: int | None = None):
    with get_db() as conn:
        if account_id is not None:
            rows = conn.execute("SELECT * FROM reel_analyses WHERE account_id = ? ORDER BY id DESC", (account_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM reel_analyses ORDER BY id DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["featured_artists"] = json.loads(d.pop("featured_artists_json", "[]"))
        out.append(d)
    return out


def sync_hiffi_insights(account_id: int | None = None):
    """Fetch an account's own Reels & Insights via official Meta Instagram Graph API."""
    import account_service

    aid = account_service.resolve_account_id(account_id=account_id)
    acc_obj = account_service.get_account(aid)
    with get_db() as conn:
        acc = None
        if acc_obj and acc_obj.get("ig_account_id"):
            acc = conn.execute("SELECT * FROM instagram_accounts WHERE id = ?", (acc_obj["ig_account_id"],)).fetchone()
        if not acc:
            acc = conn.execute("SELECT * FROM instagram_accounts ORDER BY is_default DESC, id ASC LIMIT 1").fetchone()
    if not acc:
        raise RuntimeError("No Instagram Professional account connected. Connect your account in Settings first.")
    acc = dict(acc)
    token = acc["access_token"]
    ig_uid = acc["ig_user_id"]
    artists_cfg = bridge.get_settings().get("research", {}).get("artists", [])

    with httpx.Client(timeout=30) as client:
        media_resp = client.get(f"{GRAPH_BASE}/{ig_uid}/media", params={
            "fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
            "limit": 25,
            "access_token": token,
        })
        if media_resp.status_code != 200:
            raise RuntimeError(f"Meta Graph API error: {media_resp.text}")
        items = media_resp.json().get("data", [])

        fetched = []
        for m in items:
            mid = m["id"]
            views = reach = shares = saved = 0
            ins_resp = client.get(f"{GRAPH_BASE}/{mid}/insights", params={
                "metric": "plays,reach,shares,saved",
                "access_token": token,
            })
            if ins_resp.status_code == 200:
                for metric in ins_resp.json().get("data", []):
                    val = metric.get("values", [{}])[0].get("value", 0)
                    if metric["name"] == "plays":
                        views = int(val)
                    elif metric["name"] == "reach":
                        reach = int(val)
                    elif metric["name"] == "shares":
                        shares = int(val)
                    elif metric["name"] == "saved":
                        saved = int(val)
            likes = int(m.get("like_count", 0))
            comments = int(m.get("comments_count", 0))
            eng_rate = round(((likes + comments + shares + saved) / max(views, reach, 1)) * 100, 2) if (views or reach) else 0.0
            cap = m.get("caption", "")
            matched_artist = next((a for a in artists_cfg if a.lower() in cap.lower()), "")
            fetched.append({
                "ig_media_id": mid, "permalink": m.get("permalink", ""), "caption": cap,
                "media_type": m.get("media_product_type") or m.get("media_type", "REELS"),
                "timestamp": m.get("timestamp", ""), "views": views, "reach": reach,
                "likes": likes, "comments": comments, "shares": shares, "saved": saved,
                "engagement_rate": eng_rate, "featured_artist": matched_artist,
                "topic": cap.splitlines()[0][:80] if cap else "",
            })

    avg_views = sum(x["views"] for x in fetched) / max(len(fetched), 1)
    with get_db() as conn:
        for x in fetched:
            tier = "top" if x["views"] >= avg_views * 1.4 and x["views"] > 0 else ("low" if x["views"] < avg_views * 0.6 else "average")
            conn.execute(
                """INSERT INTO hiffi_insights
                   (account_id, ig_media_id, permalink, caption, media_type, timestamp, views, reach, likes, comments,
                    shares, saved, engagement_rate, topic, featured_artist, performance_tier, snapshot_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                   ON CONFLICT(ig_media_id) DO UPDATE SET
                     account_id=excluded.account_id,
                     views=excluded.views, reach=excluded.reach, likes=excluded.likes, comments=excluded.comments,
                     shares=excluded.shares, saved=excluded.saved, engagement_rate=excluded.engagement_rate,
                     performance_tier=excluded.performance_tier, snapshot_at=datetime('now')""",
                (aid, x["ig_media_id"], x["permalink"], x["caption"], x["media_type"], x["timestamp"],
                 x["views"], x["reach"], x["likes"], x["comments"], x["shares"], x["saved"],
                 x["engagement_rate"], x["topic"], x["featured_artist"], tier),
            )
    return get_hiffi_insights_summary(account_id=aid)


def get_hiffi_insights_summary(account_id: int | None = None):
    """Return an account's stored Reels insights + aggregated top artists/formats/feedback."""
    with get_db() as conn:
        if account_id is not None:
            rows = [dict(r) for r in conn.execute("SELECT * FROM hiffi_insights WHERE account_id = ? ORDER BY views DESC, id DESC", (account_id,)).fetchall()]
            fb = [dict(r) for r in conn.execute("SELECT * FROM prediction_feedback WHERE account_id = ? ORDER BY id DESC LIMIT 20", (account_id,)).fetchall()]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM hiffi_insights ORDER BY views DESC, id DESC").fetchall()]
            fb = [dict(r) for r in conn.execute("SELECT * FROM prediction_feedback ORDER BY id DESC LIMIT 20").fetchall()]
    avg_views = round(sum(r["views"] for r in rows) / max(len(rows), 1)) if rows else 0
    avg_eng = round(sum(r["engagement_rate"] for r in rows) / max(len(rows), 1), 2) if rows else 0.0
    artist_scores: dict[str, list[int]] = {}
    for r in rows:
        if r["featured_artist"]:
            artist_scores.setdefault(r["featured_artist"], []).append(r["views"])
    top_artists = sorted(
        [{"artist": a, "avg_views": round(sum(v) / len(v)), "count": len(v)} for a, v in artist_scores.items()],
        key=lambda x: x["avg_views"], reverse=True,
    )[:8]
    return {
        "reels": rows,
        "avg_views": avg_views,
        "avg_engagement_rate": avg_eng,
        "top_artists": top_artists,
        "feedback": fb,
    }


def get_intelligence_summary(account_id: int | None = None):
    """Aggregate Source 1 (Competitors), Source 2 (Viral Reels), and Source 3 (Account Insights) scoped by account."""
    pages = list_competitor_pages(account_id=account_id)
    reels = list_reel_analyses(account_id=account_id)
    hiffi_sum = get_hiffi_insights_summary(account_id=account_id)

    # Aggregate top hooks, artists, and formats across all 3 sources
    artist_freq: dict[str, int] = {}
    for p in pages:
        for a in p.get("frequent_artists", []):
            artist_freq[a] = artist_freq.get(a, 0) + 1
    for r in reels:
        for a in r.get("featured_artists", []):
            artist_freq[a] = artist_freq.get(a, 0) + 2
    for a in hiffi_sum["top_artists"]:
        artist_freq[a["artist"]] = artist_freq.get(a["artist"], 0) + 2

    trending_artists = sorted([{"artist": k, "weight": v} for k, v in artist_freq.items()], key=lambda x: x["weight"], reverse=True)[:10]
    return {
        "competitor_count": len(pages),
        "analyzed_reels_count": len(reels),
        "hiffi_reels_count": len(hiffi_sum["reels"]),
        "trending_artists": trending_artists,
        "top_hooks": [r["hook"] for r in reels[:6] if r.get("hook")],
        "hiffi_avg_views": hiffi_sum["avg_views"],
        "hiffi_avg_engagement": hiffi_sum["avg_engagement_rate"],
    }
