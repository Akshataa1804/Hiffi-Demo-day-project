"""Multi-Platform Content Adaptation Engine (1 central idea -> 5 platform-native edits)."""
import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import broll_fetcher
import carousel_generator
import hiffi_bridge as bridge
import script_agent
from db import get_db
from platform_profiles import PLATFORM_PROFILES

MP_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hiffi-mp")
PATH_ENV = f"/opt/homebrew/bin:/usr/local/bin:{os.environ.get('PATH', '')}"


def _run_cmd(cmd, cwd=None):
    env = {**os.environ, "PATH": PATH_ENV, "HIFFI_HOME": str(bridge.WORKSPACE_ROOT), "HF_HUB_DISABLE_XET": "1"}
    res = subprocess.run(cmd, cwd=str(cwd or bridge.WORKSPACE_ROOT), env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout or f"Command failed: {' '.join(cmd)}")[-1200:])
    return res.stdout


def _adapt_metadata(central: dict, platforms: list[str]) -> dict:
    """Generate distinct hooks, captions, hashtags, cut windows, and suitability per platform."""
    transcript = central.get("transcript", "")
    artists = json.loads(central.get("artists_json") or "[]")
    prompt = f"""Adapt ONE central hip-hop story for these platforms: {', '.join(platforms)}.
NEVER reuse identical captions or hooks across platforms. Preserve original facts and meaning.

Topic: {central['title']}
Summary: {central['summary']}
Artists: {', '.join(artists)}
Transcript snippet (if video): {transcript[:6000]}

Platform Rules:
- NEVER write "Proof of concept", "PROOF:", or "PROOF & CONTEXT" in any hook, banner, caption, or script.
- ALWAYS keep captions & hooks warm, gossipy, human, and never stiff engagement-bait ("Stay locked in", "Drop your thoughts in the comments").
- instagram: 25-45s, strong visual stop-scroll hook, warm storytelling + context visuals.
- facebook: 35-60s, context-first opening understandable to broad audiences.
- tiktok: 20-45s, conversational cold-open hook, immediate punchline/reaction.
- x: 30-90s, 1:1 square, news-first lead + sharp debate-sparking post for replies/quote posts. Set "hook" to a clean 2-4 word topic tag (e.g. "TOUR DISPUTE" or artist name).
- youtube_shorts: 30-60s, Hook->Context->Conflict->Payoff, mirrored top clip + continuous bottom context B-rolls.
- carousel: 5 visual photo slides tailored for X & Facebook news feeds, crisp headline + debate question.

Return ONLY JSON object keyed by platform name, each with:
- "suitability_score": 0-100
- "suitability_reason": 1 sentence
- "hook": short on-screen headline/hook tailored to that platform
- "title": platform title / searchable title
- "caption": unique platform-native post text / caption
- "hashtags": space-separated hashtags (or comma tags for YouTube)
- "seo_description": description for YouTube/Facebook (empty string for others)
- "start_sec": number (if transcript available, else 45)
- "end_sec": number (matching platform duration range)
"""
    try:
        res = script_agent.call_llm_json(prompt)
        if isinstance(res, dict):
            return res
    except Exception:
        pass

    clean_t = script_agent._clean_news_title(central["title"])
    base_pick = script_agent.pick_clip_moment(transcript, clean_t, artists) if transcript else {"start_sec": 45.0, "end_sec": 81.0}
    s0 = float(base_pick.get("start_sec", 45.0))
    artist_tags = " ".join(f"#{''.join(c for c in a if c.isalnum())}" for a in artists[:3] if a)
    main_artist = artists[0] if artists else "Hip-Hop"
    out = {}
    for p in platforms:
        prof = PLATFORM_PROFILES[p]
        if p == "instagram":
            hook, cap = clean_t[:62], f"{clean_t} 👀 Nobody saw that coming — fair take or wild reach?"
            ps, pe, score = s0, s0 + 30.0, 92
        elif p == "facebook":
            hook, cap = f"Here's what happened: {clean_t[:44]}", f"Here's the full context on {clean_t}. {central['summary']} Where do you stand on this?"
            ps, pe, score = max(0.0, s0 - 12.0), s0 + 40.0, 86
        elif p == "tiktok":
            hook, cap = "Wait until you hear this", f"Wait until you hear what just came up about {main_artist} 😳"
            ps, pe, score = s0 + 6.0, s0 + 30.0, 90
        elif p == "x":
            hook = f"{main_artist.upper()} IN THE NEWS"
            cap = f"{clean_t}. {central['summary'][:105]} — Is {main_artist} right here or way off?"
            ps, pe, score = max(0.0, s0 - 4.0), s0 + 56.0, 93
        elif p == "carousel":
            hook = clean_t[:65]
            cap = f"{clean_t} 📲 Swipe through the full breakdown — what's your honest verdict?"
            ps, pe, score = 0.0, 0.0, 91
        else:
            hook, cap = f"{main_artist}: {clean_t[:54]}", f"{clean_t} | Full context & reaction."
            ps, pe, score = s0, s0 + 42.0, 90
        out[p] = {
            "suitability_score": score if p != "youtube_long" else 74,
            "suitability_reason": (
                f"{pe - ps:.0f}s tailored edit with visual context B-rolls ({prof['goal']})."
                if p != "carousel"
                else "5-slide visual photo breakdown tailored for X & Facebook feeds."
            ),
            "hook": hook,
            "title": clean_t,
            "caption": cap,
            "hashtags": f"{artist_tags} #HipHopNews #HipHop #RapCulture #Hiffi".strip(),
            "seo_description": f"{clean_t}\n\n{central['summary']}" if "youtube" in p else "",
            "start_sec": ps,
            "end_sec": pe,
        }
    return out


