"""Multi-account 4x5 hip-hop research & topic generation engine with global duplicate prevention."""
import csv
import json
import os
import re
from datetime import date
from typing import Optional

import httpx

import account_service
import dedup_engine
import hiffi_bridge as bridge
import intelligence_service
from db import get_db

FORMATS = ("Podcast Clip", "News Recap", "Countdown", "Deep Dive")
CATEGORIES = (
    "Hip-hop news and breaking developments",
    "Paparazzi sightings, celebrity appearances and public events",
    "Podcast clips and interesting interview moments",
    "Rappers' personal lives, relationships and lifestyle",
    "Controversies, beefs and public disputes",
    "Rapper career stories and achievements",
    "Music releases, albums and collaborations",
    "Artist interviews and viral moments",
    "Industry developments and business stories",
    "Other relevant rapper-related stories",
)


def _load_research_inputs(when: str):
    folders = bridge.get_day_folders(when)
    report_path = folders["research"] / "report.md"
    csv_path = folders["research"] / "videos.csv"
    if not report_path.exists() or not csv_path.exists():
        bridge.run_find_videos(when)
    report_text = report_path.read_text() if report_path.exists() else ""
    videos = []
    if csv_path.exists():
        with csv_path.open(newline="", encoding="utf-8") as f:
            videos = list(csv.DictReader(f))
    return report_text, videos


def _parse_headlines(report_text: str):
    headlines = []
    in_section = False
    for line in report_text.splitlines():
        if line.startswith("## Hot-topic headlines"):
            in_section = True
            continue
        if in_section and line.startswith("## "):
            break
        m = re.match(r"^- \[(.+?)\]\((https?://.+?)\)", line.strip())
        if m:
            headlines.append({"title": m.group(1), "url": m.group(2)})
    return headlines


TYPE_BUCKETS = ("podcast", "controversy", "papz_personal", "event", "news")


def _classify_bucket_and_category(title: str, has_video: bool = False) -> tuple[str, str]:
    low = (title or "").lower()
    if has_video or any(k in low for k in ("podcast", "interview", "vlad", "no jumper", "joe budden", "club shay", "drink champs", "breakfast club", "big facts", "85 south")):
        if any(k in low for k in ("beef", "diss", "lawsuit", "sued", "prison", "trial", "arrest", "feud", "slams", "threaten", "accuse")):
            return ("podcast" if has_video else "controversy"), "Podcast clips and interesting interview moments" if has_video else "Controversies, beefs and public disputes"
        return "podcast", "Podcast clips and interesting interview moments"
    if any(k in low for k in ("spotted", "paparazzi", "girlfriend", "wife", "dating", "pregnant", "baby", "kids", "father", "family", "marriage", "divorce", "mansion", "watch", "chain", "jewelry", "tattoo", "wellness", "mental health")):
        return "papz_personal", "Rappers' personal lives, relationships and lifestyle"
    if any(k in low for k in ("festival", "musicfest", "concert", "tour", "grammy", "bet awards", "rolling loud", "birthday bash", "party", "holiday", "thanksgiving", "appearance", "stage", "showcases", "hiatus")):
        return "event", "Paparazzi sightings, celebrity appearances and public events"
    if any(k in low for k in ("beef", "diss", "lawsuit", "sued", "dismissal", "prison", "jail", "trial", "verdict", "guilty", "rico", "arrest", "charged", "feud", "slams", "calls out", "accuses", "bust-up", "robbed", "kidnapped")):
        return "controversy", "Controversies, beefs and public disputes"
    if any(k in low for k in ("album", "song", "single", "leaks", "track", "collab", "collaboration", "release", "freestyle", "billboard", "deal", "film", "tv")):
        return "news", "Music releases, albums and collaborations" if any(x in low for x in ("album", "song", "single", "track", "leaks", "collab")) else "Industry developments and business stories"
    return "news", "Hip-hop news and breaking developments"


def _fetch_extra_typed_headlines() -> list[dict]:
    """Pull a small live batch of Papz/Personal and Event hip-hop stories so every type has real candidates."""
    import html as _html
    import xml.etree.ElementTree as ET

    feeds = [
        ("papz_personal", "https://news.google.com/rss/search?q=rapper+(spotted+OR+girlfriend+OR+wife+OR+dating+OR+mansion+OR+watch)+when:5d&hl=en-US&gl=US&ceid=US:en"),
        ("event", "https://news.google.com/rss/search?q=hip+hop+(festival+OR+concert+OR+tour+OR+awards+OR+birthday+party)+when:5d&hl=en-US&gl=US&ceid=US:en"),
    ]
    out: list[dict] = []
    for bucket, url in feeds:
        try:
            r = httpx.get(url, timeout=8, follow_redirects=True)
            root = ET.fromstring(r.text)
            for item in list(root.iter("item"))[:10]:
                t = _html.unescape(item.findtext("title") or "").strip()
                lk = (item.findtext("link") or "").strip()
                if t and lk:
                    out.append({"title": t, "url": lk, "bucket": bucket})
        except Exception:
            continue
    return out


