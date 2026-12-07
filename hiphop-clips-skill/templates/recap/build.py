"""Build a recap's HyperFrames project from its post folder.

usage: build.py <post-dir>
Reads <post-dir>/source/spec.json, source/voice.wav and source/voice-words.json (whisper-cli -ojf -ml 1 -sow);
writes index.html, compositions/ and assets/vo.wav into <post-dir>, which is the HyperFrames project root.
spec.json: {"tag", "credit"?, "fix"?: {heard: shown}, "replace"?: [[spoken, shown]], "scenes": [{"at", "body"}]}
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

W, H = 1080, 1920
DEFAULT_FIX = {"Hiffy": "Hiffi", "Hifi": "Hiffi"}


def replace_phrases(words, replacements):
    for spoken, shown in replacements:
        target, shown = spoken.lower().split(), shown.split()
        i = 0
        while i <= len(words) - len(target):
            if [w[2].lower() for w in words[i:i + len(target)]] == target:
                start, end = words[i][0], words[i + len(target) - 1][1]
                step = (end - start) / len(shown)
                words[i:i + len(target)] = [[start + k * step, start + (k + 1) * step, text] for k, text in enumerate(shown)]
                i += len(shown)
            else:
                i += 1
    return words


def load_words(path, fixes):
    tokens = json.loads(path.read_text())["transcription"]
    words = [[t["offsets"]["from"] / 1000, t["offsets"]["to"] / 1000, t["text"].strip()]
             for t in tokens if t["text"].strip()]
    for i, w in enumerate(words):
        if w[2] in fixes:
            w[2] = fixes[w[2]]
        if w[2] == "he" and i + 1 < len(words) and words[i + 1][2] == "still":
            w[2] = "he's"
    return words


def find(words, phrase, fallback_time=None):
    target = [w.strip(".,?!'\"") for w in (phrase or "").lower().split() if w.strip(".,?!'\"")]
    clean = [w[2].lower().strip(".,?!'\"") for w in words]
    if target:
        for i in range(len(clean)):
            if clean[i:i + len(target)] == target:
                return words[i][0]
        # Partial single-word fallback if Whisper split punctuation/contractions
        for i, tok in enumerate(clean):
            if tok == target[0]:
                return words[i][0]
    if fallback_time is not None:
        return fallback_time
    raise SystemExit(f"phrase not found: {phrase}")


def caption_groups(words):
    groups, current = [], []
    for i, w in enumerate(words):
        current.append(i)
        ends_sentence = w[2][-1] in ".?!," and w[2] != "J."
        pause = i + 1 < len(words) and words[i + 1][0] - w[1] >= 0.15
        if w[2] != "J." and (len(current) >= 3 or ends_sentence or pause or i == len(words) - 1):
            groups.append(current)
            current = []
    return groups


ROOT_CSS = """
:root { --red: #e1121c; --ink: #ffffff; --ground: #000000; --muted: #9a9a9a; }
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body { width: 1080px; height: 1920px; overflow: hidden; background: #000000; }
#root { position: relative; width: 1080px; height: 1920px; overflow: hidden; font-family: Inter, sans-serif; background: #000000; }
#bg { position: absolute; inset: 0; background: #000000; }
#brand { position: absolute; left: 64px; top: 92px; display: flex; align-items: center; gap: 16px; z-index: 5; }
#brand-mark { width: 64px; height: 64px; background: var(--red); color: #fff; font-family: "Archivo Black"; font-size: 44px;
  display: flex; align-items: center; justify-content: center; border-radius: 10px; }
#brand-name { font-family: "Archivo Black"; font-size: 36px; color: #fff; letter-spacing: 0.06em; }
#brand-tag { font-family: Oswald; font-weight: 700; font-size: 26px; color: #fff; background: rgba(255,255,255,0.12);
  padding: 5px 14px; border-radius: 6px; letter-spacing: 0.12em; }
#credit { position: absolute; right: 64px; top: 108px; text-align: right; font-family: Inter; font-weight: 700;
  font-size: 26px; color: #b5b5b5; letter-spacing: 0.04em; z-index: 5; }
