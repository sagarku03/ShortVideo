"""Visual continuity checker (dHash + pHash + wHash + 32-bin RGB histograms) and FFmpeg palette harmonizer."""

import concurrent.futures
import json
import math
import os
import statistics
import subprocess
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image


@lru_cache(maxsize=4)
def _dct_matrix(n: int) -> np.ndarray:
    """Build orthonormal 1D DCT-II transform matrix of size n x n."""
    k = np.arange(n, dtype=np.float32)[:, None]
    i = np.arange(n, dtype=np.float32)[None, :]
    mat = np.cos(math.pi * (2.0 * i + 1.0) * k / (2.0 * n))
    mat[0, :] *= math.sqrt(1.0 / n)
    mat[1:, :] *= math.sqrt(2.0 / n)
    return mat


def compute_dhash(im: Image.Image, hash_size: int = 8) -> int:
    """Compute a 64-bit difference hash (dHash) over horizontal luminance gradients."""
    gray = im.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = 0
    for val in diff.flatten():
        bits = (bits << 1) | int(bool(val))
    return bits


def compute_phash(im: Image.Image, hash_size: int = 8, highfreq_factor: int = 4) -> int:
    """Compute a 64-bit perceptual DCT hash (pHash) resilient to minor crop/contrast drift."""
    img_size = hash_size * highfreq_factor
    gray = im.convert("L").resize((img_size, img_size), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.float32)
    c_mat = _dct_matrix(img_size)
    dct_2d = (c_mat @ arr) @ c_mat.T
    low_freq = dct_2d[:hash_size, :hash_size]
    ac_vals = low_freq.flatten()[1:]
    med = float(np.median(ac_vals)) if ac_vals.size else 0.0
    bits = 0
    for val in (low_freq >= med).flatten():
        bits = (bits << 1) | int(bool(val))
    return bits


def compute_whash(im: Image.Image, hash_size: int = 8) -> int:
    """Compute a 64-bit Haar wavelet perceptual hash (wHash) over low-frequency spatial energy."""
    img_size = hash_size * 8
    gray = im.convert("L").resize((img_size, img_size), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.float32) / 255.0
    # Iteratively downsample via 2D Haar LL average band until hash_size x hash_size
    cur = arr
    while cur.shape[0] > hash_size:
        h, w = cur.shape
        even_rows = cur[0:h:2, :] + cur[1:h:2, :]
        cur = (even_rows[:, 0:w:2] + even_rows[:, 1:w:2]) * 0.5
    med = float(np.median(cur))
    bits = 0
    for val in (cur >= med).flatten():
        bits = (bits << 1) | int(bool(val))
    return bits


def hamming_distance(a: int, b: int) -> int:
    """Count differing bits between two integer hashes."""
    return (a ^ b).bit_count()


def compute_rgb_hist32(arr_rgb: np.ndarray) -> np.ndarray:
    """Compute concatenated normalized 32-bin-per-channel RGB histogram (96 dims)."""
    hists = []
    for ch in range(3):
        h, _ = np.histogram(arr_rgb[:, :, ch], bins=32, range=(0, 256))
        h = h.astype(np.float32)
        s = float(h.sum())
        if s > 0:
            h /= s
        hists.append(h)
    return np.concatenate(hists)


def histogram_distance(h1: np.ndarray, h2: np.ndarray) -> float:
    """Compute normalized L1/2 histogram distance in [0.0, 1.0] (0=identical palette, 1=disjoint)."""
    # Per-channel sum is 1.0, total sum across 3 channels is 3.0 -> divide L1 by 6.0
    return float(np.sum(np.abs(h1 - h2)) / 6.0)


def _mean_saturation(arr_rgb: np.ndarray) -> float:
    """Estimate normalized HSV saturation in [0.0, 1.0] from an RGB uint8 array."""
    f = arr_rgb.astype(np.float32) / 255.0
    mx = np.max(f, axis=2)
    mn = np.min(f, axis=2)
    diff = mx - mn
    sat = np.where(mx > 1e-5, diff / np.maximum(mx, 1e-5), 0.0)
    return float(np.mean(sat))


def _resolve_ordered_scene_files(
    scenes_dir: Path | None = None,
    config_path: Path | None = None,
) -> tuple[Path, list[Path]]:
    """Resolve chronologically ordered unique scene paths from project.json or scenes_dir."""
    paths: list[Path] = []
    resolved_dir: Path | None = None

    if config_path and Path(config_path).exists():
        cp = Path(config_path).resolve()
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        s_dir = Path(cfg.get("scenes_dir", "scenes"))
        if not s_dir.is_absolute():
            s_dir = (cp.parent / s_dir).resolve()
        resolved_dir = s_dir
        seen: set[str] = set()
        for sc in cfg.get("scenes", []):
            fname = sc.get("file")
            if fname and fname not in seen:
                seen.add(fname)
                p = s_dir / fname
                if p.exists():
                    paths.append(p)
    elif scenes_dir:
        resolved_dir = Path(scenes_dir).resolve()
        exts = {".png", ".jpg", ".jpeg", ".webp"}
        paths = sorted(p for p in resolved_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)

    if not resolved_dir or not paths:
        raise ValueError("No valid scene images found to analyze visual continuity.")
    return resolved_dir, paths


