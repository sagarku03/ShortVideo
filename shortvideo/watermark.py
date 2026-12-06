"""Multi-scale NCC corner sparkle detector and reverse-alpha watermark remover."""

import math
from functools import lru_cache
from pathlib import Path
from PIL import Image

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


@lru_cache(maxsize=64)
def generate_sparkle_alpha(
    size: int,
    exp_p: float = 0.68,
    slope: float = 18.0,
) -> tuple[float, ...]:
    """Generate a normalized [0..1] 4-point astroid star alpha template of given square size."""
    sz = max(8, int(size))
    half = (sz - 1) / 2.0
    out: list[float] = []
    for y in range(sz):
        ny = abs(y - half) / max(1.0, half)
        ny_p = ny ** exp_p
        for x in range(sz):
            nx = abs(x - half) / max(1.0, half)
            d = (nx ** exp_p + ny_p) - 1.0
            v = 0.5 - d * slope
            out.append(0.0 if v <= 0.0 else (1.0 if v >= 1.0 else v))
    return tuple(out)


def _subpixel_alpha_np(size: int, dx: float = 0.0, dy: float = 0.0, exp_p: float = 0.68, slope: float = 18.0):
    sz = max(8, int(size))
    half = (sz - 1) / 2.0
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float64)
    nx = np.abs(xx - (half + dx)) / max(1.0, half)
    ny = np.abs(yy - (half + dy)) / max(1.0, half)
    d = (nx ** exp_p + ny ** exp_p) - 1.0
    return np.clip(0.5 - d * slope, 0.0, 1.0)


def _ncc_at(lum_grid: list[float], w: int, h: int, alpha: tuple[float, ...], size: int, ix: int, iy: int) -> float:
    """Pure-Python Normalized Cross-Correlation fallback at a single (ix, iy) window."""
    if ix < 0 or iy < 0 or ix + size > w or iy + size > h:
        return -1.0
    m = size * size
    s = o = y_sum = vv = r_sum = 0.0
    a_idx = 0
    for dy in range(size):
        row_off = (iy + dy) * w + ix
        for dx in range(size):
            lum = lum_grid[row_off + dx]
            cc = alpha[a_idx]
            a_idx += 1
            s += cc * lum
            o += cc
            y_sum += cc * cc
            vv += lum
            r_sum += lum * lum
    b = o / m
    xm = vv / m
    cov = s / m - b * xm
    var_a = max(0.0, y_sum / m - b * b)
    var_l = max(0.0, r_sum / m - xm * xm)
    denom = math.sqrt(var_a) * math.sqrt(var_l)
    return (cov / denom) if denom >= 1e-4 else -1.0


def _best_ncc_numpy(roi_lum: "np.ndarray", roi_int: "np.ndarray", roi_sq_int: "np.ndarray", size: int) -> tuple[int, int, float]:
    """Compute exact 2D Normalized Cross-Correlation over an entire ROI via FFT + integral images."""
    rh, rw = roi_lum.shape
    if size > rh or size > rw:
        return 0, 0, -1.0
    tpl = np.asarray(generate_sparkle_alpha(size), dtype=np.float64).reshape((size, size))
    m = float(size * size)
    b = float(tpl.mean())
    var_a = float(np.mean(tpl * tpl) - b * b)
    if var_a <= 1e-8:
        return 0, 0, -1.0
    std_a = math.sqrt(var_a)

    vh = rh - size + 1
    vw = rw - size + 1
    box_sum = roi_int[size:, size:] - roi_int[:-size, size:] - roi_int[size:, :-size] + roi_int[:-size, :-size]
    box_sq = roi_sq_int[size:, size:] - roi_sq_int[:-size, size:] - roi_sq_int[size:, :-size] + roi_sq_int[:-size, :-size]

    xm = box_sum / m
    var_l = np.maximum(0.0, box_sq / m - xm * xm)
    std_l = np.sqrt(var_l)

    fh = 1 << (rh + size - 2).bit_length()
    fw = 1 << (rw + size - 2).bit_length()
    conv = np.fft.irfft2(
        np.fft.rfft2(roi_lum, s=(fh, fw)) * np.fft.rfft2(tpl[::-1, ::-1], s=(fh, fw)),
        s=(fh, fw),
    )
    corr_sum = conv[size - 1 : size - 1 + vh, size - 1 : size - 1 + vw]
    cov = corr_sum / m - b * xm
    denom = std_a * std_l
    with np.errstate(divide="ignore", invalid="ignore"):
        ncc_map = np.where(denom >= 1e-4, cov / denom, -1.0)

    flat_idx = int(np.argmax(ncc_map))
    by, bx = divmod(flat_idx, vw)
    return int(bx), int(by), float(ncc_map[by, bx])


