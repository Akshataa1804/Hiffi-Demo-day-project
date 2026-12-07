#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from hiffi import HOME, settings

HISTORY = Path(os.environ.get("HIFFI_HISTORY", HOME / settings()["workspace"]["history"]))
SIMILAR_TITLE = settings()["history"]["similar_title"]
RECENT_DAYS = settings()["history"]["recent_days"]
STOPWORDS = {"the", "a", "an", "of", "on", "in", "to", "and", "for", "his", "her", "is", "at", "vs", "with", "says"}


def load():
    if not HISTORY.exists():
        return []
    return [json.loads(line) for line in HISTORY.read_text().splitlines() if line.strip()]


def video_id(url):
    if not url:
        return None
    match = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", url)
    return match.group(1) if match else url if re.fullmatch(r"[\w-]{11}", url) else None


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def words(text):
    return {w for w in re.findall(r"[a-z0-9$]+", (text or "").lower()) if w not in STOPWORDS}


def similarity(a, b):
    a, b = words(a), words(b)
    return len(a & b) / len(a | b) if a and b else 0.0


def artist_set(entry):
    return {slug(a) for a in entry.get("artists", [])}


def describe(entry):
    where = f" {entry['video_id']} {entry['start']:.0f}-{entry['end']:.0f}s" if entry.get("video_id") else ""
    return f"{entry['id']} [{entry['format']}] {entry['title']} (story: {entry['story']}){where} → {entry.get('file', '')}"


def find_conflicts(history, candidate, today):
    blocks, warnings = [], []
    vid = candidate.get("video_id")
    for entry in history:
        if vid and entry.get("video_id") == vid:
            overlap = min(entry["end"], candidate["end"]) - max(entry["start"], candidate["start"])
            (blocks if overlap > 0 else warnings).append(
                ("same video, overlapping moment" if overlap > 0 else "same video, different moment", entry))
        if candidate.get("story") and entry["story"] == candidate["story"]:
            same_format = entry["format"] == candidate["format"]
            (blocks if same_format else warnings).append(
                ("same story, same format" if same_format else "same story, different format", entry))
            continue
        recent = date.fromisoformat(entry["date"]) >= today - timedelta(days=RECENT_DAYS)
        if similarity(entry["title"], candidate.get("title", "")) >= SIMILAR_TITLE:
            warnings.append(("similar title", entry))
        elif recent and entry["format"] == candidate["format"] and artist_set(entry) & artist_set(candidate) \
                and similarity(entry["title"], candidate.get("title", "")) > 0.2:
            warnings.append((f"same artist + format within {RECENT_DAYS} days", entry))
    return blocks, warnings


def candidate_from(args):
    vid = video_id(args.video)
    return {
        "title": args.title or "",
        "story": slug(args.story) if args.story else "",
        "format": args.format or "",
        "artists": [a.strip() for a in (args.artists or "").split(",") if a.strip()],
        "video_id": vid,
        "start": args.start or 0.0,
        "end": args.end if args.end is not None else (args.start or 0.0),
    }


def print_conflicts(blocks, warnings):
    for reason, entry in blocks:
        print(f"DUPLICATE  {reason}: {describe(entry)}")
    for reason, entry in warnings:
        print(f"WARN       {reason}: {describe(entry)}")
    if not blocks and not warnings:
        print("OK         nothing similar in history")


def cmd_check(args):
    blocks, warnings = find_conflicts(load(), candidate_from(args), date.today())
    print_conflicts(blocks, warnings)
    return 1 if blocks else 0


def cmd_add(args):
    history = load()
    candidate = candidate_from(args)
    if not candidate["story"] or not candidate["format"] or not candidate["title"]:
        sys.exit("add needs --title, --story and --format")
    blocks, warnings = find_conflicts(history, candidate, date.today())
    if blocks and not args.update:
        print_conflicts(blocks, warnings)
        print("Not added. If this is a genuinely new development, re-run with --update \"what is new\".")
        return 1
    day = args.date or date.today().isoformat()
    number = args.id or f"{day}-{sum(1 for e in history if e['date'] == day) + 1:02d}"
    file = Path(args.file).expanduser().resolve() if args.file else None
    if file and file.is_relative_to(HOME):
        file = file.relative_to(HOME)
    entry = {"id": number, "date": day, **candidate, "file": str(file or ""),
             "sources": [s for s in (args.sources or "").split(",") if s], "update": args.update or "",
             "status": "made"}
    if not candidate["video_id"]:
        for key in ("video_id", "start", "end"):
            entry.pop(key)
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY.open("a") as handle:
        handle.write(json.dumps(entry) + "\n")
    print(f"added {describe(entry)}")
    return 0


def cmd_list(args):
    since = date.today() - timedelta(days=args.days)
    for entry in load():
        if date.fromisoformat(entry["date"]) >= since:
            print(describe(entry) + (f"  [update: {entry['update']}]" if entry.get("update") else ""))
    return 0


def used_moments():
    moments = {}
    for entry in load():
        if entry.get("video_id"):
            moments.setdefault(entry["video_id"], []).append(entry)
    return moments


def main():
    parser = argparse.ArgumentParser(description="Hiffi content history: check for and record made posts.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "add"):
        p = sub.add_parser(name)
        p.add_argument("--title")
        p.add_argument("--story", help="stable story key, e.g. 'yella-beezy-mo3-trial'")
        p.add_argument("--format", choices=["clip", "recap", "countdown", "deep-dive"])
        p.add_argument("--artists", help="comma-separated")
        p.add_argument("--video", help="YouTube URL or ID of the source clip")
        p.add_argument("--start", type=float)
        p.add_argument("--end", type=float)
        if name == "add":
            p.add_argument("--file")
            p.add_argument("--sources", help="comma-separated article URLs")
            p.add_argument("--update", help="what is new, to allow a repeat story")
            p.add_argument("--date")
            p.add_argument("--id")
    p = sub.add_parser("list")
    p.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    return {"check": cmd_check, "add": cmd_add, "list": cmd_list}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
