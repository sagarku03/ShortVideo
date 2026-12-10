"""Pre-render AI visual quality guard: detects corrupt/blank frames, extreme exposures, and accidental 2x2 grids."""

import concurrent.futures
import os
from pathlib import Path
import numpy as np
from PIL import Image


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
        or (ink_to_grad < 0.14 and uniq_5bit > 1300)
        or (uniq_5bit > 2600 and ink_to_grad < 0.22)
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

    arr = np.asarray(im, dtype=np.float32)
    mean_lum = float(arr.mean())
    std_lum = float(arr.std())

    if std_lum < 7.5:
        issues.append(f"Blank/flat render detected on '{p.name}' (std={std_lum:.1f} < 7.5).")
    elif mean_lum < 14.0 or mean_lum > 246.0:
        warnings.append(f"Extreme exposure on '{p.name}' (mean={mean_lum:.1f}).")

    # 2x2 split-grid detector: check if both center horizontal & vertical midlines have continuous uniform gutters/seams
    is_grid = False
    if min(w, h) >= 256:
        gray = arr.mean(axis=2)
        cy, cx = h // 2, w // 2
        h_seam_jump = float(np.mean(np.abs(gray[cy, :] - gray[cy - 6, :])))
        v_seam_jump = float(np.mean(np.abs(gray[:, cx] - gray[:, cx - 6])))
        h_flat = float(np.std(gray[cy, :])) < 14.0
        v_flat = float(np.std(gray[:, cx])) < 14.0
        if (h_flat and v_flat) and (h_seam_jump > 18.0 or v_seam_jump > 18.0):
            is_grid = True
            warnings.append(
                f"Possible multi-panel 2x2 split grid detected in '{p.name}' (regenerate as single full-bleed 1:1 scene)."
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
    for rep in reports:
        errors.extend(rep["issues"])
        warnings.extend(rep["warnings"])
        if not rep.get("style_2d_ok", True):
            non_2d_files.append(rep["file"])

    return {
        "passed": len(errors) == 0,
        "checked_count": len(reports),
        "non_2d_files": non_2d_files,
        "errors": errors,
        "warnings": warnings,
        "reports": reports,
    }