def analyze_best_platform(central: dict, suggested_format: str = "", allowed: list[str] | None = None) -> tuple[str, str]:
    """Analyze the topic once and pick ONLY the single best platform/format."""
    pool = allowed or ["instagram", "facebook", "tiktok", "x", "youtube_shorts", "carousel"]
    has_video = bool((central.get("source_video_url") or "").strip())
    title = script_agent._clean_news_title(central.get("title") or "")
    summary = central.get("summary") or ""
    low = f"{title} {summary} {suggested_format}".lower()

    prompt = f"""Pick the SINGLE BEST format/platform from {pool} for this hip-hop topic:
Title: {title}
Summary: {summary}
Has source podcast/interview video: {has_video}
Suggested format: {suggested_format}

Guidelines:
- "carousel": Best for news updates without video (new song/album drops, lists, Billboard chart news, fashion, multi-fact updates) -> ideal for X & Facebook.
- "x": Best for heated industry disputes, lawsuits, beefs, or controversial takes (when video exists -> 1:1 headshot + context B-rolls for debate).
- "youtube_shorts": Best for storytelling/explanation clips (mirrored 50/50 split with continuous bottom B-rolls).
- "instagram": Best for high-share celebrity gossip/moments (with 4-scene photo tea recap if no video, or dynamic clip if video).
- "facebook": Best for broad nostalgic discussions or older-gen context stories.
- "tiktok": Best for quick, funny, shocking <30s viral reactions.

Return ONLY JSON: {{"best_platform": "<one of {pool}>", "reason": "<1 clear sentence explaining why>"}}"""
    try:
        res = script_agent.call_llm_json(prompt)
        if isinstance(res, dict) and res.get("best_platform") in pool:
            return res["best_platform"], str(res.get("reason") or "Selected as top fit for this story.")
    except Exception:
        pass

    if not has_video:
        if any(k in low for k in ("song", "album", "single", "release", "releases", "stream", "billboard", "track", "countdown", "top ", "deal", "tour dates", "luxury", "birthday", "spotted")):
            if "carousel" in pool:
                return "carousel", "News/release story works best as a 5-slide photo carousel for X & Facebook."
        if any(k in low for k in ("remember", "throwback", "history", "years ago", "interview", "classic")):
            if "facebook" in pool:
                return "facebook", "Story-driven cultural update tailored as a warm visual recap for Facebook."
        pick = "instagram" if "instagram" in pool else pool[0]
        return pick, "Breaking gossip news packaged with warm conversational narration and context photos."

    if any(k in low for k in ("blasts", "slams", "lawsuit", "sued", "dispute", "contract", "beef", "feud", "calls out", "exposed", "responds", "controvers", "charged")):
        if "x" in pool:
            return "x", "Heated dispute & breaking reaction is best suited for an X 1:1 debate clip."
    if any(k in low for k in ("laugh", "hilarious", "funny", "narrated", "😭", "😂", "throwback", "react")):
        if "tiktok" in pool:
            return "tiktok", "Quick viral reaction fits TikTok fast-cut retention."
    if any(k in low for k in ("talks", "history", "explains", "early", "incident", "why", "story")):
        if "youtube_shorts" in pool:
            return "youtube_shorts", "Storytelling breakdown shines in the 50/50 mirrored split with continuous B-rolls on YouTube Shorts."
    pick = "instagram" if "instagram" in pool else pool[0]
    return pick, "High-share celebrity interview moment tailored for Instagram Reels."


