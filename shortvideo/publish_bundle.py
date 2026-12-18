"""Auto-publish bundle generator: synced .srt closed captions, 4:5-safe Cover PNG, and YouTube/Reels SEO pack."""

from pathlib import Path
import re
from PIL import Image, ImageFont


def format_srt_timestamp(seconds: float) -> str:
    """Format fractional seconds into standard SubRip 'HH:MM:SS,mmm' string."""
    ms_total = max(0, int(round(float(seconds) * 1000)))
    hrs = ms_total // 3_600_000
    rem = ms_total % 3_600_000
    mins = rem // 60_000
    rem %= 60_000
    secs = rem // 1000
    ms = rem % 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def generate_srt_from_phrases(phrases: list[dict], out_srt: Path) -> Path:
    """Write clean UTF-8 .srt subtitles from timed narration phrases for YouTube Search & Google AI indexing."""
    blocks: list[str] = []
    idx = 1
    for ph in phrases or []:
        txt = re.sub(r"\s*[—–-]+\s*$", "", str(ph.get("text", "")).strip()).strip()
        if not txt:
            continue
        st = format_srt_timestamp(float(ph.get("start", 0.0)))
        en = format_srt_timestamp(max(float(ph.get("start", 0.0)) + 0.2, float(ph.get("end", 0.5))))
        blocks.append(f"{idx}\n{st} --> {en}\n{txt}")
        idx += 1

    out_srt.parent.mkdir(parents=True, exist_ok=True)
    out_srt.write_text("\n\n".join(blocks) + ("\n" if blocks else ""), encoding="utf-8")
    return out_srt


def build_cover_frame(
    scene_path: Path,
    title_lines: list,
    out_cover: Path,
    bold_font_path: str | None = None,
    sub_font_path: str | None = None,
    watermark: str = "@SochWhatIf",
    width: int | None = None,
    height: int | None = None,
    theme: dict | None = None,
) -> Path:
    """Create a 4:5-center-safe high-contrast cover frame thumbnail scaled to target video width (2K default)."""
    from .image_quality_check import trim_uniform_outer_border
    from .video_renderer import H, W, _even, build_static_header

    cw = int(width or W)
    ch = int(height or H)
    scale = max(0.5, cw / 1080.0)
    header_h = _even(int(round(310 * scale)))
    panel_w = cw
    panel_h = _even(int(round(cw * (4.0 / 3.0))))
    px = 0
    py = header_h

    bg_rgb = tuple(theme["bg_rgb"]) if isinstance(theme, dict) and "bg_rgb" in theme else (0, 0, 0)
    canvas = Image.new("RGB", (cw, ch), bg_rgb)
    header = build_static_header(
        title_lines,
        bold_font_path,
        theme=theme,
        header_h=header_h,
        header_kicker=None,
        width=cw,
    )
    canvas.paste(header, (0, 0))

    if Path(scene_path).exists():
        with Image.open(scene_path) as im_raw:
            im, _ = trim_uniform_outer_border(im_raw.convert("RGB"))
        iw, ih = im.size
        target_ratio = panel_w / max(1, panel_h)
        src_ratio = iw / max(1, ih)
        if abs(src_ratio - target_ratio) > 0.01:
            if src_ratio > target_ratio:
                nw = max(1, int(round(ih * target_ratio)))
                left = (iw - nw) // 2
                im = im.crop((left, 0, left + nw, ih))
            else:
                nh = max(1, int(round(iw / target_ratio)))
                top = (ih - nh) // 2
                im = im.crop((0, top, iw, top + nh))
        panel = im.resize((panel_w, panel_h), Image.Resampling.LANCZOS)
        canvas.paste(panel, (px, py))

    if watermark:
        from .video_renderer import _draw_translucent_watermark
        wm_sz = max(16, int(round(28 * scale)))
        wm_path = sub_font_path or bold_font_path
        try:
            fnt = ImageFont.truetype(wm_path, wm_sz) if wm_path and Path(wm_path).exists() else ImageFont.load_default()
        except OSError:
            fnt = ImageFont.load_default()
        wm_y = int(round(1655 * scale))
        _draw_translucent_watermark(canvas, watermark, fnt, wm_y, scale, panel_w)

    out_cover.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_cover, format="PNG")
    return out_cover


def build_publish_pack(
    cfg: dict,
    out_video: Path,
    srt_path: Path | None = None,
    cover_path: Path | None = None,
    out_json: Path | None = None,
) -> dict:
    """Build multi-platform YouTube Shorts, Instagram Reels & Facebook Reels SEO bundle alongside rendered MP4."""
    from .social_seo import build_multiplatform_seo_pack

    return build_multiplatform_seo_pack(
        cfg,
        out_video,
        srt_path=srt_path,
        cover_path=cover_path,
        out_json=out_json,
    )