def _account_strategy_context(acc: dict) -> str:
    """Build strictly isolated training context for a single account."""
    prof = acc.get("strategy_profile") or {}
    prefs = acc.get("research_prefs") or {}

    if acc["slug"] == "atlanta_hiphop":
        return f"""ACCOUNT IDENTITY: Atlanta HipHop ({acc.get('handle')})
Training Source: EXCLUSIVE Atlanta HipHop PDF Strategy Document (DO NOT use spreadsheet patterns from other accounts).
Identity Summary: {acc.get('identity_summary', '')}
Research Focus: {prefs.get('focus', '')}
Preferred Topics from PDF: {json.dumps(prof.get('preferred_topics', []))}
Atlanta Artists & Personalities from PDF: {json.dumps(prof.get('artists_and_personalities', []))}
Atlanta News & Events: {json.dumps(prof.get('news_and_events', []))}
Atlanta Podcast & Video Sources: {json.dumps(prof.get('podcast_and_video_sources', []))}
Tone & Storytelling: {prof.get('tone_and_storytelling', '')}
Prioritize: {json.dumps(prof.get('prioritize', []))}
Avoid: {json.dumps(prof.get('avoid', []))}
Editorial Instructions: {json.dumps(prof.get('editorial_instructions', []))}"""

    # Spreadsheet-trained accounts (Official_Hiphop, Raphop Official, Hiphop Snippets)
    top_artists = [a["name"] for a in prof.get("top_artists", [])[:15]]
    top_cats = [c["name"] for c in prof.get("top_categories", [])[:6]]
    top_purposes = [p["name"] for p in prof.get("top_purposes", [])[:12]]
    sample_hooks = prof.get("sample_hooks", [])[:10]
    top_perf = prof.get("top_performing_examples", [])[:6]
    return f"""ACCOUNT IDENTITY: {acc['name']} ({acc.get('handle')})
Training Source: Account-specific historical spreadsheet posts ({prof.get('total_assigned_posts', 0)} verified posts).
Identity Summary: {acc.get('identity_summary', '')}
Research Focus: {prefs.get('focus', '')}
Top Historically Covered Artists: {json.dumps(top_artists)}
Top Historical Categories: {json.dumps(top_cats)}
Frequent Formats / Purposes: {json.dumps(top_purposes)}
Repeated Historical Patterns: {json.dumps(prof.get('repeated_patterns', [])[:10])}
Historical Hook Style Examples: {json.dumps(sample_hooks)}
Top Performing Historical Examples: {json.dumps(top_perf)}"""


