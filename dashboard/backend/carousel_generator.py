"""Generate 5-slide 1080x1080 branded Hiffi Carousel posts (X, Facebook, Instagram) with photos on visual slides."""
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

import hiffi_bridge as bridge
import news_media
import script_agent

W, H = 1080, 1080
FONT_BOLD = str(bridge.SKILL_DIR / "assets/fonts/OpenSans-Bold.ttf")
FONT_EXTRA = str(bridge.SKILL_DIR / "assets/fonts/OpenSans-ExtraBold.ttf")


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in (text or "").split():
        cand = f"{cur} {word}".strip()
        if cur and font.getlength(cand) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def _fit_crop(im: Image.Image, target_w: int, target_h: int) -> Image.Image:
    src = im.convert("RGBA")
    sr, tr = src.width / src.height, target_w / target_h
    if sr > tr:
        nw = int(src.height * tr)
        left = (src.width - nw) // 2
        src = src.crop((left, 0, left + nw, src.height))
    else:
        nh = int(src.width / tr)
        top = max(0, int((src.height - nh) * 0.18))
        src = src.crop((0, top, src.width, min(src.height, top + nh)))
    return src.resize((target_w, target_h), Image.Resampling.LANCZOS)


def _backdrop_slide(slide_num: int, total: int, bg_path: Path | None, darken: float = 0.34, blur: int = 0) -> Image.Image:
    if bg_path and bg_path.exists():
        bg = _fit_crop(Image.open(bg_path), W, H)
        if blur > 0:
            bg = bg.filter(ImageFilter.GaussianBlur(blur))
        bg = ImageEnhance.Brightness(bg).enhance(darken)
        # Subtle bottom dark gradient for typography pop
        grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        for y in range(H // 2, H):
            alpha = int(205 * ((y - H // 2) / (H // 2)))
            gd.line([(0, y), (W, y)], fill=(8, 8, 10, alpha))
        im = Image.alpha_composite(bg, grad)
    else:
        im = Image.new("RGBA", (W, H), (10, 10, 12, 255))

    draw = ImageDraw.Draw(im)
    draw.rectangle([0, 0, W, 10], fill="#E12033")
    _paste_logo(im, 64, 48, 175, 54)
    f_num = ImageFont.truetype(FONT_BOLD, 28)
    draw.text((W - 64, 75), f"{slide_num}/{total}", font=f_num, fill="#D4D4D8", anchor="rm")
    return im


def _paste_logo(canvas: Image.Image, x: int, y: int, max_w: int = 185, max_h: int = 58):
    logo_path = bridge.WORKSPACE_ROOT / bridge.get_settings()["clip_frame"]["logo_file"]
    if not logo_path.exists():
        return
    logo = Image.open(logo_path).convert("RGBA")
    logo.thumbnail((max_w, max_h))
    canvas.alpha_composite(logo, (x, y))


def generate_carousel_slides(out_dir: Path, title: str, summary: str, artists: list[str], why_trending: str = "", transcript: str = "", source_links: list[str] | None = None) -> list[Path]:
    """Create 5 visual 1080x1080 carousel slides using decoded news/story photos (logo-trimmed)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    total = 5
    clean_title = script_agent._clean_news_title(title)
    main_artist = artists[0] if artists else (clean_title.split()[0] if clean_title else "Hip-Hop")

    photos: list[Path] = []
    article_facts: list[str] = []
    try:
        pkg = news_media.gather_story_package(
            title, artists, source_links or [], out_dir / "_img", target_media=4, include_clips=False
        )
        photos = [p for p in pkg["images"] if p.exists()]
        article_facts = script_agent._extract_article_facts(pkg.get("article_text", ""), main_artist, summary)
    except Exception:
        photos = []

    def p_at(idx: int) -> Path | None:
        return photos[idx % len(photos)] if photos else None

    f_huge = ImageFont.truetype(FONT_EXTRA, 58)
    f_mid = ImageFont.truetype(FONT_BOLD, 42)
    f_body = ImageFont.truetype(FONT_BOLD, 34)
    f_kicker = ImageFont.truetype(FONT_EXTRA, 28)

    slides: list[Path] = []

    # Slide 1: Photo-backed Cover Hook
    s1 = _backdrop_slide(1, total, p_at(0), darken=0.45, blur=0)
    d1 = ImageDraw.Draw(s1)
    lines = _wrap(clean_title, f_huge, W - 128)[:4]
    y = H - 170 - len(lines) * 72 - (60 if artists else 0)
    d1.text((64, max(170, y - 48)), "HOT TEA", font=f_kicker, fill="#E12033")
    cy = max(218, y)
    for line in lines:
        d1.text((64, cy), line, font=f_huge, fill="#FFFFFF")
        cy += 72
    if artists:
        d1.text((64, cy + 12), " · ".join(artists[:4]), font=f_body, fill="#FFE14D")
    d1.rounded_rectangle([64, H - 122, 288, H - 56], radius=14, fill="#E12033")
    d1.text((176, H - 89), "SWIPE >>", font=f_kicker, fill="#FFFFFF", anchor="mm")
    p1 = out_dir / "slide_01.png"
    s1.convert("RGB").save(p1)
    slides.append(p1)

    # Slide 2: Context Photo Card + Breakdown
    s2 = _backdrop_slide(2, total, p_at(1), darken=0.18, blur=16)
    d2 = ImageDraw.Draw(s2)
    d2.text((64, 150), "THE STORY", font=f_kicker, fill="#E12033")
    pic_box_y = 205
    if p_at(1):
        card = _fit_crop(Image.open(p_at(1)), W - 128, 430)
        s2.paste(card, (64, pic_box_y))
        ty = pic_box_y + 460
    else:
        ty = 230
    story_txt = article_facts[0] if article_facts else re.sub(r"\s+", " ", (summary or clean_title)).strip()
    for line in _wrap(story_txt, f_body, W - 128)[:6]:
        d2.text((64, ty), line, font=f_body, fill="#FFFFFF")
        ty += 48
    p2 = out_dir / "slide_02.png"
    s2.convert("RGB").save(p2)
    slides.append(p2)

    # Slide 3: Key Moment / Cultural Context over visual backdrop (distinct from Slide 2 summary)
    s3 = _backdrop_slide(3, total, p_at(2), darken=0.26, blur=12)
    d3 = ImageDraw.Draw(s3)
    d3.text((64, 175), "KEY DETAILS", font=f_kicker, fill="#FFE14D")
    quote = article_facts[1] if len(article_facts) > 1 else (re.sub(r"\s+", " ", (summary or clean_title)).strip())
    if transcript:
        sents = [s.strip() for s in transcript.split(".") if len(s.strip()) > 35]
        if sents:
            quote = f'"{sents[0][:170]}."'
    d3.rounded_rectangle([64, 240, W - 64, 830], radius=24, fill=(18, 18, 22, 215), outline="#E12033", width=4)
    qy = 295
    for line in _wrap(quote, f_mid, W - 180)[:7]:
        d3.text((94, qy), line, font=f_mid, fill="#FFFFFF")
        qy += 58
    p3 = out_dir / "slide_03.png"
    s3.convert("RGB").save(p3)
    slides.append(p3)

    # Slide 4: Debate Angle (built for X & Facebook replies)
    s4 = _backdrop_slide(4, total, p_at(3), darken=0.28, blur=8)
    d4 = ImageDraw.Draw(s4)
    d4.text((64, 220), "WHAT'S NEXT", font=f_kicker, fill="#E12033")
    debate_txt = (
        article_facts[2]
        if len(article_facts) > 2
        else (
            why_trending.strip()
            if why_trending and not why_trending.lower().startswith(("5-slide", "tailored "))
            else f"{clean_title}: {summary or 'Developing story across hip-hop news.'}"
        )
    )
    wy = 290
    for line in _wrap(debate_txt, f_mid, W - 128)[:7]:
        d4.text((64, wy), line, font=f_mid, fill="#FFFFFF")
        wy += 60
    p4 = out_dir / "slide_04.png"
    s4.convert("RGB").save(p4)
    slides.append(p4)

    # Slide 5: Branded Closer
    s5 = _backdrop_slide(5, total, p_at(0), darken=0.20, blur=18)
    d5 = ImageDraw.Draw(s5)
    _paste_logo(s5, (W - 300) // 2, 330, 300, 96)
    d5.rectangle([(W - 140) // 2, 460, (W + 140) // 2, 468], fill="#E12033")
    d5.text((W // 2, 520), "Follow @official_hiffi", font=f_huge, fill="#FFFFFF", anchor="mt")
    d5.text((W // 2, 608), "Reply with your take · Save & Repost", font=f_body, fill="#FFE14D", anchor="mt")
    p5 = out_dir / "slide_05.png"
    s5.convert("RGB").save(p5)
    slides.append(p5)

    return slides
