"""Build a deep dive's HyperFrames project from its post folder.

usage: build_deep.py <post-dir>
Reads <post-dir>/source/: scenes.py (the edit), voice.wav, voice-words.json, bed.wav, names.json
({"split": {...}, "replace": {...}} whisper name fixes) and sfx-cues.json (from sfx.py, optional).
Writes index.html, compositions/ and assets/{vo,bed}.wav into <post-dir>, the HyperFrames project root.
"""
import importlib.util
import json
import shutil
import random
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import icons as I

if len(sys.argv) < 2:
    raise SystemExit(__doc__)
PROJECT = Path(sys.argv[1]).expanduser().resolve()
SOURCE = PROJECT / "source"
_spec = importlib.util.spec_from_file_location("scenes", SOURCE / "scenes.py")
scenes = importlib.util.module_from_spec(_spec)
sys.modules["scenes"] = scenes
_spec.loader.exec_module(scenes)
SCENES, END_CARD_SECONDS = scenes.SCENES, scenes.END_CARD_SECONDS
_names = json.loads((SOURCE / "names.json").read_text()) if (SOURCE / "names.json").exists() else {}
SPLIT, REPL = _names.get("split", {}), _names.get("replace", {})
VO_START = 0.6
FPS = 30

CSS = """
#root { position: absolute; inset: 0; overflow: hidden; }
.bg { position: absolute; inset: 0; width: 1920px; height: 1080px; object-fit: cover; }
.cam { position: absolute; inset: 0; transform-origin: 50% 50%; }
.abs { position: absolute; }
.kicker { font-family: Oswald; font-weight: 700; font-size: 30px; letter-spacing: 0.16em; color: #d71920; text-transform: uppercase; white-space: nowrap; }
.kicker.tapek { background: #151414; color: #efece6; padding: 4px 14px; }
.head { font-family: "Archivo Black"; color: #151414; text-transform: uppercase; line-height: 0.98; text-shadow: 6px 6px 0 #d71920; white-space: nowrap; }
.head.light { color: #efece6; text-shadow: 6px 6px 0 #d71920; }
.line { font-family: Inter; font-weight: 700; font-size: 36px; color: #151414; line-height: 1.25; }
.line.light { color: #efece6; }
.line .r { color: #d71920; }
.tape { z-index: 10; font-family: Oswald; font-weight: 700; letter-spacing: 0.08em; color: #efece6; background: #151414; padding: 8px 22px 6px; text-transform: uppercase; white-space: nowrap; box-shadow: 4px 5px 0 rgba(0,0,0,0.18); }
.tape.redt { background: #d71920; }
.tape.lt { background: #efece6; color: #151414; }
.stamp { font-family: "Archivo Black"; color: #d71920; border: 8px solid #d71920; padding: 4px 26px 0; text-transform: uppercase; white-space: nowrap; opacity: 0.92; mix-blend-mode: multiply; letter-spacing: 0.02em; }
.stamp.onblack { mix-blend-mode: normal; background: rgba(21,20,20,0.55); }
.panel { position: absolute; top: -20px; bottom: -20px; }
.panel img { width: 100%; height: 100%; object-fit: cover; }
.cut { filter: drop-shadow(0 10px 14px rgba(0,0,0,0.25)); }
.card { background: #efece6; box-shadow: 6px 8px 0 rgba(0,0,0,0.22); }
.doc { padding: 34px 38px; }
.doc .title { font-family: "Archivo Black"; font-size: 34px; color: #151414; margin-bottom: 26px; letter-spacing: 0.02em; }
.doc .bar { height: 16px; background: #a9a6a1; margin-bottom: 18px; }
.doc .hl { background: #d71920; opacity: 0.85; }
.cal { width: 300px; text-align: center; }
.cal .top { background: #d71920; color: #efece6; font-family: Oswald; font-weight: 700; font-size: 34px; padding: 10px 0 8px; letter-spacing: 0.1em; }
.cal .num { font-family: "Archivo Black"; color: #151414; font-size: 120px; line-height: 1.15; padding: 8px 0 10px; }
.cal .sub { font-family: Oswald; font-weight: 700; font-size: 32px; color: #6f6c69; padding-bottom: 14px; letter-spacing: 0.1em; }
.pola { background: #f4f2ed; padding: 14px 14px 56px; box-shadow: 5px 7px 0 rgba(0,0,0,0.25); }
.pola .ph { background: #2a2827; overflow: hidden; display: flex; align-items: flex-end; justify-content: center; }
.pola .ph img { width: 100%; height: 100%; object-fit: cover; object-position: 50% 15%; }
.pola .cap { position: absolute; left: 0; right: 0; bottom: 8px; text-align: center; font-family: Oswald; font-weight: 700; font-size: 30px; white-space: nowrap; color: #151414; letter-spacing: 0.06em; }
.pin { position: absolute; top: -10px; left: 50%; width: 22px; height: 22px; margin-left: -11px; border-radius: 50%; background: #d71920; box-shadow: 2px 3px 0 rgba(0,0,0,0.3); }
.shield { font-family: "Archivo Black"; color: #efece6; background: #1f4aa8; border: 6px solid #efece6; outline: 4px solid #151414; padding: 10px 18px; font-size: 44px; border-radius: 10px 10px 40px 40px; }
.bill { position: absolute; }
"""

