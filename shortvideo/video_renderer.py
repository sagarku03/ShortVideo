"""Clean 9:16 @SochWhatIf 3:4 comic Short/Reel renderer (panel-only micro-motion, IG/FB/YT 35% safe-zone captions & SFX)."""

import array
import concurrent.futures
import gc
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from collections import OrderedDict, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, features as _pil_features

from .audio_analysis import build_speech_gap_duck_filter, get_duration
from .channel_compliance_audit import BGM_MOODS, CAPTION_STYLES, LAYOUT_THEMES
from .publish_bundle import build_cover_frame, build_publish_pack, generate_srt_from_phrases
from .image_quality_check import audit_visual_assets, trim_uniform_outer_border
from .sound_effects import build_bgm_silence_vacuum_filter, build_voice_fx_filter, resolve_sfx_clips
from .watermark_remover import is_watermark_cleaned

_FONT_TLS = threading.local()

QUALITY_PRESETS: dict[str, tuple[int, int]] = {
    "720p": (720, 1280),
    "1080p": (1080, 1920),
    "1080p_hq": (1080, 1920),
    "2k": (1440, 2560),
    "4k": (2160, 3840),
}
DEFAULT_QUALITY = "2k"
W, H = QUALITY_PRESETS[DEFAULT_QUALITY]
FPS = 60
SQUARE_SIZE = 1440
SQUARE_Y = 460
SAFE_TEXT_MAX_W = 1080
SAFE_RIGHT_BOUND = 1193
DEFAULT_DOWNLOADS_DIR = Path("/sdcard/Download/ShortVideos")
_HAS_RAQM = bool(hasattr(ImageFont, "Layout") and _pil_features.check("raqm"))


