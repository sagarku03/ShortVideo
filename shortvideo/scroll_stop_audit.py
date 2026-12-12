"""0.5s scroll-stop saliency, WCAG header contrast, and Shorts/Reels Dark+Light feed legibility simulator."""

import json
from pathlib import Path
import numpy as np
from PIL import Image


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    """Compute sRGB WCAG relative luminance in [0.0, 1.0]."""
    out = []
    for c in rgb:
        s = max(0.0, min(1.0, c / 255.0))
        out.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def wcag_contrast_ratio(fg: tuple[int, int, int], bg: tuple[int, int, int]) -> float:
    """Compute WCAG 2.1 contrast ratio between foreground and background RGB colors."""
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _compute_saliency_metrics(im: Image.Image) -> dict:
    """Analyze gradient edge density, center-40% saliency bias, foreground pop, and thumbnail clarity."""
    # Downscale to mobile feed thumbnail resolution (216x216 / 216x384 equivalent scale)
    thumb = im.convert("RGB").resize((216, int(round(216 * im.height / max(1, im.width)))), Image.Resampling.LANCZOS)
    arr = np.asarray(thumb, dtype=np.float32)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    # Horizontal & vertical gradient energy map
    gx = np.abs(lum[:, 1:] - lum[:, :-1])
    gy = np.abs(lum[1:, :] - lum[:-1, :])
    h, w = lum.shape
    grad = np.zeros_like(lum)
    grad[:, :-1] += gx
    grad[:-1, :] += gy

    # Center 45% focal window vs border ring
    y0, y1 = int(h * 0.25), int(h * 0.75)
    x0, x1 = int(w * 0.25), int(w * 0.75)
    center_grad = float(np.mean(grad[y0:y1, x0:x1])) if (y1 > y0 and x1 > x0) else float(np.mean(grad))
    mean_grad = float(np.mean(grad))
    center_focus_ratio = round(center_grad / max(1e-3, mean_grad), 3)

    # Contrast P95-P5 spread & color pop
    p5, p95 = np.percentile(lum, [5, 95])
    dynamic_range = float(p95 - p5)
    f = arr / 255.0
    sat = np.where(np.max(f, axis=2) > 1e-4, (np.max(f, axis=2) - np.min(f, axis=2)) / np.maximum(np.max(f, axis=2), 1e-4), 0.0)
    color_pop = float(np.mean(sat))

    # Border edge contrast against Dark Feed (#0F0F0F = lum ~15) & Light Feed (#FFFFFF = lum 255)
    top_row = float(np.mean(lum[:4, :]))
    bot_row = float(np.mean(lum[-4:, :]))
    side_col = float(np.mean(np.concatenate([lum[:, :4].ravel(), lum[:, -4:].ravel()])))
    edge_lum = (top_row + bot_row + side_col) / 3.0
    dark_feed_sep = abs(edge_lum - 12.0)
    light_feed_sep = abs(255.0 - edge_lum)

    return {
        "thumbnail_size": [w, h],
        "mean_edge_energy": round(mean_grad, 2),
        "center_edge_energy": round(center_grad, 2),
        "center_focus_ratio": center_focus_ratio,
        "luma_dynamic_range_p95_p5": round(dynamic_range, 1),
        "mean_saturation": round(color_pop, 3),
        "dark_feed_border_diff": round(dark_feed_sep, 1),
        "light_feed_border_diff": round(light_feed_sep, 1),
    }