"""

SCENE_CSS = """
#root { position: absolute; inset: 0; background: #000000; }
.title-bar { position: absolute; left: 56px; right: 56px; top: 175px; height: 176px; display: flex; flex-direction: column;
  align-items: center; justify-content: flex-end; text-align: center; gap: 8px; z-index: 4; }
.title-main { font-family: "Archivo Black"; font-size: 46px; line-height: 1.12; color: #ffffff; text-transform: uppercase; }
.square-stage { position: absolute; left: 0; top: 371px; width: 1080px; height: 1080px; background: #000000; overflow: hidden; z-index: 2; }
.square-stage img, .square-stage video { width: 100%; height: 100%; object-fit: cover; object-position: center 20%; display: block; opacity: 1; }
.wrap { z-index: 2; position: absolute; left: 84px; right: 84px; top: 300px; height: 950px; display: flex; flex-direction: column;
  align-items: center; justify-content: center; text-align: center; gap: 20px; }
.photo { position: relative; width: 760px; height: 560px; border-radius: 26px; overflow: hidden;
  border: 4px solid rgba(255,255,255,0.22); box-shadow: 0 24px 60px rgba(0,0,0,0.65); flex-shrink: 0; }
.photo img, .photo video { width: 100%; height: 100%; object-fit: cover; object-position: center 20%; display: block; }
.photo .grad { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0) 60%, rgba(0,0,0,0.55) 100%); pointer-events: none; }
.kicker { font-family: Oswald; font-weight: 700; font-size: 28px; letter-spacing: 0.14em; color: var(--red, #e1121c); text-transform: uppercase; }
.big { font-family: "Archivo Black"; font-size: 92px; line-height: 1.02; color: #fff; text-transform: uppercase; }
.huge { font-family: "Archivo Black"; font-size: 180px; line-height: 0.95; color: #fff; }
.mid { font-family: "Archivo Black"; font-size: 56px; line-height: 1.08; color: #fff; text-transform: uppercase; }
.small { font-family: Inter; font-weight: 700; font-size: 28px; line-height: 1.25; color: #d6d6d6; }
.red { color: #e1121c; }
.box .kicker { color: #ff5a60; }
.row { display: flex; align-items: center; justify-content: center; gap: 28px; }
.box { background: rgba(255,255,255,0.07); border: 3px solid rgba(255,255,255,0.18); border-radius: 18px; padding: 26px 30px; width: 100%; }
.box.hot { border-color: #e1121c; background: rgba(225,18,28,0.16); }
.old { position: relative; color: #8a8a8a; }
.old .line { position: absolute; left: -8px; right: -8px; top: 52%; height: 10px; background: #e1121c; border-radius: 5px; transform-origin: 0 50%; }
.arrow { font-family: "Archivo Black"; font-size: 90px; color: #e1121c; }
.stamp { font-family: "Archivo Black"; font-size: 88px; color: #e1121c; border: 10px solid #e1121c; padding: 6px 30px; border-radius: 14px; }
.tag { font-family: Oswald; font-weight: 700; font-size: 32px; color: #000; background: #fff; padding: 4px 14px; border-radius: 6px; letter-spacing: 0.1em; }
"""

SCENE_JS = """
const tl = gsap.timeline({ paused: true });
const root = document.querySelector('[data-composition-id="__ID__"]');
root.querySelectorAll(".in").forEach((el, i) => {
  const at = parseFloat(el.dataset.at || (0.05 + i * 0.12));
  tl.fromTo(el, { opacity: 0, y: 46, scale: 0.96 }, { opacity: 1, y: 0, scale: 1, duration: 0.32, ease: "power3.out" }, at);
});
root.querySelectorAll(".slam").forEach((el) => {
  const at = parseFloat(el.dataset.at || 0.3);
  tl.fromTo(el, { opacity: 0, scale: 1.8, rotation: -8 }, { opacity: 1, scale: 1, rotation: -6, duration: 0.22, ease: "back.out(2)" }, at);
});
root.querySelectorAll(".line").forEach((el) => {
  const at = parseFloat(el.dataset.at || 0.6);
  tl.fromTo(el, { scaleX: 0 }, { scaleX: 1, duration: 0.3, ease: "power2.inOut" }, at);
});
root.querySelectorAll(".count").forEach((el) => {
  const at = parseFloat(el.dataset.at || 0.1);
  const to = parseFloat(el.dataset.to);
  const obj = { v: 0 };
  tl.fromTo(obj, { v: 0 }, { v: to, duration: 0.8, ease: "power2.out",
    onUpdate: () => { el.textContent = (el.dataset.prefix || "") + Math.round(obj.v).toLocaleString("en-US"); } }, at);
});
root.querySelectorAll(".kb").forEach((el) => {
  tl.fromTo(el, { scale: 1.0 }, { scale: 1.12, duration: __DUR__, ease: "none" }, 0);
});
const wrapEl = root.querySelector(".wrap");
if (wrapEl) {
  tl.fromTo(wrapEl, { scale: 1 }, { scale: 1.04, duration: __DUR__, ease: "none" }, 0);
}
window.__timelines["__ID__"] = tl;
"""

CAPTIONS_CSS = """
#root { position: absolute; inset: 0; }
.cg { position: absolute; left: 0; width: 100%; top: 1510px; display: flex; flex-wrap: wrap; justify-content: center;
  gap: 10px; padding: 0 70px; opacity: 0; visibility: hidden; }
.cw { position: relative; display: inline-block; font-family: "Archivo Black"; font-size: 62px; line-height: 1.05; color: #fff;
  text-transform: uppercase; padding: 8px 14px 12px; text-shadow: 0 6px 18px rgba(0,0,0,0.6); isolation: isolate; }
.cw .bg { position: absolute; inset: 0; background: #e1121c; border-radius: 10px; opacity: 0; transform: scaleX(0);
  transform-origin: 0 50%; z-index: 0; }
.cw .tx { position: relative; z-index: 1; }
"""


def scene_file(sid, body, duration, bg_img=None, square=False):
    extra = (
        "\n.wrap { top: 125px; height: 700px; gap: 12px; }"
        "\n.photo { width: 580px; height: 390px; border-radius: 20px; }"
        "\n.kicker { font-size: 26px; } .mid { font-size: 40px; } .small { font-size: 26px; } .big { font-size: 56px; }"
        if square else ""
    )
    inner = body if ("title-bar" in body or "square-stage" in body) else f'    <div class="wrap">\n{body}\n    </div>'
    return f"""<template>
  <style>{SCENE_CSS}{extra}</style>
  <div id="root" data-composition-id="{sid}" data-width="{W}" data-height="{H}">
{inner}
  </div>
  <script>{SCENE_JS.replace("__ID__", sid).replace("__DUR__", f"{duration:.2f}")}</script>
</template>
"""


def captions_file(words, groups, total, square=False):
    html, js = [], []
    for gi, group in enumerate(groups):
        spans = []
        for wi in group:
            text = words[wi][2].strip(",").upper()
            spans.append(f'<span class="cw" id="cw{wi}"><span class="bg" id="cb{wi}"></span><span class="tx">{text}</span></span>')
        html.append(f'    <div class="cg" id="cg{gi}">{"".join(spans)}</div>')
        start = max(words[group[0]][0] - 0.05, 0.1)
        next_start = words[groups[gi + 1][0]][0] - 0.05 if gi + 1 < len(groups) else total
        end = max(min(words[group[-1]][1] + 0.4, next_start), start + 0.3)
        js.append(f'tl.set("#cg{gi}", {{ visibility: "visible" }}, {start:.3f});')
        js.append(f'tl.fromTo("#cg{gi}", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.12, ease: "power2.out" }}, {start:.3f});')
        for wi in group:
            ws, we = words[wi][0], words[wi][1]
            js.append(f'tl.to("#cb{wi}", {{ opacity: 1, scaleX: 1, duration: 0.12, ease: "power2.out" }}, {ws:.3f});')
            js.append(f'tl.to("#cb{wi}", {{ opacity: 0, duration: 0.08, ease: "power2.in" }}, {max(we, ws + 0.15):.3f});')
        js.append(f'tl.to("#cg{gi}", {{ opacity: 0, duration: 0.1, ease: "power2.in" }}, {end - 0.1:.3f});')
        js.append(f'tl.set("#cg{gi}", {{ opacity: 0, visibility: "hidden" }}, {end:.3f});')
    extra = "\n.cg { top: 860px; padding: 0 70px; } .cw { font-size: 52px; padding: 6px 10px 8px; }" if square else ""
    return f"""<template>
  <style>{CAPTIONS_CSS}{extra}</style>
  <div id="root" data-composition-id="captions" data-width="{W}" data-height="{H}">
{chr(10).join(html)}
  </div>
  <script>
const tl = gsap.timeline({{ paused: true }});
{chr(10).join(js)}
window.__timelines["captions"] = tl;
  </script>
</template>
"""


def build(project, aspect="9:16"):
    global W, H
    square = aspect == "1:1"
    if square:
        W, H = 1080, 1080
    source = project / "source"
    spec = json.loads((source / "spec.json").read_text())
    words = load_words(source / "voice-words.json", {**DEFAULT_FIX, **spec.get("fix", {})})
    audio = source / "voice.wav"
    voice_len = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                               "-of", "csv=p=0", str(audio)]))
    lead = 0.4
    words = [[s + lead, e + lead, t] for s, e, t in words]
    total = round(voice_len + lead + 1.6, 2)

    n_scenes = max(1, len(spec["scenes"]))
    starts = [0.0]
    for si, sc in enumerate(spec["scenes"][1:], start=1):
        fb = round((total - 1.2) * si / n_scenes, 2)
        t = find(words, sc.get("at", ""), fallback_time=fb) - 0.12
        starts.append(max(starts[-1] + 0.8, min(total - 1.5, t)))
    words = replace_phrases(words, spec.get("replace", []))
    (project / "compositions").mkdir(parents=True, exist_ok=True)
    (project / "assets").mkdir(exist_ok=True)
    shutil.copy(audio, project / "assets" / "vo.wav")

    hosts = []
    for i, scene in enumerate(spec["scenes"]):
        sid = f"s{i + 1}"
        start = starts[i]
        end = starts[i + 1] if i + 1 < len(starts) else total
        duration = round(end - start, 3)
        (project / "compositions" / f"{sid}.html").write_text(scene_file(sid, scene["body"], duration, bg_img=scene.get("bg_img"), square=square))
        hosts.append(f'      <div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" '
                     f'data-start="{start:.3f}" data-duration="{duration:.3f}" data-track-index="1" data-track-kind="graphics" '
                     f'data-width="{W}" data-height="{H}"></div>')

    (project / "compositions" / "captions.html").write_text(captions_file(words, caption_groups(words), total, square=square))
    root_extra = f"\nhtml, body, #root {{ width: {W}px; height: {H}px; }}\n#brand {{ left: 56px; top: 44px; transform: scale(0.82); transform-origin: 0 0; }}" if square else ""
    index = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>{ROOT_CSS}{root_extra}</style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="{W}" data-height="{H}">
      <div id="bg"></div>
      <div id="brand"><div id="brand-mark">H</div><div id="brand-name">HIFFI</div><div id="brand-tag">{spec["tag"]}</div></div>
{chr(10).join(hosts)}
      <div id="captions" data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0"
        data-duration="{total}" data-track-index="2" data-track-kind="captions" data-width="{W}" data-height="{H}"></div>
      <audio id="vo" src="assets/vo.wav" data-start="{lead}" data-track-index="3"></audio>
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      tl.fromTo("#brand", {{ opacity: 0, x: -30 }}, {{ opacity: 1, x: 0, duration: 0.3, ease: "power3.out" }}, 0.05);
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""
    (project / "index.html").write_text(index)
    print(project.name, "total", total, "scene starts", [round(s, 2) for s in starts])


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("post", type=Path)
    ap.add_argument("--aspect", choices=["9:16", "1:1"], default="9:16")
    ns = ap.parse_args()
    build(ns.post.expanduser().resolve(), aspect=ns.aspect)
