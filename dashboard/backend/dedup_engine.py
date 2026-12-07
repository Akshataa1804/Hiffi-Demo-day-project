"""Global semantic & entity duplicate prevention across all 4 accounts and historical sources."""
import json
import re
from typing import Optional

import hiffi_bridge as bridge
import script_agent
from db import get_db

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "of", "in", "on", "at", "to", "for", "with", "from",
    "by", "as", "is", "are", "was", "were", "be", "been", "being", "about", "after", "before",
    "over", "under", "into", "onto", "that", "this", "his", "her", "their", "its", "who", "what",
    "why", "how", "when", "where", "new", "latest", "viral", "video", "clip", "podcast", "interview",
    "rapper", "hip", "hop", "hiphop", "artist", "talks", "speaks", "says", "reacts", "reveals",
    "opens", "up", "addresses", "responds", "breaks", "silence", "official", "full", "story",
}

EVENT_SYNONYMS = {
    "sued": "lawsuit", "suing": "lawsuit", "legal": "lawsuit", "petition": "lawsuit", "defamation": "lawsuit", "court": "trial",
    "arrest": "arrested", "jail": "prison", "indicted": "charged", "rico": "trial", "verdict": "trial", "sentenced": "prison",
    "diss": "beef", "feud": "beef", "claps": "beef", "slams": "beef", "fires": "beef", "calls": "beef",
    "drops": "release", "released": "release", "unveils": "release", "teases": "release", "debuts": "release",
    "spotted": "appearance", "seen": "appearance", "paparazzi": "appearance",
}


