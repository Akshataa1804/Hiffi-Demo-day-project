"""Research & Script Agent for video_worker: reads source articles/transcripts and writes scripts, specs, and clip picks."""
import json
import os
import re
import subprocess
from pathlib import Path

import httpx

import broll_fetcher
import hiffi_bridge as bridge
import news_media


ARTIST_SEARCH_ALIASES = {
    "ye": "Kanye West",
    "kanye": "Kanye West",
    "hov": "Jay-Z",
    "drizzy": "Drake",
    "6ix9ine": "Tekashi 6ix9ine",
}

BANNED_CLICHES = (
    "drop your thoughts", "comment below", "stay locked in", "let us know in the comments",
    "what do you think about this", "subscribe for more",
    "group chat", "could not sit still", "detective overnight", "firing up the memes",
    "nobody ever scrolls past", "hold on, the hip-hop", "okay hold up",
)


def _clean_news_title(title: str) -> str:
    t = re.sub(r"\s*[-|]\s*(Billboard|XXL|Complex|Vibe|Pitchfork|TMZ|HotNewHipHop|ABC News).*$", "", title or "", flags=re.I)
    t = re.sub(r":\s*(Stream It Here|Listen Now|Listen Here|Watch Now|Watch).*$", "", t, flags=re.I)
    return t.strip(" -:")


def _extract_quoted_title(title: str) -> str:
    m = re.search(r"[‘'\"“]([^’'\"”]{2,40})[’'\"”]", title or "")
    return m.group(1) if m else ""


def _speakable_ye(text: str) -> str:
    return re.sub(r"\bYe\b", "Yay", text or "")