def _clean_broll_label(text: str, artist: str) -> str:
    cleaned = re.sub(r"^(proof\s*(&|and)?\s*context|proof\s*of\s*concept|proof|context)\s*[:|-]\s*", "", text or "", flags=re.I).strip()
    return (cleaned or artist or "IN THE SPOTLIGHT")[:38].upper()


def _build_clip_inserts(central_id: int, when: str, platform: str, artists: list[str], clip_dur: float, banner_hint: str = "") -> Path | None:
    """Fetch 2 unique artist/context B-roll images for any video platform (no weird 'PROOF' labels)."""
    dur = max(12.0, float(clip_dur or 32.0))
    main_artist = artists[0] if artists else "Hip Hop"
    search_artist = script_agent.ARTIST_SEARCH_ALIASES.get(main_artist.lower(), main_artist)
    broll_dir = bridge.get_day_folders(when)["work"] / f"clip-broll-{central_id}"
    try:
        items = broll_fetcher.fetch_broll_batch(
            broll_dir,
            [(search_artist, _clean_broll_label(banner_hint, main_artist)), (f"{search_artist} concert", "ON STAGE / LIVE")],
            target_count=2,
        )
        if not items:
            return None
        slots = [round(dur * 0.22, 2), round(dur * 0.62, 2)]
        timeline = []
        for idx, it in enumerate(items[:2]):
            s = slots[idx]
            e = min(dur - 1.2, round(s + 3.2, 2))
            if e - s < 1.5:
                continue
            lbl = _clean_broll_label(banner_hint, main_artist) if (platform == "x" and idx == 0) else ""
            timeline.append({"image": it["image"], "start": s, "end": e, "label": lbl})
        if not timeline:
            return None
        inserts_path = broll_dir / f"inserts-{platform}.json"
        inserts_path.write_text(json.dumps(timeline, indent=2))
        return inserts_path
    except Exception:
        return None


