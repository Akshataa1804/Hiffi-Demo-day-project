"""Repeatable training data importers for Hiffi Progress XLSX and Atlanta HipHop PDF/DOCX."""
import hashlib
import json
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Optional

import openpyxl
from pypdf import PdfReader

import account_service
import hiffi_bridge as bridge
import script_agent
from db import get_db

IMPORTS_DIR = bridge.WORKSPACE_ROOT / "share" / "training_imports"

# Explicit handle -> account slug mapping observed in Hiffi Work progress .xlsx
HANDLE_TO_SLUG = {
    "official_hiphopmusic": "official_hiphop",
    "ohiphope7k": "official_hiphop",
    "ohiphopmusic": "official_hiphop",
    "raphop_official": "raphop_official",
    "raphop_official_": "raphop_official",
    "_hiphop_snippets": "hiphop_snippets",
    "hiphopsnip78590": "hiphop_snippets",
    "atlanta_hiphop_": "atlanta_hiphop",
}

AMBIGUOUS_HANDLES = {"official_hiffi", "ssuperlabs27781"}

# Sheet hints (used only as a suggestion when flagging rows without explicit handles)
SHEET_SUGGESTIONS = {
    "akshata(vidhyarth)": "official_hiphop",
    "vishaal": "official_hiphop",
    "raphop adarsh intern": "raphop_official",
    "bharath (trainee)": "hiphop_snippets",
    "bharath (trainee 1)": "hiphop_snippets",
    "akshata- atlanta_hiphop_": "atlanta_hiphop",
}

IGNORED_SHEETS = {"daily mail update", "data review", "artist list"}
HANDLE_RE = re.compile(r"(?:tiktok\.com/@|x\.com/|twitter\.com/|instagram\.com/(?!p/|reel/))([A-Za-z0-9._]+)", re.I)

CATEGORY_KEYWORDS = {
    "Podcast clips and interesting interview moments": ("interview", "podcast", "talks", "speaks", "explains", "opens up", "drink champs", "club shay", "vlad", "no jumper", "breakfast club", "big facts", "85 south"),
    "Controversies, beefs and public disputes": ("beef", "diss", "lawsuit", "sued", "arrest", "trial", "rico", "gang", "guilty", "slams", "calls out", "exposed", "drama", "feud", "robbed", "kidnapped"),
    "Music releases, albums and collaborations": ("album", "song", "single", "track", "release", "collab", "feature", "stream", "billboard", "freestyle", "studio", "snippet"),
    "Rapper career stories and achievements": ("legacy", "history", "throwback", "first", "milestone", "empire", "award", "grammy", "bet", "career", "record"),
    "Paparazzi sightings, celebrity appearances and public events": ("spotted", "paparazzi", "festival", "concert", "stage", "party", "event", "birthday", "appearance", "tour"),
    "Rappers' personal lives, relationships and lifestyle": ("father", "family", "wife", "girlfriend", "relationship", "mental health", "wellness", "watch", "chain", "mansion", "tattoo", "evict"),
    "Industry developments and business stories": ("label", "deal", "payout", "contract", "business", "film", "tv", "spending", "money", "ceo"),
}


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _clean_text(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s.lower() in ("none", "nan", "-") else s


def _parse_int(val) -> Optional[int]:
    s = _clean_text(val).replace(",", "")
    if not s:
        return None
    try:
        return int(float(s))
    except Exception:
        return None


def _categorize_text(text: str) -> str:
    low = text.lower()
    for cat, kws in CATEGORY_KEYWORDS.items():
        if any(k in low for k in kws):
            return cat
    return "Artist interviews and viral moments"


def _extract_artists(text: str, artist_vocab: list[str]) -> list[str]:
    low = text.lower()
    found = []
    for a in artist_vocab:
        if len(a) <= 2:
            if re.search(rf"\b{re.escape(a.lower())}\b", low):
                found.append(a)
        elif a.lower() in low:
            found.append(a)
    return found[:6]


def _normalize_signature(title: str, purpose: str, yt_url: str, drive_url: str) -> str:
    basis = yt_url or drive_url or f"{title} {purpose}"
    norm = re.sub(r"[^a-z0-9]+", " ", basis.lower()).strip()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:24]


