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
    from .renderer import BLACK, H, W, WHITE, YELLOW, _even, build_static_header

    cw = int(width or W)
    ch = int(height or H)
    scale = max(0.5, cw / 1080.0)
    header_h = int(round(410 * scale))
    sq_size = _even(1040 * scale)
    px = (cw - sq_size) // 2
    py = int(round(420 * scale))
    border_w = max(2, int(round(5 * scale)))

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
            im = im_raw.convert("RGB")
        iw, ih = im.size
        s = min(iw, ih)
        left, top = (iw - s) // 2, (ih - s) // 2
        sq = im.crop((left, top, left + s, top + s)).resize((sq_size, sq_size), Image.Resampling.LANCZOS)
        canvas.paste(sq, (px, py))
        d = ImageDraw.Draw(canvas)
        d.rectangle((px, py, px + sq_size, py + sq_size), outline=YELLOW, width=border_w)

    if watermark:
        d = ImageDraw.Draw(canvas)
        wm_sz = max(16, int(round(30 * scale)))
        fnt = ImageFont.truetype(bold_font_path, wm_sz) if bold_font_path else ImageFont.load_default()
        bb = d.textbbox((0, 0), watermark, font=fnt)
        wm_y = int(round(1412 * scale))
        wm_stroke = max(2, int(round(3 * scale)))
        d.text(((cw - (bb[2] - bb[0])) // 2, wm_y), watermark, font=fnt, fill=WHITE, stroke_width=wm_stroke, stroke_fill=BLACK)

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