SCENE_JS = r"""
const tl = gsap.timeline({ paused: true });
const root = document.querySelector('[data-composition-id="%(id)s"]');
const D = %(dur).3f;
const at = (el, d) => parseFloat(el.dataset.at || d);
const E = { "in-up": [{ opacity: 0, y: 60 }, { opacity: 1, y: 0, duration: 0.45, ease: "back.out(1.6)" }],
  "in-down": [{ opacity: 0, y: -80 }, { opacity: 1, y: 0, duration: 0.45, ease: "back.out(1.6)" }],
  "in-left": [{ opacity: 0, x: -140 }, { opacity: 1, x: 0, duration: 0.5, ease: "back.out(1.4)" }],
  "in-right": [{ opacity: 0, x: 160 }, { opacity: 1, x: 0, duration: 0.5, ease: "back.out(1.4)" }],
  "pop": [{ opacity: 0, scale: 0.4 }, { opacity: 1, scale: 1, duration: 0.42, ease: "back.out(2.2)" }],
  "fade": [{ opacity: 0 }, { opacity: 1, duration: 0.5, ease: "power1.out" }],
  "drop": [{ opacity: 0, y: -500, rotation: -12 }, { opacity: 1, y: 0, rotation: 0, duration: 0.6, ease: "bounce.out" }] };
Object.entries(E).forEach(([k, [from, to]]) => {
  root.querySelectorAll("." + k).forEach((el) => {
    const f = Object.assign({}, from), t = Object.assign({}, to);
    if (el.dataset.rot) { f.rotation = (f.rotation || 0) + parseFloat(el.dataset.rot); t.rotation = parseFloat(el.dataset.rot); }
    tl.fromTo(el, f, t, at(el, 0.1));
  });
});
root.querySelectorAll(".slam").forEach((el) => {
  const r = parseFloat(el.dataset.rot || -8), a = at(el, 0.4);
  tl.fromTo(el, { opacity: 0, scale: 2.3, rotation: r - 6 }, { opacity: 1, scale: 1, rotation: r, duration: 0.2, ease: "power4.in" }, a);
  tl.fromTo(root.querySelector(".cam"), { x: 0, y: 0 }, { keyframes: [{ x: -10, y: 6, duration: 0.04 }, { x: 8, y: -5, duration: 0.04 }, { x: -4, y: 3, duration: 0.04 }, { x: 0, y: 0, duration: 0.05 }] }, a + 0.2);
});
root.querySelectorAll(".type").forEach((el) => {
  tl.fromTo(el, { clipPath: "inset(0 100%% 0 0)" }, { clipPath: "inset(0 0%% 0 0)", duration: parseFloat(el.dataset.len || 0.6), ease: "steps(" + (el.dataset.steps || 14) + ")" }, at(el, 0.15));
});
root.querySelectorAll(".wipe").forEach((el) => {
  tl.fromTo(el, { clipPath: "inset(0 100%% 0 0)" }, { clipPath: "inset(0 0%% 0 0)", duration: parseFloat(el.dataset.len || 0.5), ease: "power2.inOut" }, at(el, 0.2));
});
root.querySelectorAll(".draw").forEach((el) => {
  const L = parseFloat(el.dataset.len || 2000);
  tl.fromTo(el, { strokeDasharray: L, strokeDashoffset: L }, { strokeDashoffset: 0, duration: parseFloat(el.dataset.dur || 0.8), ease: "power2.inOut" }, at(el, 0.3));
});
root.querySelectorAll(".move").forEach((el) => {
  tl.to(el, { x: parseFloat(el.dataset.x || 0), y: parseFloat(el.dataset.y || 0), duration: parseFloat(el.dataset.dur || 1.2), ease: el.dataset.ease || "power1.inOut" }, at(el, 0.3));
});
root.querySelectorAll(".tilt").forEach((el) => {
  const seq = (el.dataset.seq || "0").split(",").map(Number);
  seq.forEach((v, i) => tl.to(el, { rotation: v, svgOrigin: el.dataset.svgo, duration: 0.6, ease: "back.out(1.5)" }, at(el, 0.4) + i * 0.9));
});
root.querySelectorAll(".spin").forEach((el) => {
  tl.fromTo(el, { rotation: 0, svgOrigin: el.dataset.svgo }, { rotation: parseFloat(el.dataset.deg || 720), svgOrigin: el.dataset.svgo, duration: Math.max(0.5, D - 0.2), ease: "power1.inOut" }, 0);
});
root.querySelectorAll(".flicker").forEach((el) => {
  tl.fromTo(el, { opacity: 0 }, { keyframes: [{ opacity: 1, duration: 0.05 }, { opacity: 0.2, duration: 0.05 }, { opacity: 1, duration: 0.06 }] }, at(el, 0.2));
});
tl.fromTo(root.querySelector(".push"), { scale: 1 }, { scale: %(push).3f, duration: D, ease: "none" }, 0);
window.__timelines["%(id)s"] = tl;
"""


