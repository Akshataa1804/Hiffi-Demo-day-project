#!/usr/bin/env python3
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from boundaries import clean_cut
from hiffi import HOME, SKILL, post_paths, settings
from reframe import crop_plan

BRAND, AUDIO, FRAME, CLIPS = settings()["brand"], settings()["audio"], settings()["clip_frame"], settings()["clips"]
OUTRO = settings().get("outro", {})

WIDTH, HEIGHT, FPS = 1080, 1920, 30
TITLE_FONT, CAPTION_FONT = str(SKILL / FRAME["title_font"]), str(SKILL / FRAME["caption_font"])
SINGLE, SPLIT = FRAME["single"], FRAME["split"]
WHISPER_MODEL = Path.home() / ".cache/whisper/ggml-small.en.bin"
CAPTION_HEIGHT = 200
CAPTION_SIZE = FRAME["caption_size"]
CAPTION_MAX_CHARS, CAPTION_MAX_WORDS = 22, 3
POP_FRAMES = 4

def download_section(url, start, end, workdir):
    subprocess.run([
        "yt-dlp", "-q", "--no-warnings",
        "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
        "--download-sections", f"*{start}-{end}", "--force-keyframes-at-cuts",
        "--merge-output-format", "mp4", "-o", str(workdir / "source.%(ext)s"), url,
    ], check=True)
    return next(workdir.glob("source.*"))


def probe(source):
    output = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                             "stream=width,height:format=duration", "-of", "json", str(source)],
                            check=True, capture_output=True, text=True).stdout
    data = json.loads(output)
    return data["streams"][0]["width"], data["streams"][0]["height"], float(data["format"]["duration"])


def transcribe_words(source, workdir):
    audio = workdir / "audio.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-ar", "16000", "-ac", "1", str(audio)],
                   check=True)
    subprocess.run(["whisper-cli", "-m", str(WHISPER_MODEL), "-f", str(audio), "-ojf", "-of", str(workdir / "words"),
                    "-ml", "1", "-sow", "-np"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tokens = json.loads((workdir / "words.json").read_text())["transcription"]
    words = []
    for token in tokens:
        text = token["text"].strip()
        if re.search(r"\w", text):
            words.append((token["offsets"]["from"] / 1000, token["offsets"]["to"] / 1000, text))
        elif words and re.search(r"[.?!,]", text):
            start, end, previous = words[-1]
            words[-1] = (start, end, previous + text)
    return words


def trim(source, start, end, workdir):
    trimmed = workdir / "trimmed.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{end - start:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-c:a", "aac", "-b:a", "256k", str(trimmed)],
                   check=True)
    return trimmed


def caption_chunks(words):
    chunks, current = [], []
    for word in words:
        text = " ".join(w for _, _, w in current + [word])
        if current and (len(current) == CAPTION_MAX_WORDS or len(text) > CAPTION_MAX_CHARS):
            chunks.append(current)
            current = []
        current.append(word)
        if re.search(r"[.?!,]$", word[2]):
            chunks.append(current)
            current = []
    if current:
        chunks.append(current)
    timed = []
    for index, chunk in enumerate(chunks):
        next_start = chunks[index + 1][0][0] if index + 1 < len(chunks) else chunk[-1][1] + 0.3
        end = next_start if next_start - chunk[-1][1] < 0.6 else chunk[-1][1] + 0.3
        timed.append({"start": chunk[0][0], "end": end, "words": chunk})
    return timed