def _llm_generate_account_topics(
    acc: dict,
    when: str,
    report_text: str,
    already_allocated: list[dict],
    count: int = 12,
    exclude_titles: list[str] | None = None,
) -> Optional[list[dict]]:
    """Use Gemini or OpenAI REST API to synthesize account-specific candidate topics."""
    intel = intelligence_service.get_intelligence_summary(account_id=acc["id"])
    recent_reels = intelligence_service.list_reel_analyses(account_id=acc["id"])[:6]
    reel_briefs = [
        {"topic": r["topic"], "artists": r["featured_artists"], "hook": r["hook"], "views": r["views"], "url": r["reel_url"]}
        for r in recent_reels
    ]

    allocated_summary = [
        {"account": x.get("source", ""), "title": x.get("title", ""), "artists": x.get("artists", [])}
        for x in already_allocated[:35]
    ]

    strategy_block = _account_strategy_context(acc)
    prompt = f"""You are the Lead Content Strategist for **{acc['name']}** ({acc.get('handle')}).
Date: {when}

{strategy_block}

Account-Scoped Intelligence:
- Competitors tracked={intel['competitor_count']}, Viral reels analyzed={intel['analyzed_reels_count']}, Account reels={intel['hiffi_reels_count']}
- Top weighted artists: {json.dumps(intel['trending_artists'])}
- Top hooks: {json.dumps(intel['top_hooks'])}
- Viral reel references: {json.dumps(reel_briefs)}

GLOBAL DUPLICATE PREVENTION (CRITICAL):
Do NOT pick the same story, controversy, lawsuit, interview claim, or video as any of these already-allocated or excluded topics across the other 3 Hiffi accounts:
Already Allocated Across Accounts: {json.dumps(allocated_summary)}
Explicitly Excluded Titles: {json.dumps(exclude_titles or [])}
(Note: The same artist MAY appear on a DIFFERENT account ONLY if the underlying story/development/angle is genuinely different.)

Today's Fresh Research Report (trending artists, news headlines, and ranked podcast uploads):
{report_text[:9500]}

Generate {count} distinct candidate topics tailored specifically to **{acc['name']}'s identity and audience** (the best 5 unique ones across diverse types will be kept).
Make sure your candidates span ALL 5 content types (do NOT return only News Recaps):
1. **Podcast** (`suggested_format: "Podcast Clip"` from the YouTube podcast uploads in the report)
2. **Controversies** (beefs, lawsuits, disses, trials, public disputes)
3. **Papz & Personal** (paparazzi sightings, relationships, lifestyle, luxury, family)
4. **Event** (festivals, concerts, tours, award shows, parties, birthdays)
5. **News** (breaking hip-hop news, music releases, business developments)

Allowed Categories (choose the single best category per topic):
{json.dumps(list(CATEGORIES))}

Score each candidate out of 100 on account relevance (`relevance_score`) and viral potential (`viral_score`), considering:
- Account-specific historical/reference alignment
- Audience relevance & identity match
- Artist popularity & current news relevance
- Viral potential & competitor/reference validation
- Story freshness & source/video availability

Return ONLY a valid JSON array of {count} objects with keys:
- "title": catchy topic title (sentence case, <= 12 words)
- "summary": 1-2 sentence explanation of what happened
- "artists": list of artist/personality names involved
- "category": exact string from Allowed Categories above
- "source_links": list of 1-2 source URLs from the report (or relevant YouTube URLs)
- "why_trending": 1 sentence explaining why this is trending/relevant to {acc['name']} specifically
- "reason_recommended": 1 sentence explaining how it matches {acc['name']}'s training profile
- "reference_match": list of 0-2 strings citing matching historical pattern, artist, or PDF theme from this account's profile
- "scoring_breakdown": object with integer 0-100 keys: account_fit, trending_relevance, artist_popularity, viral_potential, freshness, source_availability
- "relevance_score": integer 60-99 (account-weighted relevance score)
- "viral_score": integer 60-99
- "trending_potential": "Viral" | "High" | "Medium"
- "suggested_format": one of ["Podcast Clip", "News Recap", "Countdown", "Deep Dive"]
- "source_video_url": YouTube watch URL from the report if Podcast Clip, else ""
"""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if gemini_key:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
        resp = httpx.post(
            url,
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
            },
            timeout=65,
        )
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
        return data if isinstance(data, list) else data.get("topics", [])

    if openai_key:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {openai_key}"},
            json={
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.7,
            },
            timeout=65,
        )
        resp.raise_for_status()
        data = json.loads(resp.json()["choices"][0]["message"]["content"])
        return data if isinstance(data, list) else data.get("topics", [])

    return None


def _match_artists(text: str, artist_vocab: list[str]) -> list[str]:
    low = (text or "").lower()
    matched = []
    for a in artist_vocab:
        if re.search(rf"\b{re.escape(a.lower())}\b", low):
            matched.append(a)
    return matched[:4]


def _account_affinity_score(acc: dict, title: str, summary: str, artists: list[str]) -> tuple[int, list[str]]:
    """Compute deterministic account-identity affinity score & matched references."""
    prof = acc.get("strategy_profile") or {}
    text = f"{title} {summary}".lower()
    matches: list[str] = []
    bonus = 0

    if acc["slug"] == "atlanta_hiphop":
        atl_artists = prof.get("artists_and_personalities", [])
        atl_topics = prof.get("preferred_topics", [])
        atl_kw = ("atlanta", "atl", "georgia", "fulton", "zone 6", "ysl", "one musicfest", "birthday bash", "85 south", "big facts", "concrete boys")
        for a in atl_artists:
            if a.lower() in text or a in artists:
                bonus += 10
                matches.append(f"PDF Artist: {a}")
        for kw in atl_kw:
            if kw in text:
                bonus += 8
                matches.append(f"ATL Keyword: {kw}")
        if not matches and any("atlanta" in str(t).lower() for t in atl_topics):
            bonus += 2
    else:
        top_artists = [x["name"] for x in prof.get("top_artists", [])[:20]]
        for a in top_artists:
            if a.lower() in text or a in artists:
                bonus += 8
                matches.append(f"Historical Top Artist: {a}")
        for p in prof.get("top_purposes", [])[:12]:
            pname = p["name"]
            if len(pname) > 4 and any(w in text for w in pname.lower().split()[:2] if len(w) > 3):
                bonus += 4
                matches.append(f"Historical Pattern: {pname}")
                break

    if acc["slug"] == "hiphop_snippets" and any(k in text for k in ("interview", "clip", "vlad", "no jumper", "speaks", "reacts", "takes")):
        bonus += 7
    if acc["slug"] == "raphop_official" and any(k in text for k in ("studio", "album", "drop", "throwback", "react", "freestyle", "collab")):
        bonus += 7
    if acc["slug"] == "official_hiphop" and any(k in text for k in ("breaking", "lawsuit", "beef", "billboard", "legacy", "interview")):
        bonus += 6

    return min(25, bonus), list(dict.fromkeys(matches))[:3]