def extract_video_id(url: str) -> str:
    if not url:
        return ""
    m = re.search(r"(?:v=|shorts/|youtu\.be/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else ""


def _canonical_url(url: str) -> str:
    """Normalize URL while preserving YouTube video IDs (never collapse youtube.com/watch?v=...)."""
    u = (url or "").strip()
    if not u:
        return ""
    vid = extract_video_id(u)
    if vid:
        return f"yt:{vid}"
    return u.split("?")[0].lower()


def _tokenize_story(text: str, artists: list[str] | None = None) -> tuple[set[str], set[str]]:
    """Return (all_meaningful_tokens, non_artist_event_tokens)."""
    artist_words = set()
    for a in (artists or []):
        for w in re.findall(r"[a-z0-9]+", a.lower()):
            if len(w) > 1:
                artist_words.add(w)
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    all_tokens = set()
    event_tokens = set()
    for w in words:
        if len(w) <= 2 or w in STOPWORDS:
            continue
        norm = EVENT_SYNONYMS.get(w, w)
        all_tokens.add(norm)
        if w not in artist_words and norm not in artist_words:
            event_tokens.add(norm)
    return all_tokens, event_tokens


def make_story_key(title: str, artists: list[str] | None = None) -> str:
    _, ev = _tokenize_story(title, artists)
    head_artist = re.sub(r"[^a-z0-9]+", "-", (artists[0] if artists else "hiphop").lower()).strip("-")
    core = "-".join(sorted(ev)[:5]) or re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:36]
    return f"{head_artist}-{core}"[:64]


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _containment(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def load_global_corpus(cycle_date: str, exclude_account_id: Optional[int] = None) -> list[dict]:
    """Gather existing topics, allocations, generated jobs, history.jsonl, and spreadsheet posts."""
    corpus: list[dict] = []

    with get_db() as conn:
        # 1 & 2. Current generation cycle allocations across all 4 accounts (prevents cross-account overlap)
        rows = conn.execute(
            """SELECT dt.id, dt.date, dt.account_id, dt.title, dt.summary, dt.artists_json,
                      dt.source_links_json, dt.source_video_url, dt.status, dt.story_key,
                      a.name AS account_name
               FROM daily_topics dt
               JOIN accounts a ON a.id = dt.account_id
               WHERE dt.date = ? AND dt.status != 'rejected'""",
            (cycle_date,),
        ).fetchall()
        for r in rows:
            # Skip topics currently being replaced inside the same account if caller handles them
            if exclude_account_id and r["date"] == cycle_date and r["account_id"] == exclude_account_id and r["status"] != "approved":
                continue
            artists = json.loads(r["artists_json"] or "[]")
            urls = json.loads(r["source_links_json"] or "[]")
            if r["source_video_url"]:
                urls.append(r["source_video_url"])
            all_t, ev_t = _tokenize_story(f"{r['title']} {r['summary']}", artists)
            corpus.append({
                "source": f"topic:{r['account_name']} ({r['date']})",
                "account_id": r["account_id"],
                "same_cycle": r["date"] == cycle_date,
                "title": r["title"],
                "summary": r["summary"],
                "artists": [a.lower() for a in artists],
                "urls": {_canonical_url(u) for u in urls if _canonical_url(u)},
                "video_ids": {extract_video_id(u) for u in urls if extract_video_id(u)},
                "all_tokens": all_t,
                "event_tokens": ev_t,
            })

        # 3. Generated / published video jobs & central_content across all accounts
        job_rows = conn.execute(
            """SELECT vj.title, vj.source_video_url, vj.date, a.name AS account_name
               FROM video_jobs vj JOIN accounts a ON a.id = vj.account_id
               WHERE vj.status != 'failed'"""
        ).fetchall()
        for r in job_rows:
            all_t, ev_t = _tokenize_story(r["title"])
            vid = extract_video_id(r["source_video_url"])
            corpus.append({
                "source": f"video_job:{r['account_name']} ({r['date']})",
                "same_cycle": r["date"] == cycle_date,
                "title": r["title"],
                "summary": "",
                "artists": [],
                "urls": {_canonical_url(r["source_video_url"])} if r["source_video_url"] else set(),
                "video_ids": {vid} if vid else set(),
                "all_tokens": all_t,
                "event_tokens": ev_t,
            })

        cc_rows = conn.execute(
            """SELECT cc.title, cc.summary, cc.artists_json, cc.source_video_url, cc.date, COALESCE(a.name, 'Official_Hiphop') AS account_name
               FROM central_content cc LEFT JOIN accounts a ON a.id = cc.account_id"""
        ).fetchall()
        for r in cc_rows:
            artists = json.loads(r["artists_json"] or "[]")
            all_t, ev_t = _tokenize_story(f"{r['title']} {r['summary']}", artists)
            vid = extract_video_id(r["source_video_url"])
            corpus.append({
                "source": f"central_content:{r['account_name']} ({r['date']})",
                "same_cycle": r["date"] == cycle_date,
                "title": r["title"],
                "summary": r["summary"] or "",
                "artists": [a.lower() for a in artists],
                "urls": {_canonical_url(r["source_video_url"])} if r["source_video_url"] else set(),
                "video_ids": {vid} if vid else set(),
                "all_tokens": all_t,
                "event_tokens": ev_t,
            })

        # 4. Imported historical posts (cap recent/unique titles to keep comparisons fast + URL index)
        hist_rows = conn.execute(
            """SELECT title, purpose, artists_json, yt_url, ig_url, tiktok_url, x_url
               FROM account_historical_posts
               WHERE assignment_status = 'assigned' AND title != ''
               ORDER BY id DESC LIMIT 1500"""
        ).fetchall()
        for r in hist_rows:
            artists = json.loads(r["artists_json"] or "[]")
            urls = [u for u in (r["yt_url"], r["ig_url"], r["tiktok_url"], r["x_url"]) if u]
            all_t, ev_t = _tokenize_story(f"{r['title']} {r['purpose']}", artists)
            corpus.append({
                "source": "spreadsheet_history",
                "same_cycle": False,
                "title": r["title"],
                "summary": r["purpose"] or "",
                "artists": [a.lower() for a in artists],
                "urls": {_canonical_url(u) for u in urls if _canonical_url(u)},
                "video_ids": {extract_video_id(u) for u in urls if extract_video_id(u)},
                "all_tokens": all_t,
                "event_tokens": ev_t,
            })

    # 5. CLI history.jsonl
    for entry in bridge.get_history(30):
        artists = entry.get("artists") or []
        t = entry.get("title", "")
        vid = entry.get("video_id") or ""
        all_t, ev_t = _tokenize_story(t, artists)
        corpus.append({
            "source": "history.jsonl",
            "same_cycle": False,
            "title": t,
            "summary": "",
            "artists": [a.lower() for a in artists],
            "urls": set(),
            "video_ids": {vid} if vid else set(),
            "all_tokens": all_t,
            "event_tokens": ev_t,
        })

    return corpus


def _semantic_batch_check(candidates: list[dict], existing_items: list[dict]) -> dict[int, str]:
    """Use LLM to detect rewritten headlines covering the exact same underlying story/event."""
    if not candidates or not existing_items:
        return {}
    cand_lines = [
        f"C{i}: title={c['title']} | artists={c.get('artists', [])} | summary={c.get('summary', '')[:160]}"
        for i, c in enumerate(candidates)
    ]
    exist_lines = [
        f"E{j}: [{e['source']}] title={e['title']} | summary={e.get('summary', '')[:120]}"
        for j, e in enumerate(existing_items[:45])
    ]
    prompt = f"""Check if any candidate topic C0..C{len(candidates)-1} is the SAME underlying story/controversy/news development/podcast moment as any existing item E0..E{len(exist_lines)-1}.

CRITICAL RULES:
- Treat a story as a DUPLICATE if it covers the same real-world incident, controversy, lawsuit, interview claim, or news event even if the headline/wording is completely rewritten.
- DO NOT treat two topics as duplicates just because they feature the SAME artist — if the underlying story/angle is genuinely different (e.g., new album release vs. separate legal case vs. throwback interview), it is UNIQUE.

Candidates:
{chr(10).join(cand_lines)}

Existing Allocated / Published Topics:
{chr(10).join(exist_lines)}

Return ONLY JSON: {{"duplicates": [{{"cand_index": 0, "matched_existing": "E3", "reason": "Both cover the same Drake/UMG legal filing"}}]}}"""
    try:
        res = script_agent.call_llm_json(prompt, timeout=35)
        dups = {}
        if isinstance(res, dict):
            for item in res.get("duplicates", []):
                idx = item.get("cand_index")
                if isinstance(idx, int):
                    dups[idx] = f"{item.get('matched_existing', '')}: {item.get('reason', 'Same underlying story')}"
        return dups
    except Exception:
        return {}


def check_candidate(candidate: dict, corpus: list[dict]) -> tuple[bool, str]:
    """Fast deterministic check: returns (is_duplicate, reason)."""
    title = candidate.get("title", "")
    summary = candidate.get("summary", "")
    artists = [a.lower() for a in (candidate.get("artists") or [])]
    urls = list(candidate.get("source_links") or [])
    if candidate.get("source_video_url"):
        urls.append(candidate["source_video_url"])
    norm_urls = {_canonical_url(u) for u in urls if _canonical_url(u)}
    vids = {extract_video_id(u) for u in urls if extract_video_id(u)}
    all_t, ev_t = _tokenize_story(f"{title} {summary}", candidate.get("artists"))

    for item in corpus:
        if vids and (vids & item["video_ids"]):
            return True, f"Duplicate YouTube video already used in {item['source']}"
        if norm_urls and (norm_urls & item["urls"]):
            return True, f"Duplicate source URL already used in {item['source']}"

        # Only enforce strict text similarity against recent topics/jobs (or high overlap against spreadsheet history)
        is_recent_or_cycle = item["source"].startswith(("topic:", "video_job:", "central_content:", "history.jsonl"))
        shared_artists = set(artists) & set(item["artists"])
        ev_jac = _jaccard(ev_t, item["event_tokens"])
        ev_con = _containment(ev_t, item["event_tokens"])
        all_jac = _jaccard(all_t, item["all_tokens"])

        if is_recent_or_cycle:
            if all_jac >= 0.50 or (ev_con >= 0.65 and len(ev_t & item["event_tokens"]) >= 3):
                return True, f"Overlapping story with {item['source']}: '{item['title'][:60]}'"
            if shared_artists and (ev_jac >= 0.36 or (ev_con >= 0.50 and len(ev_t & item["event_tokens"]) >= 2)):
                return True, f"Same artist & overlapping event as {item['source']}: '{item['title'][:60]}'"
        else:
            # Against thousands of historical spreadsheet rows, require strong story-event match
            if all_jac >= 0.68 or (shared_artists and ev_jac >= 0.58 and len(ev_t & item["event_tokens"]) >= 3):
                return True, f"Matches imported historical post: '{item['title'][:60]}'"

    return False, ""


def filter_unique_candidates(
    cycle_date: str,
    candidates: list[dict],
    exclude_account_id: Optional[int] = None,
    use_llm: bool = True,
) -> tuple[list[dict], list[dict]]:
    """Filter candidates against global corpus + intra-batch overlap. Returns (accepted, rejected)."""
    corpus = load_global_corpus(cycle_date, exclude_account_id=exclude_account_id)
    prelim_accepted = []
    rejected = []

    for c in candidates:
        is_dup, reason = check_candidate(c, corpus)
        if is_dup:
            rejected.append({**c, "reject_reason": reason})
            continue
        # Add to local corpus so we don't accept two overlapping stories within the same 5-topic batch
        artists = c.get("artists") or []
        urls = list(c.get("source_links") or []) + ([c["source_video_url"]] if c.get("source_video_url") else [])
        all_t, ev_t = _tokenize_story(f"{c.get('title', '')} {c.get('summary', '')}", artists)
        prelim_accepted.append(c)
        corpus.append({
            "source": "topic:current_batch",
            "same_cycle": True,
            "title": c.get("title", ""),
            "summary": c.get("summary", ""),
            "artists": [a.lower() for a in artists],
            "urls": {_canonical_url(u) for u in urls if _canonical_url(u)},
            "video_ids": {extract_video_id(u) for u in urls if extract_video_id(u)},
            "all_tokens": all_t,
            "event_tokens": ev_t,
        })

    if use_llm and prelim_accepted:
        recent_items = [x for x in corpus if x["source"].startswith("topic:") and x["source"] != "topic:current_batch"]
        sem_dups = _semantic_batch_check(prelim_accepted, recent_items)
        final_accepted = []
        for idx, c in enumerate(prelim_accepted):
            if idx in sem_dups:
                rejected.append({**c, "reject_reason": f"Semantic duplicate ({sem_dups[idx]})"})
            else:
                final_accepted.append(c)
        return final_accepted, rejected

    return prelim_accepted, rejected


def sync_topic_allocation(cycle_date: str, account_id: int, topic_id: int, topic: dict, status: str = "recommended"):
    """Record or update a topic in global_topic_allocations."""
    artists = topic.get("artists") or []
    urls = list(topic.get("source_links") or []) + ([topic["source_video_url"]] if topic.get("source_video_url") else [])
    vid = next((extract_video_id(u) for u in urls if extract_video_id(u)), "")
    _, ev_t = _tokenize_story(f"{topic.get('title', '')} {topic.get('summary', '')}", artists)
    story_key = topic.get("story_key") or make_story_key(topic.get("title", ""), artists)
    with get_db() as conn:
        conn.execute("DELETE FROM global_topic_allocations WHERE topic_id = ?", (topic_id,))
        conn.execute(
            """INSERT INTO global_topic_allocations
               (cycle_date, account_id, topic_id, story_key, canonical_title, canonical_summary,
                artists_json, entities_json, source_urls_json, source_video_id, semantic_tokens_json, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                cycle_date,
                account_id,
                topic_id,
                story_key,
                topic.get("title", ""),
                topic.get("summary", ""),
                json.dumps(artists),
                json.dumps(artists),
                json.dumps(urls),
                vid,
                json.dumps(sorted(ev_t)),
                status,
            ),
        )
