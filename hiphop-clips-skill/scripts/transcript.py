#!/usr/bin/env python3
import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from hiffi import day

WHISPER_MODEL = Path.home() / ".cache/whisper/ggml-small.en.bin"


def video_id_from(value):
    match = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", value)
    return match.group(1) if match else value


def youtube_snippets(video_id):
    workdir = Path(tempfile.mkdtemp(prefix="captions-"))
    subprocess.run(["yt-dlp", "-q", "--no-warnings", "--socket-timeout", "15", "--skip-download", "--write-subs", "--write-auto-subs",
                    "--sub-langs", "en,en-orig,en-US", "--sub-format", "json3", "-o", str(workdir / "subs"),
                    f"https://www.youtube.com/watch?v={video_id}"], check=True, capture_output=True, timeout=30)
    events = json.loads(next(workdir.glob("subs*.json3")).read_text())["events"]
    return [(e["tStartMs"] / 1000, e.get("dDurationMs", 0) / 1000, "".join(seg["utf8"] for seg in e["segs"]).strip())
            for e in events if "segs" in e and "".join(seg["utf8"] for seg in e["segs"]).strip()]


def whisper_snippets(video_id, start, end):
    workdir = Path(tempfile.mkdtemp(prefix="transcript-"))
    section = [] if math.isinf(end) and start == 0 else ["--download-sections", f"*{start}-{'inf' if math.isinf(end) else end}"]
    subprocess.run(["yt-dlp", "-q", "--no-warnings", "--socket-timeout", "15", "-f", "ba", *section, "-x", "--audio-format", "wav",
                    "--postprocessor-args", "ffmpeg:-ar 16000 -ac 1", "-o", str(workdir / "audio.%(ext)s"),
                    f"https://www.youtube.com/watch?v={video_id}"], check=True, timeout=120)
    subprocess.run(["whisper-cli", "-m", str(WHISPER_MODEL), "-f", str(workdir / "audio.wav"), "-oj",
                    "-of", str(workdir / "out"), "-np"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    segments = json.loads((workdir / "out.json").read_text())["transcription"]
    return [(start + s["offsets"]["from"] / 1000, (s["offsets"]["to"] - s["offsets"]["from"]) / 1000, s["text"].strip())
            for s in segments]


def main():
    parser = argparse.ArgumentParser(description="Print a timestamped YouTube transcript.")
    parser.add_argument("video", help="YouTube URL or video ID")
    parser.add_argument("--from", dest="start", type=float, default=0)
    parser.add_argument("--to", dest="end", type=float, default=float("inf"))
    parser.add_argument("--group", type=float, default=10, help="seconds of speech per printed line")
    parser.add_argument("--whisper", action="store_true", help="skip YouTube captions, transcribe locally")
    parser.add_argument("--date", help="day folder the transcript is saved in (default: today)")
    args = parser.parse_args()
    lines = []

    video_id = video_id_from(args.video)
    window = "" if args.start == 0 and args.end == float("inf") else f"-{int(args.start)}-{int(min(args.end, 10**7))}"
    saved = day(args.date)["research"] / "transcripts" / f"{video_id}{window}.txt"
    if saved.exists() and saved.stat().st_size > 100:
        print(saved.read_text().strip())
        return
    snippets = None
    if not args.whisper:
        try:
            snippets = youtube_snippets(video_id)
        except Exception as error:
            print(f"YouTube captions unavailable ({type(error).__name__}); transcribing locally…", file=sys.stderr)
    if snippets is None:
        snippets = whisper_snippets(video_id, args.start, args.end)

    line_start, words = None, []
    for start, duration, text in snippets:
        if not args.start <= start <= args.end:
            continue
        if line_start is None:
            line_start = start
        words.append(text.replace("\n", " "))
        if start + duration - line_start >= args.group:
            lines.append(f"[{int(line_start)}s {int(line_start) // 60}:{int(line_start) % 60:02d}] {' '.join(words)}")
            line_start, words = None, []
    if words:
        lines.append(f"[{int(line_start)}s {int(line_start) // 60}:{int(line_start) % 60:02d}] {' '.join(words)}")
    print("\n".join(lines))
    window = "" if args.start == 0 and args.end == float("inf") else f"-{int(args.start)}-{int(min(args.end, 10**7))}"
    saved = day(args.date)["research"] / "transcripts" / f"{video_id}{window}.txt"
    saved.write_text("\n".join(lines) + "\n")
    print(f"saved {saved}", file=sys.stderr)


if __name__ == "__main__":
    main()