def _fallback_account_topics(
    acc: dict,
    when: str,
    report_text: str,
    videos: list[dict],
    exclude_titles: list[str] | None = None,
    count: int = 12,
) -> list[dict]:
    """Deterministic account-aware topic builder when LLM API is unavailable or needs extra candidates."""
    excluded = {t.lower() for t in (exclude_titles or [])}
    settings = bridge.get_settings()
    artists_cfg = settings.get("research", {}).get("artists", [])
    blocked_clip_channels = {"xxl", "complex news", "hotnewhiphop"}
    candidates: list[dict] = []

    for v in videos:
        title = (v.get("title") or "").strip()
        if not title or title.lower() in excluded:
            continue
        if (v.get("channel") or "").strip().lower() in blocked_clip_channels:
            continue
        url = v.get("url", "")
        matched_artists = _match_artists(title, artists_cfg)
        base_score = min(92, max(66, int(float(v.get("score", 7) or 7) * 6.5)))
        aff, refs = _account_affinity_score(acc, title, v.get("channel", ""), matched_artists)
        clip_bonus = 6 if acc["slug"] in ("hiphop_snippets", "official_hiphop") else 2
        rel_score = min(98, base_score + aff + clip_bonus - 6)
        bucket, cat = _classify_bucket_and_category(f"{v.get('channel', '')} {title}", has_video=True)
        candidates.append({
            "title": title[:95],
            "summary": f"New {v.get('channel', 'podcast')} upload ({v.get('views', '?')} views) featuring {', '.join(matched_artists) or 'hip-hop commentary'}.",
            "artists": matched_artists,
            "category": cat,
            "content_bucket": bucket,
            "source_links": [url] if url else [],
            "why_trending": f"Pulling {v.get('views_per_hour', 'strong')} views/hr on {v.get('channel', 'YouTube')}; aligned with {acc['name']}.",
            "reason_recommended": f"Scored {rel_score}/100 for {acc['name']} based on channel identity and historical fit.",
            "reference_match": refs,
            "scoring_breakdown": {
                "account_fit": min(98, 65 + aff),
                "trending_relevance": base_score,
                "artist_popularity": 82 if matched_artists else 68,
                "viral_potential": base_score,
                "freshness": 88,
                "source_availability": 95,
            },
            "relevance_score": rel_score,
            "viral_score": base_score,
            "trending_potential": "Viral" if base_score >= 86 else ("High" if base_score >= 74 else "Medium"),
            "suggested_format": "Podcast Clip",
            "source_video_url": url,
        })

    all_headlines = [{"title": h["title"], "url": h["url"], "bucket": ""} for h in _parse_headlines(report_text)]
    all_headlines.extend(_fetch_extra_typed_headlines())
    seen_hl = set()
    for h in all_headlines:
        title = h["title"].strip()
        if not title or title.lower() in excluded or title.lower() in seen_hl:
            continue
        seen_hl.add(title.lower())
        matched_artists = _match_artists(title, artists_cfg)
        aff, refs = _account_affinity_score(acc, title, "", matched_artists)
        rel_score = min(96, 72 + aff)
        bucket, cat = _classify_bucket_and_category(title, has_video=False)
        if h.get("bucket") in TYPE_BUCKETS and bucket == "news":
            bucket = h["bucket"]
            cat = (
                "Rappers' personal lives, relationships and lifestyle"
                if bucket == "papz_personal"
                else "Paparazzi sightings, celebrity appearances and public events"
            )
        candidates.append({
            "title": title[:95],
            "summary": f"Hip-hop {bucket.replace('_', ' & ')} headline covering {', '.join(matched_artists) or 'the culture'}.",
            "artists": matched_artists,
            "category": cat,
            "content_bucket": bucket,
            "source_links": [h["url"]],
            "why_trending": f"Featured in today's {bucket.replace('_', ' & ')} feeds and tailored to {acc['name']}.",
            "reason_recommended": f"Strong {bucket.replace('_', ' & ')} match for {acc['name']}'s audience.",
            "reference_match": refs,
            "scoring_breakdown": {
                "account_fit": min(98, 66 + aff),
                "trending_relevance": 84,
                "artist_popularity": 80 if matched_artists else 65,
                "viral_potential": 80,
                "freshness": 92,
                "source_availability": 85,
            },
            "relevance_score": rel_score,
            "viral_score": 82,
            "trending_potential": "High",
            "suggested_format": "News Recap",
            "source_video_url": "",
        })

    # Account-specific evergreen / reference seeds if live feeds need extra unique slots
    if acc["slug"] == "atlanta_hiphop":
        atl_seeds = [
            ("ONE Musicfest Pauses 2026: What It Means for Atlanta", "Atlanta's flagship Piedmont Park hip-hop festival announced a 2026 hiatus ahead of a 2027 overhaul.", ["T.I.", "Gucci Mane"], "Paparazzi sightings, celebrity appearances and public events", "News Recap", "event", ""),
            ("Georgia Film & TV Drop Hits ATL Music Video Scene", "Georgia film and TV production slipped to $2B, affecting Atlanta directors and indie rap visuals.", ["Lil Yachty", "21 Savage"], "Industry developments and business stories", "News Recap", "news", ""),
            ("2 Chainz Opens Up About Wellness, Family & Business Longevity", "Atlanta rap veteran 2 Chainz shares personal insights on health, wellness, spiritual experiences, and life outside the booth.", ["2 Chainz"], "Rappers' personal lives, relationships and lifestyle", "News Recap", "papz_personal", ""),
            ("Young Thug YSL Trial Testimony: Key Developments in Fulton County", "Courtroom testimony in Fulton County examines YSL allegations and YFN Lucci developments.", ["Young Thug", "YFN Lucci"], "Controversies, beefs and public disputes", "News Recap", "controversy", ""),
            ("21 Savage Explains Why Rap Isn't Declining on Club Shay Shay", "21 Savage breaks down tour fees and solo streaming highs while addressing hip-hop's commercial debate.", ["21 Savage"], "Podcast clips and interesting interview moments", "Podcast Clip", "podcast", "https://www.youtube.com/watch?v=_fT7xi8cJPU"),
            ("Concrete Boys & Underground Acts Driving New ATL Buzz", "Lil Yachty's Concrete Boys alongside 1300SAINT and Sol Messiah are reshaping Atlanta's next wave.", ["Lil Yachty", "Concrete Boys", "1300SAINT"], "Music releases, albums and collaborations", "News Recap", "news", ""),
        ]
        for t, s, arts, cat, fmt, bkt, vurl in atl_seeds:
            candidates.append({
                "title": t,
                "summary": s,
                "artists": arts,
                "category": cat,
                "content_bucket": bkt,
                "source_links": [vurl] if vurl else [],
                "why_trending": "Core Atlanta HipHop editorial priority from reference PDF.",
                "reason_recommended": "Directly grounded in Atlanta HipHop's PDF strategy document.",
                "reference_match": ["Atlanta HipHop PDF Blueprint"],
                "scoring_breakdown": {"account_fit": 95, "trending_relevance": 82, "artist_popularity": 85, "viral_potential": 84, "freshness": 80, "source_availability": 80},
                "relevance_score": 90,
                "viral_score": 84,
                "trending_potential": "High",
                "suggested_format": fmt,
                "source_video_url": vurl if fmt == "Podcast Clip" else "",
            })
    else:
        slug_seeds = {
            "official_hiphop": [
                ("Hip-Hop's Biggest Legacy Moments That Changed the Culture", "Spotlight on career-defining turning points across mainstream rap.", [], "Rapper career stories and achievements", "Countdown"),
                ("Rap Birthdays & Milestones Making Noise Today", "Notable artist anniversaries and milestone moments across hip-hop.", [], "Other relevant rapper-related stories", "News Recap"),
            ],
            "raphop_official": [
                ("Studio Session Stories Behind Iconic Rap Hits", "How top rappers built unexpected verses and last-minute studio gems.", [], "Music releases, albums and collaborations", "News Recap"),
                ("Upcoming Rap Collabs & Album Rollouts to Watch", "Confirmed studio link-ups and album timelines making noise right now.", [], "Music releases, albums and collaborations", "News Recap"),
                ("Inside Rappers' Custom Jewelry & Watch Collections", "Breaking down the newest luxury pieces and custom chains spotted lately.", [], "Rappers' personal lives, relationships and lifestyle", "Countdown"),
            ],
            "hiphop_snippets": [
                ("Unfiltered Podcast Hot Takes Dividing Rap Fans This Week", "Short, high-debate interview soundbites from hip-hop's loudest voices.", [], "Artist interviews and viral moments", "Countdown"),
                ("Rising Underground Rappers Turning Heads in New Interviews", "Emerging voices sharing candid stories on tour, labels, and independence.", [], "Podcast clips and interesting interview moments", "News Recap"),
                ("Throwback Rapper Soundbites That Predicted Everything", "Revisiting bold claims from past interviews that aged into reality.", [], "Rapper career stories and achievements", "News Recap"),
                ("Fast-Rising Street & Internet Moments Driving Replies", "Quick-hit roundup of viral rap clips sparking nonstop debate.", [], "Other relevant rapper-related stories", "News Recap"),
            ],
        }
        for t, s, arts, cat, fmt in slug_seeds.get(acc["slug"], []):
            candidates.append({
                "title": t,
                "summary": s,
                "artists": arts,
                "category": cat,
                "source_links": [],
                "why_trending": f"Matches {acc['name']}'s historical audience patterns.",
                "reason_recommended": f"Aligned with {acc['name']}'s content mix.",
                "reference_match": [f"{acc['name']} Historical Mix"],
                "scoring_breakdown": {"account_fit": 82, "trending_relevance": 74, "artist_popularity": 75, "viral_potential": 76, "freshness": 72, "source_availability": 80},
                "relevance_score": 76,
                "viral_score": 75,
                "trending_potential": "Medium",
                "suggested_format": fmt,
                "source_video_url": "",
            })

    candidates.sort(key=lambda c: int(c.get("relevance_score", 70)), reverse=True)
    return candidates[:max(count, 60)]