def _apply_ffmpeg_harmonize(src: Path, dst: Path, brightness: float, contrast: float, saturation: float) -> bool:
    """Run FFmpeg eq filter on a scene frame cleanly (supports safe atomic in-place writes)."""
    vf = f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}"
    same_target = src.resolve() == dst.resolve()
    work_dst = dst.with_name(f".{dst.stem}.harm_tmp{dst.suffix}") if same_target else dst
    cmd = ["ffmpeg", "-y", "-i", str(src), "-vf", vf, "-frames:v", "1", str(work_dst)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    ok = proc.returncode == 0 and work_dst.exists()
    if ok and same_target:
        os.replace(work_dst, dst)
    elif same_target and work_dst.exists():
        work_dst.unlink(missing_ok=True)
    return ok


def _analyze_scene_continuity(p: Path) -> dict:
    with Image.open(p) as raw:
        im = raw.convert("RGB")
        w, h = im.size
        probe = im.resize((256, 256), Image.Resampling.BILINEAR) if min(w, h) > 256 else im
        arr = np.asarray(probe, dtype=np.uint8)
        luma_map = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        lum = float(np.mean(luma_map))
        contrast_std = float(np.std(luma_map))
        sat = _mean_saturation(arr)
        dh = compute_dhash(im)
        ph = compute_phash(im)
        wh = compute_whash(im)
        hist = compute_rgb_hist32(arr)
    return {
        "file": p.name,
        "path": p,
        "size": [w, h],
        "aspect": round(w / max(1, h), 3),
        "luma": round(lum, 2),
        "contrast_std": round(contrast_std, 2),
        "saturation": round(sat, 3),
        "dhash_hex": f"{dh:016x}",
        "phash_hex": f"{ph:016x}",
        "whash_hex": f"{wh:016x}",
        "_dhash": dh,
        "_phash": ph,
        "_whash": wh,
        "_hist": hist,
    }


def check_visual_continuity(
    scenes_dir: Path | None = None,
    config_path: Path | None = None,
    harmonize: bool = False,
    out_dir: Path | None = None,
    in_place: bool = False,
) -> dict:
    """Check dHash duplication, 32-bin RGB palette drift, exposure jumps, and optionally harmonize via FFmpeg eq."""
    resolved_dir, scene_paths = _resolve_ordered_scene_files(scenes_dir=scenes_dir, config_path=config_path)

    workers = min(4, max(1, os.cpu_count() or 2), max(1, len(scene_paths)))
    if workers > 1 and len(scene_paths) >= 3:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            records = list(pool.map(_analyze_scene_continuity, scene_paths))
    else:
        records = [_analyze_scene_continuity(p) for p in scene_paths]
    ratios = {round(r["size"][0] / max(1, r["size"][1]), 2) for r in records}

    med_luma = float(statistics.median(r["luma"] for r in records))
    med_sat = float(statistics.median(r["saturation"] for r in records))
    med_hist = np.median(np.stack([r["_hist"] for r in records], axis=0), axis=0)
    s_sum = float(np.sum(med_hist))
    if s_sum > 0:
        med_hist = med_hist * (3.0 / s_sum)

    warnings: list[str] = []
    transitions = []
    near_dupes = []
    jarring_cuts = []
    palette_outliers = []

    if len(ratios) > 1:
        warnings.append(f"Mixed scene aspect ratios detected ({sorted(ratios)}); standardize on 1:1 or 4:5.")

    for idx, cur in enumerate(records):
        dist_med = histogram_distance(cur["_hist"], med_hist)
        luma_delta_med = cur["luma"] - med_luma
        sat_ratio = (med_sat / max(0.08, cur["saturation"])) if cur["saturation"] > 0 else 1.0
        cur["palette_drift_from_median"] = round(dist_med, 3)

        # Recommend exact FFmpeg eq parameters when frame exposure or saturation diverges noticeably
        eq_b = max(-0.18, min(0.18, -luma_delta_med / 255.0 * 0.75))
        eq_s = max(0.78, min(1.28, 1.0 + (sat_ratio - 1.0) * 0.55))
        eq_c = 1.06 if cur["contrast_std"] < 28.0 else (0.95 if cur["contrast_std"] > 78.0 else 1.0)
        needs_grade = abs(luma_delta_med) > 28.0 or dist_med > 0.36 or abs(sat_ratio - 1.0) > 0.32
        cur["recommended_ffmpeg_eq"] = (
            f"eq=brightness={eq_b:.3f}:contrast={eq_c:.3f}:saturation={eq_s:.3f}" if needs_grade else None
        )
        if needs_grade:
            palette_outliers.append(cur["file"])
            warnings.append(
                f"Palette/exposure outlier '{cur['file']}': luma={cur['luma']:.1f} (median {med_luma:.1f}), "
                f"hist_drift={dist_med:.2f} -> {cur['recommended_ffmpeg_eq']}"
            )

        if idx > 0:
            prev = records[idx - 1]
            h_dist = hamming_distance(prev["_dhash"], cur["_dhash"])
            p_dist = hamming_distance(prev["_phash"], cur["_phash"])
            w_dist = hamming_distance(prev["_whash"], cur["_whash"])
            c_dist = histogram_distance(prev["_hist"], cur["_hist"])
            l_jump = abs(cur["luma"] - prev["luma"])
            transitions.append({
                "from": prev["file"],
                "to": cur["file"],
                "dhash_hamming": h_dist,
                "phash_hamming": p_dist,
                "whash_hamming": w_dist,
                "hist_distance": round(c_dist, 3),
                "luma_jump": round(l_jump, 2),
            })
            if h_dist <= 3 or (p_dist <= 5 and w_dist <= 5):
                near_dupes.append((prev["file"], cur["file"], min(h_dist, p_dist)))
                warnings.append(
                    f"Near-identical consecutive artwork '{prev['file']}' -> '{cur['file']}' "
                    f"(dHash={h_dist}, pHash={p_dist}, wHash={w_dist}); vary camera/pose."
                )
            if l_jump >= 62.0 and c_dist >= 0.42:
                jarring_cuts.append((prev["file"], cur["file"], round(l_jump, 1), round(c_dist, 2)))
                warnings.append(
                    f"Jarring visual jump '{prev['file']}' -> '{cur['file']}' (luma_jump={l_jump:.1f}, hist_dist={c_dist:.2f})."
                )

    # Also detect recycled/duplicate non-consecutive panels across the entire episode
    global_near_dupes = []
    for i in range(len(records)):
        for j in range(i + 2, len(records)):
            a_rec, b_rec = records[i], records[j]
            dh_g = hamming_distance(a_rec["_dhash"], b_rec["_dhash"])
            ph_g = hamming_distance(a_rec["_phash"], b_rec["_phash"])
            wh_g = hamming_distance(a_rec["_whash"], b_rec["_whash"])
            if dh_g <= 2 or (ph_g <= 4 and wh_g <= 4):
                global_near_dupes.append((a_rec["file"], b_rec["file"], min(dh_g, ph_g)))
                warnings.append(
                    f"Recycled/duplicate panel across episode '{a_rec['file']}' & '{b_rec['file']}' "
                    f"(dHash={dh_g}, pHash={ph_g}, wHash={wh_g})."
                )

    harmonized_files = []
    if harmonize:
        target_dir = resolved_dir if in_place else (Path(out_dir).resolve() if out_dir else (resolved_dir / "harmonized"))
        target_dir.mkdir(parents=True, exist_ok=True)
        for cur in records:
            dst = target_dir / cur["file"]
            if cur["recommended_ffmpeg_eq"]:
                parts = cur["recommended_ffmpeg_eq"].split("=", 1)[1].split(":")
                kv = dict(x.split("=") for x in parts)
                ok = _apply_ffmpeg_harmonize(
                    cur["path"],
                    dst,
                    brightness=float(kv["brightness"]),
                    contrast=float(kv["contrast"]),
                    saturation=float(kv["saturation"]),
                )
                if ok:
                    harmonized_files.append(str(dst))
            elif not in_place:
                # Copy clean non-outlier frame into out_dir so out_dir has full ready sequence
                with Image.open(cur["path"]) as im:
                    im.save(dst)

    penalty = (
        len(near_dupes) * 14
        + len(global_near_dupes) * 10
        + len(jarring_cuts) * 10
        + len(palette_outliers) * 5
        + (8 if len(ratios) > 1 else 0)
    )
    continuity_score = max(0, min(100, 100 - penalty))

    clean_frames = [
        {k: v for k, v in r.items() if not k.startswith("_") and k != "path"}
        for r in records
    ]

    return {
        "scenes_dir": str(resolved_dir),
        "scene_count": len(records),
        "continuity_score": continuity_score,
        "median_luma": round(med_luma, 2),
        "median_saturation": round(med_sat, 3),
        "near_duplicate_pairs": near_dupes,
        "global_near_duplicate_pairs": global_near_dupes,
        "jarring_cut_pairs": jarring_cuts,
        "palette_outlier_files": palette_outliers,
        "harmonized_count": len(harmonized_files),
        "harmonized_files": harmonized_files,
        "warnings": warnings,
        "transitions": transitions,
        "frames": clean_frames,
    }