def _scale_bounds(w: int, h: int) -> tuple[int, int]:
    vscale = min(w, h) / 720.0
    s_min = max(18, int(round(max(28.0 * vscale, 0.045 * min(w, h)))))
    s_max = max(s_min + 8, int(round(max(112.0 * vscale, 0.13 * min(w, h)))))
    return s_min, s_max


def _detect_numpy(rgb: Image.Image, threshold: float) -> dict | None:
    """Fast vectorized coarse-to-fine multi-scale sparkle detection using NumPy."""
    w, h = rgb.size
    arr_full = np.asarray(rgb, dtype=np.float64)
    lum_full = (0.299 * arr_full[:, :, 0] + 0.587 * arr_full[:, :, 1] + 0.114 * arr_full[:, :, 2]) / 255.0

    # Downsample to <= 384px max dimension for ultra-fast coarse scan
    scale_f = min(1.0, 384.0 / max(w, h))
    ww = max(64, int(round(w * scale_f)))
    wh = max(64, int(round(h * scale_f)))
    if scale_f < 1.0:
        w_im = rgb.resize((ww, wh), Image.Resampling.BILINEAR)
        w_arr = np.asarray(w_im, dtype=np.float64)
        w_lum = (0.299 * w_arr[:, :, 0] + 0.587 * w_arr[:, :, 1] + 0.114 * w_arr[:, :, 2]) / 255.0
    else:
        w_lum = lum_full

    s_min, s_max = _scale_bounds(w, h)
    w_smin = max(10, int(round(s_min * scale_f)))
    w_smax = max(w_smin + 4, int(round(s_max * scale_f)))
    scale_step = max(2, int(round(5 * scale_f)))

    sx0 = int(0.65 * ww)
    sy0 = int(0.65 * wh)
    c_roi = w_lum[sy0:, sx0:]
    crh, crw = c_roi.shape
    c_int = np.zeros((crh + 1, crw + 1), dtype=np.float64)
    c_sq = np.zeros((crh + 1, crw + 1), dtype=np.float64)
    c_int[1:, 1:] = np.cumsum(np.cumsum(c_roi, axis=0), axis=1)
    c_sq[1:, 1:] = np.cumsum(np.cumsum(c_roi * c_roi, axis=0), axis=1)

    best_coarse = {"size": w_smin, "x": sx0, "y": sy0, "ncc": -1.0}
    for s in range(w_smin, w_smax + 1, scale_step):
        if s >= crw or s >= crh:
            break
        bx, by, sc = _best_ncc_numpy(c_roi, c_int, c_sq, s)
        if sc > best_coarse["ncc"]:
            best_coarse = {"size": s, "x": sx0 + bx, "y": sy0 + by, "ncc": sc}

    if best_coarse["ncc"] < threshold * 0.72:
        return None

    # Full-resolution fine refinement (step=1 on scale inside local patch)
    s_f = int(round(best_coarse["size"] / scale_f))
    x_f = int(round(best_coarse["x"] / scale_f))
    y_f = int(round(best_coarse["y"] / scale_f))
    win_s = max(4, int(math.ceil(scale_step / scale_f)) + 2)
    s_lo = max(s_min, s_f - win_s)
    s_hi = min(s_max, s_f + win_s)
    margin = max(12, int(math.ceil(4.0 / scale_f)) + 4)

    rx0 = max(int(0.62 * w), x_f - margin)
    ry0 = max(int(0.62 * h), y_f - margin)
    rx1 = min(w, x_f + s_hi + margin)
    ry1 = min(h, y_f + s_hi + margin)
    f_roi = lum_full[ry0:ry1, rx0:rx1]
    frh, frw = f_roi.shape
    f_int = np.zeros((frh + 1, frw + 1), dtype=np.float64)
    f_sq = np.zeros((frh + 1, frw + 1), dtype=np.float64)
    f_int[1:, 1:] = np.cumsum(np.cumsum(f_roi, axis=0), axis=1)
    f_sq[1:, 1:] = np.cumsum(np.cumsum(f_roi * f_roi, axis=0), axis=1)

    best = {"size": s_f, "x": x_f, "y": y_f, "ncc": -1.0}
    for s2 in range(s_lo, s_hi + 1):
        if s2 > frw or s2 > frh:
            break
        bx, by, sc = _best_ncc_numpy(f_roi, f_int, f_sq, s2)
        if sc > best["ncc"]:
            best = {"size": s2, "x": rx0 + bx, "y": ry0 + by, "ncc": sc}

    if best["ncc"] < threshold:
        return None

    cx = best["x"] + best["size"] / 2.0
    cy = best["y"] + best["size"] / 2.0
    in_r = (w - cx) / w
    in_b = (h - cy) / h
    if not (0.025 <= in_r <= 0.25 and 0.025 <= in_b <= 0.25):
        return None
    return best