def _even(value: float | int) -> int:
    return max(2, (int(round(value)) // 2) * 2)


def get_default_output_dir() -> Path:
    """Return mobile Download/ShortVideos folder on Android (or ~/ShortVideos on desktop CI)."""
    sdcard_dl = Path("/sdcard/Download")
    target = DEFAULT_DOWNLOADS_DIR if sdcard_dl.is_dir() else (Path.home() / "ShortVideos")
    target.mkdir(parents=True, exist_ok=True)
    return target


def _slugify_output_name(cfg: dict | None, config_path: Path) -> str:
    parts = []
    for row in (cfg or {}).get("title_lines") or []:
        if isinstance(row, list):
            parts.append("".join(str(t.get("text", "")) for t in row if isinstance(t, dict) and t.get("type", "text") == "text"))
        elif isinstance(row, str):
            parts.append(row)
    raw = " ".join(parts).strip() or config_path.parent.name or config_path.stem
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", raw).strip("_").lower()[:64]
    return slug or "shortvideo"


def resolve_render_output_path(
    config_path: Path,
    output_path: str | Path | None = None,
    cfg: dict | None = None,
    overwrite_policy: str | None = None,
) -> Path:
    """Resolve rendered MP4 path with optional overwrite protection ('overwrite', 'auto_increment', 'fail_if_exists')."""
    if cfg is None and config_path.exists():
        try:
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    policy = str(overwrite_policy or (cfg or {}).get("overwrite_policy") or "overwrite").strip().lower()
    if output_path is not None and str(output_path).strip():
        raw_p = Path(output_path)
        target = raw_p if raw_p.is_absolute() else (get_default_output_dir() / raw_p.name)
    else:
        target = get_default_output_dir() / f"{_slugify_output_name(cfg, config_path)}.mp4"

    if policy == "fail_if_exists" and target.exists():
        raise FileExistsError(f"Output already exists and overwrite_policy='fail_if_exists': {target}")
    if policy == "auto_increment" and target.exists():
        stem, suffix = target.stem, target.suffix or ".mp4"
        idx = 2
        while True:
            cand = target.with_name(f"{stem}_v{idx}{suffix}")
            if not cand.exists():
                return cand
            idx += 1
    return target


def resolve_video_profile(
    cfg: dict | None = None,
    quality_override: str | None = None,
    fps_override: int | None = None,
) -> dict:
    """Resolve canvas dimensions, scaling multiplier, FPS (default 60), and CRF for 720p/1080p/2k/4k."""
    c = cfg or {}
    q_raw = str(quality_override or c.get("quality") or DEFAULT_QUALITY).strip().lower()
    if q_raw not in QUALITY_PRESETS:
        q_raw = DEFAULT_QUALITY
    width, height = QUALITY_PRESETS[q_raw]
    scale = width / 1080.0
    fps = int(fps_override if fps_override is not None else c.get("fps", FPS))
    fps = max(24, min(60, fps))
    default_crf = 18 if q_raw in ("2k", "4k", "1080p_hq") else 22
    crf = int(c.get("crf", default_crf))
    return {
        "quality": q_raw,
        "width": width,
        "height": height,
        "scale": scale,
        "fps": fps,
        "crf": crf,
    }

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

_REPO_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

DEVANAGARI_FONT_CANDIDATES = [
    "/system/fonts/NotoSansDevanagari-VF.ttf",
    "/system/fonts/NotoSansDevanagariUI-VF.ttf",
    "/system/fonts/NotoSansDevanagari-Bold.ttf",
    "/system/fonts/NotoSansDevanagari-Regular.ttf",
    "/system/fonts/NotoSerifDevanagari-VF.ttf",
    "/system/fonts/KohinoorDevanagari-Bold.otf",
    str(_REPO_FONTS_DIR / "NotoSansDevanagari-VF.ttf"),
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
]


def _yield_mobile_heartbeat(frame_idx: int, yield_every: int = 24, gc_every: int = 240) -> None:
    """Micro-yield GIL & run periodic GC so Termux/Android MCP servers stay responsive and RAM stays flat."""
    if yield_every > 0 and (frame_idx + 1) % yield_every == 0:
        time.sleep(0.001)
    if gc_every > 0 and (frame_idx + 1) % gc_every == 0:
        gc.collect()


def find_font(candidates, custom_path=None):
    """Return the first existing font path from custom_path or system candidates."""
    if custom_path and Path(custom_path).exists():
        return custom_path
    for p in candidates:
        if Path(p).exists():
            return p
    return None


_BUNDLED_NOTO_DIR = Path(__file__).resolve().parent / "assets" / "noto_emojis"
_NOTO_CACHE_DIR = Path.home() / ".cache" / "shortvideo" / "noto_emojis"
_NOTO_MEM_CACHE: dict[str, Image.Image] = {}


def _emoji_codepoint_candidates(emoji_char: str) -> list[str]:
    """Build candidate hex codepoint slugs matching Google Noto Emoji CDN naming."""
    full = "_".join(f"{ord(c):x}" for c in emoji_char)
    no_fe0f = "_".join(f"{ord(c):x}" for c in emoji_char if ord(c) != 0xFE0F)
    out = [full]
    if no_fe0f and no_fe0f not in out:
        out.append(no_fe0f)
    return out


def _fetch_google_noto_emoji(emoji_char: str) -> Image.Image | None:
    """Resolve authentic 512px Google Noto Color Emoji PNG from bundle, disk cache, or Google CDN."""
    if not emoji_char:
        return None
    cached = _NOTO_MEM_CACHE.get(emoji_char)
    if cached is not None:
        return cached

    cands = _emoji_codepoint_candidates(emoji_char)
    for base_dir in (_BUNDLED_NOTO_DIR, _NOTO_CACHE_DIR):
        for cp in cands:
            p = base_dir / f"{cp}.png"
            if p.exists():
                try:
                    with Image.open(p) as im:
                        rgba = im.convert("RGBA")
                    _NOTO_MEM_CACHE[emoji_char] = rgba
                    return rgba
                except Exception:
                    pass

    _NOTO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for cp in cands:
        url = f"https://fonts.gstatic.com/s/e/notoemoji/latest/{cp}/512.png"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    raw = resp.read()
                    dest = _NOTO_CACHE_DIR / f"{cp}.png"
                    dest.write_bytes(raw)
                    with Image.open(dest) as im:
                        rgba = im.convert("RGBA")
                    _NOTO_MEM_CACHE[emoji_char] = rgba
                    return rgba
        except Exception:
            continue
    return None


def render_vector_emoji(emoji_char: str, target_h: int) -> Image.Image:
    """Render official Google Noto Color Emoji PNG cleanly at target_h with system NotoColorEmoji fallback."""
    img = _fetch_google_noto_emoji(emoji_char)
    if img is None:
        sz = max(64, target_h * 4)
        img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        candidates = ["/system/fonts/NotoColorEmojiFlags.ttf"] if any(0x1F1E6 <= ord(c) <= 0x1F1FF for c in emoji_char) else []
        candidates.extend(EMOJI_FONT_CANDIDATES)
        efont_path = find_font(candidates)
        if efont_path:
            try:
                efont = ImageFont.truetype(efont_path, 109)
                tmp = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
                ImageDraw.Draw(tmp).text((10, 10), emoji_char, font=efont, embedded_color=True)
                if tmp.getbbox():
                    img = tmp
            except Exception:
                pass
    else:
        img = img.copy()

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


_INLINE_EMOJI_CHARS = ("⚡", "💀", "🔥", "💡", "⚠️", "⚠", "👊", "🧠", "✅", "❌")
_HEADER_ACRONYMS = frozenset({
    "AI", "UPI", "ISRO", "NASA", "US", "UK", "USA", "UN", "ICU", "ATM", "ATMS",
    "AQI", "DNA", "TV", "VR", "GDP", "CEO", "2D", "3D", "2K", "4K", "5G", "7G",
})


def _smart_title_case(text: str) -> str:
    """Convert shouting ALL-CAPS ASCII strings to natural mixed Title Case while preserving acronyms & mixed strings."""
    s = str(text or "")
    alpha = [c for c in s if c.isascii() and c.isalpha()]
    if len(alpha) < 3 or any(c.islower() for c in alpha):
        return s

    words_out: list[str] = []
    for tok in s.split():
        bare = re.sub(r"^[^A-Za-z0-9/]+|[^A-Za-z0-9/]+$", "", tok)
        base_acr = bare.split("'")[0].upper()
        if base_acr in _HEADER_ACRONYMS:
            # Preserve acronym upper while fixing trailing possessive like ATM'S -> ATM's
            fixed = re.sub(r"'S\b", "'s", tok)
            words_out.append(fixed)
        else:
            conv = re.sub(r"[A-Za-z]+", lambda m: m.group(0).capitalize(), tok)
            conv = re.sub(r"([A-Za-z])'([A-Z])\b", lambda m: f"{m.group(1)}'{m.group(2).lower()}", conv)
            words_out.append(conv)
    return " ".join(words_out)


_EMOJI_BMP_RANGE = r"\u231A-\u231B\u23E9-\u23FA\u2600-\u27BF\u2B05-\u2B07\u2B1B-\u2B1C\u2B50\u2B55"
_EMOJI_CORE_CLASS = rf"[\U0001F300-\U0001FAFF{_EMOJI_BMP_RANGE}]"
_INLINE_EMOJI_RE = re.compile(
    rf"([\U0001F1E6-\U0001F1FF]{{2}}|"
    rf"(?:{_EMOJI_CORE_CLASS}[\uFE0E\uFE0F]?(?:[\U0001F3FB-\U0001F3FF])?(?:\u200D{_EMOJI_CORE_CLASS}[\uFE0E\uFE0F]?)*))"
)


def _expand_header_tokens(tokens: list) -> list[dict]:
    """Split ANY inline Google Unicode emoji out of plain text tokens cleanly."""
    expanded: list[dict] = []
    for tok in tokens:
        if not isinstance(tok, dict):
            continue
        if tok.get("type", "text") == "emoji":
            expanded.append(tok)
            continue
        txt = _smart_title_case(str(tok.get("text", "")))
        col = tok.get("color", "WHITE")
        parts = _INLINE_EMOJI_RE.split(txt)
        for part in parts:
            if not part:
                continue
            if _INLINE_EMOJI_RE.fullmatch(part):
                expanded.append({"type": "emoji", "text": part})
            else:
                expanded.append({"type": "text", "text": part, "color": col})
    return expanded


def build_static_header(
    title_lines,
    bold_font_path: str | None,
    theme: dict | None = None,
    header_h: int | None = None,
    header_kicker: str | None = None,
    kicker_font_path: str | None = None,
    width: int = W,
) -> Image.Image:
    """Render clean 2-line Title Case top header anchored close above the comic frame (no kicker clutter)."""
    scale = max(0.5, width / 1080.0)
    resolved_h = int(header_h) if header_h is not None else int(round(310 * scale))
    th = theme or LAYOUT_THEMES["cinema_dark"]
    bg_rgb = th["bg_rgb"]
    header = Image.new("RGB", (width, resolved_h), bg_rgb)
    draw = ImageDraw.Draw(header)
    min_top = int(round(88 * scale)) if resolved_h <= int(round(325 * scale)) else int(round(78 * scale))
    block_h = int(round(166 * scale))
    bottom_pad = int(round(24 * scale))
    base_top = max(min_top, resolved_h - block_h - bottom_pad)
    line_y = [base_top, base_top + int(round(86 * scale))] if len(title_lines) >= 2 else [base_top + int(round(68 * scale))]
    max_line_w = int(round(960 * scale))
    margin_x = int(round(48 * scale))

    for idx, raw_tokens in enumerate(title_lines[:2]):
        tokens = _expand_header_tokens(raw_tokens)
        has_dev = any(re.search(r"[\u0900-\u097f]", str(t.get("text", ""))) for t in tokens if t.get("type", "text") == "text")
        active_font_path = find_font(DEVANAGARI_FONT_CANDIDATES) if has_dev else bold_font_path
        active_font_path = active_font_path or bold_font_path
        text_kwargs = {"layout_engine": ImageFont.Layout.RAQM} if (has_dev and _HAS_RAQM) else {}

        font_sz = int(round(72 * scale))
        min_font_sz = int(round(48 * scale))
        step_sz = max(4, int(round(6 * scale)))
        while font_sz >= min_font_sz:
            font = ImageFont.truetype(active_font_path, font_sz, **text_kwargs) if active_font_path else ImageFont.load_default()
            total_w = 0
            rendered_parts = []
            for token in tokens:
                text = token["text"]
                kind = token.get("type", "text")
                if kind == "emoji":
                    em_img = render_vector_emoji(text, max(int(round(44 * scale)), font_sz - int(round(6 * scale))))
                    rendered_parts.append(("EMOJI", em_img, em_img.width))
                    total_w += em_img.width
                else:
                    cname = str(token.get("color", "WHITE")).upper()
                    if cname == "WHITE":
                        color = WHITE
                    elif cname == "YELLOW":
                        color = YELLOW
                    else:
                        color = parse_color(token.get("color", "WHITE"))
                        from .storyboard_planner import _wcag_on_black
                        if _wcag_on_black(color) < 5.5:
                            color = YELLOW
                    bbox = draw.textbbox((0, 0), text, font=font)
                    tw = bbox[2] - bbox[0]
                    rendered_parts.append(("TEXT", (text, color), tw))
                    total_w += tw
            if total_w <= max_line_w or not active_font_path:
                break
            font_sz -= step_sz

        x = max(margin_x, (width - total_w) // 2)
        y = line_y[idx]
        em_y_off = int(round(6 * scale))
        for kind, payload, pw in rendered_parts:
            if kind == "EMOJI":
                header.paste(payload, (x, y + em_y_off), payload)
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
    """Build 1-3 word caption chunks from exact word timestamps (or fallback acoustic weights)."""
    chunks = []
    for item in phrases:
        t0, t1, text = float(item["start"]), float(item["end"]), item["text"]
        explicit_words = item.get("words") if isinstance(item.get("words"), list) else None
        word_spans = []
        if explicit_words:
            for wobj in explicit_words:
                if not isinstance(wobj, dict):
                    continue
                w_tok = str(wobj.get("word", "")).strip()
                if not w_tok or not re.search(r"[A-Za-z0-9\u0900-\u097F]", w_tok):
                    continue
                ws = max(t0, float(wobj.get("start", t0)))
                we = max(ws + 0.02, float(wobj.get("end", ws + 0.05)))
                word_spans.append((w_tok, round(ws, 3), round(we, 3)))
        if not word_spans:
            words = [w for w in text.split() if re.search(r"[A-Za-z0-9\u0900-\u097F]", w)]
            if not words:
                continue
            weights = [_spoken_weight(w) for w in words]
            total_w = sum(weights)
            dur = max(0.20, t1 - t0)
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


def _render_caption_group(
    frame: Image.Image,
    active_chunk,
    active_idx: int,
    sub_font: ImageFont.FreeTypeFont,
    caption_style: str = "yellow_white",
    caption_y: int | None = None,
    sub_font_path: str | None = None,
):
    """Draw borderless safe-zone-clamped word chunks scaled to canvas width (1080p/2K/4K, Devanagari RAQM)."""
    draw = ImageDraw.Draw(frame)
    canvas_w = frame.width or W
    scale = max(0.5, canvas_w / 1080.0)
    resolved_cy = int(caption_y) if caption_y is not None else int(round(1558 * scale))
    cstyle = CAPTION_STYLES.get(caption_style, CAPTION_STYLES["yellow_white"])
    base_rgb = cstyle["base_rgb"]
    active_rgb = cstyle["active_rgb"]

    words = [g[0] for g in active_chunk]
    has_dev = any(re.search(r"[\u0900-\u097f]", w) for w in words)
    kw_raqm = {"layout_engine": ImageFont.Layout.RAQM} if (has_dev and _HAS_RAQM) else {}
    dev_cache = getattr(_FONT_TLS, "dev_font_path", None)
    if dev_cache is None:
        dev_cache = find_font(DEVANAGARI_FONT_CANDIDATES) or ""
        _FONT_TLS.dev_font_path = dev_cache
    use_path = (dev_cache if has_dev and dev_cache else None) or sub_font_path or getattr(sub_font, "path", None)

    safe_max_w = int(round(810 * scale))
    safe_right_bound = int(round(895 * scale))
    min_x = int(round(54 * scale))
    max_y = int(round(1660 * scale))
    stroke_w = max(3, int(round(5 * scale)))

    font_cache = getattr(_FONT_TLS, "fonts", None)
    if font_cache is None:
        font_cache = {}
        _FONT_TLS.fonts = font_cache

    active_font = sub_font
    space_w = int(round(14 * scale))
    widths: list[int] = []
    total_w = 0
    for base_sz in (54, 48, 42, 36):
        f_sz = int(round(base_sz * scale))
        if use_path and Path(str(use_path)).exists():
            fkey = (str(use_path), f_sz, bool(kw_raqm))
            active_font = font_cache.get(fkey)
            if active_font is None:
                active_font = ImageFont.truetype(str(use_path), f_sz, **kw_raqm)
                font_cache[fkey] = active_font
        space_w = draw.textbbox((0, 0), " ", font=active_font)[2]
        widths = [draw.textbbox((0, 0), w, font=active_font)[2] for w in words]
        total_w = sum(widths) + space_w * max(0, len(words) - 1)
        if total_w <= safe_max_w or not use_path:
            break

    # Center horizontally, clamped strictly clear of right-side icon rail, borderless outlined text
    is_rgba = frame.mode == "RGBA"
    outline_col = (0, 0, 0, 255) if is_rgba else BLACK
    x = max(min_x, min(safe_right_bound - total_w, (canvas_w - total_w) // 2))
    y = min(resolved_cy, max_y)
    for idx, (w, ww) in enumerate(zip(words, widths)):
        col = active_rgb if idx == active_idx else base_rgb
        fill_col = (col[0], col[1], col[2], 255) if is_rgba else col
        draw.text((x, y), w, font=active_font, fill=fill_col, stroke_width=stroke_w, stroke_fill=outline_col)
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


_HW_ENCODER_CANDIDATES = ("h264_nvenc", "h264_qsv", "h264_amf", "h264_mediacodec")
_ENCODER_PROBE_CACHE: dict[str, str] = {}
_FILTER_PROBE_CACHE: set[str] | None = None


def check_ffmpeg_filter(name: str) -> bool:
    """Return True if an FFmpeg filter is built into the local ffmpeg binary (cached)."""
    global _FILTER_PROBE_CACHE
    if _FILTER_PROBE_CACHE is None:
        try:
            out = subprocess.check_output(
                ["ffmpeg", "-hide_banner", "-filters"], text=True, stderr=subprocess.DEVNULL, timeout=8
            )
            parsed: set[str] = set()
            for line in out.splitlines():
                parts = line.strip().split()
                if len(parts) >= 3 and "->" in parts[2]:
                    parsed.add(parts[1])
            _FILTER_PROBE_CACHE = parsed
        except Exception:
            _FILTER_PROBE_CACHE = set()
    return name in _FILTER_PROBE_CACHE


def ffmpeg_preflight_info() -> dict:
    """Summarize cached ffmpeg/ffprobe availability, active H.264 encoder, and key filters."""
    return {
        "ffmpeg_path": shutil.which("ffmpeg"),
        "ffprobe_path": shutil.which("ffprobe"),
        "h264_encoder": detect_h264_encoder("auto"),
        "filters": {
            "sidechaincompress": check_ffmpeg_filter("sidechaincompress"),
            "loudnorm": check_ffmpeg_filter("loudnorm"),
            "blackdetect": check_ffmpeg_filter("blackdetect"),
            "eq": check_ffmpeg_filter("eq"),
        },
    }


def verify_rendered_video(
    mp4_path: Path,
    expected_width: int,
    expected_height: int,
    expected_fps: int,
    expected_duration: float,
) -> dict:
    """Run automated post-render ffprobe contract verification on codec, resolution, fps, BT.709, and A/V sync."""
    p = Path(mp4_path)
    if not p.exists() or p.stat().st_size <= 0:
        return {"verified": False, "errors": [f"Missing or empty rendered file: {p}"], "warnings": []}

    errors: list[str] = []
    warnings: list[str] = []
    try:
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)],
            text=True,
            timeout=15,
        )
        probe = json.loads(raw)
    except Exception as exc:
        return {"verified": False, "errors": [f"ffprobe failed on {p.name}: {exc}"], "warnings": []}

    streams = probe.get("streams") or []
    fmt = probe.get("format") or {}
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if not v_stream:
        errors.append("No video stream found in output MP4.")
    else:
        vw, vh = int(v_stream.get("width", 0)), int(v_stream.get("height", 0))
        if vw != expected_width or vh != expected_height:
            errors.append(f"Resolution mismatch: got {vw}x{vh}, expected {expected_width}x{expected_height}.")
        if v_stream.get("pix_fmt") != "yuv420p":
            warnings.append(f"Pixel format is {v_stream.get('pix_fmt')} (mobile-safest is yuv420p).")
        fps_raw = str(v_stream.get("r_frame_rate") or "0/1")
        try:
            num, den = fps_raw.split("/")
            actual_fps = round(float(num) / max(1.0, float(den)), 2)
        except Exception:
            actual_fps = 0.0
        if abs(actual_fps - expected_fps) > 1.5:
            warnings.append(f"FPS drift: got {actual_fps}, expected {expected_fps}.")
        if v_stream.get("color_space") and v_stream.get("color_space") != "bt709":
            warnings.append(f"Color space is {v_stream.get('color_space')}, expected bt709.")

    if not a_stream:
        errors.append("No audio stream found in output MP4.")
    else:
        if int(a_stream.get("channels", 0)) < 1:
            errors.append("Audio stream has 0 channels.")

    v_dur = float(v_stream.get("duration") or fmt.get("duration") or 0.0) if v_stream else 0.0
    a_dur = float(a_stream.get("duration") or fmt.get("duration") or 0.0) if a_stream else 0.0
    av_delta = abs(v_dur - a_dur)
    if v_dur > 0 and a_dur > 0 and av_delta > 0.85:
        warnings.append(f"Audio/video duration delta is {av_delta:.2f}s (v={v_dur:.2f}s, a={a_dur:.2f}s).")
    if expected_duration > 0 and abs(v_dur - expected_duration) > 1.0:
        warnings.append(f"Rendered video duration {v_dur:.2f}s diverges from target {expected_duration:.2f}s.")

    return {
        "verified": len(errors) == 0,
        "size_bytes": p.stat().st_size,
        "video_codec": (v_stream or {}).get("codec_name"),
        "audio_codec": (a_stream or {}).get("codec_name"),
        "resolution": f"{(v_stream or {}).get('width', 0)}x{(v_stream or {}).get('height', 0)}",
        "pix_fmt": (v_stream or {}).get("pix_fmt"),
        "color_space": (v_stream or {}).get("color_space"),
        "video_duration": round(v_dur, 3),
        "audio_duration": round(a_dur, 3),
        "av_sync_delta_sec": round(av_delta, 3),
        "errors": errors,
        "warnings": warnings,
    }


def detect_h264_encoder(preferred: str = "auto") -> str:
    """Detect fastest working H.264 encoder (probing hardware encoders and falling back safely to libx264)."""
    req = str(preferred or "auto").strip().lower()
    if req in ("libx264", "cpu"):
        return "libx264"
    if req != "auto":
        return req
    if "auto" in _ENCODER_PROBE_CACHE:
        return _ENCODER_PROBE_CACHE["auto"]

    try:
        listed = subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        _ENCODER_PROBE_CACHE["auto"] = "libx264"
        return "libx264"

    for enc in _HW_ENCODER_CANDIDATES:
        if enc not in listed:
            continue
        probe = subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=black:s=360x640:d=0.1:r=30", "-c:v", enc, "-pix_fmt", "yuv420p", "-f", "null", "-"],
            capture_output=True,
            check=False,
        )
        if probe.returncode == 0:
            _ENCODER_PROBE_CACHE["auto"] = enc
            return enc

    _ENCODER_PROBE_CACHE["auto"] = "libx264"
    return "libx264"


def _encoder_args(encoder: str, preset: str, crf: int, motion_mode: str = "subtle_drift", fps: int = FPS, width: int = W) -> list[str]:
    """Build encoder-specific FFmpeg video quality arguments matching mobile H.264 High@L5.1 + BT.709 specs."""
    gop = str(max(15, min(60, int(fps))))
    bt709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-g", gop]
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", str(crf), "-pix_fmt", "yuv420p", *bt709]
    if encoder == "h264_qsv":
        return ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", str(crf), "-pix_fmt", "yuv420p", *bt709]
    if encoder == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "balanced", "-pix_fmt", "yuv420p", *bt709]
    if encoder == "h264_mediacodec":
        mbps = "24M" if width >= 2160 else ("16M" if width >= 1440 else "10M")
        return ["-c:v", "h264_mediacodec", "-b:v", mbps, "-level", "5.1", "-pix_fmt", "yuv420p", *bt709]
    args = ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high", "-level:v", "5.1", "-bf", "2"]
    if motion_mode == "still":
        args.extend(["-tune", "stillimage"])
    args.extend(["-pix_fmt", "yuv420p", *bt709])
    return args