def check_scroll_stop(
    config_path: Path | None = None,
    image_path: Path | None = None,
    title_lines: list[str] | None = None,
    layout_theme: str = "cinema_dark",
) -> dict:
    """Simulate 0.5s mobile scroll-stop power, Dark/Light UI feed contrast, and title readability."""
    from shortvideo.video_renderer import LAYOUT_THEMES, SAFE_TEXT_MAX_W

    target_img: Path | None = Path(image_path).resolve() if image_path else None
    lines = list(title_lines or [])
    theme_name = layout_theme

    cfg: dict | None = None
    if config_path and Path(config_path).exists():
        cp = Path(config_path).resolve()
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        theme_name = str(cfg.get("layout_theme", theme_name))
        if not lines:
            raw_tl = cfg.get("title_lines") or []
            for row in raw_tl:
                if isinstance(row, list):
                    lines.append("".join(str(tok.get("text", "")) for tok in row if isinstance(tok, dict) and tok.get("type", "text") == "text").strip())
                else:
                    lines.append(str(row).strip())
            lines = [x for x in lines if x]
        if target_img is None:
            scenes = cfg.get("scenes") or []
            s_dir = Path(cfg.get("scenes_dir", "scenes"))
            if not s_dir.is_absolute():
                s_dir = (cp.parent / s_dir).resolve()
            if scenes and scenes[0].get("file"):
                target_img = s_dir / scenes[0]["file"]

    if not target_img or not target_img.exists():
        raise ValueError("Provide an existing image_path (scene 1 or cover) or config_path with scenes[0].")

    if theme_name not in LAYOUT_THEMES:
        theme_name = "cinema_dark"
    th = LAYOUT_THEMES[theme_name]

    with Image.open(target_img) as raw:
        im = raw.convert("RGB")
        sal = _compute_saliency_metrics(im)

    # WCAG Header Readability Check across Line 1 (text_rgb) & Line 2 highlight color on canvas bg
    hdr_bg = tuple(th["bg_rgb"])
    c1 = wcag_contrast_ratio(tuple(th["text_rgb"]), hdr_bg)
    line2_rgb = tuple(th["accent_rgb"])
    if cfg is not None:
        raw_tl = cfg.get("title_lines") or []
        if len(raw_tl) >= 2 and isinstance(raw_tl[1], list) and raw_tl[1] and isinstance(raw_tl[1][0], dict):
            from shortvideo.video_renderer import parse_color

            c_str = str(raw_tl[1][0].get("color", "")).strip()
            if c_str:
                try:
                    line2_rgb = tuple(parse_color(c_str))
                except Exception:
                    pass
    c2 = wcag_contrast_ratio(line2_rgb, hdr_bg)
    min_wcag = min(c1, c2)

    # Feed Dark/Light background separation check (canvas outer background vs YT #0F0F0F & IG Light #FFFFFF)
    canvas_bg = tuple(th["bg_rgb"])
    canvas_vs_dark_ui = wcag_contrast_ratio(canvas_bg, (15, 15, 15))
    canvas_vs_light_ui = wcag_contrast_ratio(canvas_bg, (255, 255, 255))

    # Score saliency (50 pts) + dynamic pop (25 pts) + packaging contrast/legibility (25 pts)
    score = 0.0
    fixes: list[str] = []

    # 1. Center focal punch & edge clarity
    if sal["center_focus_ratio"] >= 1.05:
        score += 24
    elif sal["center_focus_ratio"] >= 0.85:
        score += 18
    else:
        score += 10
        fixes.append("Scene 1 focal subject is weak in center 45% vs busy borders; pull main subject closer/centered.")

    if sal["mean_edge_energy"] >= 18.0:
        score += 18
    elif sal["mean_edge_energy"] >= 10.0:
        score += 12
    else:
        score += 5
        fixes.append("First frame looks visually flat at 216px thumbnail size; increase ink line contrast or silhouette pop.")

    if sal["luma_dynamic_range_p95_p5"] >= 120.0:
        score += 18
    elif sal["luma_dynamic_range_p95_p5"] >= 75.0:
        score += 13
    else:
        score += 6
        fixes.append("Low tonal dynamic range in first frame; boost foreground/background separation.")

    if 0.16 <= sal["mean_saturation"] <= 0.82:
        score += 15
    elif sal["mean_saturation"] >= 0.08:
        score += 10
    else:
        score += 5
        fixes.append("First frame palette is near-monochrome; add one warm/high-chroma focal accent.")

    # 2. WCAG Header Text Contrast (>= 4.5 AA, >= 7.0 AAA for mobile fast scan)
    if min_wcag >= 7.0:
        score += 15
    elif min_wcag >= 4.5:
        score += 11
    else:
        score += 4
        fixes.append(f"Header text WCAG contrast is only {min_wcag}:1 (< 4.5:1); increase contrast in layout_theme '{theme_name}'.")

    # 3. Title scannability at 0.5s
    joined_title = " ".join(lines).strip()
    word_count = len(joined_title.split()) if joined_title else 0
    longest_line = max((len(x.strip()) for x in lines), default=0)
    if 1 <= len(lines) <= 2 and word_count <= 7 and longest_line <= 22:
        score += 10
    elif word_count <= 10:
        score += 6
        fixes.append(f"Header text ({word_count} words, max line {longest_line} chars) is slightly dense for 0.5s scroll-stop; aim for <= 6 words.")
    else:
        score += 2
        fixes.append(f"Header text too long ({word_count} words) for SAFE_TEXT_MAX_W={SAFE_TEXT_MAX_W}px quick glance; trim to 2 crisp lines.")

    final_score = max(0, min(100, round(score)))
    grade = "A" if final_score >= 85 else ("B" if final_score >= 72 else ("C" if final_score >= 58 else "D"))

    return {
        "image_analyzed": str(target_img),
        "layout_theme": theme_name,
        "scroll_stop_score": final_score,
        "grade": grade,
        "passed": final_score >= 72 and min_wcag >= 4.5,
        "saliency_metrics": sal,
        "contrast_checks": {
            "header_line1_wcag": c1,
            "header_line2_wcag": c2,
            "min_header_wcag": min_wcag,
            "canvas_vs_dark_ui_ratio": canvas_vs_dark_ui,
            "canvas_vs_light_ui_ratio": canvas_vs_light_ui,
        },
        "title_lines": lines,
        "safe_text_max_width_px": SAFE_TEXT_MAX_W,
        "fixes": fixes,
    }