def _build_shorts_inserts(central_id: int, when: str, title: str, artists: list[str], clip_dur: float) -> Path | None:
    """Fetch many unique context B-roll images and tile them continuously across [0, clip_dur] for Shorts bottom half."""
    dur = max(15.0, float(clip_dur or 42.0))
    target_n = max(6, min(10, int(dur // 5)))
    main_artist = artists[0] if artists else "Hip Hop"
    search_artist = script_agent.ARTIST_SEARCH_ALIASES.get(main_artist.lower(), main_artist)
    queries = [(search_artist, main_artist.upper())]
    if len(artists) > 1:
        s2 = script_agent.ARTIST_SEARCH_ALIASES.get(artists[1].lower(), artists[1])
        queries.append((s2, artists[1].upper()))
    queries.extend([
        (f"{search_artist} concert", "ON STAGE / LIVE"),
        (f"{search_artist} stage", "IN THE SPOTLIGHT"),
        ("hip hop recording studio", "IN THE STUDIO"),
    ])
    broll_dir = bridge.get_day_folders(when)["work"] / f"shorts-broll-{central_id}"
    try:
        items = broll_fetcher.fetch_broll_batch(broll_dir, queries, target_count=target_n)
        if not items:
            return None
        seg_len = dur / len(items)
        timeline = []
        for idx, it in enumerate(items):
            s = round(idx * seg_len, 2)
            e = round((idx + 1) * seg_len + 0.08, 2)
            timeline.append({"image": it["image"], "start": s, "end": e, "label": it["label"]})
        inserts_path = broll_dir / "inserts.json"
        inserts_path.write_text(json.dumps(timeline, indent=2))
        return inserts_path
    except Exception:
        return None


DEFAULT_ALL_PLATFORMS = ["instagram", "facebook", "tiktok", "x", "youtube_shorts", "carousel"]


def _render_variant(variant_id: int):
    with get_db() as conn:
        v = conn.execute(
            """SELECT pv.*, cc.date, cc.account_id, cc.title AS central_title, cc.summary, cc.artists_json, cc.source_video_url,
                      COALESCE(dt.source_links_json, '[]') AS source_links_json,
                      COALESCE(a.slug, 'official_hiphop') AS account_slug
               FROM platform_variants pv
               JOIN central_content cc ON cc.id = pv.central_id
               LEFT JOIN daily_topics dt ON dt.id = cc.topic_id
               LEFT JOIN accounts a ON a.id = cc.account_id
               WHERE pv.id = ?""",
            (variant_id,),
        ).fetchone()
        if not v:
            return
        v = dict(v)

    def upd(**kw):
        sets = ["updated_at = datetime('now')"] + [f"{k} = ?" for k in kw]
        with get_db() as conn:
            conn.execute(f"UPDATE platform_variants SET {', '.join(sets)} WHERE id = ?", [*kw.values(), variant_id])

    try:
        upd(status="rendering", stage_detail=f"Adapting for {PLATFORM_PROFILES[v['platform']]['label']}", progress_pct=45, error_message="")
        when = v["date"]
        acc_slug = v.get("account_slug") or "official_hiphop"
        slug = bridge.hiffi.slugify(v["central_title"])
        multi_root = bridge.WORKSPACE_ROOT / "days" / when / "2-final" / "multi"
        if acc_slug != "official_hiphop":
            multi_root = multi_root / acc_slug
        out_dir = multi_root / v["platform"]
        out_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = out_dir / f"{v['central_id']:02d}-{slug}.mp4"

        # Check if another completed variant on the same central_id has identical render params (Shared Master optimization)
        prof = PLATFORM_PROFILES[v["platform"]]
        with get_db() as conn:
            siblings = conn.execute(
                "SELECT * FROM platform_variants WHERE central_id = ? AND id != ? AND status = 'completed' AND output_file != ''",
                (v["central_id"], variant_id),
            ).fetchall()
        reused = None
        for sib in siblings:
            sib_prof = PLATFORM_PROFILES[sib["platform"]]
            if (
                abs(sib["start_sec"] - v["start_sec"]) < 1.0
                and abs(sib["end_sec"] - v["end_sec"]) < 1.0
                and sib["hook"] == v["hook"]
                and sib_prof["outro"] == prof["outro"]
                and sib_prof["aspect"] == prof["aspect"]
                and (sib["platform"] == "youtube_shorts") == (v["platform"] == "youtube_shorts")
            ):
                reused = sib
                break

        if reused and (bridge.WORKSPACE_ROOT / reused["output_file"]).exists():
            shutil.copy(bridge.WORKSPACE_ROOT / reused["output_file"], out_mp4)
            upd(
                status="completed", stage_detail=f"Shared master from {reused['platform']}", progress_pct=100,
                output_file=str(out_mp4.relative_to(bridge.WORKSPACE_ROOT)), shared_master_from_id=reused["id"],
            )
            return

        if v["platform"] == "carousel":
            carousel_dir = multi_root / "carousel" / f"{v['central_id']:02d}-{slug}"
            artists_list = json.loads(v.get("artists_json") or "[]")
            links_list = json.loads(v.get("source_links_json") or "[]")
            with get_db() as conn:
                cc = conn.execute("SELECT transcript FROM central_content WHERE id = ?", (v["central_id"],)).fetchone()
                tr = cc["transcript"] if cc else ""
            slides = carousel_generator.generate_carousel_slides(
                carousel_dir, v["central_title"], v["summary"], artists_list, v["summary"], tr, source_links=links_list
            )
            rel_slides = [str(s.relative_to(bridge.WORKSPACE_ROOT)) for s in slides]
            upd(status="completed", stage_detail="5 X/FB carousel slides ready", progress_pct=100, output_file=rel_slides[0] if rel_slides else "", carousel_slides_json=json.dumps(rel_slides))
            return

        if v["source_video_url"]:
            aspect = prof.get("aspect", "9:16")
            layout_arg = "broll-split" if v["platform"] == "youtube_shorts" else "track"
            cmd = [
                str(bridge.VENV_PYTHON), str(bridge.SCRIPTS_DIR / "make_clip.py"), v["source_video_url"],
                "--start", str(v["start_sec"]), "--end", str(v["end_sec"]),
                "--hook", v["hook"] if v["platform"] != "x" else "",
                "--aspect", aspect if aspect in ("9:16", "1:1") else "9:16",
                "--date", when, "--layout", layout_arg, "--out", str(out_mp4),
            ]
            artists_list = json.loads(v.get("artists_json") or "[]")
            clip_dur = max(0.0, float(v["end_sec"]) - float(v["start_sec"]))
            if v["platform"] == "youtube_shorts":
                cmd.append("--mirror")
                ins = _build_shorts_inserts(v["central_id"], when, v["central_title"], artists_list, clip_dur)
                if ins:
                    cmd.extend(["--inserts", str(ins)])
            else:
                ins = _build_clip_inserts(v["central_id"], when, v["platform"], artists_list, clip_dur, v["hook"])
                if ins:
                    cmd.extend(["--inserts", str(ins)])
            if v["platform"] == "tiktok":
                cmd.append("--exact")
            if not prof["outro"]:
                cmd.append("--no-outro")
            _run_cmd(cmd)
        else:
            # Visual gossip-voiceover recap pipeline for EVERY platform when topic is article/news
            aspect = prof.get("aspect", "9:16")
            recap_aspect = "1:1" if aspect == "1:1" else "9:16"
            post_dir = bridge.WORKSPACE_ROOT / "days" / when / "3-projects" / f"mp-{acc_slug}-{v['central_id']}-{v['platform']}"
            (post_dir / "source").mkdir(parents=True, exist_ok=True)
            script_text, spec, _, _ = script_agent.write_recap_package(
                {
                    "title": v["central_title"] or v["title"],
                    "summary": v["summary"],
                    "artists_json": v["artists_json"],
                    "source_links_json": v.get("source_links_json", "[]"),
                },
                post_dir,
                platform=v["platform"],
            )
            (post_dir / "source" / "script.json").write_text(json.dumps({"text": script_text}, indent=2))
            (post_dir / "source" / "spec.json").write_text(json.dumps(spec, indent=2))
            _run_cmd([str(bridge.VENV_PYTHON), str(bridge.SKILL_DIR / "templates/recap/tts_turbo.py"), str(post_dir), "--voice", "gossip"])
            _run_cmd([str(bridge.VENV_PYTHON), str(bridge.SKILL_DIR / "templates/recap/build.py"), str(post_dir), "--aspect", recap_aspect])
            raw_mp4 = bridge.get_day_folders(when)["work"] / f"mp-{acc_slug}-{v['central_id']}-{v['platform']}-raw.mp4"
            _run_cmd(["npx", "--yes", "hyperframes@0.9.11", "render", "-o", str(raw_mp4)], cwd=post_dir)
            _run_cmd([
                "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_mp4),
                "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "160k",
                "-movflags", "+faststart", str(out_mp4),
            ])

        if not out_mp4.exists() or out_mp4.stat().st_size < 50_000:
            raise RuntimeError(f"Output file missing or corrupt ({out_mp4.name})")
        dur_str = _run_cmd(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out_mp4)])
        if float(dur_str.strip() or 0) < 12.0:
            out_mp4.unlink(missing_ok=True)
            raise RuntimeError(f"Rendered video incomplete ({dur_str.strip()}s < 12s)")
        upd(status="completed", stage_detail="Ready for review", progress_pct=100, output_file=str(out_mp4.relative_to(bridge.WORKSPACE_ROOT)))
    except Exception as exc:
        upd(status="failed", stage_detail="Render failed", error_message=str(exc))


def generate_for_topic(topic_id: int, platforms: list[str] | None = None, auto_best: bool = False):
    """Create/update a Central Record for topic_id and queue ALL requested platform formats (or auto_best)."""
    allowed = [p for p in (platforms or []) if p in PLATFORM_PROFILES]
    if not auto_best and not allowed:
        allowed = list(DEFAULT_ALL_PLATFORMS)

    with get_db() as conn:
        t = conn.execute("SELECT * FROM daily_topics WHERE id = ?", (topic_id,)).fetchone()
        if not t:
            raise ValueError("Topic not found")
        t = dict(t)
        conn.execute("UPDATE daily_topics SET status = 'approved' WHERE id = ?", (topic_id,))
        conn.execute("UPDATE global_topic_allocations SET status = 'approved' WHERE topic_id = ?", (topic_id,))
        existing_central = conn.execute("SELECT * FROM central_content WHERE topic_id = ? ORDER BY id DESC LIMIT 1", (topic_id,)).fetchone()

    if existing_central:
        central = dict(existing_central)
        central_id = central["id"]
        transcript = central.get("transcript") or ""
    else:
        transcript = ""
        if t.get("source_video_url"):
            try:
                transcript = _run_cmd([
                    str(bridge.VENV_PYTHON), str(bridge.SCRIPTS_DIR / "transcript.py"),
                    t["source_video_url"], "--from", "0", "--to", "360", "--date", t["date"],
                ])
            except Exception:
                transcript = ""

        with get_db() as conn:
            t_acc_id = t.get("account_id") or 1
            cur = conn.execute(
                """INSERT INTO central_content
                   (date, account_id, topic_id, title, summary, artists_json, source_video_url, transcript, recommended_platforms_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, '[]')""",
                (t["date"], t_acc_id, topic_id, t["title"], t["summary"], t["artists_json"], t.get("source_video_url", ""), transcript),
            )
            central_id = cur.lastrowid
            central = dict(conn.execute("SELECT * FROM central_content WHERE id = ?", (central_id,)).fetchone())

    if auto_best:
        best_p, best_reason = analyze_best_platform(central, t.get("suggested_format", ""), allowed or None)
        chosen = [best_p]
    else:
        best_p, best_reason = analyze_best_platform(central, t.get("suggested_format", ""), allowed)
        chosen = allowed

    with get_db() as conn:
        conn.execute("UPDATE central_content SET recommended_platforms_json = ? WHERE id = ?", (json.dumps([best_p]), central_id))
        existing_platforms = {
            r["platform"]
            for r in conn.execute("SELECT platform FROM platform_variants WHERE central_id = ?", (central_id,)).fetchall()
        }

    to_create = [p for p in chosen if p not in existing_platforms]
    adapted = _adapt_metadata(central, to_create) if to_create else {}
    variant_ids = []
    with get_db() as conn:
        for p in to_create:
            meta = adapted.get(p, {})
            fmt = "carousel" if p == "carousel" else ("long" if p == "youtube_long" else ("clip" if central["source_video_url"] else "recap"))
            reason = best_reason if (p == best_p and best_reason) else meta.get("suitability_reason", "")
            score = max(int(meta.get("suitability_score", 90)), 94 if p == best_p else 80)
            cur = conn.execute(
                """INSERT INTO platform_variants
                   (central_id, platform, format_type, suitability_score, suitability_reason,
                    hook, title, caption, hashtags, seo_description, start_sec, end_sec,
                    status, stage_detail, progress_pct)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', 'Waiting in queue', 0)""",
                (
                    central_id, p, fmt, score, reason,
                    meta.get("hook", central["title"]), meta.get("title", central["title"]),
                    meta.get("caption", ""), meta.get("hashtags", ""), meta.get("seo_description", ""),
                    float(meta.get("start_sec", 45.0)), float(meta.get("end_sec", 85.0)),
                ),
            )
            variant_ids.append(cur.lastrowid)

    for vid in variant_ids:
        MP_EXECUTOR.submit(_render_variant, vid)
    return list_central_with_variants(t["date"], account_id=t.get("account_id"))


def generate_for_approved_topics(
    when: str | None = None,
    account_id: int | None = None,
    topic_ids: list[int] | None = None,
    platforms: list[str] | None = None,
    auto_best: bool = False,
):
    """Approve (if topic_ids given) and queue all platform types in Multi-Platform Studio."""
    target_date = when or date.today().isoformat()
    with get_db() as conn:
        if topic_ids:
            ph = ",".join("?" for _ in topic_ids)
            conn.execute(f"UPDATE daily_topics SET status = 'approved' WHERE id IN ({ph})", topic_ids)
            conn.execute(f"UPDATE global_topic_allocations SET status = 'approved' WHERE topic_id IN ({ph})", topic_ids)
            rows = conn.execute(f"SELECT id FROM daily_topics WHERE id IN ({ph}) ORDER BY rank ASC", topic_ids).fetchall()
        elif account_id is not None:
            rows = conn.execute(
                "SELECT id FROM daily_topics WHERE date = ? AND account_id = ? AND status IN ('approved', 'selected') ORDER BY rank ASC",
                (target_date, account_id),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id FROM daily_topics WHERE date = ? AND status IN ('approved', 'selected') ORDER BY rank ASC",
                (target_date,),
            ).fetchall()
    if not rows:
        raise ValueError("No approved or selected topics found to send to Multi-Platform Studio.")
    for r in rows:
        generate_for_topic(r["id"], platforms=platforms, auto_best=auto_best)
    return list_central_with_variants(target_date, account_id=account_id)


def add_platform_variant(central_id: int, platform: str):
    """Optionally add and render another format/platform under an existing Central Record."""
    if platform not in PLATFORM_PROFILES:
        raise ValueError(f"Unsupported platform: {platform}")
    with get_db() as conn:
        central = conn.execute("SELECT * FROM central_content WHERE id = ?", (central_id,)).fetchone()
        if not central:
            raise ValueError("Central record not found")
        central = dict(central)
    adapted = _adapt_metadata(central, [platform])
    meta = adapted.get(platform, {})
    fmt = "carousel" if platform == "carousel" else ("long" if platform == "youtube_long" else ("clip" if central["source_video_url"] else "recap"))
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO platform_variants
               (central_id, platform, format_type, suitability_score, suitability_reason,
                hook, title, caption, hashtags, seo_description, start_sec, end_sec,
                status, stage_detail, progress_pct)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', 'Waiting in queue', 0)""",
            (
                central_id, platform, fmt, int(meta.get("suitability_score", 85)), meta.get("suitability_reason", ""),
                meta.get("hook", central["title"]), meta.get("title", central["title"]),
                meta.get("caption", ""), meta.get("hashtags", ""), meta.get("seo_description", ""),
                float(meta.get("start_sec", 45.0)), float(meta.get("end_sec", 85.0)),
            ),
        )
        vid = cur.lastrowid
    MP_EXECUTOR.submit(_render_variant, vid)
    return list_central_with_variants(central["date"])


