"""Turn a background-removed cut-out into a black-and-white halftone sticker with a white outline.

usage: halftone.py <cutout.png> <out.png>
Cut out first with `npx hyperframes remove-background`; keep originals in <post-dir>/source/photos/ and write the
sticker to <post-dir>/assets/img/.
"""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

def halftone(src, out, height=1100, cell=9, outline=16):
    im = Image.open(src).convert("RGBA")
    im = im.resize((int(im.width * height / im.height), height), Image.LANCZOS)
    alpha = im.split()[3].point(lambda a: 255 if a > 110 else 0).filter(ImageFilter.MedianFilter(5))
    import cv2
    base = np.asarray(im.convert("L"))
    eq = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(6, 6)).apply(base)
    m = np.asarray(alpha) > 0
    lo, hi = np.percentile(eq[m], 3), np.percentile(eq[m], 97)
    eq = np.clip((eq.astype(np.float32) - lo) / (hi - lo), 0, 1) ** 0.95 * 255
    gray = Image.fromarray(eq.astype(np.uint8))
    g = np.asarray(gray, dtype=np.float32) / 255
    w, h = im.size
    dots = Image.new("L", (w, h), 245)
    d = ImageDraw.Draw(dots)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            ox = x + (cell // 2 if (y // cell) % 2 else 0)
            v = g[min(y + cell // 2, h - 1), min(ox, w - 1)]
            r = (1 - v) * cell * 0.62 + 0.4
            if r > 0.6:
                d.ellipse([ox - r, y + cell / 2 - r, ox + r, y + cell / 2 + r], fill=18)
    pad = outline * 2 + 10
    canvas = Image.new("RGBA", (w + 2 * pad, h + pad), (0, 0, 0, 0))
    a = Image.new("L", canvas.size, 0); a.paste(alpha, (pad, pad))
    sticker = a.filter(ImageFilter.MaxFilter(outline * 2 + 1)).filter(ImageFilter.GaussianBlur(1.2)).point(lambda v: 255 if v > 100 else 0)
    shadow = sticker.filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * 0.35))
    canvas.paste(Image.new("RGBA", canvas.size, (0, 0, 0, 255)), (6, 10), shadow)
    canvas.paste(Image.new("RGBA", canvas.size, (246, 244, 238, 255)), (0, 0), sticker)
    body = Image.merge("RGBA", (dots, dots, dots, alpha))
    canvas.paste(body, (pad, pad), alpha)
    bbox = canvas.getbbox()
    canvas.crop(bbox).save(out)

if __name__ == "__main__":
    halftone(sys.argv[1], sys.argv[2])
