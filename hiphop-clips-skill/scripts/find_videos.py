#!/usr/bin/env python3
import argparse
import csv
import html
import math
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from hiffi import day, settings
from history import used_moments

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def parse_date(text):
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return parsedate_to_datetime(text)


def term_pattern(term):
    return re.compile(r"(?<![\w$])" + re.escape(term.lower()) + r"(?![\w$])")


def find_terms(text, patterns):
    lowered = text.lower()
    return [term for term, pattern in patterns.items() if pattern.search(lowered)]


def fetch_headlines(feeds, since):
    headlines = []
    for url in feeds:
        try:
            root = ET.fromstring(fetch(url))
        except Exception as error:
            print(f"  skip feed {url}: {error}", file=sys.stderr)
            continue
        for item in root.iter("item"):
            published = parse_date(item.findtext("pubDate"))
            if published and published < since:
                continue
            title = html.unescape(item.findtext("title") or "").strip()
            if title:
                headlines.append({"title": title, "link": item.findtext("link") or "", "source": url})
    return headlines


def rank_topics(headlines, artist_patterns, hot_patterns):
    artist_counts = Counter()
    hot_headlines = []
    for headline in headlines:
        artists = find_terms(headline["title"], artist_patterns)
        hot = find_terms(headline["title"], hot_patterns)
        artist_counts.update(set(artists))
        if artists and hot:
            hot_headlines.append({**headline, "artists": artists, "hot_words": hot})
    return artist_counts, hot_headlines


def fetch_videos(channels, since):
    videos = []
    for name, channel_id in channels.items():
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        try:
            root = ET.fromstring(fetch(url))
        except Exception as error:
            print(f"  skip channel {name}: {error}", file=sys.stderr)
            continue
        for entry in root.findall("atom:entry", NS):
            alt = entry.find("atom:link[@rel='alternate']", NS)
            href = alt.attrib.get("href", "") if alt is not None else ""
            if "/shorts/" in href:
                continue
            published = parse_date(entry.findtext("atom:published", namespaces=NS))
            if published < since:
                continue
            stats = entry.find("media:group/media:community/media:statistics", NS)
            videos.append({
                "channel": name,
                "video_id": entry.findtext("yt:videoId", namespaces=NS),
                "title": entry.findtext("atom:title", namespaces=NS),
                "published": published,
                "views": int(stats.get("views", 0)) if stats is not None else 0,
            })
    return videos


USED = used_moments()


def score_videos(videos, artist_counts, artist_patterns, hot_patterns, now):
    for video in videos:
        hours = max((now - video["published"]).total_seconds() / 3600, 1)
        video["views_per_hour"] = round(video["views"] / hours)
        video["artists"] = find_terms(video["title"], artist_patterns)
        video["hot_words"] = find_terms(video["title"], hot_patterns)
        trending = sum(artist_counts.get(artist, 0) for artist in video["artists"])
        video["score"] = round(
            math.log10(video["views_per_hour"] + 1) * 2
            + math.log10(trending + 1) * 3
            + len(video["artists"]) * 1.0
            + len(video["hot_words"]) * 1.5,
            2,
        )
    return sorted(videos, key=lambda video: video["score"], reverse=True)


def write_report(path, artist_counts, hot_headlines, videos):
    lines = [f"# Hip-hop clip finder — {datetime.now():%Y-%m-%d %H:%M}", ""]
    lines += ["## Trending artists in the news", ""]
    lines += [f"- **{artist}** — {count} headlines" for artist, count in artist_counts.most_common(15)]
    lines += ["", "## Hot-topic headlines (artist + controversy/news word)", ""]
    lines += [f"- [{h['title']}]({h['link']})" for h in hot_headlines[:25]]
    lines += ["", "## Ranked podcast / interview videos", ""]
    for rank, video in enumerate(videos, 1):
        url = f"https://www.youtube.com/watch?v={video['video_id']}"
        tags = ", ".join(video["artists"] + video["hot_words"]) or "—"
        used = "".join(f" · **ALREADY CLIPPED {e['start']:.0f}-{e['end']:.0f}s ({e['id']})**"
                       for e in USED.get(video["video_id"], []))
        lines.append(
            f"{rank}. **[{video['title']}]({url})** — {video['channel']} · "
            f"{video['views']:,} views · {video['views_per_hour']:,}/hr · score {video['score']} · {tags}{used}"
        )
    Path(path).write_text("\n".join(lines) + "\n")


def write_csv(path, videos):
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["score", "channel", "title", "url", "published", "views", "views_per_hour",
                         "artists", "hot_words", "already_clipped"])
        for video in videos:
            writer.writerow([
                video["score"], video["channel"], video["title"],
                f"https://www.youtube.com/watch?v={video['video_id']}",
                video["published"].isoformat(), video["views"], video["views_per_hour"],
                "; ".join(video["artists"]), "; ".join(video["hot_words"]),
                "; ".join(f"{e['start']:.0f}-{e['end']:.0f}s ({e['id']})" for e in USED.get(video["video_id"], [])),
            ])


def main():
    parser = argparse.ArgumentParser(description="Find clip-worthy US hip-hop podcast moments.")
    parser.add_argument("--date", help="day folder to write into (default: today)")
    parser.add_argument("--out", type=Path, help="override the output folder (default: the day's research folder)")
    args = parser.parse_args()

    config = settings()["research"]
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=config["lookback_days"])
    artist_patterns = {a: term_pattern(a) for a in config["artists"]}
    hot_patterns = {w: term_pattern(w) for w in config["hot_words"]}

    print("Fetching news headlines…", file=sys.stderr)
    headlines = fetch_headlines(config["news_feeds"], since)
    artist_counts, hot_headlines = rank_topics(headlines, artist_patterns, hot_patterns)

    print("Fetching podcast channel uploads…", file=sys.stderr)
    videos = fetch_videos(config["channels"], since)
    ranked = score_videos(videos, artist_counts, artist_patterns, hot_patterns, now)[: config["top_n"]]

    out = args.out or day(args.date)["research"]
    out.mkdir(parents=True, exist_ok=True)
    write_report(out / "report.md", artist_counts, hot_headlines, ranked)
    write_csv(out / "videos.csv", ranked)
    print(f"{len(headlines)} headlines, {len(videos)} recent videos → {out}/report.md, {out}/videos.csv",
          file=sys.stderr)


if __name__ == "__main__":
    main()