def regenerate_variant(variant_id: int):
    with get_db() as conn:
        conn.execute(
            "UPDATE platform_variants SET status='queued', stage_detail='Re-queued', progress_pct=0, error_message='', updated_at=datetime('now') WHERE id=?",
            (variant_id,),
        )
    MP_EXECUTOR.submit(_render_variant, variant_id)
    return {"ok": True, "variant_id": variant_id}


def _probe_mp4_meta(rel_output: str) -> tuple[float, str]:
    """Probe MP4 duration and generate a frame-3 JPEG thumbnail next to the MP4 if needed."""
    full = bridge.WORKSPACE_ROOT / rel_output
    if not full.exists() or full.suffix.lower() != ".mp4":
        return 0.0, ""
    dur = 0.0
    try:
        out = _run_cmd(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(full)])
        dur = round(float(out.strip() or 0), 2)
    except Exception:
        dur = 0.0
    thumb = full.with_name(f"{full.stem}-thumb.jpg")
    if not thumb.exists():
        try:
            _run_cmd(["ffmpeg", "-y", "-loglevel", "error", "-ss", "3", "-i", str(full), "-frames:v", "1", "-vf", "scale=540:-1", str(thumb)])
        except Exception:
            pass
    rel_thumb = str(thumb.relative_to(bridge.WORKSPACE_ROOT)) if thumb.exists() else ""
    return dur, rel_thumb