def caption_frame(words, active, scale):
    texts = [re.sub(r"[^\w'$%?!-]", "", w) for _, _, w in words]
    texts = [text.upper() for text in texts] if FRAME["caption_upper"] else texts
    size = int(CAPTION_SIZE * scale)
    font = ImageFont.truetype(CAPTION_FONT, size)
    space = font.getlength(" ")
    widths = [font.getlength(text) for text in texts]
    while sum(widths) + space * (len(texts) - 1) > WIDTH - 80:
        size -= 4
        font = ImageFont.truetype(CAPTION_FONT, size)
        space, widths = font.getlength(" "), [font.getlength(text) for text in texts]
    image = Image.new("RGBA", (WIDTH, CAPTION_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    x = (WIDTH - sum(widths) - space * (len(texts) - 1)) / 2
    for index, (text, width) in enumerate(zip(texts, widths)):
        draw.text((x, CAPTION_HEIGHT / 2), text, font=font, anchor="lm",
                  fill=FRAME["caption_active"] if index == active else FRAME["text"],
                  stroke_width=max(size // 10, 3), stroke_fill=FRAME["caption_stroke"])
        x += width + space
    return image.tobytes()


def caption_track(chunks, duration):
    blank = bytes(WIDTH * CAPTION_HEIGHT * 4)
    cache = {}
    for frame in range(int(duration * FPS) + 1):
        time = frame / FPS
        chunk_index = next((i for i, c in enumerate(chunks) if c["start"] <= time < c["end"]), None)
        if chunk_index is None:
            yield blank
            continue
        chunk = chunks[chunk_index]
        active = max(i for i, word in enumerate(chunk["words"]) if word[0] <= time or i == 0)
        pop = min(int((time - chunk["start"]) * FPS), POP_FRAMES)
        key = (chunk_index, active, pop)
        if key not in cache:
            cache[key] = caption_frame(chunk["words"], active, 0.86 + 0.14 * pop / POP_FRAMES)
        yield cache[key]


def title_image(path, text):
    text = text.upper() if FRAME["title_upper"] else text
    for size in range(FRAME["title_size"], 22, -2):
        font = ImageFont.truetype(TITLE_FONT, size)
        lines = wrap_to_width(text, font, WIDTH - 120)
        if len(lines) <= 2:
            break
    lines = lines[:2]
    line_height = int(size * 1.25)
    image = Image.new("RGBA", (WIDTH, line_height * len(lines) + size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for row, line in enumerate(lines):
        draw.text((WIDTH // 2, row * line_height), line, font=font, fill=FRAME["text"], anchor="mt")
    image = image.crop((0, 0, WIDTH, image.getbbox()[3]))
    image.save(path)
    return path, image.height


def wrap_to_width(text, font, width):
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and font.getlength(candidate) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    return lines + [current] if current else lines


def logo_image(path, logo_path, corner="default"):
    logo = Image.open(logo_path).convert("RGBA")
    if corner == "top_right":
        logo.thumbnail((156, 48))
        pad_x, pad_y = 14, 10
        pill = Image.new("RGBA", (logo.width + pad_x * 2, logo.height + pad_y * 2), (0, 0, 0, 0))
        ImageDraw.Draw(pill).rounded_rectangle([0, 0, pill.width - 1, pill.height - 1], radius=12, fill=(10, 10, 10, 155))
        pill.alpha_composite(logo, (pad_x, pad_y))
        pill.save(path)
        return path, WIDTH - pill.width - 28, 28
    x, y, max_width, max_height = FRAME["logo"]
    logo.thumbnail((max_width, max_height))
    logo.save(path)
    return path, x + (max_width - logo.width) // 2, y + (max_height - logo.height) // 2


def outro_image(path, logo_path, text):
    image = Image.new("RGBA", (WIDTH, HEIGHT), FRAME["background"])
    draw = ImageDraw.Draw(image)
    if logo_path and Path(logo_path).exists():
        logo = Image.open(logo_path).convert("RGBA")
        logo.thumbnail((380, 120))
        image.alpha_composite(logo, ((WIDTH - logo.width) // 2, 770))
    draw.rectangle([(WIDTH - 120) // 2, 922, (WIDTH + 120) // 2, 928], fill=BRAND.get("red", "#E12033"))
    font = ImageFont.truetype(TITLE_FONT, 50)
    lines = wrap_to_width(text, font, WIDTH - 200)
    for row, line in enumerate(lines):
        draw.text((WIDTH // 2, 975 + row * 66), line, font=font, fill=FRAME["text"], anchor="mt")
    image.convert("RGB").save(path)
    return path


def broll_image(path, image_path, size=(1200, 1302), label=None, label_pos="top"):
    w, h = size
    # For 9:16 single-box cutaways (w=1080, h=1172), render 1:1 (1080x1080) inside solid black (opaque) canvas below the title
    square_inside_vertical = (w == 1080 and h > 1080)
    fw, fh = (1080, 1080) if square_inside_vertical else (w, h)
    src = Image.open(image_path).convert("RGBA")
    src_ratio, target_ratio = src.width / src.height, fw / fh
    if src_ratio > target_ratio:
        new_w = int(src.height * target_ratio)
        left = (src.width - new_w) // 2
        src = src.crop((left, 0, left + new_w, src.height))
    else:
        new_h = int(src.width / target_ratio)
        top = max(0, int((src.height - new_h) * 0.22))
        src = src.crop((0, top, src.width, min(src.height, top + new_h)))
    src = src.resize((fw, fh), Image.Resampling.LANCZOS)
    if square_inside_vertical:
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 255))
        canvas.paste(src, (0, 0))
        src = canvas
    if label:
        draw = ImageDraw.Draw(src)
        f_sz = 26 if label_pos == "bottom" else 30
        font = ImageFont.truetype(TITLE_FONT, f_sz)
        banner_max_w = fw - 160
        lines = wrap_to_width(label.strip().upper(), font, banner_max_w)[:2]
        if lines:
            line_h = f_sz + 8
            pad_x, pad_y = (18, 10) if label_pos == "bottom" else (22, 14)
            text_w = max(int(font.getlength(ln)) for ln in lines)
            box_w = min(fw - 128, text_w + pad_x * 2 + 16)
            box_h = len(lines) * line_h + pad_y * 2
            bx = 44 if label_pos == "bottom" else 64
            by = (fh - box_h - 32) if label_pos == "bottom" else (108 if fw == fh else 36)
            draw.rounded_rectangle([bx, by, bx + box_w, by + box_h], radius=12, fill=(12, 12, 12, 225))
            draw.rounded_rectangle([bx, by, bx + 10, by + box_h], radius=4, fill="#E12033")
            ty = by + pad_y
            for ln in lines:
                draw.text((bx + 24, ty), ln, font=font, fill="#FFFFFF")
                ty += line_h
    src.convert("RGB").save(path)
    return path


def credit_image(path, text):
    font = ImageFont.truetype(TITLE_FONT, FRAME.get("credit_size", 28))
    image = Image.new("RGBA", (int(font.getlength(text)) + 8, FRAME["credit_size"] * 2), (0, 0, 0, 0))
    ImageDraw.Draw(image).text((0, image.height // 2), text, font=font, fill=FRAME.get("credit_color", "#8A8A8A"), anchor="lm")
    image.save(path)
    return path


def piecewise(points):
    expression = str(points[-1][1])
    for (_, value), (next_start, _) in reversed(list(zip(points, points[1:]))):
        snapped = max(0.0, round(next_start * FPS) / FPS - 0.005)
        expression = f"if(lt(t\\,{snapped:.3f})\\,{value}\\,{expression})"
    return expression


def clamp(value, low, high):
    return int(max(low, min(high, value)))


def crop_box(width, height, aspect, face, height_share):
    box_height = int(height * height_share) // 2 * 2
    box_width = int(box_height * aspect) // 2 * 2
    if box_width > width // 2 * 2:
        box_width = width // 2 * 2
        box_height = int(box_width / aspect) // 2 * 2
    x = clamp(face["x"] * width - box_width / 2, 0, width - box_width)
    y = clamp(face["y"] * height - box_height * 0.40, 0, height - box_height)
    return box_width, box_height, x, y


def span(pair):
    return pair[1] - pair[0]


SHORTS_TOP = [371, 955]
SHORTS_BOT = [961, 1545]
SHORTS_CAPTION_CENTER = 958


def layout_filters(plan, mirror=False):
    width, height = plan["width"], plan["height"]
    single_aspect = WIDTH / span(SINGLE["video"])
    top_aspect, bottom_aspect = WIDTH / span(SPLIT["top"]), WIDTH / span(SPLIT["bottom"])
    single, top, bottom, split_on = [], [], [], []
    sizes = {}
    for segment in plan["segments"]:
        faces, start = segment["faces"], segment["start"]
        if segment["kind"] == "single":
            w, h, x, y = crop_box(width, height, single_aspect, faces[0], 0.76)
            sizes["single"] = (w, h)
            single.append((start, (x, y)))
            split_on.append((start, 0))
        else:
            for name, target, aspect, face in (("top", top, top_aspect, faces[0]),
                                               ("bottom", bottom, bottom_aspect, faces[1])):
                w, h, x, y = crop_box(width, height, aspect, face, 0.5)
                sizes[name] = (w, h)
                target.append((start, (x, y)))
            split_on.append((start, 1))
    centre = {"x": 0.5, "y": 0.4}
    for name, target, aspect, share in (("single", single, single_aspect, 1.0), ("top", top, top_aspect, 0.5),
                                        ("bottom", bottom, bottom_aspect, 0.5)):
        if not target:
            w, h, x, y = crop_box(width, height, aspect, centre, share)
            sizes[name] = (w, h)
            target.append((0, (x, y)))
    xy = lambda points, i: piecewise([(s, v[i]) for s, v in points])
    split = piecewise(split_on)
    flip = "hflip," if mirror else ""
    crop = lambda name, points, out_height: (
        f"crop={sizes[name][0]}:{sizes[name][1]}:x='{xy(points, 0)}':y='{xy(points, 1)}',"
        f"scale={WIDTH}:{out_height},setsar=1")
    filters = [
        f"color=c={FRAME['background']}:s={WIDTH}x{HEIGHT}:r={FPS}[bg]",
        f"[0:v]fps={FPS},{flip}setpts=PTS-STARTPTS,split=3[a][b][c]",
        f"[a]{crop('single', single, span(SINGLE['video']))}[single]",
        f"[b]{crop('top', top, span(SPLIT['top']))}[top]",
        f"[c]{crop('bottom', bottom, span(SPLIT['bottom']))}[bottom]",
        f"[bg][single]overlay=0:{SINGLE['video'][0]}:enable='not({split})'[v1]",
        f"[v1][top]overlay=0:{SPLIT['top'][0]}:enable='{split}'[v2]",
        f"[v2][bottom]overlay=0:{SPLIT['bottom'][0]}:enable='{split}'[base]",
    ]
    return filters, split


def fill_filters(plan, mirror=False):
    width, height = plan["width"], plan["height"]
    scaled_height = int(height * WIDTH / width) // 2 * 2
    box = span(SINGLE["video"])
    flip = "hflip," if mirror else ""
    points = [(segment["start"], clamp(segment["faces"][0]["y"] * scaled_height - box * 0.42, 0, scaled_height - box))
              for segment in plan["segments"]]
    filters = [
        f"color=c={FRAME['background']}:s={WIDTH}x{HEIGHT}:r={FPS}[bg]",
        f"[0:v]{flip}scale={WIDTH}:{scaled_height},crop={WIDTH}:{box}:0:'{piecewise(points)}',setsar=1[single]",
        f"[bg][single]overlay=0:{SINGLE['video'][0]}[base]",
    ]
    return filters, "0"


def square_filters(plan, mirror=False):
    """Full-bleed 1:1 face-tracked headshot framing for X (Twitter)."""
    width, height = plan["width"], plan["height"]
    points, crop_w, crop_h = [], width, height
    for seg in plan["segments"]:
        face = seg["faces"][0] if seg.get("faces") else {"x": 0.5, "y": 0.4}
        crop_w, crop_h, x, y = crop_box(width, height, 1.0, face, 0.80)
        points.append((seg["start"], (x, y)))
    if not points:
        crop_w, crop_h, x, y = crop_box(width, height, 1.0, {"x": 0.5, "y": 0.4}, 0.80)
        points.append((0, (x, y)))
    xy = lambda pts, i: piecewise([(s, v[i]) for s, v in pts])
    flip = "hflip," if mirror else ""
    filters = [
        f"[0:v]fps={FPS},{flip}setpts=PTS-STARTPTS,"
        f"crop={crop_w}:{crop_h}:x='{xy(points, 0)}':y='{xy(points, 1)}',"
        f"scale={WIDTH}:{HEIGHT},setsar=1[base]",
    ]
    return filters, "0"


def broll_split_filters(plan, mirror=True):
    """Equal 50/50 split for YouTube Shorts: mirrored original footage on top, continuous B-roll slot below."""
    width, height = plan["width"], plan["height"]
    top_h = span(SHORTS_TOP)
    top_aspect = WIDTH / top_h
    points, crop_w, crop_h = [], width, height
    for seg in plan["segments"]:
        face = seg["faces"][0] if seg.get("faces") else {"x": 0.5, "y": 0.4}
        crop_w, crop_h, x, y = crop_box(width, height, top_aspect, face, 0.72)
        points.append((seg["start"], (x, y)))
    if not points:
        crop_w, crop_h, x, y = crop_box(width, height, top_aspect, {"x": 0.5, "y": 0.4}, 0.72)
        points.append((0, (x, y)))
    xy = lambda pts, i: piecewise([(s, v[i]) for s, v in pts])
    flip = "hflip," if mirror else ""
    filters = [
        f"color=c={FRAME['background']}:s={WIDTH}x{HEIGHT}:r={FPS}[bg]",
        f"[0:v]fps={FPS},{flip}setpts=PTS-STARTPTS,"
        f"crop={crop_w}:{crop_h}:x='{xy(points, 0)}':y='{xy(points, 1)}',"
        f"scale={WIDTH}:{top_h},setsar=1[topvid]",
        f"[bg][topvid]overlay=0:{SHORTS_TOP[0]}[base]",
    ]
    return filters, "0"


def render(source, output, base_filters, overlays, captions, caption_y, duration, outro=None, brolls=None, broll_box=None):
    inputs = ["-i", str(source)]
    input_count = 1
    filters = list(base_filters)
    stream = "base"
    bx, by, bw, bh = broll_box or (0, SINGLE["video"][0], WIDTH, span(SINGLE["video"]))
    for b_idx, (img_path, b_start, b_end) in enumerate(brolls or ()):
        b_dur = max(0.2, b_end - b_start)
        b_frames = int(round(b_dur * FPS)) + 2
        idx = input_count
        input_count += 1
        inputs += ["-loop", "1", "-t", f"{b_dur + 0.1:.3f}", "-framerate", str(FPS), "-i", str(img_path)]
        filters.append(
            f"[{idx}:v]zoompan=z='min(zoom+0.002,1.10)':d={b_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={bw}x{bh}:fps={FPS},"
            f"setpts=PTS-STARTPTS+{b_start:.3f}/TB[br{b_idx}]"
        )
        label = f"b{b_idx}"
        filters.append(f"[{stream}][br{b_idx}]overlay={bx}:{by}:enable='between(t\\,{b_start:.3f}\\,{b_end:.3f})':eof_action=pass[{label}]")
        stream = label
    for image, x, y, enable in overlays:
        inputs += ["-i", str(image)]
        index = input_count
        input_count += 1
        label = f"o{index}"
        condition = f":enable='{enable}'" if enable else ""
        filters.append(f"[{stream}][{index}:v]overlay={x}:{y}{condition}[{label}]")
        stream = label
    if captions is not None:
        index = input_count
        input_count += 1
        inputs += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{WIDTH}x{CAPTION_HEIGHT}", "-r", str(FPS), "-i", "pipe:0"]
        filters.append(f"[{stream}][{index}:v]overlay=0:'{caption_y}':eval=frame:eof_action=pass[final]")
        stream = "final"
    fade_start = max(0.0, duration - 0.15)
    filters.append(f"[{stream}]trim=duration={duration:.3f},setpts=PTS-STARTPTS[clipv]")
    filters.append(
        f"[0:a]atrim=duration={duration:.3f},asetpts=PTS-STARTPTS,highpass=f=70,"
        f"loudnorm=I={AUDIO['loudness_lufs']}:TP={AUDIO['true_peak_db']}:LRA=11,"
        f"afade=t=out:st={fade_start:.3f}:d=0.15,aresample=48000,aformat=channel_layouts=stereo[clipa]"
    )
    if outro:
        outro_sec = float(outro["seconds"])
        img_idx = input_count
        input_count += 1
        inputs += ["-loop", "1", "-t", f"{outro_sec:.3f}", "-framerate", str(FPS), "-i", str(outro["image"])]
        filters.append(f"[{img_idx}:v]fade=t=in:st=0:d=0.35,fade=t=out:st={max(0.0, outro_sec - 0.4):.3f}:d=0.4,setsar=1[outrov]")
        if outro.get("sfx") and Path(outro["sfx"]).exists():
            sfx_idx = input_count
            input_count += 1
            inputs += ["-i", str(outro["sfx"])]
            vol = outro.get("sfx_volume", 0.35)
            filters.append(f"[{sfx_idx}:a]volume={vol},afade=t=out:st={max(0.0, outro_sec - 0.5):.3f}:d=0.5,apad=whole_dur={outro_sec:.3f},atrim=0:{outro_sec:.3f},aresample=48000,aformat=channel_layouts=stereo[outroa]")
        else:
            filters.append(f"anullsrc=r=48000:cl=stereo:d={outro_sec:.3f}[outroa]")
        filters.append("[clipv][clipa][outrov][outroa]concat=n=2:v=1:a=1[vout][anorm]")
        vmap, amap, total_dur = "[vout]", "[anorm]", duration + outro_sec
    else:
        vmap, amap, total_dur = "[clipv]", "[clipa]", duration
    command = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters),
               "-map", vmap, "-map", amap, "-t", f"{total_dur:.3f}", "-r", str(FPS),
               "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
               "-ar", "48000", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(output)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    if captions is not None:
        for frame in captions:
            process.stdin.write(frame)
    process.stdin.close()
    if process.wait() != 0:
        raise SystemExit("ffmpeg failed")


def main():
    parser = argparse.ArgumentParser(description="Cut a YouTube moment into a branded 9:16 captioned clip.")
    parser.add_argument("url")
    parser.add_argument("--start", type=float, required=True, help="seconds")
    parser.add_argument("--end", type=float, required=True, help="seconds")
    parser.add_argument("--hook", default="", help="headline above the video, in sentence case")
    parser.add_argument("--credit", default="", help="on-screen source line, drawn only if clip_frame.credit is true")
    parser.add_argument("--logo", type=Path, default=HOME / FRAME["logo_file"], help="corner logo (default: clip_frame.logo_file)")
    parser.add_argument("--layout", choices=["auto", "track", "fill", "broll-split"], default="auto",
                        help="track = follow faces; fill = center crop; broll-split = 50/50 top clip + bottom B-rolls")
    parser.add_argument("--mirror", action="store_true", help="horizontally mirror source footage before framing")
    parser.add_argument("--force-split", action="store_true", help="keep two-person split layout for the entire clip")
    parser.add_argument("--swap-split", action="store_true", help="swap top/bottom in split layout (use so guest is top, host is bottom)")
    parser.add_argument("--no-captions", action="store_true", help="use when the source has burned-in captions")
    parser.add_argument("--no-outro", action="store_true", help="skip the branded 6-second outro end-card")
    parser.add_argument("--allow-vertical", action="store_true", help="allow vertical portrait source videos (off by default to block third-party Shorts/tweet cards)")
    parser.add_argument("--aspect", choices=["9:16", "1:1"], default="9:16",
                        help="output aspect ratio (9:16 vertical or 1:1 square for X)")
    parser.add_argument("--inserts", type=Path, help="JSON file of context image overlays [{image, start, end, label, pos}]")
    parser.add_argument("--plan-only", action="store_true", help="print the cut and crop plan, then exit")
    parser.add_argument("--exact", action="store_true", help="cut exactly at --start/--end instead of at sentence boundaries")
    parser.add_argument("--post", type=int, help="post number; with --slug, writes to the day's final folder")
    parser.add_argument("--slug", help="short name for the file, e.g. 'mona-apologizes-cardi-b'")
    parser.add_argument("--date", help="day folder (default: today)")
    parser.add_argument("--out", type=Path, help="explicit output path instead of --post/--slug")
    args = parser.parse_args()
    if args.aspect == "1:1":
        global WIDTH, HEIGHT, CAPTION_HEIGHT, CAPTION_SIZE, SINGLE
        WIDTH, HEIGHT = 1080, 1080
        CAPTION_HEIGHT = 110
        CAPTION_SIZE = 34
        SINGLE = {"video": [0, 1080], "caption_center": 995, "title_bottom": 120}
    if not args.out:
        if not (args.post and args.slug):
            parser.error("give --post and --slug, or --out")
        args.out = post_paths(args.post, args.slug, args.date)["final"]
    if not args.logo.exists():
        args.logo = None

    workdir = Path(tempfile.mkdtemp(prefix="clip-"))
    try:
        pad_before, pad_after = (0, 0) if args.exact else (CLIPS["boundary_before"] + 1, CLIPS["boundary_after"] + 1)
        window_start = max(0.0, args.start - pad_before)
        raw = download_section(args.url, window_start, args.end + pad_after, workdir)
        raw_duration = probe(raw)[2]
        words = transcribe_words(raw, workdir)
        if args.exact or not words:
            cut = {"start": args.start - window_start, "end": min(args.end - window_start, raw_duration)}
        else:
            cut = clean_cut(words, args.start - window_start, args.end - window_start, raw_duration, CLIPS,
                            at_video_start=window_start == 0)
            print(f"  cut {window_start + cut['start']:.1f}-{window_start + cut['end']:.1f}s "
                  f"(asked {args.start:.0f}-{args.end:.0f}s, {cut['end'] - cut['start']:.1f}s)")
            print(f"  starts: \"{cut['first_words']}…\"" + ("" if cut["clean_start"] else "  [no sentence start found nearby]"))
            print(f"  ends:   \"…{cut['last_words']}\"" + ("" if cut["clean_end"] else "  [no sentence end found nearby; cut at the longest pause]"))
        source = trim(raw, cut["start"], cut["end"], workdir)
        words = [(a - cut["start"], b - cut["start"], w) for a, b, w in words if a >= cut["start"] - 0.01 and b <= cut["end"] + 0.3]
        width, height, duration = probe(source)
        if height > width and not args.allow_vertical:
            raise SystemExit(f"Source video is vertical ({width}x{height}); skipping third-party Short/tweet-card upload.")
        if duration < 12.0:
            raise SystemExit(f"Trimmed clip too short ({duration:.2f}s < 12s) — incomplete clip prevented.")
        layout = args.layout if args.layout != "auto" else ("track" if width / height > 1.2 else "fill")
        plan = crop_plan(source)
        if args.force_split:
            split_segs = [s for s in plan["segments"] if s["kind"] == "split"]
            if split_segs:
                faces = split_segs[0]["faces"]
                plan["segments"] = [{"start": 0.0, "kind": "split", "faces": faces}]
        if args.swap_split:
            for s in plan["segments"]:
                if s["kind"] == "split" and len(s["faces"]) >= 2:
                    s["faces"] = [s["faces"][1], s["faces"][0]]
        if args.mirror:
            for s in plan["segments"]:
                for face in s.get("faces", []):
                    face["x"] = round(1.0 - float(face["x"]), 4)
        for segment in plan["segments"]:
            print(f"  {segment['start']:5.1f}s {segment['kind']:6} "
                  + " ".join(f"x={face['x']:.2f} y={face['y']:.2f}" for face in segment["faces"]))
        if args.aspect == "1:1":
            base, split = square_filters(plan, mirror=args.mirror)
        elif layout == "broll-split":
            base, split = broll_split_filters(plan, mirror=args.mirror)
        else:
            base, split = layout_filters(plan, mirror=args.mirror) if layout == "track" else fill_filters(plan, mirror=args.mirror)
        if args.plan_only:
            return
        overlays = []
        if args.hook:
            for frame, condition in ((SINGLE, f"not({split})"), (SPLIT, split)):
                if condition == "0":
                    continue
                path, title_height = title_image(workdir / f"title-{frame['title_bottom']}.png", args.hook)
                overlays.append((path, 0, frame["title_bottom"] - title_height, None if split == "0" else condition))
        if args.logo:
            path, x, y = logo_image(workdir / "logo.png", args.logo, corner="top_right" if args.aspect == "1:1" else "default")
            if split == "0":
                overlays.append((path, x, y, None))
            else:
                overlays.append((path, x, y, f"not({split})"))
                overlays.append((path, x, SPLIT["bottom"][1] + 12, split))
        if args.credit and FRAME["credit"]:
            logo_x, logo_y, _, logo_height = FRAME["logo"]
            overlays.append((credit_image(workdir / "credit.png", args.credit), 60,
                             logo_y + logo_height // 2 - FRAME.get("credit_size", 28), None))
        brolls = []
        broll_box = (0, SHORTS_BOT[0], WIDTH, span(SHORTS_BOT)) if layout == "broll-split" else (0, SINGLE["video"][0], WIDTH, span(SINGLE["video"]))
        if args.inserts and args.inserts.exists():
            seen_brolls = set()
            broll_size = (broll_box[2], broll_box[3])
            items = json.loads(args.inserts.read_text())
            for idx, item in enumerate(items):
                img_key = str(Path(item["image"]).resolve())
                if img_key in seen_brolls:
                    raise SystemExit(f"Duplicate B-roll image in {args.inserts}: {item['image']} (never use one B-roll twice)")
                seen_brolls.add(img_key)
                b_start, b_end = float(item["start"]), float(item["end"])
                if layout == "broll-split" and idx == len(items) - 1:
                    b_end = max(b_end, duration)
                b_path = broll_image(
                    workdir / f"broll-{idx}.png", item["image"],
                    size=broll_size, label=item.get("label", ""),
                    label_pos="bottom" if layout == "broll-split" else "top",
                )
                brolls.append((b_path, b_start, b_end))
        captions = None
        if not args.no_captions:
            captions = caption_track(caption_chunks(words), duration)
        offset = CAPTION_HEIGHT // 2
        if layout == "broll-split":
            caption_y = str(SHORTS_CAPTION_CENTER - offset)
        else:
            caption_y = (f"if({split}\\,{SPLIT['caption_center'] - offset}\\,{SINGLE['caption_center'] - offset})"
                         if split != "0" else str(SINGLE["caption_center"] - offset))
        outro = None
        if OUTRO.get("enabled") and not args.no_outro:
            outro = {
                "image": outro_image(workdir / "outro.png", args.logo or (HOME / FRAME["logo_file"]),
                                     OUTRO.get("text", "Follow Hiffi for more such content")),
                "seconds": OUTRO.get("seconds", 6.0),
                "sfx": str(SKILL / OUTRO["sfx"]) if OUTRO.get("sfx") else None,
                "sfx_volume": OUTRO.get("sfx_volume", 0.35),
            }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = args.out.with_name(f".tmp-{args.out.name}")
        render(source, tmp_out, base, overlays, captions, caption_y, duration, outro=outro, brolls=brolls, broll_box=broll_box)
        if not tmp_out.exists() or probe(tmp_out)[2] < 12.0:
            raise SystemExit(f"Rendered clip incomplete: {tmp_out}")
        shutil.move(str(tmp_out), str(args.out))
        print(args.out)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()