def _row_fingerprint(sheet_name: str, yt_url: str, ig_url: str, tiktok_url: str, x_url: str, drive_url: str, title: str, purpose: str) -> str:
    """Stable content fingerprint so re-imports and overlapping sheets don't duplicate posts."""
    urls = "|".join(u.split("?")[0].strip().lower() for u in (yt_url, ig_url, tiktok_url, x_url, drive_url) if u)
    clean_title = re.sub(r"\s+", " ", title.lower()).strip()
    key = urls if urls else f"{sheet_name.lower()}|{clean_title}|{purpose.lower().strip()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _detect_handles(urls: list[str]) -> set[str]:
    found = set()
    for u in urls:
        if not u or "http" not in u:
            continue
        for m in HANDLE_RE.finditer(u):
            h = m.group(1).lower()
            if h not in ("share", "status", "video", "shorts", "watch", "file"):
                found.add(h)
    return found


def _classify_row(sheet_name: str, handles: set[str], slug_to_id: dict[str, int]) -> tuple[Optional[int], str, str]:
    """Return (account_id, assignment_status, reason) without guessing on ambiguous rows."""
    mapped_slugs = {HANDLE_TO_SLUG[h] for h in handles if h in HANDLE_TO_SLUG}
    ambig = {h for h in handles if h in AMBIGUOUS_HANDLES}
    unknown = {h for h in handles if h not in HANDLE_TO_SLUG and h not in AMBIGUOUS_HANDLES}

    if "atlanta_hiphop" in mapped_slugs:
        return None, "ignored", "Ignored: Atlanta HipHop uses PDF reference only."

    if len(mapped_slugs) > 1:
        return None, "needs_review", f"Conflicting account handles detected: {', '.join(sorted(handles))}"

    if len(mapped_slugs) == 1 and ambig:
        slug = next(iter(mapped_slugs))
        return None, "needs_review", f"Mixed handles ({slug} + {', '.join(sorted(ambig))}) — verify account before training."

    if len(mapped_slugs) == 1 and not unknown:
        slug = next(iter(mapped_slugs))
        return slug_to_id.get(slug), "assigned", f"Matched account handle(s): {', '.join(sorted(handles))}"

    if ambig or unknown:
        return None, "needs_review", f"Unmapped or shared handles ({', '.join(sorted(handles))}); manual review required."

    suggested = SHEET_SUGGESTIONS.get(sheet_name.lower())
    hint = f" (sheet suggests {suggested})" if suggested else ""
    return None, "needs_review", f"No account handle found in row URLs{hint}; manual review required."


def _find_header_row(rows: list[tuple]) -> tuple[int, list[str]]:
    for idx, r in enumerate(rows[:6]):
        cells = [_clean_text(c) for c in (r or ())]
        low = {c.lower() for c in cells if c}
        if low & {"yt shorts", "instagram", "tik tok", "x", "x(twitter)", "drive link"}:
            return idx, cells
    return 0, [_clean_text(c) for c in (rows[0] if rows else ())]


