"""9:16 @sochozaratv-style 2D comic Short/Reel video renderer, comic overlays, and musical audio mixer."""

import json
import math
import random
import re
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from .audio import get_duration

W, H = 1080, 1920
FPS = 30
SQUARE_SIZE = 1080
SQUARE_Y = 430

WHITE = (255, 255, 255)
YELLOW = (255, 212, 0)
BLACK = (0, 0, 0)
CYAN_GLOW = (90, 235, 255)
GOLD_GLOW = (255, 210, 75)

BOLD_FONT_CANDIDATES = [
    "/system/fonts/BarlowSemiCondensed-ExtraBold.ttf",
    "/system/fonts/Roboto-Bold.ttf",
    "/system/fonts/DroidSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]

SUB_FONT_CANDIDATES = [
    "/system/fonts/BarlowSemiCondensed-ExtraBold.ttf",
    "/system/fonts/BarlowSemiCondensed-Bold.ttf",
    "/system/fonts/SourceSansPro-Bold.ttf",
    "/system/fonts/DroidSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]

EMOJI_FONT_CANDIDATES = [
    "/system/fonts/NotoColorEmoji.ttf",
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
]


def find_font(candidates, custom_path=None):
    """Return the first existing font path from custom_path or system candidates."""
    if custom_path and Path(custom_path).exists():
        return custom_path
    for p in candidates:
        if Path(p).exists():
            return p
    return None


def render_vector_emoji(emoji_char: str, target_h: int) -> Image.Image:
    """Render 4x-supersampled color emoji icons with NotoColorEmoji fallback."""
    sz = target_h * 4
    img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    base = emoji_char.replace("\ufe0f", "").replace("\U0001f3fd", "").replace("\U0001f3fb", "")

    if base == "⚡":
        pts = [
            (sz * 0.58, sz * 0.04),
            (sz * 0.18, sz * 0.54),
            (sz * 0.48, sz * 0.54),
            (sz * 0.36, sz * 0.96),
            (sz * 0.84, sz * 0.42),
            (sz * 0.52, sz * 0.42),
        ]
        d.polygon(pts, fill=(255, 215, 0, 255), outline=(255, 140, 0, 255), width=max(4, sz // 36))
    elif base == "💀":
        cx, cy = sz * 0.5, sz * 0.44
        r = sz * 0.36
        d.ellipse((cx - r, cy - r, cx + r, cy + r * 0.92), fill=(238, 240, 245, 255), outline=(40, 40, 48, 255), width=max(4, sz // 40))
        jw, jh = sz * 0.22, sz * 0.20
        d.rounded_rectangle((cx - jw, cy + r * 0.35, cx + jw, cy + r * 0.95 + jh * 0.4), radius=sz * 0.07, fill=(238, 240, 245, 255), outline=(40, 40, 48, 255), width=max(4, sz // 40))
        er = sz * 0.105
        d.ellipse((cx - sz * 0.16 - er, cy - er * 0.5, cx - sz * 0.16 + er, cy + er * 1.4), fill=(35, 35, 42, 255))
        d.ellipse((cx + sz * 0.16 - er, cy - er * 0.5, cx + sz * 0.16 + er, cy + er * 1.4), fill=(35, 35, 42, 255))
        d.polygon([(cx, cy + sz * 0.14), (cx - sz * 0.055, cy + sz * 0.27), (cx + sz * 0.055, cy + sz * 0.27)], fill=(35, 35, 42, 255))
        for tx in (-0.11, 0.0, 0.11):
            x_line = cx + sz * tx
            d.line([(x_line, cy + sz * 0.30), (x_line, cy + sz * 0.40)], fill=(45, 45, 52, 255), width=max(3, sz // 45))
    elif base == "🔥":
        outer = [
            (sz * 0.52, sz * 0.05),
            (sz * 0.78, sz * 0.38),
            (sz * 0.86, sz * 0.65),
            (sz * 0.72, sz * 0.92),
            (sz * 0.30, sz * 0.92),
            (sz * 0.16, sz * 0.62),
            (sz * 0.28, sz * 0.36),
            (sz * 0.40, sz * 0.48),
        ]
        inner = [
            (sz * 0.50, sz * 0.38),
            (sz * 0.68, sz * 0.62),
            (sz * 0.60, sz * 0.88),
            (sz * 0.40, sz * 0.88),
            (sz * 0.34, sz * 0.64),
        ]
        d.polygon(outer, fill=(255, 102, 0, 255))
        d.polygon(inner, fill=(255, 220, 40, 255))
    elif base == "💡":
        cx, cy = sz * 0.5, sz * 0.40
        r = sz * 0.28
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 222, 50, 255), outline=(230, 150, 0, 255), width=max(4, sz // 40))
        d.rounded_rectangle((cx - sz * 0.14, cy + r * 0.65, cx + sz * 0.14, sz * 0.86), radius=sz * 0.04, fill=(175, 185, 195, 255))
        d.rounded_rectangle((cx - sz * 0.10, sz * 0.84, cx + sz * 0.10, sz * 0.93), radius=sz * 0.03, fill=(110, 120, 130, 255))
    elif base == "⚠":
        tri = [(sz * 0.50, sz * 0.08), (sz * 0.92, sz * 0.88), (sz * 0.08, sz * 0.88)]
        d.polygon(tri, fill=(255, 204, 0, 255), outline=(200, 130, 0, 255), width=max(4, sz // 36))
        d.rounded_rectangle((sz * 0.46, sz * 0.33, sz * 0.54, sz * 0.64), radius=sz * 0.03, fill=(30, 30, 35, 255))
        d.ellipse((sz * 0.45, sz * 0.70, sz * 0.55, sz * 0.80), fill=(30, 30, 35, 255))
    elif base == "👊":
        d.rounded_rectangle((sz * 0.16, sz * 0.24, sz * 0.84, sz * 0.80), radius=sz * 0.18, fill=(224, 168, 125, 255), outline=(90, 52, 30, 255), width=max(4, sz // 38))
        for kx in (0.33, 0.50, 0.67):
            d.line([(sz * kx, sz * 0.25), (sz * kx, sz * 0.54)], fill=(90, 52, 30, 255), width=max(4, sz // 48))
        d.rounded_rectangle((sz * 0.26, sz * 0.55, sz * 0.66, sz * 0.74), radius=sz * 0.08, fill=(210, 148, 105, 255), outline=(90, 52, 30, 255), width=max(4, sz // 44))
    elif base == "🧠":
        d.ellipse((sz * 0.12, sz * 0.20, sz * 0.56, sz * 0.78), fill=(255, 165, 185, 255), outline=(170, 75, 105, 255), width=max(4, sz // 40))
        d.ellipse((sz * 0.44, sz * 0.20, sz * 0.88, sz * 0.78), fill=(255, 165, 185, 255), outline=(170, 75, 105, 255), width=max(4, sz // 40))
        d.line([(sz * 0.50, sz * 0.22), (sz * 0.50, sz * 0.76)], fill=(170, 75, 105, 255), width=max(4, sz // 42))
    elif base == "✅":
        d.rounded_rectangle((sz * 0.10, sz * 0.10, sz * 0.90, sz * 0.90), radius=sz * 0.18, fill=(46, 204, 113, 255))
        d.line([(sz * 0.28, sz * 0.52), (sz * 0.45, sz * 0.70), (sz * 0.74, sz * 0.34)], fill=(255, 255, 255, 255), width=max(8, sz // 14), joint="curve")
    elif base == "❌":
        d.line([(sz * 0.20, sz * 0.20), (sz * 0.80, sz * 0.80)], fill=(235, 64, 52, 255), width=max(8, sz // 12))
        d.line([(sz * 0.80, sz * 0.20), (sz * 0.20, sz * 0.80)], fill=(235, 64, 52, 255), width=max(8, sz // 12))
    else:
        efont_path = find_font(EMOJI_FONT_CANDIDATES)
        if efont_path:
            efont = ImageFont.truetype(efont_path, 109)
            tmp = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
            ImageDraw.Draw(tmp).text((10, 10), emoji_char, font=efont, embedded_color=True)
            if tmp.getbbox():
                img = tmp

    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    w, h = img.size
    if w == 0 or h == 0:
        return Image.new("RGBA", (1, target_h), (0, 0, 0, 0))
    new_w = max(1, int(w * (target_h / h)))
    return img.resize((new_w, target_h), Image.Resampling.LANCZOS)


def parse_color(name: str):
    """Map color name or #RRGGBB hex string to an RGB tuple."""
    up = name.upper()
    if up == "YELLOW":
        return YELLOW
    if up == "WHITE":
        return WHITE
    if name.startswith("#") and len(name) == 7:
        return tuple(int(name[i : i + 2], 16) for i in (1, 3, 5))
    return WHITE


def build_static_header(title_lines, bold_font_path: str | None) -> Image.Image:
    """Render the top black header bar positioned tightly above the 1:1 artwork."""
    header = Image.new("RGB", (W, SQUARE_Y), BLACK)
    draw = ImageDraw.Draw(header)
    font = ImageFont.truetype(bold_font_path, 74) if bold_font_path else ImageFont.load_default()

    line_y = [212, 304] if len(title_lines) >= 2 else [256]
    for idx, tokens in enumerate(title_lines[:2]):
        total_w = 0
        rendered_parts = []
        for token in tokens:
            text = token["text"]
            kind = token.get("type", "text")
            if kind == "emoji":
                em_img = render_vector_emoji(text, 68)
                rendered_parts.append(("EMOJI", em_img, em_img.width))
                total_w += em_img.width
            else:
                color = parse_color(token.get("color", "WHITE"))
                bbox = draw.textbbox((0, 0), text, font=font)
                tw = bbox[2] - bbox[0]
                rendered_parts.append(("TEXT", (text, color), tw))
                total_w += tw

        x = (W - total_w) // 2
        y = line_y[idx]
        for kind, payload, pw in rendered_parts:
            if kind == "EMOJI":
                header.paste(payload, (x, y + 6), payload)
            else:
                txt, col = payload
                draw.text((x, y), txt, font=font, fill=col)
            x += pw

    return header


def _spoken_weight(word: str) -> float:
    """Estimate spoken duration weight, expanding digits like 1901/2026 to spoken syllable length."""
    clean = word.strip(".,?!-\"'")
    if re.fullmatch(r"\d{4}", clean):
        # Spoken years in Hindi/English take ~4-5 words worth of time (e.g. 'ek hazaar nau sau ek')
        return 18.0
    if re.fullmatch(r"\d+", clean):
        return max(4.0, len(clean) * 3.8)
    pause_bonus = 2.2 if word and word[-1] in ".,?!" else 0.0
    return max(2.5, len(clean)) + pause_bonus


def build_word_chunks(phrases):
    """Distribute phrase durations across words by spoken syllable weight and group into 1-3 word chunks."""
    chunks = []
    for item in phrases:
        t0, t1, text = float(item["start"]), float(item["end"]), item["text"]
        words = text.split()
        if not words:
            continue
        weights = [_spoken_weight(w) for w in words]
        total_w = sum(weights)
        dur = max(0.25, t1 - t0)

        word_spans = []
        cur = t0
        for w, wt in zip(words, weights):
            wd = dur * (wt / total_w)
            word_spans.append((w, cur, cur + wd))
            cur += wd

        i = 0
        while i < len(word_spans):
            group = [word_spans[i]]
            char_len = len(word_spans[i][0])
            i += 1
            while i < len(word_spans) and len(group) < 3 and (char_len + 1 + len(word_spans[i][0])) <= 22:
                group.append(word_spans[i])
                char_len += 1 + len(word_spans[i][0])
                i += 1
            chunks.append((group[0][1], group[-1][2], group))
    return chunks


def draw_caption(
    frame: Image.Image,
    t: float,
    chunks,
    sub_font: ImageFont.FreeTypeFont,
    pop_font: ImageFont.FreeTypeFont,
):
    """Draw tight @sochozaratv-style captions right under the artwork with yellow active pop."""
    active_chunk = None
    for c_start, c_end, group in chunks:
        if c_start <= t <= c_end + 0.08:
            active_chunk = group
            break
    if not active_chunk:
        return

    draw = ImageDraw.Draw(frame)
    words = [g[0] for g in active_chunk]
    active_idx = len(active_chunk) - 1
    for idx, (_, _, we) in enumerate(active_chunk):
        if t <= we:
            active_idx = idx
            break

    fonts = [pop_font if idx == active_idx else sub_font for idx in range(len(words))]
    space_w = draw.textbbox((0, 0), " ", font=sub_font)[2]
    widths = [draw.textbbox((0, 0), w, font=f)[2] for w, f in zip(words, fonts)]
    total_w = sum(widths) + space_w * (len(words) - 1)

    x = (W - total_w) // 2
    base_y = 1554
    for idx, (w, ww, f) in enumerate(zip(words, widths, fonts)):
        col = YELLOW if idx == active_idx else WHITE
        y = base_y - 3 if idx == active_idx else base_y
        draw.text((x, y), w, font=f, fill=col, stroke_width=4, stroke_fill=BLACK)
        x += ww + space_w


def load_scene_images(scenes, scenes_dir: Path, crop_corner_badge: bool = True):
    """Preload scene images and resize to 1240x1240 for crisp Ken Burns and focal cuts."""
    cache = {}
    for sc in scenes:
        fname = sc["file"]
        if fname in cache:
            continue
        p = scenes_dir / fname
        if not p.exists():
            raise FileNotFoundError(f"Missing scene image: {p}")
        im = Image.open(p).convert("RGB")
        iw, ih = im.size
        side = min(iw, ih)
        left = (iw - side) // 2
        top = (ih - side) // 2
        im = im.crop((left, top, left + side, top + side))
        if crop_corner_badge and sc.get("crop_corner_badge", True):
            # Crop top-left 86% to exclude tiny generator corner marks cleanly
            safe_side = int(side * 0.86)
            im = im.crop((0, 0, safe_side, safe_side))
        cache[fname] = im.resize((1240, 1240), Image.Resampling.LANCZOS)
    return cache


def crop_animated_frame(
    base_img: Image.Image,
    progress: float,
    mode: str,
    focal_box=None,
    punch: bool = False,
    t_local: float = 0.0,
) -> Image.Image:
    """Apply focal cropping, Ken Burns zoom/pan, micro-shake, or 3-frame cut punch."""
    bw, bh = base_img.size
    ease = 0.5 - 0.5 * math.cos(math.pi * progress)

    if focal_box and len(focal_box) == 4:
        fx0, fy0, fx1, fy1 = focal_box
        sub_side = max(240, int(min(fx1 - fx0, fy1 - fy0) * bw))
        cx = int(((fx0 + fx1) * 0.5) * bw)
        cy = int(((fy0 + fy1) * 0.5) * bh)
        base_scale = sub_side / bw
    else:
        base_scale = 0.96
        cx, cy = bw // 2, bh // 2

    if mode == "zoom_in":
        crop_side = int(bw * base_scale * (1.0 - 0.10 * ease))
    elif mode == "zoom_out":
        crop_side = int(bw * base_scale * (0.90 + 0.10 * ease))
    elif mode == "pan_right":
        crop_side = int(bw * base_scale * 0.91)
        shift = int(bw * base_scale * 0.045)
        cx = int((cx - shift) + (2 * shift * ease))
    elif mode == "pan_left":
        crop_side = int(bw * base_scale * 0.91)
        shift = int(bw * base_scale * 0.045)
        cx = int((cx + shift) - (2 * shift * ease))
    elif mode == "shake_zoom":
        crop_side = int(bw * base_scale * (0.98 - 0.09 * ease))
        shake = math.sin(progress * math.pi * 12) * max(0.0, 1.0 - progress * 2.2) * 16
        cx = int(cx + shake)
        cy = int(cy + shake * 0.6)
    else:
        crop_side = int(bw * base_scale)

    if punch and t_local < 0.12:
        punch_scale = 1.0 - 0.06 * math.sin(math.pi * (t_local / 0.12))
        crop_side = int(crop_side * punch_scale)

    crop_side = max(180, min(bw, crop_side))
    half = crop_side // 2
    x0 = max(0, min(bw - crop_side, cx - half))
    y0 = max(0, min(bh - crop_side, cy - half))
    cropped = base_img.crop((x0, y0, x0 + crop_side, y0 + crop_side))
    return cropped.resize((SQUARE_SIZE, SQUARE_SIZE), Image.Resampling.BILINEAR)


def apply_comic_overlay(patch: Image.Image, overlay_type: str | None, t: float, progress: float) -> Image.Image:
    """Draw animated comic overlays (sparks, speed_lines, red_tension, glow_ring)."""
    if not overlay_type:
        return patch

    rgba = patch.convert("RGBA")
    ov = Image.new("RGBA", (SQUARE_SIZE, SQUARE_SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if overlay_type == "sparks":
        rng = random.Random(int(t * 15))
        for i in range(14):
            ang = (i * 2.39996 + t * 1.4) % (2 * math.pi)
            dist = 180 + ((i * 53 + int(t * 140)) % 340)
            px = int(SQUARE_SIZE * 0.5 + math.cos(ang) * dist)
            py = int(SQUARE_SIZE * 0.5 + math.sin(ang) * dist)
            r = 4 + (i % 4) * 2
            col = CYAN_GLOW if i % 2 == 0 else GOLD_GLOW
            alpha = int(140 + 90 * math.sin(t * 8 + i))
            d.ellipse((px - r, py - r, px + r, py + r), fill=(*col, alpha))
            if rng.random() < 0.35:
                d.line([(px, py), (px + rng.randint(-28, 28), py + rng.randint(-28, 28))], fill=(*CYAN_GLOW, 170), width=3)

    elif overlay_type == "speed_lines":
        cx, cy = SQUARE_SIZE // 2, SQUARE_SIZE // 2
        phase = int(t * 24)
        for i in range(32):
            ang = (i / 32.0) * 2 * math.pi + (phase % 3) * 0.04
            r_in = 390 + ((i * 19 + phase * 11) % 65)
            r_out = 780
            alpha = 115 if i % 2 == 0 else 75
            x1, y1 = int(cx + math.cos(ang) * r_in), int(cy + math.sin(ang) * r_in)
            x2, y2 = int(cx + math.cos(ang) * r_out), int(cy + math.sin(ang) * r_out)
            d.line([(x1, y1), (x2, y2)], fill=(255, 255, 255, alpha), width=4 if i % 3 == 0 else 2)

    elif overlay_type == "red_tension":
        pulse = int(65 + 45 * math.sin(t * 7.5))
        for border in range(0, 75, 10):
            a = max(0, int(pulse * (1.0 - border / 75.0)))
            d.rectangle((border, border, SQUARE_SIZE - border, SQUARE_SIZE - border), outline=(255, 35, 35, a), width=10)

    elif overlay_type == "glow_ring":
        pulse = 0.5 + 0.5 * math.sin(t * 5.0)
        r = int(310 + 25 * pulse)
        cx, cy = SQUARE_SIZE // 2, SQUARE_SIZE // 2
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 215, 70, int(75 + 45 * pulse)), width=6)

    return Image.alpha_composite(rgba, ov).convert("RGB")


def _piano_voice(freq: float, age: float) -> float:
    """Warm electric-piano / Rhodes tone with soft harmonic decay."""
    if age < 0 or age > 1.8:
        return 0.0
    env = min(1.0, age / 0.012) * math.exp(-age * 2.6)
    return env * (
        0.65 * math.sin(2.0 * math.pi * freq * age)
        + 0.25 * math.sin(2.0 * math.pi * freq * 2.0 * age) * math.exp(-age * 4.5)
        + 0.10 * math.sin(2.0 * math.pi * freq * 3.0 * age) * math.exp(-age * 8.0)
    )


def generate_ambient_sfx_wav(out_wav: Path, duration: float, scenes, act_switches=None):
    """Synthesize a musical 3-act arpeggio BGM + pulse + scene-matched SFX cues."""
    sr = 44100
    n_samples = int(duration * sr)
    buf = [0.0] * n_samples

    t_act2 = act_switches[0] if act_switches and len(act_switches) >= 1 else duration * 0.45
    t_act3 = act_switches[1] if act_switches and len(act_switches) >= 2 else duration * 0.73

    # 96 BPM 8th-note chord arpeggios
    step_dur = 60.0 / 96.0 / 2.0  # 0.3125s per note
    act1_chords = [
        (146.83, 174.61, 220.00, 293.66),  # Dm
        (116.54, 146.83, 174.61, 233.08),  # Bb
        (130.81, 164.81, 196.00, 261.63),  # C
        (110.00, 130.81, 164.81, 220.00),  # Am
    ]
    act2_chords = [
        (130.81, 164.81, 196.00, 261.63),  # C
        (174.61, 220.00, 261.63, 349.23),  # F
        (196.00, 246.94, 293.66, 392.00),  # G
        (164.81, 196.00, 246.94, 329.63),  # Em
    ]
    act3_chords = [
        (110.00, 130.81, 164.81, 220.00),  # Am
        (174.61, 220.00, 261.63, 349.23),  # F
        (130.81, 164.81, 196.00, 261.63),  # C
        (98.00, 123.47, 146.83, 196.00),   # G
    ]

    total_steps = int(duration / step_dur) + 1
    rng = random.Random(42)

    for step in range(total_steps):
        t_note = step * step_dur
        if t_note >= duration:
            break
        if t_note < t_act2:
            chords = act1_chords
        elif t_note < t_act3:
            chords = act2_chords
        else:
            chords = act3_chords

        chord = chords[(step // 4) % len(chords)]
        freq = chord[step % len(chord)]
        root_freq = chord[0] * 0.5
        fade_out = min(1.0, max(0.0, (duration - t_note) / 2.0))

        start_i = int(t_note * sr)
        note_len = min(n_samples - start_i, int(1.3 * sr))
        for j in range(note_len):
            age = j / sr
            val = _piano_voice(freq, age) * 0.075 * fade_out
            if step % 4 == 0:
                val += math.sin(2.0 * math.pi * root_freq * age) * math.exp(-age * 2.2) * 0.065 * fade_out
            if step % 2 == 1 and j < int(0.035 * sr):
                # Soft brushed hi-hat tick
                hat_env = math.exp(-(age * 95.0))
                val += (rng.uniform(-1.0, 1.0) - rng.uniform(-1.0, 1.0)) * 0.015 * hat_env * fade_out
            buf[start_i + j] += val

    # Scene-matched SFX cues
    for sc in scenes:
        t_start = float(sc["start"])
        is_flash = bool(sc.get("flash", False))
        sfx = sc.get("sfx") or ("impact" if is_flash else "whoosh")
        if t_start <= 0.1:
            continue
        idx_start = int(t_start * sr)

        # Transition whoosh
        whoosh_len = int(0.18 * sr)
        prev = 0.0
        for j in range(-int(0.06 * sr), whoosh_len):
            pos = idx_start + j
            if 0 <= pos < n_samples:
                env = math.sin(math.pi * (j + int(0.06 * sr)) / (whoosh_len + int(0.06 * sr)))
                raw = rng.uniform(-1.0, 1.0)
                prev = 0.80 * prev + 0.20 * raw
                buf[pos] += prev * env * (0.15 if is_flash else 0.06)

        if sfx in ("impact", "crash"):
            thud_len = int((0.55 if sfx == "crash" else 0.30) * sr)
            for j in range(thud_len):
                pos = idx_start + j
                if 0 <= pos < n_samples:
                    tau = j / sr
                    f_drop = 105.0 * math.exp(-tau * 9.0) + 38.0
                    env = math.exp(-tau * (6.5 if sfx == "crash" else 10.5))
                    noise = rng.uniform(-0.35, 0.35) if sfx == "crash" else 0.0
                    buf[pos] += (math.sin(2.0 * math.pi * f_drop * tau) + noise) * env * 0.24

        elif sfx == "zap":
            zap_len = int(0.22 * sr)
            for j in range(zap_len):
                pos = idx_start + j
                if 0 <= pos < n_samples:
                    tau = j / sr
                    env = math.exp(-tau * 15.0)
                    crackle = math.sin(2.0 * math.pi * (1400 - 900 * tau) * tau) * 0.5 + rng.uniform(-0.6, 0.6)
                    buf[pos] += crackle * env * 0.14

        elif sfx == "snip":
            snip_len = int(0.14 * sr)
            for j in range(snip_len):
                pos = idx_start + j
                if 0 <= pos < n_samples:
                    tau = j / sr
                    env = math.exp(-tau * 28.0)
                    ring = math.sin(2.0 * math.pi * 2400 * tau) + math.sin(2.0 * math.pi * 3850 * tau)
                    buf[pos] += ring * env * 0.12

        elif sfx == "chime":
            chime_len = int(0.45 * sr)
            for j in range(chime_len):
                pos = idx_start + j
                if 0 <= pos < n_samples:
                    tau = j / sr
                    env = math.exp(-tau * 7.5)
                    buf[pos] += (math.sin(2.0 * math.pi * 880 * tau) + 0.4 * math.sin(2.0 * math.pi * 1760 * tau)) * env * 0.12

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        pcm = bytearray()
        for s in buf:
            clamped = max(-0.95, min(0.95, s))
            pcm.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(pcm))


def validate_project(config_path: Path) -> dict:
    """Validate project.json schema, audio file, and scene images before rendering."""
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    cfg_dir = config_path.parent
    errors = []

    for req in ("title_lines", "audio_path", "scenes_dir", "scenes", "phrases"):
        if req not in cfg:
            errors.append(f"Missing required field: {req}")

    if errors:
        return {"valid": False, "errors": errors}

    audio_path = Path(cfg["audio_path"])
    if not audio_path.is_absolute():
        audio_path = (cfg_dir / audio_path).resolve()
    if not audio_path.exists():
        errors.append(f"Audio file not found: {audio_path}")

    scenes_dir = Path(cfg["scenes_dir"])
    if not scenes_dir.is_absolute():
        scenes_dir = (cfg_dir / scenes_dir).resolve()
    if not scenes_dir.exists():
        errors.append(f"Scenes directory not found: {scenes_dir}")
    else:
        for idx, sc in enumerate(cfg["scenes"]):
            sp = scenes_dir / sc["file"]
            if not sp.exists():
                errors.append(f"Scene {idx + 1} missing: {sp}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "scene_count": len(cfg.get("scenes", [])),
        "phrase_count": len(cfg.get("phrases", [])),
        "audio_path": str(audio_path),
    }


def build_video(config_path: Path, output_path: Path, max_duration: float | None = None) -> dict:
    """Render the full 9:16 MP4 from a project.json configuration file."""
    check = validate_project(config_path)
    if not check["valid"]:
        raise ValueError(f"Invalid project config: {check['errors']}")

    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    cfg_dir = config_path.parent

    audio_path = Path(cfg["audio_path"])
    if not audio_path.is_absolute():
        audio_path = (cfg_dir / audio_path).resolve()

    scenes_dir = Path(cfg["scenes_dir"])
    if not scenes_dir.is_absolute():
        scenes_dir = (cfg_dir / scenes_dir).resolve()

    duration = float(cfg.get("duration") or get_duration(audio_path))
    if max_duration is not None:
        duration = min(duration, max_duration)

    bold_font = find_font(BOLD_FONT_CANDIDATES, cfg.get("bold_font"))
    sub_font_path = find_font(SUB_FONT_CANDIDATES, cfg.get("subtitle_font"))
    sub_font = ImageFont.truetype(sub_font_path, 60) if sub_font_path else ImageFont.load_default()
    pop_font = ImageFont.truetype(sub_font_path, 65) if sub_font_path else ImageFont.load_default()
    wm_font = ImageFont.truetype(sub_font_path, 28) if sub_font_path else ImageFont.load_default()

    scenes = cfg["scenes"]
    phrases = cfg["phrases"]
    watermark = cfg.get("watermark", "").strip()
    act_switches = cfg.get("act_switches")
    crop_badge = bool(cfg.get("crop_corner_badge", True))
    crf = int(cfg.get("crf", 22))

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        bgm_wav = tmp / "bgm_sfx_bed.wav"
        temp_video = tmp / "video_silent.mp4"

        custom_bgm = cfg.get("bgm_path")
        if custom_bgm:
            bgm_source = Path(custom_bgm)
            if not bgm_source.is_absolute():
                bgm_source = (cfg_dir / bgm_source).resolve()
        else:
            generate_ambient_sfx_wav(bgm_wav, duration, scenes, act_switches)
            bgm_source = bgm_wav

        scene_cache = load_scene_images(scenes, scenes_dir, crop_corner_badge=crop_badge)
        header_img = build_static_header(cfg["title_lines"], bold_font)
        chunks = build_word_chunks(phrases)

        total_frames = int(round(duration * FPS))
        ffmpeg_cmd = [
            "ffmpeg",
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}",
            "-r", str(FPS),
            "-i", "-",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            str(temp_video),
        ]
        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

        scene_idx = 0
        for f_idx in range(total_frames):
            t = f_idx / FPS
            while scene_idx < len(scenes) - 1 and t >= float(scenes[scene_idx]["end"]):
                scene_idx += 1

            sc = scenes[scene_idx]
            s_start, s_end = float(sc["start"]), float(sc["end"])
            t_local = max(0.0, t - s_start)
            mode = sc.get("motion", "zoom_in")
            is_flash = bool(sc.get("flash", False))
            is_punch = bool(sc.get("punch", False))
            progress = max(0.0, min(1.0, t_local / max(0.1, s_end - s_start)))

            canvas = Image.new("RGB", (W, H), BLACK)
            canvas.paste(header_img, (0, 0))

            patch = crop_animated_frame(
                scene_cache[sc["file"]],
                progress,
                mode,
                focal_box=sc.get("focal_box"),
                punch=is_punch,
                t_local=t_local,
            )
            patch = apply_comic_overlay(patch, sc.get("overlay"), t, progress)

            if is_flash and t_local < 0.08:
                alpha = 0.50 * (1.0 - t_local / 0.08)
                patch = Image.blend(patch, Image.new("RGB", (SQUARE_SIZE, SQUARE_SIZE), WHITE), alpha)

            canvas.paste(patch, (0, SQUARE_Y))

            if watermark:
                wd = ImageDraw.Draw(canvas)
                wb = wd.textbbox((0, 0), watermark, font=wm_font)
                wx = (W - (wb[2] - wb[0])) // 2
                wd.text((wx, SQUARE_Y + SQUARE_SIZE - 42), watermark, font=wm_font, fill=(235, 235, 235), stroke_width=3, stroke_fill=BLACK)

            draw_caption(canvas, t, chunks, sub_font, pop_font)
            proc.stdin.write(canvas.tobytes())

        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg silent video render failed")

        bgm_vol = float(cfg.get("bgm_volume", 0.90))
        mix_cmd = [
            "ffmpeg",
            "-y",
            "-i", str(temp_video),
            "-i", str(audio_path),
            "-i", str(bgm_source),
            "-filter_complex",
            f"[1:a]volume=1.20,aresample=44100[vo];"
            f"[2:a]volume={bgm_vol},aecho=0.8:0.75:45:0.22,aresample=44100[bed];"
            f"[vo][bed]amix=inputs=2:duration=first:dropout_transition=0,loudnorm=I=-16:TP=-1.5:LRA=7[aout]",
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            str(output_path),
        ]
        subprocess.run(mix_cmd, check=True)

    return {
        "output_path": str(output_path),
        "duration": round(duration, 3),
        "resolution": f"{W}x{H}",
        "fps": FPS,
        "frames": total_frames,
    }
