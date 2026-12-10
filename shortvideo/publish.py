"""Auto-publish bundle generator: synced .srt closed captions, 4:5-safe Cover PNG, and YouTube/Reels SEO pack."""

import json
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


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
        txt = str(ph.get("text", "")).strip()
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
    watermark: str = "@SochWhatIf",
    width: int | None = None,
    height: int | None = None,
) -> Path:
    """Create a 4:5-center-safe high-contrast cover frame thumbnail scaled to target video width (2K default)."""
    from .qa import trim_uniform_outer_border
    from .renderer import BLACK, H, W, WHITE, _even, build_static_header

    cw = int(width or W)
    ch = int(height or H)
    scale = max(0.5, cw / 1080.0)
    header_h = _even(int(round(310 * scale)))
    panel_w = cw
    panel_h = _even(int(round(cw * (4.0 / 3.0))))
    px = 0
    py = header_h

    canvas = Image.new("RGB", (cw, ch), (0, 0, 0))
    header = build_static_header(
        title_lines,
        bold_font_path,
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
        from .renderer import _draw_translucent_watermark
        wm_sz = max(16, int(round(28 * scale)))
        fnt = ImageFont.truetype(bold_font_path, wm_sz) if bold_font_path else ImageFont.load_default()
        wm_y = int(round(1338 * scale))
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
    """Build YouTube Shorts + Instagram Reels upload-ready SEO metadata bundle alongside rendered MP4."""
    title_parts = []
    for line in cfg.get("title_lines") or []:
        title_parts.append("".join(str(t.get("text", "")) for t in line if t.get("type", "text") == "text").strip())
    header_title = " ".join(p for p in title_parts if p).strip()
    phrases = cfg.get("phrases") or []
    full_script = " ".join(str(p.get("text", "")).strip() for p in phrases).strip()
    first_line = str(phrases[0].get("text", "")).strip() if phrases else header_title

    seo_title = (cfg.get("seo_title") or header_title or first_line)[:60].strip()
    desc_lines = [
        first_line,
        f"Is What If scenario mein dekhiye step-by-step scientific aur real-world domino reactions.",
        "",
        f"Channel: {cfg.get('watermark', '@SochWhatIf')} | Speculative Science, History & Geopolitics What-Ifs",
        "#WhatIf #WhatIfHindi #SochWhatIf #Shorts #ScienceHindi",
    ]
    keywords = [w for w in re.findall(r"[a-zA-Z0-9\u0900-\u097f]{4,}", f"{header_title} {first_line}".lower())][:10]

    pack = {
        "video_path": str(out_video),
        "srt_path": str(srt_path) if srt_path else None,
        "cover_path": str(cover_path) if cover_path else None,
        "recommended_title": seo_title,
        "title_mobile_chars": len(seo_title),
        "description": "\n".join(desc_lines),
        "pinned_debate_comment": f"Aapke hisaab se pehle 60 second mein sabse pehle kya badlega? Neeche comment mein likho!",
        "hashtags": ["#WhatIf", "#SochWhatIf", "#Shorts", "#ScienceFacts", "#ReelsIndia"],
        "tags": list(dict.fromkeys(["what if hindi", "soch what if", "what if scenario", *keywords]))[:14],
    }
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return pack
