"""Clean 9:16 @sochozaratv-style sequential comic Short/Reel renderer (still full-frame images, zero effects)."""

import array
import hashlib
import json
import math
import re
import subprocess
import tempfile
import wave
from collections import OrderedDict, defaultdict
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

BOLD_FONT_CANDIDATES = [
    "/system/fonts/BarlowSemiCondensed-ExtraBold.ttf",
    "/system/fonts/Roboto-Bold.ttf",
    "/system/fonts/DroidSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]

SUB_FONT_CANDIDATES = [
    "/system/fonts/BarlowSemiCondensed-Bold.ttf",
    "/system/fonts/BarlowSemiCondensed-ExtraBold.ttf",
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
    """Render the clean top black header bar positioned tightly above the 1:1 artwork."""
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
    """Estimate spoken duration weight, expanding numeric tokens for accurate word timing."""
    clean = word.strip(".,?!-\"'")
    if re.fullmatch(r"\d{4}", clean):
        return 18.0
    if re.fullmatch(r"\d+", clean):
        return max(4.0, len(clean) * 3.8)
    pause_bonus = 2.2 if word and word[-1] in ".,?!" else 0.0
    return max(2.5, len(clean)) + pause_bonus


def build_word_chunks(phrases):
    """Distribute phrase durations across words and group into 1-3 word caption chunks."""
    chunks = []
    for item in phrases:
        t0, t1, text = float(item["start"]), float(item["end"]), item["text"]
        words = text.split()
        if not words:
            continue
        weights = [_spoken_weight(w) for w in words]
        total_w = sum(weights)
        dur = max(0.20, t1 - t0)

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


def _render_caption_group(frame: Image.Image, active_chunk, active_idx: int, sub_font: ImageFont.FreeTypeFont):
    """Draw a resolved word chunk onto frame with active word highlighted in Yellow."""
    draw = ImageDraw.Draw(frame)
    words = [g[0] for g in active_chunk]
    space_w = draw.textbbox((0, 0), " ", font=sub_font)[2]
    widths = [draw.textbbox((0, 0), w, font=sub_font)[2] for w in words]
    total_w = sum(widths) + space_w * (len(words) - 1)

    x = (W - total_w) // 2
    y = 1554
    for idx, (w, ww) in enumerate(zip(words, widths)):
        col = YELLOW if idx == active_idx else WHITE
        draw.text((x, y), w, font=sub_font, fill=col, stroke_width=4, stroke_fill=BLACK)
        x += ww + space_w


def _find_caption_state(t: float, chunks, chunk_ptr: int):
    """Advance chunk pointer monotonically and clamp hangover before next chunk starts."""
    n_chunks = len(chunks)
    while chunk_ptr < n_chunks:
        c_end = chunks[chunk_ptr][1]
        next_start = chunks[chunk_ptr + 1][0] if (chunk_ptr + 1) < n_chunks else float("inf")
        eff_end = min(c_end + 0.08, next_start - 1e-4)
        if t > eff_end:
            chunk_ptr += 1
        else:
            break
    if chunk_ptr < n_chunks:
        c_start, c_end, group = chunks[chunk_ptr]
        next_start = chunks[chunk_ptr + 1][0] if (chunk_ptr + 1) < n_chunks else float("inf")
        eff_end = min(c_end + 0.08, next_start - 1e-4)
        if c_start <= t <= eff_end:
            active_idx = len(group) - 1
            for idx, (_, _, we) in enumerate(group):
                if t <= we:
                    active_idx = idx
                    break
            return chunk_ptr, chunk_ptr, active_idx
    return chunk_ptr, None, None


def draw_caption(frame: Image.Image, t: float, chunks, sub_font: ImageFont.FreeTypeFont):
    """Draw clean steady word-by-word captions (Yellow active word, White others) without pop/bounce."""
    _, c_idx, active_idx = _find_caption_state(t, chunks, 0)
    if c_idx is not None:
        _render_caption_group(frame, chunks[c_idx][2], active_idx, sub_font)


def load_scene_images(scenes, scenes_dir: Path):
    """Preload each 1:1 scene image full-frame at exact 1080x1080 (zero zoom, zero distortion)."""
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
        if iw != ih:
            side = min(iw, ih)
            left = (iw - side) // 2
            top = (ih - side) // 2
            im = im.crop((left, top, left + side, top + side))
        cache[fname] = im.resize((SQUARE_SIZE, SQUARE_SIZE), Image.Resampling.LANCZOS)
    return cache


def _piano_voice(freq: float, age: float) -> float:
    """Soft warm electric-piano tone."""
    if age < 0 or age > 1.8:
        return 0.0
    env = min(1.0, age / 0.015) * math.exp(-age * 2.5)
    return env * (
        0.70 * math.sin(2.0 * math.pi * freq * age)
        + 0.22 * math.sin(2.0 * math.pi * freq * 2.0 * age) * math.exp(-age * 4.5)
        + 0.08 * math.sin(2.0 * math.pi * freq * 3.0 * age) * math.exp(-age * 8.0)
    )


def generate_clean_bgm_wav(
    out_wav: Path,
    duration: float,
    act_switches=None,
    seamless_loop: bool = True,
):
    """Synthesize a clean 3-act background music bed using pitch-table caching (~15x faster)."""
    sr = 22050
    n_samples = int(duration * sr)
    buf = [0.0] * n_samples

    t_act2 = act_switches[0] if act_switches and len(act_switches) >= 1 else duration * 0.45
    t_act3 = act_switches[1] if act_switches and len(act_switches) >= 2 else duration * 0.73

    step_dur = 60.0 / 92.0 / 2.0
    act1_chords = [
        (146.83, 174.61, 220.00, 293.66),
        (116.54, 146.83, 174.61, 233.08),
        (130.81, 164.81, 196.00, 261.63),
        (110.00, 130.81, 164.81, 220.00),
    ]
    act2_chords = [
        (130.81, 164.81, 196.00, 261.63),
        (174.61, 220.00, 261.63, 349.23),
        (196.00, 246.94, 293.66, 392.00),
        (164.81, 196.00, 246.94, 329.63),
    ]
    act3_chords = [
        (110.00, 130.81, 164.81, 220.00),
        (174.61, 220.00, 261.63, 349.23),
        (130.81, 164.81, 196.00, 261.63),
        (98.00, 123.47, 146.83, 196.00),
    ]

    tau = 2.0 * math.pi
    note_max_len = int(1.05 * sr)
    note_cache = {}

    def _get_note_wave(freq: float, root_freq: float | None):
        key = (freq, root_freq)
        cached = note_cache.get(key)
        if cached is not None:
            return cached
        wave_arr = [0.0] * note_max_len
        for j in range(note_max_len):
            age = j / sr
            val = _piano_voice(freq, age) * 0.055
            if root_freq is not None:
                val += math.sin(tau * root_freq * age) * math.exp(-age * 2.2) * 0.045
            wave_arr[j] = val
        note_cache[key] = wave_arr
        return wave_arr

    total_steps = int(duration / step_dur) + 1
    for step in range(total_steps):
        t_note = step * step_dur
        if t_note >= duration:
            break
        chords = act1_chords if t_note < t_act2 else (act2_chords if t_note < t_act3 else act3_chords)
        chord = chords[(step // 4) % len(chords)]
        freq = chord[step % len(chord)]
        root_freq = chord[0] * 0.5 if step % 4 == 0 else None
        fade_out = 1.0 if seamless_loop else min(1.0, max(0.0, (duration - t_note) / 2.0))
        note_wave = _get_note_wave(freq, root_freq)

        start_i = int(t_note * sr)
        if seamless_loop and n_samples > 0:
            for j in range(note_max_len):
                buf[(start_i + j) % n_samples] += note_wave[j]
        else:
            mix_len = min(n_samples - start_i, note_max_len)
            for j in range(mix_len):
                buf[start_i + j] += note_wave[j] * fade_out

    pcm = array.array("h", (int(max(-0.95, min(0.95, s)) * 32767) for s in buf))
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def validate_project(config_path: Path) -> dict:
    """Validate project.json schema, audio file, scene images, and clean sequential pacing."""
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    cfg_dir = config_path.parent
    errors = []
    warnings = []

    for req in ("title_lines", "audio_path", "scenes_dir", "scenes", "phrases"):
        if req not in cfg:
            errors.append(f"Missing required field: {req}")

    if errors:
        return {"valid": False, "errors": errors, "warnings": warnings}

    audio_path = Path(cfg["audio_path"])
    if not audio_path.is_absolute():
        audio_path = (cfg_dir / audio_path).resolve()
    audio_dur = None
    if not audio_path.exists():
        errors.append(f"Audio file not found: {audio_path}")
    else:
        try:
            audio_dur = get_duration(audio_path)
        except Exception:
            audio_dur = None

    scenes_dir = Path(cfg["scenes_dir"])
    if not scenes_dir.is_absolute():
        scenes_dir = (cfg_dir / scenes_dir).resolve()

    legacy_keys = {"motion", "overlay", "focal_box", "punch", "sfx"}
    found_legacy = set()
    durations = []
    file_uses: dict[str, list[int]] = defaultdict(list)
    digest_files: dict[str, list[str]] = defaultdict(list)
    hashed_paths: set[str] = set()

    if not scenes_dir.exists():
        errors.append(f"Scenes directory not found: {scenes_dir}")
    elif not cfg["scenes"]:
        errors.append("Scenes list cannot be empty.")
    else:
        for idx, sc in enumerate(cfg["scenes"]):
            fname = sc["file"]
            file_uses[fname].append(idx + 1)
            sp = scenes_dir / fname
            if not sp.exists():
                errors.append(f"Scene {idx + 1} missing: {sp}")
            elif fname not in hashed_paths:
                hashed_paths.add(fname)
                digest = hashlib.sha256(sp.read_bytes()).hexdigest()
                digest_files[digest].append(fname)
            found_legacy.update(k for k in legacy_keys if k in sc)
            dur = float(sc["end"]) - float(sc["start"])
            if dur <= 0:
                errors.append(f"Scene {idx + 1} has non-positive duration ({dur:.3f}s)")
            durations.append(dur)

        for fname, cut_nums in file_uses.items():
            if len(cut_nums) > 1:
                errors.append(
                    f"Duplicate scene image '{fname}' reused {len(cut_nums)} times (cuts {cut_nums}). "
                    "Every cut MUST use a unique image — never repeat or ping-pong scene frames."
                )

        for files_with_hash in digest_files.values():
            if len(files_with_hash) > 1:
                errors.append(
                    f"Identical image content shared by multiple scene files ({files_with_hash}). "
                    "Every cut MUST have distinct artwork."
                )

    if found_legacy:
        warnings.append(
            f"Deprecated effect keys ignored by clean renderer: {sorted(found_legacy)}. "
            "Use sequential in-art keyframes instead of video motion/overlays."
        )

    slow_count = sum(1 for d in durations if d > 1.2)
    if slow_count:
        warnings.append(
            f"{slow_count} scene(s) hold longer than 1.2s (max {max(durations):.2f}s). "
            "Split long holds into 0.4s-0.85s continuous keyframes for smooth pacing."
        )

    # Audio-visual and caption sync audit
    scenes = cfg.get("scenes", [])
    phrases = cfg.get("phrases", [])
    overlap_scenes = 0
    gap_scenes = 0
    for idx in range(1, len(scenes)):
        prev_end = float(scenes[idx - 1]["end"])
        cur_start = float(scenes[idx]["start"])
        if cur_start < prev_end - 0.02:
            overlap_scenes += 1
        elif cur_start - prev_end > 0.05:
            gap_scenes += 1
    if overlap_scenes:
        errors.append(f"{overlap_scenes} overlapping scene timestamp transition(s) detected (next start < prev end).")
    if gap_scenes:
        warnings.append(f"{gap_scenes} visual timeline gap(s) > 0.05s between adjacent scenes.")

    for idx, ph in enumerate(phrases):
        ps, pe = float(ph["start"]), float(ph["end"])
        if pe <= ps:
            errors.append(f"Phrase {idx + 1} has non-positive duration ({ps:.3f}s..{pe:.3f}s).")
        if idx > 0 and ps < float(phrases[idx - 1]["end"]) - 0.02:
            warnings.append(f"Phrase {idx + 1} overlaps Phrase {idx} ({ps:.3f}s < {float(phrases[idx - 1]['end']):.3f}s).")

    cross_phrase_bleed_cuts = 0
    for sc in scenes:
        ss, se = float(sc["start"]), float(sc["end"])
        for ph in phrases[1:]:
            ps = float(ph["start"])
            if ss + 0.12 < ps < se - 0.12:
                cross_phrase_bleed_cuts += 1
                break
    if cross_phrase_bleed_cuts:
        warnings.append(
            f"{cross_phrase_bleed_cuts} scene cut(s) bleed across a spoken phrase boundary (>0.12s). "
            "Re-align scenes with script-aware plan_continuity/scaffold so visuals switch cleanly on spoken boundaries."
        )

    cfg_dur = cfg.get("duration")
    if audio_dur is not None:
        if cfg_dur is not None and float(cfg_dur) < audio_dur - 0.25:
            warnings.append(
                f"Configured duration ({float(cfg_dur):.3f}s) is shorter than voiceover audio ({audio_dur:.3f}s), which can clip final words."
            )
        if scenes and float(scenes[-1]["end"]) < audio_dur - 0.35:
            warnings.append(
                f"Last scene ends at {float(scenes[-1]['end']):.3f}s before voiceover finishes ({audio_dur:.3f}s)."
            )

    stats = {}
    if durations:
        stats = {
            "min_scene_sec": round(min(durations), 3),
            "max_scene_sec": round(max(durations), 3),
            "avg_scene_sec": round(sum(durations) / len(durations), 3),
            "slow_scenes_over_1_2s": slow_count,
            "unique_scene_count": len(file_uses),
            "duplicate_scene_count": sum(1 for cuts in file_uses.values() if len(cuts) > 1),
            "cross_phrase_bleed_cuts": cross_phrase_bleed_cuts,
            "audio_duration_sec": audio_dur,
        }

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "scene_count": len(cfg.get("scenes", [])),
        "phrase_count": len(cfg.get("phrases", [])),
        "audio_path": str(audio_path),
        "stats": stats,
    }


def build_video(config_path: Path, output_path: Path, max_duration: float | None = None) -> dict:
    """Render a clean, effect-free sequential 9:16 MP4 from project.json."""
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

    audio_dur = get_duration(audio_path)
    cfg_dur = cfg.get("duration")
    if cfg_dur is None:
        duration = audio_dur
    else:
        duration = max(float(cfg_dur), audio_dur) if abs(audio_dur - float(cfg_dur)) <= 0.25 else float(cfg_dur)
    if max_duration is not None:
        duration = min(duration, max_duration)

    bold_font = find_font(BOLD_FONT_CANDIDATES, cfg.get("bold_font"))
    sub_font_path = find_font(SUB_FONT_CANDIDATES, cfg.get("subtitle_font"))
    sub_font = ImageFont.truetype(sub_font_path, 56) if sub_font_path else ImageFont.load_default()
    wm_font = ImageFont.truetype(sub_font_path, 28) if sub_font_path else ImageFont.load_default()

    active_scenes = [sc for sc in cfg["scenes"] if float(sc["start"]) < duration] or cfg["scenes"]
    phrases = cfg["phrases"]
    watermark = cfg.get("watermark", "").strip()
    act_switches = cfg.get("act_switches")
    seamless_loop = bool(cfg.get("seamless_loop", True))
    crf = int(cfg.get("crf", 22))
    preset = str(cfg.get("preset", "veryfast"))

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        bgm_wav = tmp / "bgm_clean.wav"
        temp_video = tmp / "video_silent.mp4"

        custom_bgm = cfg.get("bgm_path")
        if custom_bgm:
            bgm_source = Path(custom_bgm)
            if not bgm_source.is_absolute():
                bgm_source = (cfg_dir / bgm_source).resolve()
        else:
            generate_clean_bgm_wav(bgm_wav, duration, act_switches, seamless_loop=seamless_loop)
            bgm_source = bgm_wav

        scene_cache = load_scene_images(active_scenes, scenes_dir)
        if watermark:
            for fname, sq in scene_cache.items():
                wd = ImageDraw.Draw(sq)
                wb = wd.textbbox((0, 0), watermark, font=wm_font)
                wx = (SQUARE_SIZE - (wb[2] - wb[0])) // 2
                wd.text((wx, SQUARE_SIZE - 42), watermark, font=wm_font, fill=(235, 235, 235), stroke_width=3, stroke_fill=BLACK)

        header_img = build_static_header(cfg["title_lines"], bold_font)
        base_tpl = Image.new("RGB", (W, H), BLACK)
        base_tpl.paste(header_img, (0, 0))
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
            "-preset", preset,
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            str(temp_video),
        ]
        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

        # Bounded LRU state cache (<= 4 frames ~= 24 MB RAM) skips redundant PIL draws across identical frames
        frame_cache: OrderedDict[tuple, bytes] = OrderedDict()
        scene_idx = 0
        chunk_ptr = 0
        for f_idx in range(total_frames):
            t = f_idx / FPS
            while scene_idx < len(active_scenes) - 1 and t >= float(active_scenes[scene_idx]["end"]):
                scene_idx += 1

            sc_file = active_scenes[scene_idx]["file"]
            chunk_ptr, c_idx, w_idx = _find_caption_state(t, chunks, chunk_ptr)
            state_key = (sc_file, c_idx, w_idx)

            raw = frame_cache.get(state_key)
            if raw is None:
                canvas = base_tpl.copy()
                canvas.paste(scene_cache[sc_file], (0, SQUARE_Y))
                if c_idx is not None:
                    _render_caption_group(canvas, chunks[c_idx][2], w_idx, sub_font)
                raw = canvas.tobytes()
                frame_cache[state_key] = raw
                if len(frame_cache) > 4:
                    frame_cache.popitem(last=False)
            else:
                frame_cache.move_to_end(state_key)

            proc.stdin.write(raw)

        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg silent video render failed")

        bgm_vol = float(cfg.get("bgm_volume", 0.65))
        mix_cmd = [
            "ffmpeg",
            "-y",
            "-i", str(temp_video),
            "-i", str(audio_path),
            "-i", str(bgm_source),
            "-filter_complex",
            f"[1:a]volume=1.20,aresample=44100:async=1[vo];"
            f"[2:a]volume={bgm_vol},aecho=0.8:0.75:45:0.20,aresample=44100[bed];"
            f"[vo][bed]amix=inputs=2:duration=first:dropout_transition=0,loudnorm=I=-16:TP=-1.5:LRA=7[aout]",
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", f"{total_frames / FPS:.3f}",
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