def load_scene_images(
    scenes,
    scenes_dir: Path,
    clean_corner_badge: bool = False,
    target_w: int = SQUARE_SIZE,
    target_h: int = SQUARE_SIZE,
):
    """Preload and resize unique scene images in parallel cleanly, skipping redundant already-cleaned badges."""
    from .google_flow_bridge import clean_ai_corner_badge

    unique_names: list[str] = []
    seen: set[str] = set()
    for sc in scenes:
        fname = sc["file"]
        if fname in seen:
            continue
        seen.add(fname)
        p = scenes_dir / fname
        if not p.exists():
            raise FileNotFoundError(f"Missing scene image: {p}")
        unique_names.append(fname)

    target_ratio = target_w / max(1, target_h)

    def _load_one(fname: str) -> tuple[str, Image.Image]:
        p = scenes_dir / fname
        with Image.open(p) as raw_im:
            im, _ = trim_uniform_outer_border(raw_im.convert("RGB"))
        if clean_corner_badge and not is_watermark_cleaned(scenes_dir, p):
            im, _ = clean_ai_corner_badge(im)
        iw, ih = im.size
        src_ratio = iw / max(1, ih)
        if abs(src_ratio - target_ratio) > 0.01:
            if src_ratio > target_ratio:
                new_w = max(1, int(round(ih * target_ratio)))
                left = (iw - new_w) // 2
                im = im.crop((left, 0, left + new_w, ih))
            else:
                new_h = max(1, int(round(iw / target_ratio)))
                top = (ih - new_h) // 2
                im = im.crop((0, top, iw, top + new_h))
        return fname, im.resize((target_w, target_h), Image.Resampling.LANCZOS)

    workers = min(4, max(1, os.cpu_count() or 2), max(1, len(unique_names)))
    if workers > 1 and len(unique_names) >= 3:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            items = list(pool.map(_load_one, unique_names))
    else:
        items = [_load_one(fn) for fn in unique_names]
    return dict(items)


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


def _synth_mood_note(freq: float, root_freq: float | None, age: float, mood: str) -> float:
    """Synthesize a single note sample sculpted by BGM mood preset."""
    tau = 2.0 * math.pi
    if mood == "urgent_pulse":
        env = min(1.0, age / 0.008) * math.exp(-age * 5.2)
        val = env * (0.62 * math.sin(tau * freq * age) + 0.25 * math.sin(tau * freq * 2.0 * age)) * 0.06
        if root_freq is not None:
            val += math.sin(tau * root_freq * age) * math.exp(-age * 4.0) * 0.065
        return val
    if mood == "cosmic_ambient":
        env = min(1.0, age / 0.14) * math.exp(-age * 1.4)
        val = env * (0.72 * math.sin(tau * freq * age) + 0.20 * math.sin(tau * freq * 1.5 * age)) * 0.055
        if root_freq is not None:
            val += math.sin(tau * root_freq * age) * math.exp(-age * 1.2) * 0.045
        return val
    if mood == "clockwork_mystery":
        env = min(1.0, age / 0.005) * math.exp(-age * 9.0)
        val = env * (0.75 * math.sin(tau * freq * age) + 0.25 * math.sin(tau * freq * 3.0 * age)) * 0.065
        if root_freq is not None:
            val += math.sin(tau * root_freq * age) * math.exp(-age * 4.5) * 0.055
        return val
    if mood == "dramatic_orchestral":
        env = min(1.0, age / 0.10) * math.exp(-age * 1.8)
        val = env * (0.60 * math.sin(tau * freq * age) + 0.30 * math.sin(tau * freq * 2.0 * age) + 0.10 * math.sin(tau * freq * 3.0 * age)) * 0.055
        if root_freq is not None:
            val += math.sin(tau * root_freq * age) * math.exp(-age * 1.5) * 0.06
        return val
    # Default: suspense_piano
    val = _piano_voice(freq, age) * 0.055
    if root_freq is not None:
        val += math.sin(tau * root_freq * age) * math.exp(-age * 2.2) * 0.045
    return val


