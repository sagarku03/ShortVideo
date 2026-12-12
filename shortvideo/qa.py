"""Pre-render visual quality guard: detects corrupt/blank, blurry, under/overexposed, low-entropy, 2x2 grid, and non-2D frames."""

import concurrent.futures
import math
import os
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter, ImageStat


def _measure_image_properties(im: Image.Image, max_blur_dim: int = 512) -> dict:
    """Measure edge sharpness, perceived brightness percentiles, and Shannon entropy using Pillow + NumPy."""
    ratio = max(im.width, im.height) / float(max_blur_dim)
    if ratio > 1.0:
        resized = im.resize(
            (max(1, int(im.width // ratio)), max(1, int(im.height // ratio))),
            Image.Resampling.BILINEAR,
        )
    else:
        resized = im
    gray = resized.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edge_var = float(ImageStat.Stat(edges).var[0])
    blurriness = round(math.sqrt(max(0.0, edge_var)), 2)
    gray_hist_std = round(float(np.std(gray.histogram())), 2)

    arr = np.asarray(resized, dtype=np.float32)
    perceived = np.sqrt(
        0.241 * (arr[:, :, 0] ** 2) + 0.691 * (arr[:, :, 1] ** 2) + 0.068 * (arr[:, :, 2] ** 2)
    ) / 255.0
    p5, p50, p99 = [round(float(x), 4) for x in np.percentile(perceived, [5, 50, 99])]
    entropy = round(float(resized.entropy()), 3)
    return {
        "blurriness": blurriness,
        "gray_hist_std": gray_hist_std,
        "brightness_p5": p5,
        "brightness_p50": p50,
        "brightness_p99": p99,
        "brightness_avg": round(float(np.mean(perceived)), 4),
        "entropy": entropy,
    }


def _assess_2d_comic_style(im: Image.Image) -> dict:
    """Measure black ink-outline vs photorealistic gradient density to verify 2D flat comic art."""
    probe = im.resize((512, 512), Image.Resampling.BILINEAR)
    arr = np.asarray(probe, dtype=np.float32)
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    dx = np.abs(arr[:, 1:] - arr[:, :-1]).mean(axis=2)
    dy = np.abs(arr[1:, :] - arr[:-1, :]).mean(axis=2)
    grad = np.zeros_like(luma)
    grad[:, :-1] += dx
    grad[:-1, :] += dy

    med_grad = float(((grad >= 4.0) & (grad <= 18.0)).mean())
    ink_ratio = float(((luma < 70.0) & (grad > 25.0)).mean())
    ink_to_grad = ink_ratio / max(0.05, med_grad)

    lap = np.abs(
        4.0 * luma[1:-1, 1:-1]
        - luma[:-2, 1:-1]
        - luma[2:, 1:-1]
        - luma[1:-1, :-2]
        - luma[1:-1, 2:]
    )
    flat_plateau = float((lap < 2.2).mean())

    q5 = (arr.astype(np.uint8) >> 3)
    codes = (
        (q5[:, :, 0].astype(np.uint32) << 10)
        | (q5[:, :, 1].astype(np.uint32) << 5)
        | q5[:, :, 2].astype(np.uint32)
    )
    uniq_5bit = int(np.unique(codes).size)

    is_non_2d = bool(
        (ink_ratio < 0.022 and med_grad > 0.19)
        or (ink_to_grad < 0.14 and uniq_5bit > 1300 and (med_grad > 0.27 or ink_ratio < 0.022))
        or (uniq_5bit > 4200 and ink_to_grad < 0.18)
        or (med_grad > 0.44 and ink_to_grad < 0.15)
        or (med_grad > 0.42 and uniq_5bit > 1400 and flat_plateau < 0.18)
    )

    return {
        "style_2d_ok": not is_non_2d,
        "ink_ratio": round(ink_ratio, 4),
        "med_grad": round(med_grad, 4),
        "ink_to_grad": round(ink_to_grad, 3),
        "flat_plateau": round(flat_plateau, 3),
        "uniq_5bit_colors": uniq_5bit,
    }


def trim_uniform_outer_border(im: Image.Image, max_pct: float = 0.14) -> tuple[Image.Image, bool]:
    """Strip uniform outer white/cream margins and thin solid panel frames for true edge-to-edge full bleed."""
    rgb = im.convert("RGB")
    arr = np.asarray(rgb, dtype=np.float32)
    h, w = arr.shape[:2]
    if h < 256 or w < 256:
        return rgb, False

    max_dx = max(4, int(w * max_pct))
    max_dy = max(4, int(h * max_pct))

    def _is_light_margin(line: np.ndarray) -> bool:
        return bool((line.mean() >= 235.0 and line.std(axis=0).mean() <= 8.0) or float(line.min()) >= 232.0)

    def _scan_light(a: np.ndarray) -> tuple[int, int, int, int]:
        ah, aw = a.shape[:2]
        t, b, l, r = 0, ah, 0, aw
        while t < min(max_dy, ah // 5) and _is_light_margin(a[t, :, :]):
            t += 1
        while (ah - b) < min(max_dy, ah // 5) and b > t + 64 and _is_light_margin(a[b - 1, :, :]):
            b -= 1
        while l < min(max_dx, aw // 5) and _is_light_margin(a[t:b, l, :]):
            l += 1
        while (aw - r) < min(max_dx, aw // 5) and r > l + 64 and _is_light_margin(a[t:b, r - 1, :]):
            r -= 1
        return l, t, r, b

    l1, t1, r1, b1 = _scan_light(arr)
    had_light = (l1 > 0 or t1 > 0 or r1 < w or b1 < h)

    # Second pass: strip thin uniform solid outer frame line (e.g. comic ink frame inside white margin or matching >=3 sides)
    sub = arr[t1:b1, l1:r1]
    sh, sw = sub.shape[:2]
    thin_lim = max(3, int(min(sh, sw) * 0.035))

    def _uniform_solid_side(lines: list[np.ndarray]) -> int:
        cnt = 0
        if not lines:
            return 0
        ref = np.median(lines[0], axis=0)
        for ln in lines:
            if ln.std(axis=0).mean() <= 12.0 and np.abs(ln.mean(axis=0) - ref).max() <= 24.0:
                cnt += 1
            else:
                break
        return cnt

    lt = _uniform_solid_side([sub[i, :, :] for i in range(min(thin_lim, sh // 6))])
    lb = _uniform_solid_side([sub[sh - 1 - i, :, :] for i in range(min(thin_lim, sh // 6))])
    ll = _uniform_solid_side([sub[:, i, :] for i in range(min(thin_lim, sw // 6))])
    lr = _uniform_solid_side([sub[:, sw - 1 - i, :] for i in range(min(thin_lim, sw // 6))])

    solid_sides = sum(1 for x in (lt, lb, ll, lr) if x > 0)
    if (had_light and solid_sides >= 2) or solid_sides >= 3:
        fl = min(w - 1, l1 + ll)
        ft = min(h - 1, t1 + lt)
        fr = max(fl + 64, l1 + sw - lr)
        fb = max(ft + 64, t1 + sh - lb)
        # Re-trim any slight residual cream fringe right inside the frame line
        inner = arr[ft:fb, fl:fr]
        il, it, ir, ib = _scan_light(inner)
        if il < 16 and it < 16 and (inner.shape[1] - ir) < 16 and (inner.shape[0] - ib) < 16:
            fl, ft, fr, fb = fl + il, ft + it, fl + ir, ft + ib
    else:
        fl, ft, fr, fb = l1, t1, r1, b1

    # Safety clamp: never strip more than 16% per edge or shrink below 256px
    if fl > int(w * 0.16) or ft > int(h * 0.16) or (w - fr) > int(w * 0.16) or (h - fb) > int(h * 0.16):
        return rgb, False
    if (fr - fl) < max(256, int(w * 0.70)) or (fb - ft) < max(256, int(h * 0.70)):
        return rgb, False
    changed = fl > 0 or ft > 0 or fr < w or fb < h
    return (rgb.crop((fl, ft, fr, fb)), True) if changed else (rgb, False)


def inspect_scene_image(img_path: Path, min_dim: int = 512, require_2d: bool = True) -> dict:
    """Inspect a single scene image for blank renders, resolution issues, 2x2 grids, and non-2D/photorealistic drift."""
    p = Path(img_path)
    issues: list[str] = []
    warnings: list[str] = []
    try:
        with Image.open(p) as raw_im:
            im = raw_im.convert("RGB")
    except Exception as exc:
        return {"file": p.name, "ok": False, "style_2d_ok": False, "issues": [f"Unreadable image '{p.name}': {exc}"], "warnings": []}

    w, h = im.size
    if min(w, h) < min_dim:
        warnings.append(f"Low resolution {w}x{h} (< {min_dim}px min) on '{p.name}'.")
    aspect_ratio = round(w / max(1, h), 3)
    if abs(aspect_ratio - 0.75) > 0.08:
        warnings.append(
            f"Non-3:4 portrait aspect ratio {aspect_ratio:.2f} ({w}x{h}) on '{p.name}' (ideal 3:4 = 0.75)."
        )

    arr = np.asarray(im, dtype=np.float32)
    mean_lum = float(arr.mean())
    std_lum = float(arr.std())

    if std_lum < 7.5:
        issues.append(f"Blank/flat render detected on '{p.name}' (std={std_lum:.1f} < 7.5).")
    elif mean_lum < 14.0 or mean_lum > 246.0:
        warnings.append(f"Extreme exposure on '{p.name}' (mean={mean_lum:.1f}).")

    # 2x2 split-grid detector: check center midlines across +/- 20px gutter band
    is_grid = False
    if min(w, h) >= 256:
        gray = arr.mean(axis=2)
        cy, cx = h // 2, w // 2
        off = min(20, max(6, min(w, h) // 32))
        h_seam_jump = max(float(np.mean(np.abs(gray[cy, :] - gray[cy - d, :]))) for d in (6, off))
        v_seam_jump = max(float(np.mean(np.abs(gray[:, cx] - gray[:, cx - d]))) for d in (6, off))
        h_flat = float(np.std(gray[cy, :])) < 14.0
        v_flat = float(np.std(gray[:, cx])) < 14.0
        if (h_flat and v_flat) and (h_seam_jump > 18.0 or v_seam_jump > 18.0):
            is_grid = True
            grid_msg = f"Multi-panel 2x2 split grid detected in '{p.name}' (regenerate as single full-bleed 3:4 scene)."
            if require_2d:
                issues.append(grid_msg)
            else:
                warnings.append(grid_msg)

    props = _measure_image_properties(im)
    if std_lum >= 7.5:
        if props["blurriness"] < 6.0 and props["gray_hist_std"] > 50.0:
            issues.append(
                f"Severely blurry/unfocused frame on '{p.name}' (blurriness={props['blurriness']}). Regenerate sharp 2D comic art."
            )
        elif props["blurriness"] < 11.5:
            warnings.append(
                f"Low edge sharpness on '{p.name}' (blurriness={props['blurriness']})."
            )
        if props["brightness_p99"] < 0.24:
            warnings.append(
                f"Underexposed/too dark frame on '{p.name}' (p99_brightness={props['brightness_p99']})."
            )
        elif props["brightness_p5"] > 0.88:
            warnings.append(
                f"Overexposed/washed-out frame on '{p.name}' (p5_brightness={props['brightness_p5']})."
            )
        if props["entropy"] < 3.2:
            warnings.append(
                f"Low visual information density on '{p.name}' (entropy={props['entropy']})."
            )

    style_metrics = _assess_2d_comic_style(im)
    if require_2d and std_lum >= 7.5 and not style_metrics["style_2d_ok"]:
        issues.append(
            f"NON_2D_STYLE photorealistic/3D image detected on '{p.name}' "
            f"(ink_to_grad={style_metrics['ink_to_grad']}, med_grad={style_metrics['med_grad']}, "
            f"colors5={style_metrics['uniq_5bit_colors']}): regenerate as 2D flat cartoon comic ONLY."
        )

    return {
        "file": p.name,
        "ok": len(issues) == 0,
        "style_2d_ok": style_metrics["style_2d_ok"],
        "style_metrics": style_metrics,
        "quality_metrics": props,
        "size": [w, h],
        "mean_luma": round(mean_lum, 2),
        "std_luma": round(std_lum, 2),
        "possible_grid": is_grid,
        "issues": issues,
        "warnings": warnings,
    }


def audit_visual_assets(
    scenes_dir: Path,
    scene_files: list[str],
    min_dim: int = 512,
    require_2d: bool = True,
) -> dict:
    """Run visual QA in parallel across unique scene assets before video encoding."""
    unique_names: list[str] = []
    seen = set()
    for fname in scene_files:
        if fname not in seen:
            seen.add(fname)
            unique_names.append(fname)

    workers = min(4, max(1, os.cpu_count() or 2), max(1, len(unique_names)))
    if workers > 1 and len(unique_names) >= 3:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            reports = list(
                pool.map(
                    lambda fn: inspect_scene_image(scenes_dir / fn, min_dim=min_dim, require_2d=require_2d),
                    unique_names,
                )
            )
    else:
        reports = [inspect_scene_image(scenes_dir / fn, min_dim=min_dim, require_2d=require_2d) for fn in unique_names]

    errors = []
    warnings = []
    non_2d_files = []
    blurry_files = []
    dark_files = []
    washed_out_files = []
    for rep in reports:
        errors.extend(rep["issues"])
        warnings.extend(rep["warnings"])
        if not rep.get("style_2d_ok", True):
            non_2d_files.append(rep["file"])
        qm = rep.get("quality_metrics") or {}
        if qm and qm.get("blurriness", 99.0) < 11.5:
            blurry_files.append(rep["file"])
        if qm and qm.get("brightness_p99", 1.0) < 0.24:
            dark_files.append(rep["file"])
        if qm and qm.get("brightness_p5", 0.0) > 0.88:
            washed_out_files.append(rep["file"])

    return {
        "passed": len(errors) == 0,
        "checked_count": len(reports),
        "non_2d_files": non_2d_files,
        "blurry_files": blurry_files,
        "dark_files": dark_files,
        "washed_out_files": washed_out_files,
        "errors": errors,
        "warnings": warnings,
        "reports": reports,
    }