def promote_variant_to_library(variant_id: int) -> dict | None:
    """Move/promote an approved completed variant from Multi-Platform Studio into Content Library (video_jobs)."""
    with get_db() as conn:
        v = conn.execute(
            """SELECT pv.*, cc.date, cc.account_id, cc.topic_id, cc.title AS central_title, cc.source_video_url
               FROM platform_variants pv
               JOIN central_content cc ON cc.id = pv.central_id
               WHERE pv.id = ?""",
            (variant_id,),
        ).fetchone()
        if not v:
            return None
        v = dict(v)
        if v["status"] != "completed" or not v["output_file"]:
            return None

        title_text = (v["title"] or v["central_title"] or "").strip()
        fmt_label = f"{v['platform']} ({v['format_type']})"
        existing_jid = v.get("video_job_id")
        if existing_jid:
            job_exists = conn.execute("SELECT id FROM video_jobs WHERE id = ?", (existing_jid,)).fetchone()
            if job_exists:
                conn.execute(
                    """UPDATE video_jobs
                       SET title=?, caption=?, hashtags=?, output_file=?, approved=1, updated_at=datetime('now')
                       WHERE id=?""",
                    (title_text, v["caption"] or "", v["hashtags"] or "", v["output_file"], existing_jid),
                )
                return dict(conn.execute("SELECT * FROM video_jobs WHERE id = ?", (existing_jid,)).fetchone())

    dur, rel_thumb = _probe_mp4_meta(v["output_file"])
    with get_db() as conn:
        max_num = conn.execute("SELECT COALESCE(MAX(post_number), 0) AS m FROM video_jobs WHERE date = ?", (v["date"],)).fetchone()["m"]
        post_num = int(max_num) + 1
        slug = bridge.hiffi.slugify(f"{title_text}-{v['platform']}")
        cur = conn.execute(
            """INSERT INTO video_jobs
               (date, account_id, post_number, slug, topic_id, title, format, source_video_url,
                start_sec, end_sec, status, stage_detail, progress_pct, output_file, thumbnail_file,
                duration_sec, caption, hashtags, source_credit, approved)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?, 100, ?, ?, ?, ?, ?, ?, 1)""",
            (
                v["date"],
                v["account_id"] or 1,
                post_num,
                slug,
                v["topic_id"],
                title_text,
                fmt_label,
                v["source_video_url"] or "",
                v["start_sec"] or 0.0,
                v["end_sec"] or 0.0,
                f"Approved from Multi-Platform Studio ({v['platform']})",
                v["output_file"],
                rel_thumb,
                dur,
                v["caption"] or "",
                v["hashtags"] or "",
                "Podcast Clip" if v["source_video_url"] else "Hiffi",
            ),
        )
        jid = cur.lastrowid
        conn.execute("UPDATE platform_variants SET video_job_id = ?, approved = 1, updated_at = datetime('now') WHERE id = ?", (jid, variant_id))
        job = dict(conn.execute("SELECT * FROM video_jobs WHERE id = ?", (jid,)).fetchone())
    return job


