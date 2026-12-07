"""Paper textures and grain for a deep dive.

usage: textures.py <post-dir>   (writes <post-dir>/assets/img/paper-*.jpg and grain.png)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
rng = np.random.default_rng(3)
if len(sys.argv) < 2:
    raise SystemExit(__doc__)
OUT = str(Path(sys.argv[1]).expanduser().resolve() / "assets/img") + "/"
Path(OUT).mkdir(parents=True, exist_ok=True)
W, H = 1920, 1080

def noise(h, w, scale):
    small = rng.random((h // scale + 2, w // scale + 2)).astype(np.float32)
    return np.asarray(Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), dtype=np.float32) / 255

def streaks(h, w, strength):
    bw, bh = int(w * 1.7), int(h * 1.7)
    base = rng.random((bh // 9, bw // 120)).astype(np.float32)
    img = Image.fromarray((base * 255).astype(np.uint8)).resize((bw, bh), Image.BICUBIC).rotate(-16, resample=Image.BICUBIC)
    img = img.filter(ImageFilter.GaussianBlur(14))
    l, t = (bw - w) // 2, (bh - h) // 2
    a = np.asarray(img.crop((l, t, l + w, t + h)), dtype=np.float32) / 255
    return (a - a.mean()) * strength

def grain(h, w, amt):
    return (rng.random((h, w)).astype(np.float32) - 0.5) * amt

def specks(arr, n, color, size=2):
    im = Image.fromarray(arr)
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    for _ in range(n):
        x, y = rng.integers(0, W), rng.integers(0, H)
        if rng.random() < 0.2:
            l = rng.integers(8, 24); d.line([x, y, x + l, y + rng.integers(-2, 3)], fill=color, width=1)
        else:
            r = rng.random() * size; d.ellipse([x - r, y - r, x + r, y + r], fill=color)
    return np.asarray(im)

def save(name, lum, tint, speck_color=None):
    lum = np.clip(lum, 0, 1)
    rgb = np.stack([lum * t for t in tint], -1)
    arr = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
    if speck_color:
        arr = specks(arr, 260, speck_color)
    Image.fromarray(arr).save(OUT + name, quality=92)

paper = 0.82 + streaks(H, W, 0.32) + (noise(H, W, 220) - 0.5) * 0.06 + grain(H, W, 0.06)
save("paper-grey.jpg", paper, (1.0, 0.985, 0.955), (40, 38, 36))
light = 0.9 + streaks(H, W, 0.18) + (noise(H, W, 60) - 0.5) * 0.05 + grain(H, W, 0.05)
graph = light.copy()
for x in range(0, W, 96): graph[:, x:x + 2] -= 0.09
for y in range(0, H, 96): graph[y:y + 2, :] -= 0.09
save("paper-graph.jpg", graph, (1.0, 0.99, 0.965), (40, 38, 36))
black = 0.1 + streaks(H, W, 0.12) + (noise(H, W, 50) - 0.5) * 0.06 + grain(H, W, 0.05)
save("paper-black.jpg", black, (1, 1, 1), (120, 118, 112))
red = 0.86 + streaks(H, W, 0.3) + (noise(H, W, 200) - 0.5) * 0.08 + grain(H, W, 0.06)
save("paper-red.jpg", red, (0.93, 0.13, 0.15))
print("ok")