_MOOD_CHORD_BANKS = {
    "suspense_piano": (
        92.0,
        [(146.83, 174.61, 220.00, 293.66), (116.54, 146.83, 174.61, 233.08), (130.81, 164.81, 196.00, 261.63), (110.00, 130.81, 164.81, 220.00)],
        [(130.81, 164.81, 196.00, 261.63), (174.61, 220.00, 261.63, 349.23), (196.00, 246.94, 293.66, 392.00), (164.81, 196.00, 246.94, 329.63)],
        [(110.00, 130.81, 164.81, 220.00), (174.61, 220.00, 261.63, 349.23), (130.81, 164.81, 196.00, 261.63), (98.00, 123.47, 146.83, 196.00)],
    ),
    "urgent_pulse": (
        118.0,
        [(164.81, 196.00, 246.94, 329.63), (146.83, 185.00, 220.00, 293.66), (130.81, 164.81, 196.00, 261.63), (123.47, 146.83, 185.00, 246.94)],
        [(164.81, 196.00, 246.94, 329.63), (196.00, 246.94, 293.66, 392.00), (220.00, 261.63, 329.63, 440.00), (185.00, 220.00, 277.18, 369.99)],
        [(196.00, 246.94, 293.66, 392.00), (164.81, 196.00, 246.94, 329.63), (146.83, 174.61, 220.00, 293.66), (123.47, 155.56, 185.00, 246.94)],
    ),
    "cosmic_ambient": (
        76.0,
        [(185.00, 220.00, 277.18, 369.99), (146.83, 185.00, 220.00, 293.66), (164.81, 207.65, 246.94, 329.63), (138.59, 164.81, 207.65, 277.18)],
        [(185.00, 220.00, 277.18, 369.99), (220.00, 277.18, 329.63, 440.00), (246.94, 293.66, 369.99, 493.88), (207.65, 246.94, 311.13, 415.30)],
        [(146.83, 185.00, 220.00, 293.66), (164.81, 207.65, 246.94, 329.63), (185.00, 220.00, 277.18, 369.99), (138.59, 164.81, 207.65, 277.18)],
    ),
    "clockwork_mystery": (
        104.0,
        [(130.81, 155.56, 196.00, 261.63), (116.54, 146.83, 174.61, 233.08), (103.83, 130.81, 155.56, 207.65), (98.00, 123.47, 146.83, 196.00)],
        [(155.56, 196.00, 233.08, 311.13), (174.61, 207.65, 261.63, 349.23), (196.00, 233.08, 293.66, 392.00), (146.83, 174.61, 220.00, 293.66)],
        [(130.81, 155.56, 196.00, 261.63), (103.83, 130.81, 155.56, 207.65), (116.54, 146.83, 174.61, 233.08), (98.00, 123.47, 146.83, 196.00)],
    ),
    "dramatic_orchestral": (
        86.0,
        [(110.00, 130.81, 164.81, 220.00), (87.31, 110.00, 130.81, 174.61), (98.00, 123.47, 146.83, 196.00), (82.41, 103.83, 123.47, 164.81)],
        [(130.81, 164.81, 196.00, 261.63), (146.83, 174.61, 220.00, 293.66), (164.81, 196.00, 246.94, 329.63), (146.83, 174.61, 220.00, 293.66)],
        [(174.61, 220.00, 261.63, 349.23), (130.81, 164.81, 196.00, 261.63), (110.00, 130.81, 164.81, 220.00), (98.00, 123.47, 146.83, 196.00)],
    ),
}