def _select_diverse_topics(accepted: list[dict], needed: int) -> list[dict]:
    """Select up to `needed` topics balancing across Podcast, Controversy, Papz/Personal, Event, and News."""
    if needed <= 0 or len(accepted) <= needed:
        return accepted[:needed]

    by_bucket: dict[str, list[dict]] = {b: [] for b in TYPE_BUCKETS}
    for item in sorted(accepted, key=lambda t: t["relevance_score"], reverse=True):
        b = item.get("content_bucket") or _classify_bucket_and_category(item.get("title", ""), bool(item.get("source_video_url")))[0]
        by_bucket.setdefault(b, []).append(item)

    chosen: list[dict] = []
    used_titles: set[str] = set()
    # First pass: take the top-scoring item from each of the 5 content types
    for b in TYPE_BUCKETS:
        if len(chosen) >= needed:
            break
        for cand in by_bucket.get(b, []):
            if cand["title"] not in used_titles:
                chosen.append(cand)
                used_titles.add(cand["title"])
                break

    # Second pass: fill any remaining slots by highest relevance_score
    for cand in sorted(accepted, key=lambda t: t["relevance_score"], reverse=True):
        if len(chosen) >= needed:
            break
        if cand["title"] not in used_titles:
            chosen.append(cand)
            used_titles.add(cand["title"])

    chosen.sort(key=lambda t: t["relevance_score"], reverse=True)
    return chosen[:needed]