def torn_clip(side, seed, depth=26, step=18):
    rnd = random.Random(seed)
    pts = []
    n = 1120 // step + 2
    for i in range(n):
        y = -20 + i * step
        d = rnd.uniform(0, depth)
        pts.append((d, y))
    if side == "left":
        poly = ["100% 0%", "100% 100%"] + [f"{d:.0f}px {y}px" for d, y in reversed(pts)]
    else:
        poly = ["0% 0%"] + [f"calc(100% - {d:.0f}px) {y}px" for d, y in pts] + ["0% 100%"]
    return "polygon(" + ", ".join(poly) + ")"


def bg(kind, seed=1):
    if kind == "split-red":
        return ('<img class="bg" src="assets/img/paper-grey.jpg" alt="">'
                f'<div class="panel" style="left:1040px;right:-20px;clip-path:{torn_clip("left", seed)}"><img src="assets/img/paper-red.jpg" alt=""></div>')
    if kind == "split-red-left":
        return ('<img class="bg" src="assets/img/paper-grey.jpg" alt="">'
                f'<div class="panel" style="left:-20px;width:900px;clip-path:{torn_clip("right", seed)}"><img src="assets/img/paper-red.jpg" alt=""></div>')
    if kind == "split-black":
        return ('<img class="bg" src="assets/img/paper-grey.jpg" alt="">'
                f'<div class="panel" style="left:1000px;right:-20px;clip-path:{torn_clip("left", seed)}"><img src="assets/img/paper-black.jpg" alt=""></div>')
    return f'<img class="bg" src="assets/img/paper-{kind}.jpg" alt="">'


def attrs(at=None, rot=None, extra=""):
    s = ""
    if at is not None:
        s += f' data-at="{at:.2f}"'
    if rot is not None:
        s += f' data-rot="{rot}"'
    return s + extra


def pos(x, y, w=None, h=None, z=None, origin=None):
    s = f"left:{x}px;top:{y}px;"
    if w: s += f"width:{w}px;"
    if h: s += f"height:{h}px;"
    if z: s += f"z-index:{z};"
    if origin: s += f"transform-origin:{origin};"
    return s