def generate_clean_bgm_wav(
    out_wav: Path,
    duration: float,
    act_switches=None,
    seamless_loop: bool = True,
    bgm_mood: str = "suspense_piano",
):
    """Synthesize a clean 3-act background music bed using mood-specific keys, tempos, and timbres."""
    sr = 22050
    n_samples = int(duration * sr)
    buf = [0.0] * n_samples

    mood = bgm_mood if bgm_mood in BGM_MOODS else "suspense_piano"
    bpm, act1_chords, act2_chords, act3_chords = _MOOD_CHORD_BANKS[mood]

    t_act2 = act_switches[0] if act_switches and len(act_switches) >= 1 else duration * 0.45
    t_act3 = act_switches[1] if act_switches and len(act_switches) >= 2 else duration * 0.73

    step_dur = 60.0 / bpm / 2.0
    note_max_len = int(1.05 * sr)
    note_cache = {}

    def _get_note_wave(freq: float, root_freq: float | None):
        key = (freq, root_freq, mood)
        cached = note_cache.get(key)
        if cached is not None:
            return cached
        wave_arr = [_synth_mood_note(freq, root_freq, j / sr, mood) for j in range(note_max_len)]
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

    # Pre-render Visual QA Guard: blank renders, 2x2 grids, non-2D drift & Google Flow provenance lock
    non_2d_files: list[str] = []
    if scenes_dir.exists() and cfg.get("scenes"):
        from .enforcement_gates import verify_flow_provenance

        scene_names = [sc["file"] for sc in cfg["scenes"]]
        prov = verify_flow_provenance(scenes_dir, scene_names)
        if not prov["valid"]:
            sample = ", ".join(prov["missing"][:8])
            errors.append(
                f"[NON_FLOW_IMAGE_BLOCKED] {len(prov['missing'])} scene(s) lack valid Google Flow provenance "
                f"in {prov['manifest_path']}: [{sample}]. Generate exclusively via Google Flow — "
                "NEVER invoke AntiGem image-generator subagent."
            )
        require_2d = not bool(cfg.get("allow_non_2d", False))
        vqa = audit_visual_assets(scenes_dir, scene_names, min_dim=256, require_2d=require_2d)
        errors.extend(vqa["errors"])
        warnings.extend(vqa["warnings"])
        non_2d_files = list(vqa.get("non_2d_files") or [])

    slow_count = sum(1 for d in durations if d > 3.5)
    if slow_count:
        warnings.append(
            f"{slow_count} scene(s) hold longer than 3.5s (max {max(durations):.2f}s). "
            "Split long static holds into 1.2s-2.5s readable keyframes for steady retention."
        )
    flash_count = sum(1 for d in durations if d < 0.85)
    if flash_count:
        warnings.append(
            f"{flash_count} scene(s) flash shorter than 0.85s (min {min(durations):.2f}s, below ~900ms working-memory consolidation). "
            "Aim for 1.2s-2.5s medium pacing (target 1.65s) so viewers absorb each illustration."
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
    trigger_locked_cuts = 0
    trigger_drift_warnings = 0
    for sc in scenes:
        ss, se = float(sc["start"]), float(sc["end"])
        if sc.get("trigger_word"):
            trigger_locked_cuts += 1
            if sc.get("trigger_time") is not None:
                drift = abs(ss - float(sc["trigger_time"]))
                if drift > 0.15:
                    trigger_drift_warnings += 1
        for ph in phrases[1:]:
            ps = float(ph["start"])
            if ss + 0.12 < ps < se - 0.12:
                cross_phrase_bleed_cuts += 1
                break
    if cross_phrase_bleed_cuts:
        warnings.append(
            f"{cross_phrase_bleed_cuts} scene cut(s) bleed across a spoken phrase boundary (>0.12s). "
            "Re-align scenes with script-aware plan-storyboard/create-project so visuals switch cleanly on spoken boundaries."
        )
    if trigger_drift_warnings:
        warnings.append(
            f"{trigger_drift_warnings} trigger-locked scene cut(s) drift >0.15s from trigger_time. "
            "Re-run plan-storyboard with exact word timestamps so visual cuts snap cleanly onto trigger onsets."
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
            "slow_scenes_over_3_5s": slow_count,
            "flash_scenes_under_0_85s": flash_count,
            "unique_scene_count": len(file_uses),
            "duplicate_scene_count": sum(1 for cuts in file_uses.values() if len(cuts) > 1),
            "non_2d_scenes": len(non_2d_files),
            "cross_phrase_bleed_cuts": cross_phrase_bleed_cuts,
            "trigger_locked_cuts": trigger_locked_cuts,
            "trigger_drift_warnings": trigger_drift_warnings,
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


def _to_android_canonical_path(path: Path) -> str:
    """Normalize /sdcard/... to /storage/emulated/0/... so Android MediaProvider recognizes URIs cleanly."""
    raw = str(path)
    if raw == "/sdcard" or raw.startswith("/sdcard/"):
        return "/storage/emulated/0" + raw[len("/sdcard"):]
    return raw


def _publish_media_copy(src: Path, dst: Path) -> None:
    """Stream a completed media file sequentially + fsync so Android FUSE triggers a clean MediaStore scan."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, "rb") as rf, open(dst, "wb") as wf:
        shutil.copyfileobj(rf, wf, length=1024 * 1024)
        wf.flush()
        os.fsync(wf.fileno())
    now = time.time()
    try:
        os.utime(dst, (now, now))
    except Exception:
        pass


def _scan_media_file(path: Path) -> dict:
    """Trigger Android MediaStore indexing via Termux:API (when functional) + Android broadcast fallback."""
    info = {"path": str(path), "termux_scan": False, "broadcast_sent": False}
    if not path.exists():
        return info
    canonical = _to_android_canonical_path(path)
    scanner = shutil.which("termux-media-scan")
    if scanner:
        try:
            proc = subprocess.run([scanner, canonical], capture_output=True, text=True, check=False, timeout=5)
            info["termux_scan"] = proc.returncode == 0
        except Exception:
            pass
    am_bin = shutil.which("am")
    if am_bin:
        try:
            subprocess.run(
                [
                    am_bin,
                    "broadcast",
                    "-a",
                    "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                    "-d",
                    f"file://{canonical}",
                ],
                capture_output=True,
                check=False,
                timeout=5,
            )
            info["broadcast_sent"] = True
        except Exception:
            pass
    return info


def _mirror_to_android_movies(src_mp4: Path, resolved_output: Path, cfg: dict) -> Path | None:
    """Mirror Download/ShortVideos MP4 into /sdcard/Movies/ShortVideos/ so OEM Albums & Video apps always index it."""
    if not bool(cfg.get("mirror_to_movies", True)):
        return None
    norm = _to_android_canonical_path(resolved_output)
    if not norm.startswith("/storage/emulated/0/Download/"):
        return None
    movies_root = Path("/sdcard/Movies")
    if not movies_root.is_dir():
        return None
    target = movies_root / "ShortVideos" / resolved_output.name
    if target.resolve() == resolved_output.resolve():
        return None
    _publish_media_copy(src_mp4, target)
    _scan_media_file(target)
    return target


def _save_rgba_pam(im: Image.Image, path: Path) -> None:
    """Write an uncompressed P7 RGB_ALPHA PAM frame for fast FFmpeg RGBA overlay compositing."""
    rgba = im if im.mode == "RGBA" else im.convert("RGBA")
    hdr = (
        f"P7\nWIDTH {rgba.width}\nHEIGHT {rgba.height}\nDEPTH 4\n"
        f"MAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n"
    ).encode("ascii")
    path.write_bytes(hdr + rgba.tobytes())


def _draw_translucent_watermark(
    canvas: Image.Image,
    watermark: str,
    wm_font: ImageFont.FreeTypeFont,
    wm_y: int,
    scale: float,
    panel_w: int,
) -> None:
    """Draw a subtle ~57%-opacity centered watermark stamp clear of bottom platform UI."""
    if not watermark:
        return
    wm_pad_x = int(round(24 * scale))
    wm_stroke = max(2, int(round(3 * scale)))
    if canvas.mode == "RGBA":
        wd = ImageDraw.Draw(canvas)
        wb = wd.textbbox((0, 0), watermark, font=wm_font)
        wx = max(wm_pad_x, min(panel_w - (wb[2] - wb[0]) - wm_pad_x, (panel_w - (wb[2] - wb[0])) // 2))
        wd.text((wx, wm_y), watermark, font=wm_font, fill=(242, 242, 242, 148), stroke_width=wm_stroke, stroke_fill=(0, 0, 0, 128))
        return
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    wb = od.textbbox((0, 0), watermark, font=wm_font)
    wx = max(wm_pad_x, min(panel_w - (wb[2] - wb[0]) - wm_pad_x, (panel_w - (wb[2] - wb[0])) // 2))
    od.text((wx, wm_y), watermark, font=wm_font, fill=(242, 242, 242, 148), stroke_width=wm_stroke, stroke_fill=(0, 0, 0, 128))
    merged = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    canvas.paste(merged)


def _pipe_silent_video(
    encoder: str,
    preset: str,
    crf: int,
    temp_video: Path,
    total_frames: int,
    active_scenes,
    base_tpl: Image.Image,
    scene_cache: dict,
    chunks,
    sub_font: ImageFont.FreeTypeFont,
    panel_x: int = 0,
    panel_y: int = 414,
    panel_w: int = W,
    panel_h: int = 1920,
    caption_style: str = "yellow_white",
    caption_y: int = 1664,
    sub_font_path: str | None = None,
    width: int = W,
    height: int = H,
    fps: int = FPS,
    motion_mode: str = "subtle_drift",
    watermark: str = "",
    wm_font: ImageFont.FreeTypeFont | None = None,
    wm_y: int = 1784,
):
    """Pipe rendered frames cleanly into FFmpeg silent video stream."""
    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}",
        "-r", str(fps),
        "-i", "-",
        *_encoder_args(encoder, preset, crf, motion_mode=motion_mode, fps=fps, width=width),
        str(temp_video),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    # Bounded LRU state cache (<= 4 frames) skips redundant PIL draws across identical frames
    frame_cache: OrderedDict[tuple, bytes] = OrderedDict()
    scene_idx = 0
    chunk_ptr = 0
    broken_pipe = False
    scale = max(0.5, width / 1080.0)
    for f_idx in range(total_frames):
        t = f_idx / fps
        while scene_idx < len(active_scenes) - 1 and t >= float(active_scenes[scene_idx]["end"]):
            scene_idx += 1

        sc_file = active_scenes[scene_idx]["file"]
        chunk_ptr, c_idx, w_idx = _find_caption_state(t, chunks, chunk_ptr)
        state_key = (sc_file, c_idx, w_idx)

        raw = frame_cache.get(state_key)
        if raw is None:
            canvas = base_tpl.copy()
            pan_im = scene_cache[sc_file]
            if pan_im.size != (panel_w, panel_h):
                lx = max(0, (pan_im.width - panel_w) // 2)
                ty = max(0, (pan_im.height - panel_h) // 2)
                pan_im = pan_im.crop((lx, ty, lx + panel_w, ty + panel_h))
            canvas.paste(pan_im, (panel_x, panel_y))
            if watermark and wm_font is not None:
                _draw_translucent_watermark(canvas, watermark, wm_font, wm_y, scale, panel_w)
            if c_idx is not None:
                _render_caption_group(
                    canvas, chunks[c_idx][2], w_idx, sub_font,
                    caption_style=caption_style, caption_y=caption_y, sub_font_path=sub_font_path,
                )
            raw = canvas.tobytes()
            frame_cache[state_key] = raw
            if len(frame_cache) > 4:
                frame_cache.popitem(last=False)
        else:
            frame_cache.move_to_end(state_key)

        try:
            proc.stdin.write(raw)
        except BrokenPipeError:
            broken_pipe = True
            break
        _yield_mobile_heartbeat(f_idx)

    try:
        proc.stdin.close()
    except Exception:
        pass
    err_txt = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0 or broken_pipe:
        raise RuntimeError(f"ffmpeg silent video render ({encoder}) failed: {err_txt[-300:]}")


def _parse_ffmpeg_progress_line(line: str, total_sec: float) -> float | None:
    """Parse FFmpeg -progress line (out_time_us or out_time=HH:MM:SS.xx) into seconds."""
    if total_sec <= 0:
        return None
    if line.startswith("out_time_us="):
        try:
            us = float(line.split("=", 1)[1].strip())
            return min(total_sec, max(0.0, us / 1e6))
        except ValueError:
            return None
    m = re.match(r"^out_time=(\d+):(\d+):(\d+(?:\.\d+)?)", line.strip())
    if m:
        sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        return min(total_sec, max(0.0, sec))
    return None


def _run_ffmpeg_with_progress(
    cmd: list[str],
    total_sec: float,
    stage: str = "ffmpeg",
    emit_stderr: bool = True,
) -> float:
    """Execute FFmpeg with -progress pipe:1 parsing and return final elapsed seconds."""
    prog_cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    proc = subprocess.Popen(prog_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    last_sec = 0.0
    next_pct = 25
    if proc.stdout:
        for line in proc.stdout:
            sec = _parse_ffmpeg_progress_line(line, total_sec)
            if sec is not None and sec > last_sec:
                last_sec = sec
                if emit_stderr and total_sec >= 5.0:
                    pct = int((last_sec / total_sec) * 100)
                    if pct >= next_pct:
                        print(f"[shortvideo:{stage}] {min(100, pct)}% ({last_sec:.1f}s/{total_sec:.1f}s)", file=sys.stderr, flush=True)
                        next_pct = ((pct // 25) + 1) * 25
    err_txt = proc.stderr.read() if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        raise subprocess.CalledProcessError(rc, prog_cmd, output="", stderr=err_txt)
    return round(last_sec, 3)


def _make_parabolic_loop_bgm(bgm_source: Path, out_wav: Path, duration: float, seam_sec: float = 0.25) -> Path:
    """Apply zero-click FFmpeg parabolic acrossfade loop wrap from tail overrun onto start."""
    seam = min(max(0.06, seam_sec), max(0.06, duration * 0.18))
    fc = (
        f"[0:a]aresample=48000,asplit=2[a1][a2];"
        f"[a1]atrim=start={duration:.6f}:duration={seam:.6f},asetpts=PTS-STARTPTS[tail];"
        f"[a2]atrim=start=0:duration={duration:.6f},asetpts=PTS-STARTPTS[body];"
        f"[tail][body]acrossfade=d={seam:.6f}:c1=par:c2=par[bgm_loop]"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-stream_loop", "-1",
        "-i", str(bgm_source),
        "-filter_complex", fc,
        "-map", "[bgm_loop]",
        "-ar", "48000",
        "-ac", "2",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 44:
        return out_wav
    return bgm_source


def _concat_silent_video(
    encoder: str,
    preset: str,
    crf: int,
    tmp_dir: Path,
    temp_video: Path,
    total_frames: int,
    active_scenes,
    base_tpl: Image.Image,
    scene_cache: dict,
    chunks,
    sub_font: ImageFont.FreeTypeFont,
    panel_x: int = 0,
    panel_y: int = 414,
    panel_w: int = W,
    panel_h: int = 1920,
    caption_style: str = "yellow_white",
    caption_y: int = 1664,
    sub_font_path: str | None = None,
    motion_mode: str = "subtle_drift",
    seamless_loop: bool = True,
    loop_seam_sec: float = 0.15,
    width: int = W,
    height: int = H,
    fps: int = FPS,
    watermark: str = "",
    wm_font: ImageFont.FreeTypeFont | None = None,
    wm_y: int = 1784,
) -> tuple[int, int]:
    """Render panel-only micro-motion (rock-steady header/captions/watermark) or fast static PPM concat via FFmpeg."""
    seg_dir = tmp_dir / "concat_segs"
    seg_dir.mkdir(parents=True, exist_ok=True)
    scale = max(0.5, width / 1080.0)
    dur_sec = total_frames / fps

    first_sc_file = active_scenes[0]["file"] if active_scenes else None
    last_sc_file = active_scenes[-1]["file"] if active_scenes else None
    can_seam = (
        seamless_loop
        and loop_seam_sec > 0.0
        and first_sc_file
        and last_sc_file
        and first_sc_file != last_sc_file
        and total_frames >= int(round(fps * 1.2))
    )
    seam_frames = max(2, min(int(round(loop_seam_sec * fps)), max(2, total_frames // 8))) if can_seam else 0

    if motion_mode == "subtle_drift":
        bg_hdr_png = tmp_dir / "bg_header.png"
        base_tpl.save(bg_hdr_png, format="PNG", compress_level=3)

        panel_states: dict[tuple[str, float], Path] = {}
        panel_runs: list[tuple[Path, int]] = []
        cap_states: dict[tuple[int | None, int | None], Path] = {}
        cap_runs: list[tuple[Path, int]] = []

        band_y = max(0, min(caption_y, wm_y if watermark else caption_y) - int(round(18 * scale)))
        band_end = min(height, max(caption_y + int(round(88 * scale)), (wm_y + int(round(56 * scale))) if watermark else 0))
        band_h = _even(max(32, band_end - band_y))
        if band_y + band_h > height:
            band_y = max(0, height - band_h)
        local_cap_y = max(0, caption_y - band_y)
        local_wm_y = max(0, wm_y - band_y)

        scene_idx = 0
        chunk_ptr = 0
        prev_p = None
        p_len = 0
        prev_c = None
        c_len = 0
        for f_idx in range(total_frames):
            t = f_idx / fps
            while scene_idx < len(active_scenes) - 1 and t >= float(active_scenes[scene_idx]["end"]):
                scene_idx += 1
            sc_file = active_scenes[scene_idx]["file"]
            chunk_ptr, c_idx, w_idx = _find_caption_state(t, chunks, chunk_ptr)

            blend_alpha = 0.0
            if seam_frames > 0 and f_idx >= (total_frames - seam_frames) and sc_file == last_sc_file:
                k = f_idx - (total_frames - seam_frames)
                u = (k + 1) / (seam_frames + 1)
                blend_alpha = round(3.0 * u * u - 2.0 * u * u * u, 3)

            pkey = (sc_file, blend_alpha)
            if pkey not in panel_states:
                pp = seg_dir / f"pan_{len(panel_states):04d}.ppm"
                panel_states[pkey] = pp
            if pkey == prev_p:
                p_len += 1
            else:
                if prev_p is not None:
                    panel_runs.append((panel_states[prev_p], p_len))
                prev_p = pkey
                p_len = 1

            ckey = (c_idx, w_idx)
            if ckey not in cap_states:
                cp = seg_dir / f"cap_{len(cap_states):05d}.pam"
                cap_states[ckey] = cp
            if ckey == prev_c:
                c_len += 1
            else:
                if prev_c is not None:
                    cap_runs.append((cap_states[prev_c], c_len))
                prev_c = ckey
                c_len = 1

        if prev_p is not None and p_len > 0:
            panel_runs.append((panel_states[prev_p], p_len))
        if prev_c is not None and c_len > 0:
            cap_runs.append((cap_states[prev_c], c_len))

        def _emit_panel_ppm(item: tuple[tuple[str, float], Path]) -> None:
            (sc_file, blend_alpha), pp = item
            pim = Image.blend(scene_cache[sc_file], scene_cache[first_sc_file], blend_alpha) if blend_alpha > 0.0 else scene_cache[sc_file]
            pim.save(pp, format="PPM")

        panel_items = list(panel_states.items())
        pan_workers = min(4, max(1, os.cpu_count() or 2), max(1, len(panel_items)))
        if pan_workers > 1 and len(panel_items) >= 4:
            with concurrent.futures.ThreadPoolExecutor(max_workers=pan_workers) as pool:
                for _ in pool.map(_emit_panel_ppm, panel_items):
                    pass
        else:
            for it in panel_items:
                _emit_panel_ppm(it)

        base_cap_band = Image.new("RGBA", (width, band_h), (0, 0, 0, 0))
        if watermark and wm_font is not None:
            _draw_translucent_watermark(base_cap_band, watermark, wm_font, local_wm_y, scale, panel_w)

        def _emit_cap_pam(item: tuple[tuple[int | None, int | None], Path]) -> None:
            (ci, wi), cp = item
            band = base_cap_band.copy()
            if ci is not None:
                _render_caption_group(
                    band, chunks[ci][2], wi, sub_font,
                    caption_style=caption_style, caption_y=local_cap_y, sub_font_path=sub_font_path,
                )
            _save_rgba_pam(band, cp)

        cap_items = list(cap_states.items())
        workers = min(4, max(1, os.cpu_count() or 2), max(1, len(cap_items)))
        if workers > 1 and len(cap_items) >= 4:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                for done_i, _ in enumerate(pool.map(_emit_cap_pam, cap_items), start=1):
                    _yield_mobile_heartbeat(done_i, yield_every=24, gc_every=96)
        else:
            for done_i, it in enumerate(cap_items, start=1):
                _emit_cap_pam(it)

        def _write_concat(txt_path: Path, runs_list: list[tuple[Path, int]]) -> None:
            lines = ["ffconcat version 1.0"]
            for seg_p, n_fr in runs_list:
                lines.append(f"file '{seg_p.as_posix()}'")
                lines.append(f"duration {n_fr / fps:.6f}")
            if runs_list:
                lines.append(f"file '{runs_list[-1][0].as_posix()}'")
            txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        panel_txt = tmp_dir / "panel_concat.txt"
        cap_txt = tmp_dir / "cap_concat.txt"
        _write_concat(panel_txt, panel_runs)
        _write_concat(cap_txt, cap_runs)

        sample_pan = next(iter(scene_cache.values()))
        ox_max = max(2, (sample_pan.width - panel_w) // 2)
        oy_max = max(2, (sample_pan.height - panel_h) // 2)
        fc = (
            f"[1:v]fps={fps},crop={panel_w}:{panel_h}:"
            f"'{ox_max}+{ox_max}*sin(t*0.75)':'{oy_max}+{oy_max}*cos(t*0.52)'[pan];"
            f"[0:v][pan]overlay={panel_x}:{panel_y}:shortest=1[base];"
            f"[2:v]fps={fps}[cap];"
            f"[base][cap]overlay=0:{band_y}:format=auto:shortest=1,fps={fps}[v]"
        )
        concat_cmd = [
            "ffmpeg",
            "-y",
            "-framerate", str(fps), "-loop", "1", "-t", f"{dur_sec:.6f}", "-i", str(bg_hdr_png),
            "-f", "concat", "-safe", "0", "-i", str(panel_txt),
            "-f", "concat", "-safe", "0", "-i", str(cap_txt),
            "-filter_complex", fc,
            "-map", "[v]",
            "-t", f"{dur_sec:.6f}",
            *_encoder_args(encoder, preset, crf, motion_mode=motion_mode, fps=fps, width=width),
            str(temp_video),
        ]
        try:
            _run_ffmpeg_with_progress(concat_cmd, dur_sec, stage="video")
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"ffmpeg layered motion render ({encoder}) failed: {(exc.stderr or '')[-300:]}") from exc
        return len(panel_states) + len(cap_states), seam_frames

    state_paths: dict[tuple, Path] = {}
    runs: list[tuple[Path, int]] = []
    scene_idx = 0
    chunk_ptr = 0
    prev_key = None
    run_len = 0

    state_jobs: list[tuple[tuple, Path]] = []
    for f_idx in range(total_frames):
        t = f_idx / fps
        while scene_idx < len(active_scenes) - 1 and t >= float(active_scenes[scene_idx]["end"]):
            scene_idx += 1
        sc_file = active_scenes[scene_idx]["file"]
        chunk_ptr, c_idx, w_idx = _find_caption_state(t, chunks, chunk_ptr)

        blend_alpha = 0.0
        if seam_frames > 0 and f_idx >= (total_frames - seam_frames) and sc_file == last_sc_file:
            k = f_idx - (total_frames - seam_frames)
            u = (k + 1) / (seam_frames + 1)
            blend_alpha = round(3.0 * u * u - 2.0 * u * u * u, 3)

        state_key = (sc_file, c_idx, w_idx, blend_alpha)
        if state_key not in state_paths:
            seg_path = seg_dir / f"seg_{len(state_paths):05d}.ppm"
            state_paths[state_key] = seg_path
            state_jobs.append((state_key, seg_path))

        if state_key == prev_key:
            run_len += 1
        else:
            if prev_key is not None:
                runs.append((state_paths[prev_key], run_len))
            prev_key = state_key
            run_len = 1

    scene_base_cache: dict[str, Image.Image] = {}
    for sc_file, panel_im in scene_cache.items():
        sc_canvas = base_tpl.copy()
        sc_canvas.paste(panel_im, (panel_x, panel_y))
        scene_base_cache[sc_file] = sc_canvas

    def _emit_state_ppm(job: tuple[tuple, Path]) -> None:
        (sc_file, c_idx, w_idx, blend_alpha), seg_path = job
        if blend_alpha > 0.0:
            canvas = base_tpl.copy()
            panel_im = Image.blend(scene_cache[sc_file], scene_cache[first_sc_file], blend_alpha)
            canvas.paste(panel_im, (panel_x, panel_y))
        else:
            canvas = scene_base_cache[sc_file].copy()
        if c_idx is not None:
            _render_caption_group(
                canvas, chunks[c_idx][2], w_idx, sub_font,
                caption_style=caption_style, caption_y=caption_y, sub_font_path=sub_font_path,
            )
        canvas.save(seg_path, format="PPM")

    workers = min(4, max(1, os.cpu_count() or 2), max(1, len(state_jobs)))
    if workers > 1 and len(state_jobs) >= 4:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for done_i, _ in enumerate(pool.map(_emit_state_ppm, state_jobs), start=1):
                _yield_mobile_heartbeat(done_i, yield_every=24, gc_every=96)
    else:
        for done_i, jb in enumerate(state_jobs, start=1):
            _emit_state_ppm(jb)
            _yield_mobile_heartbeat(done_i, yield_every=24, gc_every=96)

    if prev_key is not None and run_len > 0:
        runs.append((state_paths[prev_key], run_len))

    concat_txt = tmp_dir / "concat.txt"
    lines = ["ffconcat version 1.0"]
    for seg_path, n_frames in runs:
        lines.append(f"file '{seg_path.as_posix()}'")
        lines.append(f"duration {n_frames / fps:.6f}")
    if runs:
        lines.append(f"file '{runs[-1][0].as_posix()}'")
    concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    concat_cmd = [
        "ffmpeg",
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_txt),
        "-vf", f"fps={fps}",
        "-t", f"{dur_sec:.6f}",
        *_encoder_args(encoder, preset, crf, motion_mode=motion_mode, fps=fps, width=width),
        str(temp_video),
    ]
    try:
        _run_ffmpeg_with_progress(concat_cmd, dur_sec, stage="video")
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"ffmpeg concat video render ({encoder}) failed: {(exc.stderr or '')[-300:]}") from exc
    return len(state_paths), seam_frames


def build_video(
    config_path: Path,
    output_path: Path | str | None = None,
    max_duration: float | None = None,
    clean_badge_override: bool | None = None,
    quality_override: str | None = None,
    fps_override: int | None = None,
    skip_validation: bool = False,
) -> dict:
    """Render a mobile-safe sequential 9:16 2K 60fps MP4 with H.264 High@L5.1, Voice EQ, ducking & SFX."""
    t_start = time.monotonic()
    if not skip_validation:
        check = validate_project(config_path)
        if not check["valid"]:
            raise ValueError(f"Invalid project config: {check['errors']}")

    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    cfg_dir = config_path.parent
    resolved_output = resolve_render_output_path(config_path, output_path, cfg=cfg)

    prof = resolve_video_profile(cfg, quality_override=quality_override, fps_override=fps_override)
    width = prof["width"]
    height = prof["height"]
    scale = prof["scale"]
    fps = prof["fps"]
    crf = prof["crf"]
    quality = prof["quality"]

    audio_path = Path(cfg["audio_path"])
    if not audio_path.is_absolute():
        audio_path = (cfg_dir / audio_path).resolve()

    scenes_dir = Path(cfg["scenes_dir"])
    if not scenes_dir.is_absolute():
        scenes_dir = (cfg_dir / scenes_dir).resolve()

    # Fail-closed Google Flow Provenance Gate even when skip_validation=True (never sneak non-Flow PNGs into MP4)
    from .enforcement_gates import assert_flow_provenance

    assert_flow_provenance(
        scenes_dir,
        [sc["file"] for sc in (cfg.get("scenes") or [])],
        stage="render_mp4_video",
    )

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
    sub_font = ImageFont.truetype(sub_font_path, int(round(56 * scale))) if sub_font_path else ImageFont.load_default()
    wm_font = ImageFont.truetype(sub_font_path, max(16, int(round(28 * scale)))) if sub_font_path else ImageFont.load_default()

    active_scenes = [sc for sc in cfg["scenes"] if float(sc["start"]) < duration] or cfg["scenes"]
    phrases = cfg["phrases"]
    watermark = cfg.get("watermark", "").strip()
    act_switches = cfg.get("act_switches")
    seamless_loop = bool(cfg.get("seamless_loop", True))
    clean_corner = bool(cfg.get("clean_ai_corner_badge", False)) if clean_badge_override is None else bool(clean_badge_override)
    duck_bgm = bool(cfg.get("duck_bgm", True))
    voice_fx_spec = cfg.get("voice_fx", "none")
    voice_fx_filter = build_voice_fx_filter(voice_fx_spec)
    preset = str(cfg.get("preset", "veryfast"))
    requested_enc = str(cfg.get("encoder", "auto"))
    encoder_used = detect_h264_encoder(requested_enc)

    layout_theme = str(cfg.get("layout_theme", "cinema_dark"))
    if layout_theme not in LAYOUT_THEMES:
        layout_theme = "cinema_dark"
    th = LAYOUT_THEMES[layout_theme]
    caption_style = str(cfg.get("caption_style", "yellow_white"))
    if caption_style not in CAPTION_STYLES:
        caption_style = "yellow_white"
    bgm_mood = str(cfg.get("bgm_mood", "suspense_piano"))
    if bgm_mood not in BGM_MOODS:
        bgm_mood = "suspense_piano"
    header_kicker = cfg.get("header_kicker")

    is_3x4 = th["frame_mode"] == "panel_3x4"
    is_4x5 = th["frame_mode"] == "panel_4x5"
    panel_w = width
    panel_x = 0
    if is_3x4:
        panel_h = _even(int(round(width * (4.0 / 3.0))))
        panel_y = _even(int(round(310 * scale)))
        caption_y = int(round(1558 * scale))
        wm_y = int(round(1655 * scale))
    elif is_4x5:
        panel_h = _even(int(round(width * (1180.0 / 1080.0))))
        panel_y = _even(int(round(240 * scale)))
        caption_y = panel_y + panel_h - int(round(192 * scale))
        wm_y = panel_y + panel_h - int(round(95 * scale))
    else:
        panel_h = width
        panel_y = _even(int(round(345 * scale)))
        caption_y = panel_y + panel_h - int(round(192 * scale))
        wm_y = panel_y + panel_h - int(round(95 * scale))

    motion_mode = str(cfg.get("motion_mode", "subtle_drift")).strip().lower()
    if motion_mode not in ("still", "subtle_drift"):
        motion_mode = "subtle_drift"

    loop_seam_sec = float(cfg.get("loop_seam_sec", 0.15)) if seamless_loop else 0.0
    bgm_loop_seam_sec = float(cfg.get("bgm_loop_seam_sec", 0.25))

    resolved_output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        bgm_wav = tmp / "bgm_clean.wav"
        bgm_loop_wav = tmp / "bgm_parabolic_loop.wav"
        temp_video = tmp / "video_silent.mp4"

        custom_bgm = cfg.get("bgm_path")
        if custom_bgm:
            bgm_source = Path(custom_bgm)
            if not bgm_source.is_absolute():
                bgm_source = (cfg_dir / bgm_source).resolve()
        else:
            generate_clean_bgm_wav(bgm_wav, duration, act_switches, seamless_loop=seamless_loop, bgm_mood=bgm_mood)
            bgm_source = bgm_wav

        bgm_loop_mode = "linear_fade"
        if seamless_loop and duration >= 1.0:
            looped = _make_parabolic_loop_bgm(bgm_source, bgm_loop_wav, duration, seam_sec=bgm_loop_seam_sec)
            if looped == bgm_loop_wav:
                bgm_source = bgm_loop_wav
                bgm_loop_mode = "parabolic_acrossfade"

        load_w = _even(panel_w * 1.05) if motion_mode == "subtle_drift" else panel_w
        load_h = _even(panel_h * 1.05) if motion_mode == "subtle_drift" else panel_h
        scene_cache = load_scene_images(
            active_scenes,
            scenes_dir,
            clean_corner_badge=clean_corner,
            target_w=load_w,
            target_h=load_h,
        )
        b_px = max(1, int(round(int(th.get("border_px") or 0) * scale))) if (th.get("border_px") or 0) > 0 else 0
        b_rgb = th.get("border_rgb")
        if b_px > 0 and b_rgb is not None:
            for fname, sq in scene_cache.items():
                wd = ImageDraw.Draw(sq)
                wd.rectangle((0, 0, sq.width - 1, sq.height - 1), outline=b_rgb, width=b_px)
        if watermark and motion_mode == "still":
            local_still_wm_y = max(0, wm_y - panel_y)
            for fname, sq in scene_cache.items():
                _draw_translucent_watermark(sq, watermark, wm_font, local_still_wm_y, scale, panel_w)

        header_img = build_static_header(
            cfg["title_lines"],
            bold_font,
            theme=th,
            header_h=panel_y,
            header_kicker=header_kicker,
            kicker_font_path=sub_font_path,
            width=width,
        )
        base_tpl = Image.new("RGB", (width, height), BLACK)
        base_tpl.paste(header_img, (0, 0))
        chunks = build_word_chunks(phrases)

        total_frames = int(round(duration * fps))
        render_mode = "concat_ppm"
        unique_segments = 0
        visual_loop_seam_frames = 0
        try:
            unique_segments, visual_loop_seam_frames = _concat_silent_video(
                encoder_used, preset, crf, tmp, temp_video, total_frames, active_scenes, base_tpl, scene_cache, chunks, sub_font,
                panel_x=panel_x, panel_y=panel_y, panel_w=panel_w, panel_h=panel_h,
                caption_style=caption_style, caption_y=caption_y, sub_font_path=sub_font_path,
                motion_mode=motion_mode, seamless_loop=seamless_loop, loop_seam_sec=loop_seam_sec,
                width=width, height=height, fps=fps,
                watermark=watermark, wm_font=wm_font, wm_y=wm_y,
            )
        except RuntimeError:
            if encoder_used != "libx264":
                encoder_used = "libx264"
                try:
                    unique_segments, visual_loop_seam_frames = _concat_silent_video(
                        encoder_used, preset, crf, tmp, temp_video, total_frames, active_scenes, base_tpl, scene_cache, chunks, sub_font,
                        panel_x=panel_x, panel_y=panel_y, panel_w=panel_w, panel_h=panel_h,
                        caption_style=caption_style, caption_y=caption_y, sub_font_path=sub_font_path,
                        motion_mode=motion_mode, seamless_loop=seamless_loop, loop_seam_sec=loop_seam_sec,
                        width=width, height=height, fps=fps,
                        watermark=watermark, wm_font=wm_font, wm_y=wm_y,
                    )
                except RuntimeError:
                    render_mode = "pipe"
                    _pipe_silent_video(
                        encoder_used, preset, crf, temp_video, total_frames, active_scenes, base_tpl, scene_cache, chunks, sub_font,
                        panel_x=panel_x, panel_y=panel_y, panel_w=panel_w, panel_h=panel_h,
                        caption_style=caption_style, caption_y=caption_y, sub_font_path=sub_font_path,
                        width=width, height=height, fps=fps, motion_mode=motion_mode,
                        watermark=watermark, wm_font=wm_font, wm_y=wm_y,
                    )
            else:
                render_mode = "pipe"
                _pipe_silent_video(
                    encoder_used, preset, crf, temp_video, total_frames, active_scenes, base_tpl, scene_cache, chunks, sub_font,
                    panel_x=panel_x, panel_y=panel_y, panel_w=panel_w, panel_h=panel_h,
                    caption_style=caption_style, caption_y=caption_y, sub_font_path=sub_font_path,
                    width=width, height=height, fps=fps, motion_mode=motion_mode,
                    watermark=watermark, wm_font=wm_font, wm_y=wm_y,
                )

        bgm_vol = float(cfg.get("bgm_volume", 0.68))
        sfx_clips = resolve_sfx_clips(cfg, tmp, cfg_dir, duration)
        vacuum_expr = build_bgm_silence_vacuum_filter(sfx_clips, bgm_vol)
        bgm_vol_filter = vacuum_expr or f"volume={bgm_vol}"
        out_vid_dur = total_frames / fps

        vo_filters = ["aresample=48000:async=1", f"apad=whole_dur={out_vid_dur:.6f}"]
        if voice_fx_filter:
            vo_filters.append(voice_fx_filter)
        if bool(cfg.get("normalize_vo_bus", True)):
            vo_filters.append("loudnorm=I=-16:TP=-1.5:LRA=9")
        else:
            vo_filters.insert(0, "volume=1.20")
        fc_parts = [f"[1:a]{','.join(vo_filters)}[vo_raw]"]

        if duck_bgm:
            duck_mode = str(cfg.get("duck_mode", "sidechain")).strip().lower()
            speech_segs = cfg.get("speech_segments") or []
            if duck_mode == "speech_gap" and speech_segs:
                duck_expr = build_speech_gap_duck_filter(speech_segs, vol_speech=bgm_vol * 0.55, vol_gap=bgm_vol)
                fc_parts.append(f"[2:a]{duck_expr},lowpass=f=7600,aresample=48000[bed]")
                vo_label = "vo_raw"
            else:
                fc_parts.append("[vo_raw]asplit=2[vo_sc][vo_mix]")
                fc_parts.append(f"[2:a]{bgm_vol_filter},lowpass=f=7600,aresample=48000[bed_raw]")
                fc_parts.append("[bed_raw][vo_sc]sidechaincompress=threshold=0.075:ratio=2.4:attack=18:release=260[bed]")
                vo_label = "vo_mix"
        else:
            fc_parts.append(f"[2:a]{bgm_vol_filter},lowpass=f=7600,aresample=48000[bed]")
            vo_label = "vo_raw"

        mix_inputs = [f"[{vo_label}]", "[bed]"]
        extra_inputs: list[str] = []
        for s_idx, sfx in enumerate(sfx_clips):
            inp_idx = 3 + s_idx
            extra_inputs.extend(["-i", sfx["path"]])
            s_chain = []
            if sfx["offset"] > 0 or sfx["duration"] is not None:
                trim_args = [f"start={sfx['offset']:.3f}"]
                if sfx["duration"] is not None:
                    trim_args.append(f"duration={sfx['duration']:.3f}")
                s_chain.append("atrim=" + ":".join(trim_args))
                s_chain.append("asetpts=PTS-STARTPTS")
            if sfx["fade_in"] > 0:
                s_chain.append(f"afade=t=in:st=0:d={sfx['fade_in']:.3f}")
            delay_ms = int(round(sfx["at"] * 1000))
            s_chain.extend([f"volume={sfx['volume']:.3f}", "aresample=48000", f"adelay={delay_ms}|{delay_ms}"])
            fc_parts.append(f"[{inp_idx}:a]{','.join(s_chain)}[sfx{s_idx}]")
            mix_inputs.append(f"[sfx{s_idx}]")

        fc_parts.append(
            f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:inputs_weight=1:normalize=0:duration=first:dropout_transition=0,"
            f"loudnorm=I=-14:TP=-1.0:LRA=9[aout]"
        )

        # Compatibility fix: amix does not accept inputs_weight in all ffmpeg builds; omit weights when uniform
        fc_str = ";".join(fc_parts).replace(":inputs_weight=1", "")
        staged_output = tmp / "final_faststart.mp4"
        mix_cmd = [
            "ffmpeg",
            "-y",
            "-i", str(temp_video),
            "-i", str(audio_path),
            "-i", str(bgm_source),
            *extra_inputs,
            "-filter_complex",
            fc_str,
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-ac", "2",
            "-ar", "48000",
            "-b:a", "192k",
            "-movflags", "+faststart",
            "-t", f"{total_frames / fps:.3f}",
            str(staged_output),
        ]
        _run_ffmpeg_with_progress(mix_cmd, duration, stage="mix")
        _publish_media_copy(staged_output, resolved_output)
        movies_mirror_path = _mirror_to_android_movies(staged_output, resolved_output, cfg)

    scan_info = _scan_media_file(resolved_output)
    render_verification = verify_rendered_video(resolved_output, width, height, fps, total_frames / fps)
    export_bundle = bool(cfg.get("export_publish_bundle", True))
    srt_path = None
    cover_path = None
    pack_path = None
    publish_pack = None
    if export_bundle:
        srt_path = generate_srt_from_phrases(phrases, resolved_output.with_suffix(".srt"))
        if active_scenes:
            first_scene_file = scenes_dir / active_scenes[0]["file"]
            cover_path = build_cover_frame(
                first_scene_file,
                cfg["title_lines"],
                resolved_output.with_name(f"{resolved_output.stem}_cover.png"),
                bold_font_path=bold_font,
                sub_font_path=sub_font_path,
                watermark=watermark,
                width=width,
                height=height,
                theme=th,
            )
            _scan_media_file(cover_path)
        pack_path = resolved_output.with_name(f"{resolved_output.stem}_publish_pack.json")
        publish_pack = build_publish_pack(cfg, resolved_output, srt_path=srt_path, cover_path=cover_path, out_json=pack_path)

    ledger_info = {"recorded": False}
    try:
        from .published_history import record_rendered_video

        ledger_info = record_rendered_video(
            config_path=config_path,
            output_path=resolved_output,
            duration_sec=round(duration, 2),
            resolution=f"{width}x{height}",
            fps=fps,
            sync_git=True,
        )
    except Exception as exc:
        ledger_info = {"recorded": False, "error": str(exc)}

    return {
        "output_path": str(resolved_output),
        "output_dir": str(resolved_output.parent),
        "movies_mirror_path": str(movies_mirror_path) if movies_mirror_path else None,
        "media_scan": scan_info,
        "render_verification": render_verification,
        "ledger_recorded": bool(ledger_info.get("recorded")),
        "ledger_script_saved": bool(ledger_info.get("script_saved")),
        "ledger_git_sync": ledger_info.get("git_sync"),
        "canonical_key": ledger_info.get("canonical_key"),
        "quality": quality,
        "duration": round(duration, 3),
        "resolution": f"{width}x{height}",
        "fps": fps,
        "frames": total_frames,
        "render_mode": render_mode,
        "motion_mode": motion_mode,
        "unique_segments": unique_segments,
        "layout_theme": layout_theme,
        "frame_mode": th["frame_mode"],
        "panel_size": f"{panel_w}x{panel_h}",
        "caption_y": caption_y,
        "caption_style": caption_style,
        "bgm_mood": bgm_mood,
        "vacuum_dips_applied": bool(vacuum_expr),
        "faststart": True,
        "seamless_loop": seamless_loop,
        "bgm_loop_mode": bgm_loop_mode,
        "visual_loop_seam_frames": visual_loop_seam_frames,
        "encoder_used": encoder_used,
        "voice_fx": voice_fx_spec if voice_fx_filter else "none",
        "duck_bgm": duck_bgm,
        "sfx_count": len(sfx_clips),
        "audio_target": "-14 LUFS / -1.0 dBTP @ 48kHz",
        "srt_path": str(srt_path) if srt_path else None,
        "cover_path": str(cover_path) if cover_path else None,
        "publish_pack_path": str(pack_path) if pack_path else None,
        "seo_txt_path": (publish_pack or {}).get("seo_txt_path") if "publish_pack" in locals() and isinstance(publish_pack, dict) else None,
        "multiplatform_seo": {
            "youtube_shorts": {
                k: (publish_pack.get("youtube_shorts") or {}).get(k)
                for k in ("title", "description", "tags", "tags_csv", "hashtags", "pinned_comment")
            },
            "instagram_reels": {
                k: (publish_pack.get("instagram_reels") or {}).get(k)
                for k in ("caption", "first_line_hook", "visible_before_more_125", "preview_box", "hashtags")
            },
            "facebook_reels": {
                k: (publish_pack.get("facebook_reels") or {}).get(k)
                for k in ("title", "description", "tags", "tags_csv", "hashtags", "pinned_comment")
            },
            "copy_paste_markdown": publish_pack.get("copy_paste_markdown"),
            "delivery_format_instruction": (
                "Output multiplatform_seo['copy_paste_markdown'] verbatim in chat so all 9 blocks "
                "(YT: Title, Description, Tags, Pinned Comment | IG: Caption only | FB: Title, Description, Tags, Pinned Comment) "
                "stay in separate 1-click ```text code blocks. NEVER glue multiple fields into one code block."
            ),
        } if "publish_pack" in locals() and isinstance(publish_pack, dict) else None,
        "render_sec": round(time.monotonic() - t_start, 2),
    }