def sync_variant_job(variant_id: int):
    """Keep linked Content Library video_job in sync when variant metadata or approval changes."""
    with get_db() as conn:
        v = conn.execute("SELECT * FROM platform_variants WHERE id = ?", (variant_id,)).fetchone()
        if not v or not v["video_job_id"]:
            return
        conn.execute(
            """UPDATE video_jobs
               SET title=COALESCE(NULLIF(?, ''), title), caption=?, hashtags=?, approved=?, updated_at=datetime('now')
               WHERE id=?""",
            (v["title"] or "", v["caption"] or "", v["hashtags"] or "", int(v["approved"] or 0), v["video_job_id"]),
        )


def approve_all_central_variants(central_id: int) -> list[dict]:
    """Approve all completed variants for a Central Record and move them to Content Library."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id FROM platform_variants WHERE central_id = ? AND status = 'completed'",
            (central_id,),
        ).fetchall()
        cc = conn.execute("SELECT date, account_id FROM central_content WHERE id = ?", (central_id,)).fetchone()
    if not rows:
        raise ValueError("No completed variants ready to approve in this record.")
    for r in rows:
        promote_variant_to_library(r["id"])
    return list_central_with_variants(cc["date"] if cc else None, account_id=cc["account_id"] if cc else None)


def list_central_with_variants(when=None, account_id=None):
    with get_db() as conn:
        clauses, params = [], []
        if when:
            clauses.append("cc.date = ?")
            params.append(when)
        if account_id is not None:
            clauses.append("cc.account_id = ?")
            params.append(account_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit = "" if when else "LIMIT 20"
        centrals = [
            dict(r)
            for r in conn.execute(
                f"""SELECT cc.*, COALESCE(a.name, 'Official_Hiphop') AS account_name, COALESCE(a.slug, 'official_hiphop') AS account_slug
                    FROM central_content cc LEFT JOIN accounts a ON a.id = cc.account_id
                    {where} ORDER BY cc.id DESC {limit}""",
                params,
            ).fetchall()
        ]
        for c in centrals:
            c["artists"] = json.loads(c.pop("artists_json", "[]"))
            c["recommended_platforms"] = json.loads(c.pop("recommended_platforms_json", "[]"))
            vars_list = []
            for vr in conn.execute("SELECT * FROM platform_variants WHERE central_id = ? ORDER BY id ASC", (c["id"],)).fetchall():
                vd = dict(vr)
                vd["carousel_slides"] = json.loads(vd.pop("carousel_slides_json", "[]") or "[]")
                vars_list.append(vd)
            c["variants"] = vars_list
    return centrals