def _extract_row_fields(headers: list[str], row: tuple) -> dict:
    """Extract normalized URLs, title, purpose, and view hints regardless of minor column shifts."""
    yt_url = ig_url = tiktok_url = x_url = drive_url = ""
    titles = []
    purposes = []
    views_vals = []

    for idx, val in enumerate(row):
        s = _clean_text(val)
        if not s:
            continue
        hdr = headers[idx].lower() if idx < len(headers) else ""

        if "http" in s:
            low_u = s.lower()
            if "youtube.com" in low_u or "youtu.be" in low_u:
                if not yt_url:
                    yt_url = s
            elif "instagram.com" in low_u:
                if not ig_url:
                    ig_url = s
            elif "tiktok.com" in low_u:
                if not tiktok_url:
                    tiktok_url = s
            elif "x.com" in low_u or "twitter.com" in low_u:
                if not x_url:
                    x_url = s
            elif "drive.google.com" in low_u or "bucket.superlabs.co" in low_u:
                if not drive_url:
                    drive_url = s
        elif hdr == "title" and not s.replace(".", "").isdigit():
            titles.append(s)
        elif hdr in ("purpose", "name") and not s.replace(".", "").isdigit():
            purposes.append(s)
        elif "view" in hdr or "viwe" in hdr:
            n = _parse_int(s)
            if n is not None and n > 0:
                views_vals.append(n)

    best_title = max(titles, key=len) if titles else ""
    best_purpose = " | ".join(dict.fromkeys(purposes))[:240]
    return {
        "yt_url": yt_url,
        "ig_url": ig_url,
        "tiktok_url": tiktok_url,
        "x_url": x_url,
        "drive_url": drive_url,
        "title": best_title,
        "purpose": best_purpose,
        "views_estimate": max(views_vals) if views_vals else None,
    }


def rebuild_spreadsheet_account_profile(account_id: int) -> dict:
    """Analyze assigned historical posts for one spreadsheet-trained account and save its profile."""
    acc = account_service.get_account(account_id)
    if not acc or acc["training_source_type"] != "spreadsheet":
        return {}

    with get_db() as conn:
        rows = conn.execute(
            """SELECT title, purpose, category, artists_json, yt_url, ig_url, tiktok_url, x_url, views_estimate
               FROM account_historical_posts
               WHERE account_id = ? AND assignment_status = 'assigned'""",
            (account_id,),
        ).fetchall()

    artist_counter: Counter = Counter()
    category_counter: Counter = Counter()
    purpose_counter: Counter = Counter()
    hook_samples: list[str] = []
    topic_samples: list[str] = []
    platform_counts = {"youtube": 0, "instagram": 0, "tiktok": 0, "x": 0}
    top_performing: list[dict] = []

    for r in rows:
        for a in json.loads(r["artists_json"] or "[]"):
            artist_counter[a] += 1
        if r["category"]:
            category_counter[r["category"]] += 1
        if r["purpose"]:
            purpose_counter[r["purpose"]] += 1
        if r["yt_url"]:
            platform_counts["youtube"] += 1
        if r["ig_url"]:
            platform_counts["instagram"] += 1
        if r["tiktok_url"]:
            platform_counts["tiktok"] += 1
        if r["x_url"]:
            platform_counts["x"] += 1
        t = (r["title"] or "").strip()
        if t and len(topic_samples) < 40:
            topic_samples.append(t[:140])
            first_line = t.splitlines()[0].strip()
            if first_line and len(hook_samples) < 20:
                hook_samples.append(first_line[:90])
        if r["views_estimate"] and t:
            top_performing.append({"title": t[:110], "views": r["views_estimate"], "purpose": r["purpose"]})

    top_performing.sort(key=lambda x: x["views"], reverse=True)
    repeated_topics = [p for p, c in purpose_counter.most_common(15) if c >= 2]
    profile = {
        "source": "spreadsheet",
        "total_assigned_posts": len(rows),
        "top_artists": [{"name": k, "count": v} for k, v in artist_counter.most_common(25)],
        "top_categories": [{"name": k, "count": v} for k, v in category_counter.most_common(10)],
        "top_purposes": [{"name": k, "count": v} for k, v in purpose_counter.most_common(20)],
        "repeated_patterns": repeated_topics,
        "sample_hooks": hook_samples[:15],
        "sample_titles": topic_samples[:20],
        "platform_distribution": platform_counts,
        "top_performing_examples": top_performing[:10],
    }
    account_service.update_account_settings(account_id, strategy_profile=profile)
    return profile