class Scene:
    def __init__(self, sid, start, dur, words, bg="grey"):
        self.sid, self.start, self.dur, self.words, self.bg = sid, start, dur, words, bg
        self.dark = bg == "black"
        self.parts = []

    def t(self, a, default=0.15):
        if a is None:
            return default
        if isinstance(a, (int, float)):
            return float(a)
        w = find_phrase(self.words, a, self.start - VO_START - 0.3)
        if w is None:
            raise SystemExit(f"{self.sid}: anchor not found: {a}")
        return max(0.05, w + VO_START - self.start - 0.05)

    def add(self, html):
        self.parts.append(html)
        return self

    def kicker(self, text, x, y, at=None, anim="in-left", tape=False, size=30):
        return self.add(f'<div class="abs kicker {"tapek " if tape else ""}{anim}" style="{pos(x, y)}font-size:{size}px"{attrs(self.t(at, 0.1))}>{text}</div>')

    def head(self, text, x, y, size=120, at=None, anim="type", light=False, center=False, steps=None):
        light = light or self.dark
        style = pos(x, y) + f"font-size:{size}px;"
        if center:
            style += "transform:translateX(-50%);" if anim in ("type", "wipe", "fade") else ""
        steps = steps or max(6, len(re.sub(r"<[^>]+>", "", text)))
        typing = f' data-steps="{steps}" data-len="{min(0.9, 0.04 * steps + 0.2):.2f}"'
        return self.add(f'<div class="abs head {"light " if light else ""}{anim}" style="{style}"{attrs(self.t(at, 0.25), extra=typing)}>{text}</div>')

    def line(self, text, x, y, at=None, anim="fade", light=False, size=36, w=None):
        light = light or self.dark
        return self.add(f'<div class="abs line {"light " if light else ""}{anim}" style="{pos(x, y, w)}font-size:{size}px"{attrs(self.t(at, 0.2))}>{text}</div>')

    def tape(self, text, x, y, rot=-2, at=None, size=34, red=False, anim="in-left"):
        return self.add(f'<div class="abs tape {"redt " if red else ("lt " if self.dark else "")}{anim}" style="{pos(x, y)}font-size:{size}px"{attrs(self.t(at, 0.3), rot)}>{text}</div>')

    def stamp(self, text, x, y, rot=-8, at=None, size=84, onblack=False):
        onblack = onblack or self.dark
        return self.add(f'<div class="abs stamp slam{" onblack" if onblack else ""}" style="{pos(x, y, z=20)}font-size:{size}px"{attrs(self.t(at, 0.5), rot)}>{text}</div>')

    def img(self, src, x, y, h, at=None, anim="in-right", z=None, cls="cut"):
        return self.add(f'<img class="abs {cls} {anim}" src="assets/img/{src}" style="{pos(x, y, z=z)}height:{h}px" alt=""{attrs(self.t(at, 0.05))}>')

    def svg(self, svg, x, y, at=None, anim="pop", z=None, rot=None, cls=""):
        return self.add(f'<div class="abs {anim} {cls}" style="{pos(x, y, z=z)}"{attrs(self.t(at, 0.15), rot)}>{svg}</div>')

    def fig(self, x, y, w=90, color=I.GREY, tie=False, at=None, anim="in-up", robe=False):
        return self.svg(I.figure(color, tie, w, robe), x, y, at, anim)

    def crowd(self, x, y, n, w=70, gap=10, colors=None, at=None, stagger=0.05, tie=False):
        t0 = self.t(at, 0.1)
        for i in range(n):
            c = (colors or [I.GREY])[i % len(colors or [I.GREY])]
            self.add(f'<div class="abs in-up" style="{pos(x + i * (w + gap), y)}" data-at="{t0 + i*stagger:.2f}">{I.figure(c, tie, w)}</div>')
        return self

    def cal(self, top, num, sub, x, y, at=None, rot=-3, anim="drop", num_size=120):
        return self.add(f'<div class="abs card cal {anim}" style="{pos(x, y)}"{attrs(self.t(at, 0.1), rot)}><div class="top">{top}</div><div class="num" style="font-size:{num_size}px">{num}</div>'
                        + (f'<div class="sub">{sub}</div>' if sub else "") + "</div>")

    def doc(self, title, x, y, w=430, bars=7, at=None, rot=3, anim="in-up", hl=()):
        rows = "".join(f'<div class="bar{" hl" if i in hl else ""}" style="width:{[100,92,86,96,70,88,60,94,80][i%9]}%"></div>' for i in range(bars))
        return self.add(f'<div class="abs card doc {anim}" style="{pos(x, y, w)}"{attrs(self.t(at, 0.1), rot)}><div class="title">{title}</div>{rows}</div>')

    def pola(self, inner, cap, x, y, w=230, h=250, at=None, rot=-4, anim="pop", pid=None):
        idattr = f' id="{pid}"' if pid else ""
        return self.add(f'<div class="abs pola {anim}"{idattr} style="{pos(x, y, w)}"{attrs(self.t(at, 0.2), rot)}><div class="pin"></div><div class="ph" style="height:{h}px">{inner}</div><div class="cap">{cap}</div></div>')

    def string(self, pts, at=None, dur=0.7, color=I.RED, width=4):
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        L = sum(((pts[i+1][0]-pts[i][0])**2 + (pts[i+1][1]-pts[i][1])**2) ** 0.5 for i in range(len(pts)-1))
        return self.add(f'<svg class="abs" style="left:0;top:0;z-index:6" width="1920" height="1080" viewBox="0 0 1920 1080"><path class="draw" d="{d}" stroke="{color}" stroke-width="{width}" fill="none" data-len="{L:.0f}" data-dur="{dur}" data-at="{self.t(at, 0.4):.2f}"/></svg>')

    def bills(self, x, y, n=7, at=None, spread=420, w=170):
        rnd = random.Random(sum(map(ord, self.sid)))
        t0 = self.t(at, 0.1)
        for i in range(n):
            bx, by, r = x + rnd.uniform(-spread/2, spread/2), y + rnd.uniform(-spread/4, spread/4), rnd.uniform(-30, 30)
            self.add(f'<div class="abs drop" data-layout-ignore style="{pos(int(bx), int(by))}" data-at="{t0 + i*0.07:.2f}" data-rot="{r:.0f}">{I.cash(w)}</div>')
        return self

    def html(self, bg_kind, push, seed):
        body = "\n".join(self.parts)
        return f"""<template>
  <style>{CSS}</style>
  <div id="root" data-composition-id="{self.sid}" data-width="1920" data-height="1080">
    <div class="cam"><div class="push abs" style="inset:0;width:1920px;height:1080px">
    {bg(bg_kind, seed)}
    {body}
    </div></div>
  </div>
  <script>{SCENE_JS % {"id": self.sid, "dur": self.dur, "push": push}}</script>
</template>
"""


