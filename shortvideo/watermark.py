"""Multi-scale NCC corner sparkle detector and reverse-alpha watermark remover."""

import concurrent.futures
import json
import math
import os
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


def _ncc_map_numpy(
    roi_lum: "np.ndarray", roi_int: "np.ndarray", roi_sq_int: "np.ndarray", size: int
) -> "np.ndarray | None":
    """Compute exact 2D Normalized Cross-Correlation map over an entire ROI via FFT + integral images."""
    rh, rw = roi_lum.shape
    if size > rh or size > rw:
        return None
    tpl = np.asarray(generate_sparkle_alpha(size), dtype=np.float64).reshape((size, size))
    m = float(size * size)
    b = float(tpl.mean())
    var_a = float(np.mean(tpl * tpl) - b * b)
    if var_a <= 1e-8:
        return None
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
        return np.where(denom >= 1e-4, cov / denom, -1.0)


def _best_ncc_numpy(roi_lum: "np.ndarray", roi_int: "np.ndarray", roi_sq_int: "np.ndarray", size: int) -> tuple[int, int, float]:
    """Compute peak (x, y, score) from exact 2D Normalized Cross-Correlation over an ROI."""
    ncc_map = _ncc_map_numpy(roi_lum, roi_int, roi_sq_int, size)
    if ncc_map is None:
        return 0, 0, -1.0
    vw = ncc_map.shape[1]
    flat_idx = int(np.argmax(ncc_map))
    by, bx = divmod(flat_idx, vw)
    return int(bx), int(by), float(ncc_map[by, bx])


def _valid_corner(x: int, y: int, size: int, w: int, h: int) -> bool:
    cx = x + size / 2.0
    cy = y + size / 2.0
    return (0.025 <= (w - cx) / w <= 0.28) and (0.025 <= (h - cy) / h <= 0.28)


def _extract_coarse_peaks(
    ncc_map: "np.ndarray",
    sx0: int,
    sy0: int,
    size: int,
    ww: int,
    wh: int,
    min_score: float,
    peaks: list[dict],
    min_sep: int,
) -> None:
    """Collect spatially distinct valid-corner coarse peaks from a 2D NCC map."""
    vh, vw = ncc_map.shape
    xs = sx0 + np.arange(vw, dtype=np.float64) + size / 2.0
    ys = sy0 + np.arange(vh, dtype=np.float64) + size / 2.0
    vx = (0.025 <= (ww - xs) / ww) & ((ww - xs) / ww <= 0.28)
    vy = (0.025 <= (wh - ys) / wh) & ((wh - ys) / wh <= 0.28)
    masked = np.where(np.outer(vy, vx), ncc_map, -1.0)

    for _ in range(4):
        flat_idx = int(np.argmax(masked))
        by, bx = divmod(flat_idx, vw)
        sc = float(masked[by, bx])
        if sc < min_score:
            break
        px, py = sx0 + int(bx), sy0 + int(by)
        merged = False
        for existing in peaks:
            if abs(existing["x"] - px) <= min_sep and abs(existing["y"] - py) <= min_sep:
                if sc > existing["ncc"]:
                    existing.update({"size": size, "x": px, "y": py, "ncc": sc})
                merged = True
                break
        if not merged:
            peaks.append({"size": size, "x": px, "y": py, "ncc": sc})
        y0 = max(0, by - min_sep)
        y1 = min(vh, by + min_sep + 1)
        x0 = max(0, bx - min_sep)
        x1 = min(vw, bx + min_sep + 1)
        masked[y0:y1, x0:x1] = -1.0


def _harmonic_bg_lum(patch: "np.ndarray", outer_mask: "np.ndarray", iters: int = 14) -> "np.ndarray":
    b_loc = np.where(outer_mask, patch, float(np.median(patch[outer_mask])))
    for _ in range(iters):
        nb = (
            np.roll(b_loc, 1, 0) + np.roll(b_loc, -1, 0)
            + np.roll(b_loc, 1, 1) + np.roll(b_loc, -1, 1)
        ) * 0.25
        b_loc = np.where(outer_mask, patch, nb)
    return b_loc