def _normalize_topic_payload(acc: dict, t: dict) -> dict:
    fmt = t.get("suggested_format", "Podcast Clip")
    if fmt not in FORMATS:
        fmt = "Podcast Clip" if t.get("source_video_url") else "News Recap"
    cat = t.get("category", "")
    if cat not in CATEGORIES:
        cat = "Podcast clips and interesting interview moments" if fmt == "Podcast Clip" else "Hip-hop news and breaking developments"
    artists = t.get("artists") or []
    rel = int(t.get("relevance_score", 75))
    vir = int(t.get("viral_score", rel))
    refs = t.get("reference_match") or []
    if isinstance(refs, str):
        refs = [refs]
    return {
        "title": str(t.get("title", "Untitled Hip-Hop Story"))[:120],
        "summary": str(t.get("summary", "")),
        "artists": artists,
        "category": cat,
        "content_bucket": t.get("content_bucket") or _classify_bucket_and_category(str(t.get("title", "")), bool(t.get("source_video_url")))[0],
        "source_links": t.get("source_links") or [],
        "why_trending": str(t.get("why_trending", "")),
        "reason_recommended": str(t.get("reason_recommended", t.get("why_trending", ""))),
        "reference_match": refs,
        "scoring_breakdown": t.get("scoring_breakdown") or {},
        "viral_reel_refs": t.get("viral_reel_refs") or [],
        "competitor_insight": str(t.get("competitor_insight", "")),
        "hiffi_perf_insight": str(t.get("hiffi_perf_insight", "")),
        "relevance_score": max(1, min(99, rel)),
        "viral_score": max(1, min(99, vir)),
        "trending_potential": t.get("trending_potential") or ("Viral" if vir >= 88 else ("High" if vir >= 76 else "Medium")),
        "suggested_format": fmt,
        "source_video_url": str(t.get("source_video_url", "") or ""),
        "story_key": dedup_engine.make_story_key(str(t.get("title", "")), artists),
    }