def norm(w):
    return re.sub(r"[^a-z0-9$]", "", w.lower())


def load_words():
    data = json.loads((SOURCE / "voice-words.json").read_text())["transcription"]
    out = []
    for tok in data:
        txt = tok["text"].strip()
        if not txt or txt.startswith("["):
            continue
        n = norm(txt)
        t = tok["offsets"]["from"] / 1000
        for part in SPLIT.get(n, [n]):
            if part:
                out.append((t, REPL.get(part, part)))
    return out




def find_phrase(words, phrase, after=0.0):
    target = [norm(w) for w in phrase.split() if norm(w)]
    for i, (t, w) in enumerate(words):
        if t < after:
            continue
        ok, j = True, i
        for want in target:
            if j >= len(words):
                ok = False; break
            have = words[j][1]
            if have == want or (len(want) > 3 and (have.startswith(want[:4]) or want.startswith(have[:4]) and len(have) > 3)):
                j += 1
            else:
                ok = False; break
        if ok:
            return t
    return None


def sync_audio():
    (PROJECT / "assets").mkdir(exist_ok=True)
    (PROJECT / "compositions").mkdir(exist_ok=True)
    for src, dst in ((SOURCE / "voice.wav", "vo.wav"), (SOURCE / "bed.wav", "bed.wav")):
        target = PROJECT / "assets" / dst
        if src.exists() and (not target.exists() or src.read_bytes() != target.read_bytes()):
            shutil.copy(src, target)


def main():
    sync_audio()
    words = load_words()
    vo_len = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(PROJECT / "assets/vo.wav")]))
    starts, cursor = [], 0.0
    for spec in SCENES:
        if spec["anchor"] == 0:
            starts.append(0.0); continue
        t = find_phrase(words, spec["anchor"], cursor)
        if t is None:
            raise SystemExit(f"scene anchor not found: {spec['anchor']} after {cursor:.2f}")
        starts.append(round(t + VO_START - 0.12, 2))
        cursor = t + 0.2
    total = round(vo_len + VO_START + 0.6, 2)
    end_start = total
    total = round(total + END_CARD_SECONDS, 2)
    hosts = []
    for i, spec in enumerate(SCENES):
        sid = f"s{i+1:02d}"
        start = starts[i]
        end = starts[i + 1] if i + 1 < len(SCENES) else end_start
        sc = Scene(sid, start, end - start, words, spec.get("bg", "grey"))
        spec["build"](sc)
        (PROJECT / "compositions" / f"{sid}.html").write_text(sc.html(spec.get("bg", "grey"), spec.get("push", 1.05), i * 7 + 3))
        hosts.append((sid, start, end - start))
    endc = Scene("end", end_start, END_CARD_SECONDS, words, "black")
    scenes.end_card(endc)
    (PROJECT / "compositions" / "end.html").write_text(endc.html("black", 1.03, 99))
    hosts.append(("end", end_start, END_CARD_SECONDS))
    write_root(hosts, total, starts)
    print(f"{len(hosts)} scenes, total {total:.2f}s, avg {total/len(hosts):.2f}s")


