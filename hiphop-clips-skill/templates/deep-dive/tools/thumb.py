"""1280x720 YouTube thumbnail in the deep-dive style.

usage: thumb.py <post-dir> [out.jpg]
Reads <post-dir>/source/thumb.json: {"photo": "<file in assets/img>", "kicker": "...", "lines": ["...", "..."],
"tape": "...", "stamp": "..."}; writes out.jpg (default <post-dir>/source/thumb.jpg).
"""
import json
import random
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
if len(sys.argv) < 2:
    raise SystemExit(__doc__)
POST = Path(sys.argv[1]).expanduser().resolve()
CFG = json.loads((POST / "source/thumb.json").read_text())
OUT = sys.argv[2] if len(sys.argv) > 2 else str(POST / "source/thumb.jpg")
P = str(POST / "assets/img") + "/"
W, H = 1280, 720
im = Image.open(P + "paper-grey.jpg").resize((W, H))
red = Image.open(P + "paper-red.jpg").resize((W, H))
mask = Image.new("L", (W, H), 0)
d = ImageDraw.Draw(mask)
rnd = random.Random(4)
x0 = 760
pts = [(x0 + rnd.uniform(0, 18), y) for y in range(-10, H + 20, 12)]
d.polygon([(W, 0), (W, H)] + list(reversed(pts)), fill=255)
im.paste(red, (0, 0), mask)
p = Image.open(P + CFG["photo"])
p = p.resize((int(p.width * 700 / p.height), 700))
im.paste(p, (W - p.width + 40, H - p.height + 30), p)
AB = "/System/Library/Fonts/Supplemental/Arial Black.ttf"
dr = ImageDraw.Draw(im)
k = ImageFont.truetype(AB, 30)
dr.text((60, 70), CFG["kicker"], font=k, fill=(215, 25, 32))
big = ImageFont.truetype(AB, 118)
for i, line in enumerate(CFG["lines"]):
    y = 140 + i * 150
    dr.text((66, y + 8), line, font=big, fill=(215, 25, 32))
    dr.text((60, y), line, font=big, fill=(21, 20, 20))
tape = ImageFont.truetype(AB, 34)
t = Image.new("RGBA", (560, 70), (21, 20, 20, 255))
ImageDraw.Draw(t).text((22, 10), CFG["tape"], font=tape, fill=(239, 236, 230))
t = t.rotate(3, expand=True, resample=Image.BICUBIC)
im.paste(t, (60, 470), t)
st = Image.new("RGBA", (420, 120), (0, 0, 0, 0))
sd = ImageDraw.Draw(st)
sd.rectangle([4, 4, 414, 114], outline=(215, 25, 32), width=9)
sd.text((32, 18), CFG["stamp"], font=ImageFont.truetype(AB, 66), fill=(215, 25, 32))
st = st.rotate(-8, expand=True, resample=Image.BICUBIC)
st = st.resize((st.width * 3 // 4, st.height * 3 // 4))
im.paste(st, (90, 570), st)
logo = Image.open(P + "hiffi-logo.png")
logo = logo.resize((int(logo.width * 70 / logo.height), 70))
im.paste(logo, (W - logo.width - 30, 24), logo)
im.convert("RGB").save(OUT, quality=92)