def _insert_account_topics(account_id: int, when: str, topics: list[dict], preserve_approved: bool = True):
    with get_db() as conn:
        if preserve_approved:
            approved_ids = [
                r["id"]
                for r in conn.execute(
                    "SELECT id FROM daily_topics WHERE date = ? AND account_id = ? AND status != 'approved'",
                    (when, account_id),
                ).fetchall()
            ]
            if approved_ids:
                ph = ",".join("?" for _ in approved_ids)
                conn.execute(f"DELETE FROM global_topic_allocations WHERE topic_id IN ({ph})", approved_ids)
                conn.execute(f"DELETE FROM daily_topics WHERE id IN ({ph})", approved_ids)
            existing_approved = conn.execute(
                "SELECT COUNT(*) AS c FROM daily_topics WHERE date = ? AND account_id = ? AND status = 'approved'",
                (when, account_id),
            ).fetchone()["c"]
        else:
            existing_approved = 0

        start_rank = existing_approved + 1
        needed = max(0, 5 - existing_approved)
        inserted_pairs = []
        for idx, t in enumerate(topics[:needed], start=start_rank):
            cur = conn.execute(
                """INSERT INTO daily_topics
                   (date, account_id, rank, title, summary, artists_json, source_links_json, why_trending,
                    relevance_score, trending_potential, suggested_format, source_video_url, status,
                    reason_recommended, scoring_breakdown_json, viral_reel_refs_json, competitor_insight,
                    hiffi_perf_insight, category, viral_score, reference_match_json, dedup_status, story_key)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'candidate', ?, ?, ?, ?, ?, ?, ?, ?, 'unique', ?)""",
                (
                    when,
                    account_id,
                    idx,
                    t["title"],
                    t["summary"],
                    json.dumps(t["artists"]),
                    json.dumps(t["source_links"]),
                    t["why_trending"],
                    t["relevance_score"],
                    t["trending_potential"],
                    t["suggested_format"],
                    t["source_video_url"],
                    t["reason_recommended"],
                    json.dumps(t["scoring_breakdown"]),
                    json.dumps(t["viral_reel_refs"]),
                    t["competitor_insight"],
                    t["hiffi_perf_insight"],
                    t["category"],
                    t["viral_score"],
                    json.dumps(t["reference_match"]),
                    t["story_key"],
                ),
            )
            inserted_pairs.append((cur.lastrowid, t))

    for tid, t in inserted_pairs:
        dedup_engine.sync_topic_allocation(when, account_id, tid, t, status="recommended")


def generate_account_topics(account_id: int, when: Optional[str] = None, force_refresh: bool = False, count: int = 5) -> list[dict]:
    """Generate exactly 5 unique, globally deduplicated topics for one account."""
    when = when or date.today().isoformat()
    acc = account_service.get_account(account_id)
    if not acc:
        raise ValueError("Account not found")

    try:
        account_service.set_run_status(when, account_id, "running", 15, f"Loading research & {acc['name']} profile")
        if force_refresh:
            bridge.run_find_videos(when)
        report_text, videos = _load_research_inputs(when)

        with get_db() as conn:
            approved_cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM daily_topics WHERE date = ? AND account_id = ? AND status = 'approved'",
                (when, account_id),
            ).fetchone()["c"]
        target_new = max(0, count - approved_cnt)
        if target_new == 0:
            account_service.set_run_status(when, account_id, "completed", 100, "5 approved topics already locked", count)
            return list_topics(when, account_id=account_id)

        account_service.set_run_status(when, account_id, "running", 45, f"Synthesizing tailored topics for {acc['name']}")
        already_allocated = dedup_engine.load_global_corpus(when, exclude_account_id=account_id)
        recent_alloc = [x for x in already_allocated if x["source"].startswith("topic:")]

        raw_candidates: list[dict] = []
        try:
            llm_out = _llm_generate_account_topics(acc, when, report_text, recent_alloc, count=14)
            if llm_out:
                raw_candidates.extend(llm_out)
        except Exception:
            pass

        # Append deterministic account-weighted candidates as backup pool
        raw_candidates.extend(_fallback_account_topics(acc, when, report_text, videos, count=65))
        normalized = [_normalize_topic_payload(acc, c) for c in raw_candidates]

        account_service.set_run_status(when, account_id, "running", 75, "Running global duplicate prevention across all 4 accounts")
        accepted, _ = dedup_engine.filter_unique_candidates(when, normalized, exclude_account_id=account_id, use_llm=True)
        picked = _select_diverse_topics(accepted, target_new)

        _insert_account_topics(account_id, when, picked, preserve_approved=True)
        final_topics = list_topics(when, account_id=account_id)
        account_service.set_run_status(when, account_id, "completed", 100, f"Ready: {len(final_topics)} unique topics", len(final_topics))
        return final_topics
    except Exception as exc:
        account_service.set_run_status(when, account_id, "failed", 0, "Generation failed", 0, str(exc))
        raise