def _strip_html(raw_html: str) -> str:
    text = re.sub(r"<script[^>]*>.*?</script>", " ", raw_html, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_article_texts(urls: list[str], max_chars: int = 4500) -> str:
    """Resolve Google News RSS links if needed and extract clean readable text from source articles."""
    chunks = []
    with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": news_media.UA}) as client:
        for raw_u in (urls or [])[:3]:
            if not raw_u or "youtube.com" in raw_u or "youtu.be" in raw_u:
                continue
            u = news_media.decode_google_news_url(raw_u)
            try:
                r = client.get(u)
                if r.status_code == 200:
                    txt, _, _ = news_media._extract_clean_article(r.text)
                    chunks.append(f"SOURCE ({u}):\n{(txt or _strip_html(r.text))[:1800]}")
            except Exception:
                continue
    return "\n\n".join(chunks)[:max_chars]


def call_llm_json(prompt: str, timeout: int = 60):
    """Call Gemini or OpenAI REST API if configured and return parsed JSON."""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if gemini_key:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
        resp = httpx.post(url, json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.5},
        }, timeout=timeout)
        resp.raise_for_status()
        return json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
    if openai_key:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {openai_key}"},
            json={
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.5,
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        return json.loads(resp.json()["choices"][0]["message"]["content"])
    return None


def pick_clip_moment(transcript_text: str, topic_title: str, artists: list[str]) -> dict:
    """Use LLM to pick the sharpest 30-40s self-contained moment, hook, caption, and hashtags."""
    prompt = f"""You are editing a 30-40s hip-hop podcast clip for Hiffi (@official_hiffi).
Topic: {topic_title}
Artists: {', '.join(artists)}

Transcript (with timestamps):
{transcript_text[:8000]}

Pick ONE self-contained 30-40s moment that hooks in the first 2-3s, has no sponsor reads, and ends on a clear payoff (not mid-thought).
Return ONLY JSON:
- "start_sec": number
- "end_sec": number (30-42s after start_sec)
- "hook": concise mixed-case headline (<= 10 words)
- "caption": engaging 2-sentence Instagram caption ending with a question
- "hashtags": space-separated 5-8 hashtags
"""
    lines = [l for l in transcript_text.splitlines() if l.startswith("[")]
    ts_vals = []
    for l in lines:
        m = re.match(r"\[(\d+)s\s", l)
        if m:
            ts_vals.append(float(m.group(1)))
    max_t = max(ts_vals) if ts_vals else 0.0

    try:
        res = call_llm_json(prompt)
        if res and "start_sec" in res and "end_sec" in res:
            s_l, e_l = float(res["start_sec"]), float(res["end_sec"])
            if max_t > 0 and e_l > max_t:
                e_l = max_t
            if e_l - s_l >= 20.0:
                res["start_sec"], res["end_sec"] = s_l, e_l
                return res
    except Exception:
        pass
    if max_t > 0 and max_t <= 65.0:
        start_s = 0.0
        end_s = max(25.0, min(42.0, max_t))
    else:
        start_s = 45.0 if (max_t == 0.0 or max_t >= 75.0) else max(0.0, max_t - 38.0)
        for t in ts_vals:
            if t >= 45.0 and (max_t == 0.0 or t + 25.0 <= max_t):
                start_s = t
                break
        end_s = start_s + 36.0
        if max_t > 0 and end_s > max_t:
            end_s = max_t
            if end_s - start_s < 24.0:
                start_s = max(0.0, end_s - 36.0)
    clean_hook = _clean_news_title(topic_title)
    if len(clean_hook) > 72:
        clean_hook = clean_hook[:72].rsplit(" ", 1)[0].rstrip(" &,-:")
    return {
        "start_sec": start_s,
        "end_sec": end_s,
        "hook": clean_hook,
        "caption": f"{_clean_news_title(topic_title)} — fair take or way off?",
        "hashtags": "#HipHopNews #HipHop #RapNews #Hiffi",
    }


def _extract_article_facts(article_text: str, main_artist: str, fallback_summary: str, max_sentences: int = 6) -> list[str]:
    """Pull up to N clean, non-duplicate factual sentences from scraped article text for straight news reporting."""
    if not article_text:
        return [fallback_summary.strip()] if fallback_summary.strip() else []
    body = re.sub(r"SOURCE\s*\([^)]+\):\s*", "", article_text)
    body = re.sub(r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|St|Mr|Ms|Dr|vs)\.\s*", r"\1 ", body)
    body = re.sub(r"\s+([,;:.!?])", r"\1", body)
    sents = re.split(r"(?<=[.!?])\s+", body)
    good: list[str] = []
    seen_prefixes: set[str] = set()
    for s in sents:
        s = re.sub(r"\s+", " ", s).strip()
        if len(s) < 30 or len(s) > 240:
            continue
        low = s.lower()
        if any(bad in low for bad in ("|", "read more", "getty", "wwd", "subscribe", "newsletter", "click here", "sign up", "copyright", "all rights reserved")):
            continue
        if re.match(r"^\d+/\d+/\d+", s):
            continue
        pref = re.sub(r"[^a-z0-9]+", "", low[:40])
        if pref in seen_prefixes:
            continue
        seen_prefixes.add(pref)
        good.append(s)
        if len(good) >= max_sentences:
            break
    return good or ([fallback_summary.strip()] if fallback_summary.strip() else [])


def _trim_words(text: str, max_chars: int = 58) -> str:
    t = (text or "").strip()
    if len(t) <= max_chars:
        return t
    return t[:max_chars].rsplit(" ", 1)[0].rstrip(",;:-")


def _sentence_headline(sent: str, fallback: str, max_words: int = 7) -> str:
    """Distill a crisp 4-7 word news headline directly from a factual sentence."""
    cleaned = re.sub(r"[\"“”]", "", sent or "").strip().rstrip(".!?")
    cleaned = re.sub(r"^(Meanwhile|Additionally|According to reports|In addition|However),?\s*", "", cleaned, flags=re.I)
    words = cleaned.split()
    if not words:
        return _trim_words(fallback, 52)
    short = " ".join(words[:max_words]).rstrip(",;:-")
    return _trim_words(short, 56)


def _pick_anchor_phrase(sent: str, used: set[str]) -> str | None:
    """Pick a clean, unique 2-word spoken phrase from the start of a sentence for scene syncing."""
    words = [re.sub(r"^[^A-Za-z0-9']+|[^A-Za-z0-9']+$", "", w) for w in sent.split()]
    words = [w for w in words if w]
    for i in range(max(0, len(words) - 1)):
        phrase = f"{words[i]} {words[i + 1]}".lower()
        if len(phrase) >= 5 and phrase not in used:
            used.add(phrase)
            return phrase
    return None


def _build_direct_news_fallback(
    clean_title: str,
    summary: str,
    why_trending: str,
    artists: list[str],
    article_context: str,
    platform: str = "",
) -> dict:
    """Build a direct, non-templated news script purely from the story's real facts."""
    main_artist = artists[0] if artists else "Hip-Hop"
    fact_sents = _extract_article_facts(article_context, main_artist, summary, max_sentences=6)

    lead = clean_title.strip().rstrip(".") + "."
    body_sents: list[str] = []
    # Use the lead only if the first extracted article sentence doesn't already cover it
    lead_tokens = {w.lower() for w in re.findall(r"[a-z0-9]{4,}", clean_title)}
    if fact_sents:
        first_tokens = {w.lower() for w in re.findall(r"[a-z0-9]{4,}", fact_sents[0])}
        overlap = len(lead_tokens & first_tokens) / max(len(lead_tokens), 1)
        if overlap < 0.55:
            body_sents.append(lead)
    else:
        body_sents.append(lead)

    for fs in fact_sents:
        if sum(len(x.split()) for x in body_sents) >= 92:
            break
        fs_clean = fs.strip()
        if not fs_clean.endswith((".", "!", "?")):
            fs_clean += "."
        body_sents.append(fs_clean)

    if len(body_sents) < 2 and summary and summary.strip() not in " ".join(body_sents):
        s_clean = summary.strip().rstrip(".") + "."
        body_sents.append(s_clean)
    if len(body_sents) < 2 and why_trending and why_trending.strip() not in " ".join(body_sents):
        w_clean = why_trending.strip().rstrip(".") + "."
        body_sents.append(w_clean)

    # Slight platform-native ordering without adding canned catchphrases
    if platform == "tiktok" and len(body_sents) > 3:
        body_sents = body_sents[:3]
    elif platform == "x" and len(body_sents) >= 2:
        # Put the sharpest conflict/fact up front
        body_sents = body_sents[:4]

    script = " ".join(body_sents).strip()

    # Build up to 6 dynamic scenes anchored directly to the real sentences
    kickers = ["BREAKING NEWS", "THE DETAILS", "KEY UPDATE", "BACKGROUND", "DEVELOPING", "LATEST"]
    scenes_meta: list[dict] = []
    used_anchors: set[str] = set()
    for idx, sent in enumerate(body_sents[:6]):
        anchor = None if idx == 0 else _pick_anchor_phrase(sent, used_anchors)
        if idx > 0 and not anchor:
            continue
        scenes_meta.append({
            "at": anchor,
            "kicker": kickers[idx % len(kickers)],
            "title": _trim_words(clean_title, 56) if idx == 0 else _sentence_headline(sent, clean_title),
        })

    if not scenes_meta:
        scenes_meta = [{"at": None, "kicker": "HIP-HOP NEWS", "title": _trim_words(clean_title, 56)}]

    cap_fact = body_sents[1] if len(body_sents) > 1 else (summary or clean_title)
    cap = f"{clean_title}. {cap_fact}".strip()
    if len(cap) > 220:
        cap = cap[:217].rsplit(" ", 1)[0] + "..."
    artist_tags = " ".join(f"#{re.sub(r'[^A-Za-z0-9]', '', a)}" for a in artists[:3] if a)
    hashtags = f"{artist_tags} #HipHopNews #RapNews #HipHop #Hiffi".strip()

    return {
        "script": script,
        "scenes": scenes_meta,
        "caption": cap,
        "hashtags": hashtags,
    }


def write_recap_package(topic: dict, project_dir: Path, platform: str = "") -> tuple[str, dict, str, str]:
    """Research decoded source articles and write direct, story-specific news script + 1:1 visual scenes."""
    source_links = json.loads(topic.get("source_links_json") or "[]") if isinstance(topic.get("source_links_json"), str) else (topic.get("source_links") or [])
    artists = json.loads(topic.get("artists_json") or "[]") if isinstance(topic.get("artists_json"), str) else (topic.get("artists") or [])
    raw_title = topic.get("title") or "Hip-Hop Update"
    clean_title = _clean_news_title(raw_title)
    if not artists:
        first_tok = clean_title.split()[0].strip("':,") if clean_title else ""
        if first_tok:
            artists = [first_tok]
    main_artist = artists[0] if artists else "Hip-Hop"

    img_dir = project_dir / "assets" / "img"
    story_pkg = news_media.gather_story_package(
        raw_title, artists, source_links, img_dir, target_media=6, include_clips=True
    )
    article_context = story_pkg["article_text"]
    tag = "COUNTDOWN" if topic.get("suggested_format") == "Countdown" else "NEWS"

    platform_note = f"Target platform: {platform} (vary opening & phrasing specifically for {platform})." if platform else ""
    prompt = f"""You are writing a ~30-second (75-95 word) straight hip-hop news voiceover for Hiffi.
CRITICAL RULES:
- Deliver pure, crisp, factual hip-hop news. Start directly with the real story — NEVER use a generic intro template or recurring catchphrase.
- Strictly FORBIDDEN phrases: {', '.join(BANNED_CLICHES)}.
- Do NOT end with engagement-bait questions or filler commentary; end cleanly on the latest concrete fact, date, quote, or consequence.
- Stick strictly to verified facts; say 'reportedly' for single-source claims and 'accused'/'alleges' before verdicts. Spell out numbers naturally.
- Strip publisher names like Billboard/XXL from the spoken text unless central to the report.
{platform_note}

Topic: {clean_title}
Summary: {topic.get('summary') or ''}
Artists: {', '.join(artists)}
Article Context:
{article_context or 'No external article fetched; report cleanly from the verified headline and summary.'}

Return ONLY JSON:
- "script": string (75-95 words, straight factual hip-hop news, zero canned templates)
- "image_queries": list of 6 distinct visual search queries for this specific story
- "scenes": list of 4-6 objects (first has "at": null, scenes 2+ have "at": exact 2-word spoken phrase from your script):
  Each scene has: {{"at": null or "two words", "kicker": "2-3 WORD NEWS TAG", "title": "4-7 word factual headline shown above 1:1 frame"}}
- "caption": crisp 1-2 sentence news caption
- "hashtags": space-separated 5-8 hashtags
"""
    data = None
    try:
        cand = call_llm_json(prompt)
        if cand and cand.get("script") and len(cand.get("scenes", [])) >= 3:
            low = cand["script"].lower()
            if not any(b in low for b in BANNED_CLICHES):
                data = cand
    except Exception:
        data = None

    if not data:
        data = _build_direct_news_fallback(
            clean_title=clean_title,
            summary=topic.get("summary") or "",
            why_trending=topic.get("why_trending") or "",
            artists=artists,
            article_context=article_context,
            platform=platform,
        )

    # Build mixed 1:1 visual timeline from real story MP4 clips + real decoded article images (no watermarks/logos!)
    clip_rels = [f"assets/img/{p.name}" for p in story_pkg["clips"] if p.exists()]
    img_rels = [f"assets/img/{p.name}" for p in story_pkg["images"] if p.exists()]
    # Interleave clips and photos so video movement opens strong and alternates seamlessly with real article photography
    visual_slots: list[tuple[str, str]] = []
    ci, ii = 0, 0
    while len(visual_slots) < 6 and (ci < len(clip_rels) or ii < len(img_rels)):
        if ci < len(clip_rels) and (len(visual_slots) % 3 == 0 or ii >= len(img_rels)):
            visual_slots.append(("video", clip_rels[ci]))
            ci += 1
        elif ii < len(img_rels):
            visual_slots.append(("img", img_rels[ii]))
            ii += 1

    scenes = []
    for idx, sc in enumerate(data.get("scenes", [])[:6]):
        if visual_slots:
            kind, src_rel = visual_slots[idx % len(visual_slots)]
        else:
            kind, src_rel = ("", "")
        if kind == "video":
            media_html = f'<video autoplay muted loop playsinline src="{src_rel}"></video>'
        elif kind == "img":
            media_html = f'<img class="kb" src="{src_rel}"/>'
        else:
            media_html = ""
        kicker_html = f'<div class="kicker in">{sc.get("kicker", tag)}</div>' if sc.get("kicker") else ""
        scenes.append({
            "at": sc.get("at"),
            "body": (
                f'      <div class="title-bar">\n'
                f'        {kicker_html}\n'
                f'        <div class="title-main in" data-at="0.06">{sc.get("title", clean_title[:48])}</div>\n'
                f'      </div>\n'
                f'      <div class="square-stage">\n'
                f'        {media_html}\n'
                f'      </div>'
            ),
        })

    spoken_script = _speakable_ye(data["script"])
    spec = {
        "tag": tag,
        "fix": {},
        "replace": [["Yay", "Ye"], ["yay", "Ye"]],
        "scenes": scenes,
    }
    return spoken_script, spec, data.get("caption", ""), data.get("hashtags", "")