def import_shared_spreadsheet(file_path: Path, filename: Optional[str] = None) -> dict:
    """Import Hiffi Work progress .xlsx for the 3 spreadsheet accounts, flagging ambiguous rows."""
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Spreadsheet not found: {file_path}")

    IMPORTS_DIR.mkdir(parents=True, exist_ok=True)
    fname = filename or file_path.name
    stored_copy = IMPORTS_DIR / fname
    if file_path.resolve() != stored_copy.resolve():
        shutil.copy2(file_path, stored_copy)

    fhash = _file_sha256(stored_copy)
    settings = bridge.get_settings()
    artist_vocab = settings.get("research", {}).get("artists", [])
    accounts = account_service.list_accounts()
    slug_to_id = {a["slug"]: a["id"] for a in accounts}

    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO training_imports (source_type, filename, file_path, file_hash, account_id, status)
               VALUES ('xlsx', ?, ?, ?, NULL, 'processing')""",
            (fname, str(stored_copy), fhash),
        )
        import_id = cur.lastrowid

    wb = openpyxl.load_workbook(stored_copy, read_only=True, data_only=True)
    total_rows = imported_rows = skipped_dups = flagged_rows = ignored_rows = 0
    per_account_counts = {s: 0 for s in ("official_hiphop", "raphop_official", "hiphop_snippets")}
    sheet_breakdown = {}

    try:
        with get_db() as conn:
            existing_fps = {
                r[0] for r in conn.execute("SELECT row_fingerprint FROM account_historical_posts").fetchall()
            }

            for sheet_name in wb.sheetnames:
                low_sheet = sheet_name.strip().lower()
                if low_sheet in IGNORED_SHEETS:
                    sheet_breakdown[sheet_name] = {"status": "skipped_non_post_sheet"}
                    continue
                if "atlanta" in low_sheet:
                    sheet_breakdown[sheet_name] = {"status": "ignored_atlanta_uses_pdf_only"}
                    continue

                ws = wb[sheet_name]
                rows = list(ws.iter_rows(values_only=True))
                if not rows:
                    continue
                hdr_idx, headers = _find_header_row(rows)
                s_counts = {"assigned": 0, "needs_review": 0, "duplicates": 0}

                for offset, raw_row in enumerate(rows[hdr_idx + 1 :], start=hdr_idx + 2):
                    if not raw_row:
                        continue
                    fields = _extract_row_fields(headers, raw_row)
                    has_content = bool(
                        fields["title"]
                        or fields["yt_url"]
                        or fields["ig_url"]
                        or fields["tiktok_url"]
                        or fields["x_url"]
                        or fields["drive_url"]
                    )
                    if not has_content:
                        continue

                    total_rows += 1
                    fp = _row_fingerprint(
                        sheet_name,
                        fields["yt_url"],
                        fields["ig_url"],
                        fields["tiktok_url"],
                        fields["x_url"],
                        fields["drive_url"],
                        fields["title"],
                        fields["purpose"],
                    )
                    if fp in existing_fps:
                        skipped_dups += 1
                        s_counts["duplicates"] += 1
                        continue
                    existing_fps.add(fp)

                    handles = _detect_handles([fields["yt_url"], fields["ig_url"], fields["tiktok_url"], fields["x_url"]])
                    acc_id, assign_status, reason = _classify_row(sheet_name, handles, slug_to_id)

                    if assign_status == "ignored":
                        ignored_rows += 1
                        continue
                    if assign_status == "needs_review":
                        flagged_rows += 1
                        s_counts["needs_review"] += 1
                    else:
                        imported_rows += 1
                        s_counts["assigned"] += 1
                        for sl, aid in slug_to_id.items():
                            if aid == acc_id and sl in per_account_counts:
                                per_account_counts[sl] += 1

                    combined_text = f"{fields['title']} {fields['purpose']}"
                    artists = _extract_artists(combined_text, artist_vocab)
                    category = _categorize_text(combined_text)
                    sig = _normalize_signature(fields["title"], fields["purpose"], fields["yt_url"], fields["drive_url"])

                    conn.execute(
                        """INSERT INTO account_historical_posts
                           (import_id, account_id, row_fingerprint, sheet_name, row_number,
                            assignment_status, assignment_reason, detected_handles_json,
                            title, purpose, category, artists_json,
                            yt_url, ig_url, tiktok_url, x_url, drive_url,
                            views_estimate, story_signature)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            import_id,
                            acc_id,
                            fp,
                            sheet_name,
                            offset,
                            assign_status,
                            reason,
                            json.dumps(sorted(handles)),
                            fields["title"],
                            fields["purpose"],
                            category,
                            json.dumps(artists),
                            fields["yt_url"],
                            fields["ig_url"],
                            fields["tiktok_url"],
                            fields["x_url"],
                            fields["drive_url"],
                            fields["views_estimate"],
                            sig,
                        ),
                    )
                sheet_breakdown[sheet_name] = s_counts

            summary = {
                "per_account_assigned": per_account_counts,
                "sheet_breakdown": sheet_breakdown,
            }
            conn.execute(
                """UPDATE training_imports
                   SET status='completed', total_rows=?, imported_rows=?, skipped_duplicates=?,
                       flagged_rows=?, ignored_rows=?, summary_json=?
                   WHERE id=?""",
                (total_rows, imported_rows, skipped_dups, flagged_rows, ignored_rows, json.dumps(summary), import_id),
            )
    except Exception as exc:
        with get_db() as conn:
            conn.execute(
                "UPDATE training_imports SET status='failed', error_message=? WHERE id=?",
                (str(exc), import_id),
            )
        raise
    finally:
        wb.close()

    # Rebuild strategy profiles strictly for the 3 spreadsheet accounts (NEVER Atlanta HipHop)
    for slug in ("official_hiphop", "raphop_official", "hiphop_snippets"):
        if slug in slug_to_id:
            rebuild_spreadsheet_account_profile(slug_to_id[slug])

    return get_import_record(import_id)