def _unit_grad_xy(lum: "np.ndarray", thresh_low: float = 0.003, floor: float = 0.015) -> tuple["np.ndarray", "np.ndarray"]:
    gx = np.zeros_like(lum)
    gy = np.zeros_like(lum)
    gx[:, 1:-1] = (lum[:, 2:] - lum[:, :-2]) * 0.5
    gy[1:-1, :] = (lum[2:, :] - lum[:-2, :]) * 0.5
    mag = np.hypot(gx, gy)
    den = np.maximum(mag, floor)
    ugx = np.where(mag >= thresh_low, gx / den, 0.0)
    ugy = np.where(mag >= thresh_low, gy / den, 0.0)
    return ugx, ugy


def _octant_veil_check(arr_full: "np.ndarray", x: int, y: int, size: int, exp_p: float) -> tuple[int, int, int, float]:
    """Verify neutral white additive step across all 8 octants of the 4-point star perimeter."""
    a = _subpixel_alpha_np(size, 0.0, 0.0, exp_p=exp_p, slope=16.0)
    agx = np.zeros_like(a)
    agy = np.zeros_like(a)
    agx[:, 1:-1] = (a[:, 2:] - a[:, :-2]) * 0.5
    agy[1:-1, :] = (a[2:, :] - a[:-2, :]) * 0.5
    amag = np.hypot(agx, agy)
    rim = (a > 0.25) & (a < 0.75) & (amag > 0.08)
    ys, xs = np.nonzero(rim)
    if len(ys) < 16:
        return 0, 0, 8, 0.0

    nx = agx[ys, xs] / amag[ys, xs]
    ny = agy[ys, xs] / amag[ys, xs]
    step = max(2.2, size * 0.045)
    iy = np.clip(np.round(ys + ny * step).astype(int), 0, size - 1)
    ix = np.clip(np.round(xs + nx * step).astype(int), 0, size - 1)
    oy = np.clip(np.round(ys - ny * step).astype(int), 0, size - 1)
    ox = np.clip(np.round(xs - nx * step).astype(int), 0, size - 1)
    ang = np.arctan2(ys - (size - 1) / 2.0, xs - (size - 1) / 2.0)
    octant = np.floor((ang + math.pi) / (math.pi / 4.0)).astype(int) % 8

    patch_rgb = arr_full[y : y + size, x : x + size]
    oct_ops: list[float] = []
    neutral_ok = 0
    for o in range(8):
        m = octant == o
        if not np.any(m):
            continue
        chs: list[float] = []
        for c in range(3):
            out_v = patch_rgb[oy[m], ox[m], c]
            in_v = patch_rgb[iy[m], ix[m], c]
            valid = (255.0 - out_v) > 14.0
            if np.any(valid):
                chs.append(float(np.median((in_v[valid] - out_v[valid]) / (255.0 - out_v[valid]))))
            else:
                chs.append(0.0)
        oct_ops.append(sum(chs) / 3.0)
        if min(chs) >= 0.015 and (max(chs) - min(chs)) <= 0.14:
            neutral_ok += 1

    pos_oct = sum(1 for v in oct_ops if v >= 0.025)
    neg_oct = sum(1 for v in oct_ops if v <= -0.015)
    med_op = float(np.median(oct_ops)) if oct_ops else 0.0
    return pos_oct, neutral_ok, neg_oct, med_op