def write_root(hosts, total, starts):
    host_html = "\n".join(
        f'      <div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" data-start="{s:.2f}" data-duration="{d:.2f}" data-track-index="1" data-track-kind="graphics" data-width="1920" data-height="1080"></div>'
        for sid, s, d in hosts)
    sfx = json.loads((SOURCE / "sfx-cues.json").read_text()) if (SOURCE / "sfx-cues.json").exists() else []
    lens = {"whoosh-short.mp3": 0.57, "impact-bass-1.mp3": 0.9, "click.mp3": 0.37, "pop.mp3": 0.72}
    track_end, rows = {}, []
    for i, c in enumerate(sfx):
        d = c.get("dur") or lens[c["file"]]
        tr = next(k for k in range(5, 40) if track_end.get(k, -1) <= c["t"])
        track_end[tr] = c["t"] + d + 0.01
        rows.append(f'      <audio id="sfx{i:02d}" src="assets/sfx/{c["file"]}" data-start="{c["t"]:.2f}" data-duration="{d}" data-volume="{c["vol"]}" data-track-index="{tr}"></audio>')
    sfx_html = "\n".join(rows)
    (PROJECT / "index.html").write_text(f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: #151414; }}
#root {{ position: relative; width: 1920px; height: 1080px; overflow: hidden; }}
#dust {{ position: absolute; inset: 0; z-index: 50; pointer-events: none; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total:.2f}" data-width="1920" data-height="1080">
{host_html}
      <div id="dust" data-composition-id="dust" data-composition-src="compositions/dust.html" data-start="0" data-duration="{total:.2f}" data-track-index="2" data-track-kind="graphics" data-width="1920" data-height="1080"></div>
      <audio id="vo" src="assets/vo.wav" data-start="{VO_START}" data-track-index="3"></audio>
      <audio id="bed" src="assets/bed.wav" data-start="0" data-duration="{total:.2f}" data-volume="0.035" data-track-index="4"></audio>
{sfx_html}
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
""")
    specks = random.Random(42)
    dots = []
    for i in range(46):
        x, y, r = specks.uniform(0, 1920), specks.uniform(0, 1080), specks.uniform(1.2, 3.2)
        dx, dy = specks.uniform(-120, 120), specks.uniform(-60, 60)
        shape = f"width:{r*2:.1f}px;height:{r*2:.1f}px;border-radius:50%;" if i % 4 else f"width:{r*6:.0f}px;height:1.5px;"
        dots.append((f'<div class="sp" id="sp{i}" style="left:{x:.0f}px;top:{y:.0f}px;{shape}"></div>', dx, dy))
    tw = "\n".join(f'tl.fromTo("#sp{i}", {{ x: 0, y: 0 }}, {{ x: {dx:.0f}, y: {dy:.0f}, duration: {total:.2f}, ease: "none" }}, 0);' for i, (_, dx, dy) in enumerate(dots))
    steps = int(total * 6)
    flick = f'tl.fromTo("#grain", {{ backgroundPosition: "0px 0px" }}, {{ backgroundPosition: "{steps*157}px {steps*311}px", duration: {total:.2f}, ease: "steps({steps})" }}, 0);'
    (PROJECT / "compositions" / "dust.html").write_text(f"""<template>
  <style>
#root {{ position: absolute; inset: 0; pointer-events: none; }}
.sp {{ position: absolute; background: rgba(30,28,26,0.55); }}
#grain {{ position: absolute; inset: 0; background-image: url(assets/img/grain.png); background-size: 512px 512px; opacity: 0.08; mix-blend-mode: multiply; }}
#vig {{ position: absolute; inset: 0; background: radial-gradient(ellipse at center, rgba(0,0,0,0) 60%, rgba(0,0,0,0.28) 100%); }}
  </style>
  <div id="root" data-composition-id="dust" data-width="1920" data-height="1080">
    <div id="grain"></div><div id="vig"></div>
    {"".join(d for d, _, _ in dots)}
  </div>
  <script>
const tl = gsap.timeline({{ paused: true }});
{tw}
{flick}
window.__timelines["dust"] = tl;
  </script>
</template>
""")


if __name__ == "__main__":
    main()
