"""Sparse, motivated SFX layer: ~12-18 hand-placed cues, varied samples, nudged off spoken names/numbers/quotes.

usage: sfx.py <post-dir>
Reads <post-dir>/source/sfx-plan.json: {"cues": [[scene, text in element, landing offset, sample, semitones,
gain dB, reason], ...], "protected": "<regex of words a cue must not cover>"}.
Writes <post-dir>/assets/sfx/cue-NN.wav, source/sfx-cues.json (for build_deep.py) and source/sfx-cues.md (review).
Samples come from the skill's assets/sfx/ library (licenses in assets/sfx/LICENSES.md).
"""
import json
import math
import random
import re
import struct
import subprocess
import sys
from pathlib import Path

if len(sys.argv) < 2:
    raise SystemExit(__doc__)
P = Path(sys.argv[1]).expanduser().resolve()
W = P / "source"
LIB = Path(__file__).resolve().parents[3] / "assets/sfx"
VO_START = 0.6
VO_PEAK_DB = -3.3
SFX_PEAK_DB = VO_PEAK_DB - 12

SAMPLES = {
    "paper-slide": (LIB / "paper-slide.mp3", 0.25, 0.9),
    "paper-rustle": (LIB / "paper-rustle.mp3", 0.2, 1.1),
    "page-flip": (LIB / "page-flip.mp3", 0.0, 0.56),
    "shutter": (LIB / "shutter.mp3", 0.0, 0.3),
    "pencil": (LIB / "pencil.mp3", 0.0, 0.8),
    "typewriter": (LIB / "typewriter.mp3", 0.0, 0.27),
    "bills": (LIB / "bills-flip.mp3", 3.65, 4.35),
    "clank": (LIB / "clank-prison.mp3", 1.7, 2.7),
    "low-hit-a": (LIB / "bass-impact.mp3", 0.0, 1.6),
    "low-hit-b": (LIB / "low-hit-2.mp3", 0.4, 2.6),
    "low-hit-c": (LIB / "impact-bass-2.mp3", 0.0, 2.0),
}

PLAN = json.loads((W / "sfx-plan.json").read_text())
CUES = [tuple(c) for c in PLAN["cues"]]

PROTECTED = re.compile(PLAN["protected"])


def scene_starts():
    idx = (P / "index.html").read_text()
    return {sid: float(s) for sid, s in re.findall(r'id="(s\d\d|end)" data-composition-id="[^"]+" data-composition-src="[^"]+" data-start="([\d.]+)"', idx)}


def element_at(sid, needle):
    html = (P / "compositions" / f"{sid}.html").read_text()
    if needle == "bars":
        m = re.search(r'class="abs in-down[^"]*"[^>]*data-at="([\d.]+)"', html)
    elif needle == "wipe":
        m = re.search(r'class="abs wipe[^"]*"[^>]*data-at="([\d.]+)"', html)
    else:
        i = html.index(needle, html.index('<div id="root"'))
        m = list(re.finditer(r'data-at="([\d.]+)"', html[:i]))[-1]
    return float(m.group(1))


def protected_spans():
    words = json.loads((W / "voice-words.json").read_text())["transcription"]
    spans = []
    for tok in words:
        t = re.sub(r"[^a-z0-9$,]", "", tok["text"].strip().lower())
        if t and PROTECTED.match(t):
            spans.append((tok["offsets"]["from"] / 1000 + VO_START, tok["offsets"]["to"] / 1000 + VO_START))
    return spans


def loud_len(path, start, end):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-to", str(end), "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True).stdout
    s = struct.unpack(f"<{len(raw)//2}h", raw)
    env = [max(abs(x) for x in s[i:i + 200]) for i in range(0, len(s), 200)]
    pk = max(env)
    loud = [i for i, e in enumerate(env) if e > pk * 0.2]
    return (loud[0] * 200 / 8000, (loud[-1] + 1) * 200 / 8000)


def overlap(a0, a1, spans):
    return sum(max(0, min(a1, b1) - max(a0, b0)) for b0, b1 in spans)


def nudge(t, lo, hi, spans):
    best = None
    for k in range(0, 17):
        for d in ([0] if k == 0 else [-0.05 * k, 0.05 * k]):
            o = overlap(t + d + lo, t + d + hi, spans)
            if best is None or o < best[0] - 1e-6:
                best = (o, d)
            if o == 0:
                return d, 0.0
    return best[1], best[0]


def render(cue_id, sample, semis, gain_db):
    path, a, b = SAMPLES[sample]
    out = P / "assets/sfx" / f"cue-{cue_id:02d}.wav"
    rate = 48000 * 2 ** (semis / 12)
    fade = min(0.15, (b - a) / 3)
    af = f"atrim={a}:{b},asetpts=N/SR/TB,aresample=48000,asetrate={rate:.0f},aresample=48000,afade=t=out:st={(b - a) * 48000 / rate - fade:.3f}:d={fade:.3f}"
    tmp = out.with_suffix(".tmp.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-ac", "2", "-af", af, str(tmp)], check=True)
    peak = float(re.search(r"max_volume: ([-\d.]+) dB", subprocess.run(["ffmpeg", "-hide_banner", "-i", str(tmp), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr).group(1))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-af", f"volume={SFX_PEAK_DB + gain_db - peak:.2f}dB", str(out)], check=True)
    tmp.unlink()
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)]))
    return out.name, dur


def main():
    (P / "assets/sfx").mkdir(parents=True, exist_ok=True)
    for old in (P / "assets/sfx").glob("*"):
        old.unlink()
    starts, spans = scene_starts(), protected_spans()
    random.seed(23)
    rows, cues = [], []
    for i, (sid, needle, land, sample, semis, gain, reason) in enumerate(CUES, 1):
        semis += random.uniform(-0.6, 0.6) if semis == 0 else 0
        gain += random.uniform(-1.0, 1.0)
        t = starts[sid] + element_at(sid, needle) + land
        name, dur = render(i, sample, semis, gain)
        lo, hi = loud_len(P / "assets/sfx" / name, 0, dur)
        d, ov = nudge(t, lo, hi, spans)
        cues.append({"t": round(t + d, 2), "file": name, "dur": round(dur, 2), "vol": 1.0})
        rows.append(f"| {i} | {t + d:6.2f} | {sid} | {sample} ({semis:+.1f} st, {gain:+.1f} dB) | {reason} | {d:+.2f} s{' (still overlaps %.2f s)' % ov if ov else ''} |")
    (W / "sfx-cues.json").write_text(json.dumps(cues, indent=1))
    counts = {}
    for c in CUES:
        counts[c[3]] = counts.get(c[3], 0) + 1
    seq = [c[3] for c in CUES]
    assert all(a != b for a, b in zip(seq, seq[1:])), "same sample twice in a row"
    assert max(counts.values()) <= 3
    (W / "sfx-cues.md").write_text(
        f"# {P.name}: sound-effect cue list\n\n"
        f"{len(CUES)} cues. Most cuts have no sound; the music bed carries them. "
        f"Every cue is peak-normalized to {SFX_PEAK_DB:.1f} dBFS (narration peaks at {VO_PEAK_DB} dBFS), with small pitch and gain variation, "
        "and nudged so its loud part doesn't sit on a spoken name, number or quote.\n\n"
        "| # | Time (s) | Scene | Sample (pitch, gain) | Why | Nudge |\n|---|---|---|---|---|---|\n" + "\n".join(rows) +
        "\n\nSample use: " + ", ".join(f"{k} ×{v}" for k, v in sorted(counts.items())) + "\n")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