def _extract_document_text(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(str(file_path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in pages if p.strip())
    if ext == ".docx":
        with zipfile.ZipFile(file_path) as z:
            doc = ET.fromstring(z.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paras = ["".join(t.text or "" for t in p.findall(".//w:t", ns)).strip() for p in doc.findall(".//w:p", ns)]
        return "\n".join(p for p in paras if p)
    return file_path.read_text(encoding="utf-8", errors="ignore")


def _analyze_atlanta_doc_with_llm_or_fallback(raw_text: str) -> dict:
    """Extract structured editorial strategy from the Atlanta HipHop reference PDF."""
    prompt = f"""Analyze this Atlanta HipHop channel research & editorial reference document and extract a complete content-strategy profile.

Document text (truncated to 24000 chars):
{raw_text[:24000]}

Return ONLY a JSON object with:
- "preferred_topics": list of 8-15 concrete topic themes (festivals, ATL economy, ATL street OGs, YSL/Fulton trials, underground crews, etc.)
- "artists_and_personalities": list of Atlanta artists, hosts, comedians, and public figures mentioned
- "news_and_events": list of local Atlanta news themes, venues, and cultural events
- "podcast_and_video_sources": list of YouTube channels/shows/URLs referenced in the doc
- "tone_and_storytelling": string describing the voice, framing, and hook style
- "prioritize": list of things to prioritize for Atlanta HipHop
- "avoid": list of topics/angles to avoid (e.g., generic non-ATL fluff, ungrounded rumors)
- "editorial_instructions": list of specific editorial guidelines from the doc
"""
    try:
        res = script_agent.call_llm_json(prompt, timeout=75)
        if isinstance(res, dict) and res.get("preferred_topics"):
            res["source"] = "document_llm"
            return res
    except Exception:
        pass

    # Deterministic fallback extraction directly from the PDF text
    artists_known = [
        "T.I.", "Young Dro", "Gucci Mane", "21 Savage", "Young Thug", "Future", "Gunna",
        "Lil Baby", "Lil Yachty", "Concrete Boys", "1300SAINT", "Sol Messiah", "YFN Lucci",
        "2 Chainz", "Waka Flocka Flame", "Ying Yang Twins", "OJ Da Juiceman", "André 3000",
        "DC Young Fly", "Karlous Miller", "Mayor Andre Dickens", "Big Bank", "DJ Scream",
    ]
    low = raw_text.lower()
    found_artists = [a for a in artists_known if a.lower() in low]
    yt_urls = sorted(set(re.findall(r"https?://(?:www\.)?(?:youtube\.com|youtu\.be)/[^\s)\]]+", raw_text)))[:30]
    channels = []
    for ch in ("Club Shay Shay", "Big Facts", "85 South Show", "expediTIously", "Atlanta News First", "Law&Crime Trials", "The Cruz Show", "Grind Media"):
        if ch.lower() in low:
            channels.append(ch)
    return {
        "source": "document_extracted",
        "preferred_topics": [
            "Atlanta hip-hop festivals & events (ONE Musicfest)",
            "Georgia film/TV & creative economy shifts",
            "Emerging Atlanta underground crews (Concrete Boys, 1300SAINT, Sol Messiah)",
            "Atlanta rap OG legacy & street history (Big Facts, Birthday Bash)",
            "Atlanta comedy & local commentary (85 South Show)",
            "Atlanta politics & city culture (Mayor Andre Dickens, Old vs New ATL)",
            "Fulton County / ATL legal & trial updates (YSL, YFN Lucci)",
            "Authentic Atlanta artist personal stories (21 Savage, 2 Chainz, Gucci Mane)",
        ],
        "artists_and_personalities": found_artists,
        "news_and_events": ["ONE Musicfest", "Birthday Bash Atlanta", "Georgia Film & TV Production", "Fulton County YSL Trial"],
        "podcast_and_video_sources": channels + yt_urls[:10],
        "tone_and_storytelling": "Locally grounded Atlanta hip-hop perspective; balances ATL OGs, rising Zone 6 / underground talent, civic culture, and raw street-level context.",
        "prioritize": [
            "Atlanta-rooted artists, crews, podcasts, and local news",
            "Debate-ready local hooks ('Old Atlanta vs New Atlanta', ATL festival/economy shifts)",
            "Podcast moments with clear timestamps & emotional/cultural payoff",
        ],
        "avoid": [
            "Generic non-Atlanta gossip unless directly tied to ATL artists or culture",
            "Re-using topics already recommended to Official_Hiphop, Raphop Official, or Hiphop Snippets",
        ],
        "editorial_instructions": [
            "Use this PDF as Atlanta HipHop's sole editorial blueprint; do not blend in the 3-channel spreadsheet profile.",
        ],
    }


def import_reference_document(account_id: int, file_path: Path, filename: Optional[str] = None) -> dict:
    """Import a PDF/DOCX strategy reference document (primarily for Atlanta HipHop)."""
    acc = account_service.get_account(account_id)
    if not acc:
        raise ValueError("Account not found")
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Document not found: {file_path}")

    IMPORTS_DIR.mkdir(parents=True, exist_ok=True)
    fname = filename or file_path.name
    stored_copy = IMPORTS_DIR / fname
    if file_path.resolve() != stored_copy.resolve():
        shutil.copy2(file_path, stored_copy)

    fhash = _file_sha256(stored_copy)
    raw_text = _extract_document_text(stored_copy)
    if not raw_text.strip():
        raise RuntimeError(f"No readable text extracted from {fname}")

    with get_db() as conn:
        existing_doc = conn.execute(
            "SELECT id, import_id FROM account_reference_docs WHERE account_id = ? AND file_hash = ?",
            (account_id, fhash),
        ).fetchone()
        if existing_doc:
            profile = _analyze_atlanta_doc_with_llm_or_fallback(raw_text)
            conn.execute(
                "UPDATE account_reference_docs SET extracted_profile_json = ?, raw_text = ? WHERE id = ?",
                (json.dumps(profile), raw_text, existing_doc["id"]),
            )
            account_service.update_account_settings(account_id, strategy_profile=profile)
            return {
                "duplicate_file": True,
                "doc_id": existing_doc["id"],
                "account_id": account_id,
                "filename": fname,
                "chars": len(raw_text),
                "profile": profile,
            }

        cur = conn.execute(
            """INSERT INTO training_imports (source_type, filename, file_path, file_hash, account_id, status, total_rows, imported_rows)
               VALUES (?, ?, ?, ?, ?, 'completed', 1, 1)""",
            (file_path.suffix.lstrip(".").lower() or "pdf", fname, str(stored_copy), fhash, account_id),
        )
        import_id = cur.lastrowid

        profile = _analyze_atlanta_doc_with_llm_or_fallback(raw_text)
        doc_cur = conn.execute(
            """INSERT INTO account_reference_docs (account_id, import_id, filename, file_hash, raw_text, extracted_profile_json)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (account_id, import_id, fname, fhash, raw_text, json.dumps(profile)),
        )
        doc_id = doc_cur.lastrowid
        conn.execute(
            "UPDATE training_imports SET summary_json = ? WHERE id = ?",
            (json.dumps({"doc_id": doc_id, "chars": len(raw_text), "artists_found": len(profile.get("artists_and_personalities", []))}), import_id),
        )

    account_service.update_account_settings(account_id, strategy_profile=profile)
    return {
        "duplicate_file": False,
        "import_id": import_id,
        "doc_id": doc_id,
        "account_id": account_id,
        "filename": fname,
        "chars": len(raw_text),
        "profile": profile,
    }


def list_imports() -> list[dict]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM training_imports ORDER BY id DESC LIMIT 30").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["summary"] = json.loads(d.pop("summary_json", "{}") or "{}")
        out.append(d)
    return out


def get_import_record(import_id: int) -> Optional[dict]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM training_imports WHERE id = ?", (import_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["summary"] = json.loads(d.pop("summary_json", "{}") or "{}")
    return d


def list_flagged_records(limit: int = 100) -> dict:
    """Return spreadsheet records needing manual review before account assignment."""
    with get_db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM account_historical_posts WHERE assignment_status = 'needs_review'"
        ).fetchone()["c"]
        rows = conn.execute(
            """SELECT id, sheet_name, row_number, assignment_reason, detected_handles_json,
                      title, purpose, yt_url, ig_url, tiktok_url, x_url, drive_url
               FROM account_historical_posts
               WHERE assignment_status = 'needs_review'
               ORDER BY id ASC LIMIT ?""",
            (limit,),
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["detected_handles"] = json.loads(d.pop("detected_handles_json", "[]") or "[]")
        d["suggested_slug"] = SHEET_SUGGESTIONS.get(d["sheet_name"].lower(), "")
        items.append(d)
    return {"total": total, "items": items}


def resolve_flagged_record(record_id: int, action: str, account_id: Optional[int] = None) -> dict:
    """Assign a flagged record to an account or mark it ignored, then rebuild that account's profile."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM account_historical_posts WHERE id = ?", (record_id,)).fetchone()
        if not row:
            raise ValueError("Historical record not found")
        if action == "ignore":
            conn.execute(
                "UPDATE account_historical_posts SET assignment_status='ignored', assignment_reason='Dismissed by user' WHERE id=?",
                (record_id,),
            )
            return {"ok": True, "status": "ignored"}
        if action == "assign":
            if not account_id or not account_service.get_account(account_id):
                raise ValueError("Valid account_id required to assign")
            acc = account_service.get_account(account_id)
            if acc["slug"] == "atlanta_hiphop":
                raise ValueError("Atlanta HipHop uses PDF reference only; spreadsheet rows cannot be assigned to it.")
            conn.execute(
                "UPDATE account_historical_posts SET account_id=?, assignment_status='assigned', assignment_reason='Manually verified by user' WHERE id=?",
                (account_id, record_id),
            )
        else:
            raise ValueError("Invalid action; expected 'assign' or 'ignore'")
    rebuild_spreadsheet_account_profile(account_id)
    return {"ok": True, "status": "assigned", "account_id": account_id}