def _refine_candidate_numpy(
    arr_full: "np.ndarray",
    lum_full: "np.ndarray",
    ugx_full: "np.ndarray",
    ugy_full: "np.ndarray",
    w: int,
    h: int,
    s_f: int,
    x_f: int,
    y_f: int,
    s_min: int,
    s_max: int,
    threshold: float,
) -> dict | None:
    """Fast rim-cosine local alignment + 8-octant geometric veil proof + single harmonic residual check."""
    x0_lo = max(int(0.60 * w), x_f - 6)
    y0_lo = max(int(0.60 * h), y_f - 6)
    s_lo = max(s_min, s_f - 6)
    s_hi = min(s_max, s_f + 6)

    best_rc = (-1.0, x_f, y_f, max(s_lo, min(s_hi, s_f)), 0.68)
    for s2 in range(s_lo, s_hi + 1, 2):
        for ep in (0.64, 0.68, 0.72):
            a = _subpixel_alpha_np(s2, 0.0, 0.0, exp_p=ep, slope=16.0)
            agx = np.zeros_like(a)
            agy = np.zeros_like(a)
            agx[:, 1:-1] = (a[:, 2:] - a[:, :-2]) * 0.5
            agy[1:-1, :] = (a[2:, :] - a[:-2, :]) * 0.5
            norm_a = max(float(np.sum(np.hypot(agx, agy))), 1e-6)
            for yy in range(y0_lo, min(h - s2, y_f + 7), 2):
                for xx in range(x0_lo, min(w - s2, x_f + 7), 2):
                    rc = float(np.sum(ugx_full[yy : yy + s2, xx : xx + s2] * agx + ugy_full[yy : yy + s2, xx : xx + s2] * agy)) / norm_a
                    if rc > best_rc[0]:
                        best_rc = (rc, xx, yy, s2, ep)

    # 1px fine polish around best rim-cos hit
    _, bx0, by0, bs0, bep = best_rc
    for s2 in range(max(s_min, bs0 - 1), min(s_max, bs0 + 2)):
        a = _subpixel_alpha_np(s2, 0.0, 0.0, exp_p=bep, slope=16.0)
        agx = np.zeros_like(a)
        agy = np.zeros_like(a)
        agx[:, 1:-1] = (a[:, 2:] - a[:, :-2]) * 0.5
        agy[1:-1, :] = (a[2:, :] - a[:-2, :]) * 0.5
        norm_a = max(float(np.sum(np.hypot(agx, agy))), 1e-6)
        for yy in range(max(int(0.60 * h), by0 - 2), min(h - s2, by0 + 3)):
            for xx in range(max(int(0.60 * w), bx0 - 2), min(w - s2, bx0 + 3)):
                rc = float(np.sum(ugx_full[yy : yy + s2, xx : xx + s2] * agx + ugy_full[yy : yy + s2, xx : xx + s2] * agy)) / norm_a
                if rc > best_rc[0]:
                    best_rc = (rc, xx, yy, s2, bep)

    rc, bx, by, bs, bep = best_rc
    if not _valid_corner(bx, by, bs, w, h) or rc < max(0.32, threshold * 0.72):
        return None

    pos_oct, neut_oct, neg_oct, med_op = _octant_veil_check(arr_full, bx, by, bs, bep)
    if not ((pos_oct >= 6 and neg_oct <= 2) or (pos_oct >= 5 and neg_oct == 0 and neut_oct >= 5)):
        return None
    if neut_oct < 4 or med_op < 0.045:
        return None

    # Compute combined NCC (raw + harmonic residual once) for unified [0..1] confidence score
    a = _subpixel_alpha_np(bs, 0.0, 0.0, exp_p=bep, slope=16.0)
    ac = a - a.mean()
    na = math.sqrt(float(np.sum(ac * ac)))
    p = lum_full[by : by + bs, bx : bx + bs]
    pc = p - p.mean()
    den_raw = na * math.sqrt(float(np.sum(pc * pc)))
    raw_ncc = float(np.sum(ac * pc)) / den_raw if den_raw > 1e-6 else -1.0

    outer = a < 0.02
    resid = p - _harmonic_bg_lum(p, outer, iters=16) if np.any(outer) else pc
    res_c = resid - resid.mean()
    den_h = na * math.sqrt(float(np.sum(res_c * res_c)))
    harm_ncc = float(np.sum(ac * res_c)) / den_h if den_h > 1e-6 else -1.0

    comb_ncc = max(raw_ncc, harm_ncc, rc)
    if comb_ncc < threshold:
        return None
    return {
        "size": bs,
        "x": bx,
        "y": by,
        "ncc": comb_ncc,
        "rim_cos": rc,
        "med_op": med_op,
        "exp_p": bep,
        "harmonic": harm_ncc > raw_ncc,
    }