def generate_all_accounts_topics(when: Optional[str] = None, force_refresh: bool = False) -> dict:
    """Generate 5 unique topics for each of the 4 accounts (4 x 5 = 20 unique topics)."""
    when = when or date.today().isoformat()
    if force_refresh:
        bridge.run_find_videos(when)
    else:
        _load_research_inputs(when)

    results = {}
    total = 0
    for acc in account_service.list_accounts(when):
        topics = generate_account_topics(acc["id"], when=when, force_refresh=False, count=5)
        results[acc["slug"]] = topics
        total += len(topics)
    return {"date": when, "total_topics": total, "accounts": results}


def generate_daily_topics(when: Optional[str] = None, force_refresh: bool = False, account_id: Optional[int] = None):
    """Backward-compatible entry point: generates 5 topics for the selected/default account."""
    aid = account_service.resolve_account_id(account_id=account_id)
    return generate_account_topics(aid, when=when, force_refresh=force_refresh, count=5)


def list_topics(when: Optional[str] = None, account_id: Optional[int] = None) -> list[dict]:
    """Return topics for a given date (strictly scoped by account_id when provided)."""
    when = when or date.today().isoformat()
    with get_db() as conn:
        if account_id is not None:
            rows = conn.execute(
                "SELECT * FROM daily_topics WHERE date = ? AND account_id = ? ORDER BY rank ASC, id ASC",
                (when, account_id),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM daily_topics WHERE date = ? ORDER BY account_id ASC, rank ASC, id ASC",
                (when,),
            ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["artists"] = json.loads(d.pop("artists_json", "[]") or "[]")
        d["source_links"] = json.loads(d.pop("source_links_json", "[]") or "[]")
        d["scoring_breakdown"] = json.loads(d.pop("scoring_breakdown_json", "{}") or "{}")
        d["viral_reel_refs"] = json.loads(d.pop("viral_reel_refs_json", "[]") or "[]")
        d["reference_match"] = json.loads(d.pop("reference_match_json", "[]") or "[]")
        result.append(d)
    return result


def replace_topic(topic_id: int) -> Optional[dict]:
    """Replace or regenerate a single topic while strictly honoring global duplicate prevention."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM daily_topics WHERE id = ?", (topic_id,)).fetchone()
        if not row:
            return None
        when = row["date"]
        acc_id = row["account_id"]
        existing_titles = [
            r["title"]
            for r in conn.execute("SELECT title FROM daily_topics WHERE date = ?", (when,)).fetchall()
        ]

    acc = account_service.get_account(acc_id)
    report_text, videos = _load_research_inputs(when)
    corpus = dedup_engine.load_global_corpus(when)
    recent_alloc = [x for x in corpus if x["source"].startswith("topic:")]

    raw_candidates: list[dict] = []
    try:
        llm_out = _llm_generate_account_topics(acc, when, report_text, recent_alloc, count=6, exclude_titles=existing_titles)
        if llm_out:
            raw_candidates.extend(llm_out)
    except Exception:
        pass
    raw_candidates.extend(_fallback_account_topics(acc, when, report_text, videos, exclude_titles=existing_titles, count=16))

    normalized = [_normalize_topic_payload(acc, c) for c in raw_candidates]
    accepted, _ = dedup_engine.filter_unique_candidates(when, normalized, exclude_account_id=None, use_llm=True)
    if not accepted:
        return None
    t = accepted[0]

    with get_db() as conn:
        conn.execute(
            """UPDATE daily_topics
               SET title=?, summary=?, artists_json=?, source_links_json=?, why_trending=?,
                   relevance_score=?, trending_potential=?, suggested_format=?, source_video_url=?,
                   status='candidate', reason_recommended=?, scoring_breakdown_json=?,
                   category=?, viral_score=?, reference_match_json=?, dedup_status='unique', story_key=?
               WHERE id=?""",
            (
                t["title"],
                t["summary"],
                json.dumps(t["artists"]),
                json.dumps(t["source_links"]),
                t["why_trending"],
                t["relevance_score"],
                t["trending_potential"],
                t["suggested_format"],
                t["source_video_url"],
                t["reason_recommended"],
                json.dumps(t["scoring_breakdown"]),
                t["category"],
                t["viral_score"],
                json.dumps(t["reference_match"]),
                t["story_key"],
                topic_id,
            ),
        )
    dedup_engine.sync_topic_allocation(when, acc_id, topic_id, t, status="recommended")
    return next((item for item in list_topics(when, account_id=acc_id) if item["id"] == topic_id), None)
