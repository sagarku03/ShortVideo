"""Pre-render AI visual quality guard: detects corrupt/blank frames, extreme exposures, and accidental 2x2 grids."""

from pathlib import Path
import numpy as np
from PIL import Image


def inspect_scene_image(img_path: Path, min_dim: int = 512) -> dict:
    """Inspect a single scene image for blank renders, resolution issues, or accidental 2x2 comic grids."""
    p = Path(img_path)
    issues: list[str] = []
    warnings: list[str] = []
    try:
        with Image.open(p) as raw_im:
            im = raw_im.convert("RGB")
    except Exception as exc:
        return {"file": p.name, "ok": False, "issues": [f"Unreadable image '{p.name}': {exc}"], "warnings": []}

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
        row_band = gray[max(0, cy - 3) : min(h, cy + 4), :]
        col_band = gray[:, max(0, cx - 3) : min(w, cx + 4)]
        # Strong continuous border/gutter: low longitudinal variance OR strong edge jump vs nearby interior band
        h_seam_jump = float(np.mean(np.abs(gray[cy, :] - gray[cy - 6, :])))
        v_seam_jump = float(np.mean(np.abs(gray[:, cx] - gray[:, cx - 6])))
        h_flat = float(np.std(gray[cy, :])) < 14.0
        v_flat = float(np.std(gray[:, cx])) < 14.0
        if (h_flat and v_flat) and (h_seam_jump > 18.0 or v_seam_jump > 18.0):
            is_grid = True
            warnings.append(
                f"Possible multi-panel 2x2 split grid detected in '{p.name}' (regenerate as single full-bleed 1:1 scene)."
            )

    return {
        "file": p.name,
        "ok": len(issues) == 0,
        "size": [w, h],
        "mean_luma": round(mean_lum, 2),
        "std_luma": round(std_lum, 2),
        "possible_grid": is_grid,
        "issues": issues,
        "warnings": warnings,
    }


def audit_visual_assets(scenes_dir: Path, scene_files: list[str], min_dim: int = 512) -> dict:
    """Run visual QA across unique scene assets before video encoding."""
    seen = set()
    reports = []
    errors = []
    warnings = []
    for fname in scene_files:
        if fname in seen:
            continue
        seen.add(fname)
        rep = inspect_scene_image(scenes_dir / fname, min_dim=min_dim)
        reports.append(rep)
        errors.extend(rep["issues"])
        warnings.extend(rep["warnings"])

    return {
        "passed": len(errors) == 0,
        "checked_count": len(reports),
        "errors": errors,
        "warnings": warnings,
        "reports": reports,
    }