def _scale_bounds(w: int, h: int) -> tuple[int, int]:
    vscale = min(w, h) / 720.0
    s_min = max(18, int(round(max(28.0 * vscale, 0.045 * min(w, h)))))
    s_max = max(s_min + 8, int(round(max(112.0 * vscale, 0.13 * min(w, h)))))
    return s_min, s_max


def _detect_candidates_numpy(rgb: Image.Image, threshold: float) -> list[dict]:
    """Fast rim-cosine + 8-octant neutral-step sparkle detector resistant to comic ink and distractors."""
    w, h = rgb.size
    arr_full = np.asarray(rgb, dtype=np.float64)
    lum_full = (0.299 * arr_full[:, :, 0] + 0.587 * arr_full[:, :, 1] + 0.114 * arr_full[:, :, 2]) / 255.0
    ugx_full, ugy_full = _unit_grad_xy(lum_full)

    # Scan bottom-right ROI at up to 1024px resolution so even faint (~5%) watermarks keep crisp 1px edges
    scale_f = min(1.0, 1024.0 / max(w, h))
    s_min, s_max = _scale_bounds(w, h)
    sx0_f, sy0_f = int(0.60 * w), int(0.60 * h)
    if scale_f < 1.0:
        ww = max(64, int(round(w * scale_f)))
        wh = max(64, int(round(h * scale_f)))
        w_arr = np.asarray(rgb.resize((ww, wh), Image.Resampling.BILINEAR), dtype=np.float64)
        w_lum = (0.299 * w_arr[:, :, 0] + 0.587 * w_arr[:, :, 1] + 0.114 * w_arr[:, :, 2]) / 255.0
        sx0, sy0 = int(0.60 * ww), int(0.60 * wh)
        ugx_roi, ugy_roi = _unit_grad_xy(w_lum[sy0:, sx0:])
        w_smin = max(16, int(round(s_min * scale_f)))
        w_smax = max(w_smin + 4, int(round(s_max * scale_f)))
    else:
        ww, wh = w, h
        sx0, sy0 = sx0_f, sy0_f
        ugx_roi = ugx_full[sy0:, sx0:]
        ugy_roi = ugy_full[sy0:, sx0:]
        w_smin, w_smax = s_min, s_max

    rh, rw = ugx_roi.shape
    fh = 1 << (rh + w_smax).bit_length()
    fw = 1 << (rw + w_smax).bit_length()
    fgx = np.fft.rfft2(ugx_roi, s=(fh, fw))
    fgy = np.fft.rfft2(ugy_roi, s=(fh, fw))

    scale_step = max(4, int(round((w_smax - w_smin) / 8.0)))
    min_sep = max(10, w_smin // 2)
    coarse_peaks: list[dict] = []
    min_rim = max(0.18, threshold * 0.42)
    for s in range(w_smin, w_smax + 1, scale_step):
        if s >= rw or s >= rh:
            break
        a = _subpixel_alpha_np(s, 0.0, 0.0, exp_p=0.68, slope=16.0)
        agx = np.zeros_like(a)
        agy = np.zeros_like(a)
        agx[:, 1:-1] = (a[:, 2:] - a[:, :-2]) * 0.5
        agy[1:-1, :] = (a[2:, :] - a[:-2, :]) * 0.5
        norm_a = max(float(np.sum(np.hypot(agx, agy))), 1e-6)
        # FFT linearity combines X and Y gradient correlations into one inverse transform
        spec = fgx * np.fft.rfft2(agx[::-1, ::-1], s=(fh, fw)) + fgy * np.fft.rfft2(agy[::-1, ::-1], s=(fh, fw))
        dot = np.fft.irfft2(spec, s=(fh, fw))
        vh, vw = rh - s + 1, rw - s + 1
        rmap = dot[s - 1 : s - 1 + vh, s - 1 : s - 1 + vw] / norm_a
        _extract_coarse_peaks(rmap, sx0, sy0, s, ww, wh, min_rim, coarse_peaks, min_sep)

    coarse_peaks.sort(key=lambda d: d["ncc"], reverse=True)
    seeds: list[tuple[int, int, int]] = [
        (int(round(p["size"] / scale_f)), int(round(p["x"] / scale_f)), int(round(p["y"] / scale_f)))
        for p in coarse_peaks[:5]
    ]

    # Canonical Google Flow star seed (~16.6% inset from bottom-right, size ~7.0% of min dim)
    flow_s = max(s_min, min(s_max, int(round(0.070 * min(w, h)))))
    flow_x = max(int(0.62 * w), min(w - flow_s, int(round(0.834 * w - flow_s / 2.0))))
    flow_y = max(int(0.62 * h), min(h - flow_s, int(round(0.834 * h - flow_s / 2.0))))
    sep_full = max(14, s_min // 2)
    if not any(abs(sx - flow_x) <= sep_full and abs(sy - flow_y) <= sep_full for _, sx, sy in seeds):
        seeds.append((flow_s, flow_x, flow_y))

    refined: list[dict] = []
    for s_f, x_f, y_f in seeds:
        cand = _refine_candidate_numpy(
            arr_full, lum_full, ugx_full, ugy_full, w, h, s_f, x_f, y_f, s_min, s_max, threshold
        )
        if cand is None:
            continue
        duplicate = False
        for existing in refined:
            if abs(existing["x"] - cand["x"]) <= sep_full and abs(existing["y"] - cand["y"]) <= sep_full:
                if cand["ncc"] > existing["ncc"]:
                    existing.update(cand)
                duplicate = True
                break
        if not duplicate:
            refined.append(cand)

    refined.sort(key=lambda d: (d.get("rim_cos", 0.0), d["ncc"]), reverse=True)
    return refined


def _detect_numpy(rgb: Image.Image, threshold: float) -> dict | None:
    cands = _detect_candidates_numpy(rgb, threshold)
    return cands[0] if cands else None


def detect_corner_sparkle(im: Image.Image, threshold: float = 0.43) -> dict | None:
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
    if not (0.025 <= (w - cx) / w <= 0.28 and 0.025 <= (h - cy) / h <= 0.28):
        return None
    return best


def _remove_numpy(rgb: Image.Image, det: dict) -> tuple[Image.Image, dict | None]:
    """Subpixel + multi-shape reverse alpha unblending with harmonic local background & razor-sharp 1px rim heal."""
    ix, iy, size = det["x"], det["y"], det["size"]
    base_ep = float(det.get("exp_p", 0.68))
    arr = np.asarray(rgb, dtype=np.float64)
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0

    # Refine subpixel (dx, dy), slope, and astroid sharpness exp_p (using harmonic residual if background varies strongly)
    patch_l = lum[iy : iy + size, ix : ix + size]
    p_c = patch_l - patch_l.mean()
    p_norm = math.sqrt(float(np.sum(p_c * p_c)))
    base_outer = _subpixel_alpha_np(size, 0.0, 0.0, exp_p=base_ep, slope=16.0) < 0.02
    if np.any(base_outer) and (det.get("harmonic") or det.get("ncc", 1.0) < 0.72):
        r_l = patch_l - _harmonic_bg_lum(patch_l, base_outer, iters=16)
        r_c = r_l - r_l.mean()
        r_norm = math.sqrt(float(np.sum(r_c * r_c)))
    else:
        r_c, r_norm = p_c, p_norm
    best_sub = (-1.0, 0.0, 0.0, base_ep, 16.0, None)
    if p_norm > 1e-6 or r_norm > 1e-6:
        ep_cands = sorted({round(max(0.54, min(0.76, base_ep + d)), 2) for d in (-0.04, 0.0, 0.04)})
        for ep in ep_cands:
            for sl in (12.0, 16.0, 20.0):
                for ddx in (-0.5, -0.25, 0.0, 0.25, 0.5):
                    for ddy in (-0.5, -0.25, 0.0, 0.25, 0.5):
                        a = _subpixel_alpha_np(size, ddx, ddy, exp_p=ep, slope=sl)
                        ac = a - a.mean()
                        an = math.sqrt(float(np.sum(ac * ac)))
                        sc_p = float(np.sum(ac * p_c)) / (an * p_norm) if p_norm > 1e-6 else -1.0
                        sc_r = float(np.sum(ac * r_c)) / (an * r_norm) if r_norm > 1e-6 else -1.0
                        sc = max(sc_p, sc_r)
                        if sc > best_sub[0]:
                            best_sub = (sc, ddx, ddy, ep, sl, a)
    ncc_fin, dx, dy, ep_fin, sl_fin, alpha = best_sub
    det_rim = float(det.get("rim_cos", 0.0))
    if alpha is None or (ncc_fin < 0.40 and det_rim < 0.45):
        return rgb, None

    rgb_patch = arr[iy : iy + size, ix : ix + size]
    outer = alpha < 0.02
    core = alpha > 0.45
    if not np.any(outer) or not np.any(core):
        return rgb, None

    # Estimate spatially varying local background b_est across split light/dark regions via harmonic outer diffusion
    b_est = rgb_patch.copy()
    for c in range(3):
        med = float(np.median(rgb_patch[:, :, c][outer]))
        b_ch = np.where(outer, rgb_patch[:, :, c], med)
        for _ in range(18):
            nb = (
                np.roll(b_ch, 1, 0) + np.roll(b_ch, -1, 0)
                + np.roll(b_ch, 1, 1) + np.roll(b_ch, -1, 1)
            ) * 0.25
            b_ch = np.where(outer, rgb_patch[:, :, c], nb)
        b_est[:, :, c] = b_ch

    # Validate neutral additive white veil across all 3 channels via robust core median (or octant rim step across stripes)
    op_chs = []
    for c in range(3):
        denom = (255.0 - b_est[:, :, c][core]) * alpha[core]
        valid = denom > 8.0
        if np.any(valid):
            vals = (rgb_patch[:, :, c][core][valid] - b_est[:, :, c][core][valid]) / denom[valid]
            op_chs.append(float(np.median(vals)))
        else:
            op_chs.append(0.0)

    det_med_op = float(det.get("med_op", 0.0))
    if min(op_chs) < 0.05 or (max(op_chs) - min(op_chs)) > 0.16:
        if det_rim >= 0.45 and 0.05 <= det_med_op <= 0.85:
            opacity = det_med_op
            ncc_fin = max(ncc_fin, det_rim)
        else:
            return rgb, None
    else:
        core_op = sum(op_chs) / 3.0
        # When interior ink/lights inside core drag harmonic core estimate below 8-octant rim opacity, trust local rim step
        if det_rim >= 0.48 and 0.05 <= det_med_op <= 0.85 and det_med_op > core_op + 0.03:
            opacity = det_med_op
        else:
            opacity = core_op
        opacity = max(0.06, min(0.92, opacity))

    al = np.clip(alpha * opacity, 0.0, 0.94)[:, :, None]
    unblended = np.clip((rgb_patch - al * 255.0) / (1.0 - al), 0.0, 255.0)

    # Dilate anti-aliased rim by 1px so subtle Flow curve halos vanish cleanly without smearing interior ink lines
    rim0 = (alpha > 0.01) & (alpha < 0.92)
    rim = rim0 | np.roll(rim0, 1, 0) | np.roll(rim0, -1, 0) | np.roll(rim0, 1, 1) | np.roll(rim0, -1, 1)
    if np.any(rim):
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
        unblended = np.where(safe[:, :, None], 0.85 * nbr + 0.15 * unblended, unblended)

    out = arr.copy()
    out[iy : iy + size, ix : ix + size] = unblended
    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8)), {
        "x": ix,
        "y": iy,
        "size": size,
        "ncc": round(ncc_fin, 3),
        "opacity": round(opacity, 3),
        "exp_p": ep_fin,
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


def remove_corner_watermark(im: Image.Image, threshold: float = 0.43) -> tuple[Image.Image, dict | None]:
    """Detect corner sparkle badge via multi-candidate NCC and cleanly invert neutral-white alpha blending."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    if w < 128 or h < 128:
        return rgb, None

    if np is not None:
        cur = rgb
        first_info = None
        removed_boxes: list[tuple[int, int, int]] = []
        for cand in _detect_candidates_numpy(rgb, threshold=threshold):
            cx, cy, cs = int(cand["x"]), int(cand["y"]), int(cand["size"])
            # Clean primary sparkle plus any distinct non-overlapping dual corner sparkle (e.g., Flow + Nano Banana 3)
            if first_info is not None:
                if float(cand.get("ncc", 0.0)) < max(0.72, threshold):
                    continue
                if any(abs(cx - rx) < max(cs, rs) * 0.65 and abs(cy - ry) < max(cs, rs) * 0.65 for rx, ry, rs in removed_boxes):
                    continue
            cleaned, info = _remove_numpy(cur, cand)
            if info is not None:
                cur = cleaned
                removed_boxes.append((cx, cy, cs))
                if first_info is None:
                    first_info = info
                else:
                    first_info["dual_cleaned"] = True
        return cur, first_info

    det = detect_corner_sparkle(rgb, threshold=threshold)
    if det is None:
        return rgb, None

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


_WM_RECEIPT_NAME = ".wm_cleaned.json"


def mark_watermark_cleaned(target_dir: Path, filenames: list[str]) -> None:
    """Record size + mtime_ns of already-cleaned scenes so render avoids redundant NCC rescans."""
    d = Path(target_dir)
    receipt_p = d / _WM_RECEIPT_NAME
    existing: dict = {}
    if receipt_p.exists():
        try:
            data = json.loads(receipt_p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                existing = data
        except Exception:
            existing = {}
    for fname in filenames:
        p = d / fname
        if p.is_file():
            st = p.stat()
            existing[fname] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    try:
        receipt_p.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass


def is_watermark_cleaned(target_dir: Path, img_path: Path) -> bool:
    """Return True if img_path was already watermark-cleaned cleanly and has not changed since."""
    receipt_p = Path(target_dir) / _WM_RECEIPT_NAME
    if not receipt_p.exists() or not img_path.is_file():
        return False
    try:
        data = json.loads(receipt_p.read_text(encoding="utf-8"))
        entry = data.get(img_path.name)
        if not isinstance(entry, dict):
            return False
        st = img_path.stat()
        return entry.get("size") == st.st_size and entry.get("mtime_ns") == st.st_mtime_ns
    except Exception:
        return False


def _clean_single_watermark_file(p: Path, threshold: float, dry_run: bool) -> dict | None:
    with Image.open(p) as im:
        out_im, info = remove_corner_watermark(im, threshold=threshold)
    if info is None:
        return None
    if not dry_run:
        if p.suffix.lower() == ".png":
            out_im.save(p, format="PNG", compress_level=3)
        else:
            out_im.save(p, quality=95)
    return {"file": p.name, **info}


def batch_clean_watermarks(target_dir: Path, threshold: float = 0.43, dry_run: bool = False) -> dict:
    """Scan all images in target_dir in parallel and cleanly remove corner AI badges (unless dry_run)."""
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    files = sorted(p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)
    workers = min(4, max(1, os.cpu_count() or 2), max(1, len(files)))
    if workers > 1 and len(files) >= 3:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lambda p: _clean_single_watermark_file(p, threshold, dry_run), files))
    else:
        results = [_clean_single_watermark_file(p, threshold, dry_run) for p in files]

    cleaned = [r for r in results if r is not None]
    skipped = len(files) - len(cleaned)
    if not dry_run and files:
        mark_watermark_cleaned(target_dir, [p.name for p in files])
    return {
        "directory": str(target_dir),
        "scanned": len(files),
        "cleaned_count": len(cleaned),
        "skipped_count": skipped,
        "dry_run": dry_run,
        "cleaned": cleaned[:50],
    }