def detect_corner_sparkle(im: Image.Image, threshold: float = 0.55) -> dict | None:
    """Locate 4-point corner sparkle badge in bottom-right corner using coarse-to-fine multi-scale NCC."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    if w < 128 or h < 128:
        return None
    if np is not None:
        return _detect_numpy(rgb, threshold)

    scale_f = min(1.0, 384.0 / max(w, h))
    ww = max(64, int(round(w * scale_f)))
    wh = max(64, int(round(h * scale_f)))
    work_im = rgb.resize((ww, wh), Image.Resampling.BILINEAR) if scale_f < 1.0 else rgb
    work_lum = [(0.299 * r + 0.587 * g + 0.114 * b) / 255.0 for r, g, b in work_im.getdata()]

    s_min, s_max = _scale_bounds(w, h)
    w_smin = max(10, int(round(s_min * scale_f)))
    w_smax = max(w_smin + 4, int(round(s_max * scale_f)))
    scale_step = max(2, int(round(6 * scale_f)))
    spatial_step = max(2, int(round(4 * scale_f)))

    sx0 = int(0.65 * ww)
    sy0 = int(0.65 * wh)
    best_coarse = {"size": w_smin, "x": sx0, "y": sy0, "ncc": -1.0}
    for s in range(w_smin, w_smax + 1, scale_step):
        if s >= ww or s >= wh:
            break
        alpha = generate_sparkle_alpha(s)
        for yy in range(sy0, wh - s + 1, spatial_step):
            for xx in range(sx0, ww - s + 1, spatial_step):
                score = _ncc_at(work_lum, ww, wh, alpha, s, xx, yy)
                if score > best_coarse["ncc"]:
                    best_coarse = {"size": s, "x": xx, "y": yy, "ncc": score}

    if best_coarse["ncc"] < threshold * 0.72:
        return None

    full_x0 = int(0.62 * w)
    full_y0 = int(0.62 * h)
    crop_w = w - full_x0
    crop_h = h - full_y0
    crop_lum = [(0.299 * r + 0.587 * g + 0.114 * b) / 255.0 for r, g, b in rgb.crop((full_x0, full_y0, w, h)).getdata()]
    s_f = int(round(best_coarse["size"] / scale_f))
    x_f = int(round(best_coarse["x"] / scale_f)) - full_x0
    y_f = int(round(best_coarse["y"] / scale_f)) - full_y0
    win_xy = max(4, int(math.ceil(spatial_step / scale_f)) + 3)
    win_s = max(4, int(math.ceil(scale_step / scale_f)) + 2)

    best = {"size": s_f, "x": full_x0 + max(0, x_f), "y": full_y0 + max(0, y_f), "ncc": -1.0}
    for s2 in range(max(s_min, s_f - win_s), min(s_max, s_f + win_s) + 1):
        if s2 > crop_w or s2 > crop_h:
            break
        alpha = generate_sparkle_alpha(s2)
        for yy in range(max(0, y_f - win_xy), min(crop_h - s2, y_f + win_xy) + 1):
            for xx in range(max(0, x_f - win_xy), min(crop_w - s2, x_f + win_xy) + 1):
                score = _ncc_at(crop_lum, crop_w, crop_h, alpha, s2, xx, yy)
                if score > best["ncc"]:
                    best = {"size": s2, "x": full_x0 + xx, "y": full_y0 + yy, "ncc": score}

    if best["ncc"] < threshold:
        return None
    cx = best["x"] + best["size"] / 2.0
    cy = best["y"] + best["size"] / 2.0
    if not (0.025 <= (w - cx) / w <= 0.25 and 0.025 <= (h - cy) / h <= 0.25):
        return None
    return best


def _remove_numpy(rgb: Image.Image, det: dict) -> tuple[Image.Image, dict | None]:
    """Subpixel-aligned reverse alpha unblending + 1px anti-aliased contour rim healing."""
    ix, iy, size = det["x"], det["y"], det["size"]
    arr = np.asarray(rgb, dtype=np.float64)
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0

    # Refine subpixel (dx, dy) in [-0.5..+0.5]
    patch_l = lum[iy : iy + size, ix : ix + size]
    p_c = patch_l - patch_l.mean()
    p_norm = math.sqrt(float(np.sum(p_c * p_c)))
    best_sub = (-1.0, 0.0, 0.0, None)
    if p_norm > 1e-6:
        for ddx in (-0.5, -0.25, 0.0, 0.25, 0.5):
            for ddy in (-0.5, -0.25, 0.0, 0.25, 0.5):
                a = _subpixel_alpha_np(size, ddx, ddy)
                ac = a - a.mean()
                sc = float(np.sum(ac * p_c)) / (math.sqrt(float(np.sum(ac * ac))) * p_norm)
                if sc > best_sub[0]:
                    best_sub = (sc, ddx, ddy, a)
    ncc_fin, dx, dy, alpha = best_sub
    if alpha is None:
        return rgb, None

    rgb_patch = arr[iy : iy + size, ix : ix + size]
    outer = alpha < 0.02
    active = alpha > 0.15
    if not np.any(outer) or not np.any(active):
        return rgb, None

    # Validate neutral additive white veil across all 3 channels to reject non-watermark edges
    op_chs = []
    for c in range(3):
        bgc = float(np.median(rgb_patch[:, :, c][outer]))
        t = alpha[active]
        den = float(np.sum((t * t) * max(12.0, 255.0 - bgc)))
        num = float(np.sum(t * (rgb_patch[:, :, c][active] - bgc)))
        op_chs.append(num / den if den > 1e-3 else 0.0)

    if min(op_chs) < 0.08 or (max(op_chs) - min(op_chs)) > 0.14:
        return rgb, None

    opacity = max(0.10, min(0.92, sum(op_chs) / 3.0))
    al = np.clip(alpha * opacity, 0.0, 0.95)[:, :, None]
    unblended = np.clip((rgb_patch - al * 255.0) / (1.0 - al), 0.0, 255.0)

    # Heal 1px transition rim around the concave boundary where subpixel compression/aliasing differs
    raw_rim = (alpha > 0.01) & (alpha < 0.92)
    if np.any(raw_rim):
        rim = np.zeros_like(alpha, dtype=bool)
        for oy in (-1, 0, 1):
            for ox in (-1, 0, 1):
                ys0, ys1 = max(0, -oy), min(size, size - oy)
                xs0, xs1 = max(0, -ox), min(size, size - ox)
                rim[ys0 + oy : ys1 + oy, xs0 + ox : xs1 + ox] |= raw_rim[ys0:ys1, xs0:xs1]
        clean_w = (~rim).astype(np.float64)
        acc = np.zeros_like(unblended)
        wsum = np.zeros((size, size), dtype=np.float64)
        for oy in range(-2, 3):
            for ox in range(-2, 3):
                if ox == 0 and oy == 0:
                    continue
                ys0, ys1 = max(0, -oy), min(size, size - oy)
                xs0, xs1 = max(0, -ox), min(size, size - ox)
                wt = clean_w[ys0:ys1, xs0:xs1]
                acc[ys0 + oy : ys1 + oy, xs0 + ox : xs1 + ox] += unblended[ys0:ys1, xs0:xs1] * wt[:, :, None]
                wsum[ys0 + oy : ys1 + oy, xs0 + ox : xs1 + ox] += wt
        safe = rim & (wsum > 1e-4)
        nbr = acc / np.maximum(wsum, 1e-4)[:, :, None]
        unblended = np.where(safe[:, :, None], nbr, unblended)

    out = arr.copy()
    out[iy : iy + size, ix : ix + size] = unblended
    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8)), {
        "x": ix,
        "y": iy,
        "size": size,
        "ncc": round(ncc_fin, 3),
        "opacity": round(opacity, 3),
        "dx": dx,
        "dy": dy,
    }


def _estimate_corner_bg_and_opacity(px, alpha: tuple[float, ...], size: int, ix: int, iy: int):
    """Pure-Python opacity estimator with R/G/B uniformity validation."""
    outer_vals = [[], [], []]
    for dy in range(size):
        for dx in range(size):
            if alpha[dy * size + dx] < 0.02:
                r, g, b = px[ix + dx, iy + dy]
                outer_vals[0].append(r)
                outer_vals[1].append(g)
                outer_vals[2].append(b)
    if not outer_vals[0]:
        return 0.0, False

    bg_med = [sorted(ch)[len(ch) // 2] for ch in outer_vals]
    op_chs = []
    for ch_idx in range(3):
        num = den = 0.0
        for dy in range(size):
            for dx in range(size):
                t = alpha[dy * size + dx]
                if t <= 0.15:
                    continue
                val = px[ix + dx, iy + dy][ch_idx]
                num += t * (val - bg_med[ch_idx])
                den += (t * t) * max(12.0, 255.0 - bg_med[ch_idx])
        op_chs.append(num / den if den > 1e-3 else 0.0)

    if min(op_chs) < 0.08 or (max(op_chs) - min(op_chs)) > 0.14:
        return 0.0, False
    return max(0.10, min(0.92, sum(op_chs) / 3.0)), True


def remove_corner_watermark(im: Image.Image, threshold: float = 0.55) -> tuple[Image.Image, dict | None]:
    """Detect corner sparkle badge via NCC and cleanly invert alpha blending (I_clean = (I - a*255)/(1-a))."""
    rgb = im.convert("RGB")
    det = detect_corner_sparkle(rgb, threshold=threshold)
    if det is None:
        return rgb, None

    if np is not None:
        return _remove_numpy(rgb, det)

    w, h = rgb.size
    size = det["size"]
    ix, iy = det["x"], det["y"]
    alpha = generate_sparkle_alpha(size)
    out = rgb.copy()
    px = out.load()
    opacity, ok = _estimate_corner_bg_and_opacity(px, alpha, size, ix, iy)
    if not ok:
        return rgb, None

    for dy in range(size):
        yy = iy + dy
        if yy < 0 or yy >= h:
            continue
        for dx in range(size):
            xx = ix + dx
            if xx < 0 or xx >= w:
                continue
            al = alpha[dy * size + dx] * opacity
            if al < 0.005:
                continue
            al = min(0.95, al)
            inv = 1.0 - al
            r, g, b = px[xx, yy]
            px[xx, yy] = (
                int(round(max(0.0, min(255.0, (r - al * 255.0) / inv)))),
                int(round(max(0.0, min(255.0, (g - al * 255.0) / inv)))),
                int(round(max(0.0, min(255.0, (b - al * 255.0) / inv)))),
            )

    return out, {
        "x": ix,
        "y": iy,
        "size": size,
        "ncc": round(det["ncc"], 3),
        "opacity": round(opacity, 3),
    }


def batch_clean_watermarks(target_dir: Path, threshold: float = 0.55, dry_run: bool = False) -> dict:
    """Scan all images in target_dir and cleanly remove detected corner AI badges in place (unless dry_run)."""
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    files = sorted(p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)
    cleaned = []
    skipped = 0
    for p in files:
        with Image.open(p) as im:
            out_im, info = remove_corner_watermark(im, threshold=threshold)
        if info is None:
            skipped += 1
            continue
        if not dry_run:
            if p.suffix.lower() == ".png":
                out_im.save(p, format="PNG")
            else:
                out_im.save(p, quality=95)
        cleaned.append({"file": p.name, **info})
    return {
        "directory": str(target_dir),
        "scanned": len(files),
        "cleaned_count": len(cleaned),
        "skipped_count": skipped,
        "dry_run": dry_run,
        "cleaned": cleaned[:50],
    }
