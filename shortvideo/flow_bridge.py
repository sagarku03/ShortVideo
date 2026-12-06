"""AntiGem Google Flow bridge: timestamp filename mapping, 3-bucket ref routing, corner cleanup, and sync guard."""

import json
import re
import shutil
from pathlib import Path
from PIL import Image

from .templates import MASTER_STYLE_LOCK

_TS_HMS_RE = re.compile(r"^(\d+)[-_](\d{1,2})[-_](\d{1,2})[._](\d{1,3})(?:\.[^.]+)?$")
_TS_MS_RE = re.compile(r"^(\d+)[-_](\d{1,2})[._](\d{1,3})(?:\.[^.]+)?$")
_TS_SEC_RE = re.compile(r"^(\d+)[-_](\d{1,2})(?:\.[^.]+)?$")
_LEAD_NUM_RE = re.compile(r"^(\d+)[_-]")


def parse_timestamp_filename(name: str) -> float | None:
    """Parse MM-SS.mmm, MM-SS, or HH-MM-SS.mmm filename timestamps into seconds."""
    stem_name = Path(name).name.strip()
    m = _TS_HMS_RE.match(stem_name)
    if m:
        ms = int(m.group(4).ljust(3, "0")[:3]) / 1000.0
        return round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + ms, 3)
    m = _TS_MS_RE.match(stem_name)
    if m:
        ms = int(m.group(3).ljust(3, "0")[:3]) / 1000.0
        return round(int(m.group(1)) * 60 + int(m.group(2)) + ms, 3)
    m = _TS_SEC_RE.match(stem_name)
    if m:
        return round(float(int(m.group(1)) * 60 + int(m.group(2))), 3)
    return None


def discover_timestamped_scenes(scenes_dir: Path, total_duration: float) -> list[dict] | None:
    """Build millisecond-aligned scene timeline from MM-SS.mmm files in scenes_dir if present."""
    if not scenes_dir.exists():
        return None
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    stamped: list[tuple[float, Path]] = []
    for p in scenes_dir.iterdir():
        if p.is_file() and p.suffix.lower() in exts:
            ts = parse_timestamp_filename(p.name)
            if ts is not None:
                stamped.append((ts, p))
    if not stamped:
        return None
    stamped.sort(key=lambda item: (item[0], item[1].name))
    out: list[dict] = []
    end_limit = float(total_duration) if float(total_duration) > stamped[-1][0] + 0.05 else (stamped[-1][0] + 0.5)
    for idx, (ts, p) in enumerate(stamped):
        start = 0.0 if idx == 0 and ts <= 0.05 else ts
        end = stamped[idx + 1][0] if idx < len(stamped) - 1 else end_limit
        if end <= start:
            end = start + 0.35
        out.append({"file": p.name, "start": round(start, 3), "end": round(end, 3)})
    return out


def clean_ai_corner_badge(im: Image.Image) -> tuple[Image.Image, bool]:
    """Detect and cleanly patch faint pale 4-point corner sparkle watermark in bottom-right 10%."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    if w < 128 or h < 128:
        return rgb, False
    patch_sz = max(36, min(96, int(min(w, h) * 0.10)))
    x0 = w - patch_sz
    y0 = h - patch_sz
    px = rgb.load()

    # Sample top/left border ring of the corner patch as local background median
    border_vals = []
    for x in range(x0, w - 2):
        border_vals.append(px[x, y0])
        border_vals.append(px[x, y0 + 1])
    for y in range(y0, h - 2):
        border_vals.append(px[x0, y])
        border_vals.append(px[x0 + 1, y])
    if not border_vals:
        return rgb, False

    sorted_by_lum = sorted(border_vals, key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
    bg_rgb = sorted_by_lum[len(sorted_by_lum) // 2]
    bg_lum = 0.299 * bg_rgb[0] + 0.587 * bg_rgb[1] + 0.114 * bg_rgb[2]

    # Measure bright isolated cluster inside inner region of bottom-right corner
    cx0 = x0 + 3
    cy0 = y0 + 3
    cx1 = w - 2
    cy1 = h - 2

    bright_coords = []
    for y in range(cy0, cy1):
        for x in range(cx0, cx1):
            r, g, b = px[x, y]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            sat = max(r, g, b) - min(r, g, b)
            # Translucent white/grey corner sparkle sits significantly brighter & low-saturation vs corner bg
            if (lum - bg_lum) >= 18.0 and sat <= 38:
                bright_coords.append((x, y))

    area = max(1, (cx1 - cx0) * (cy1 - cy0))
    frac = len(bright_coords) / area
    # Reject either no badge (<2%) or real scene highlight filling the corner (>45%)
    if frac < 0.02 or frac > 0.45:
        return rgb, False

    # Dilate mask slightly and replace using surrounding unmasked horizontal/vertical pixels + border median fallback
    mask_set = set(bright_coords)
    expanded = set(mask_set)
    for bx, by in mask_set:
        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                nx, ny = bx + dx, by + dy
                if x0 + 1 <= nx < w and y0 + 1 <= ny < h:
                    expanded.add((nx, ny))

    out = rgb.copy()
    opx = out.load()
    for bx, by in sorted(expanded):
        samples = []
        for ox in range(bx - 1, x0 - 1, -1):
            if (ox, by) not in expanded:
                samples.append(px[ox, by])
                break
        for oy in range(by - 1, y0 - 1, -1):
            if (bx, oy) not in expanded:
                samples.append(px[bx, oy])
                break
        if not samples:
            samples.append(bg_rgb)
        sr = sum(c[0] for c in samples) // len(samples)
        sg = sum(c[1] for c in samples) // len(samples)
        sb = sum(c[2] for c in samples) // len(samples)
        opx[bx, by] = (sr, sg, sb)
    return out, True


def _natural_sort_key(path: Path):
    """Sort numbered downloads like 01_scene_01.png, 02_..., 10_... in true numeric order."""
    parts = re.split(r"(\d+)", path.name)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def prepare_flow_job(
    plan: dict,
    anchors: list[dict] | None = None,
    project_id: str | None = None,
    image_model: str = "Nano Banana 2.1",
) -> dict:
    """Build 3-bucket (Subject/Scene/Style) per-beat Flow payloads from continuity_plan.json."""
    keyframes = plan.get("keyframes", [])
    style_lock = plan.get("style_lock", MASTER_STYLE_LOCK)

    anchor_prompts = []
    rename_handles = []
    anchors_by_kind: dict[str, list[str]] = {"subject": [], "scene": [], "style": []}

    for item in anchors or []:
        handle = str(item.get("handle", "")).strip().lstrip("@")
        desc = str(item.get("description", "")).strip()
        kind = str(item.get("kind", "character")).strip().lower()
        if not handle or not desc:
            continue
        if kind in ("character", "prop", "subject"):
            anchors_by_kind["subject"].append(handle)
        elif kind == "scene":
            anchors_by_kind["scene"].append(handle)
        elif kind == "style":
            anchors_by_kind["style"].append(handle)

        prefix = (
            "Object anchor sheet (centered on plain dark backdrop, zero text):"
            if kind == "prop"
            else (
                "Style palette sheet (abstract swatch & ink line reference, zero text):"
                if kind == "style"
                else "Character anchor sheet (front and 3/4 view on plain cream backdrop, zero text):"
            )
        )
        anchor_prompts.append(f"{prefix} {desc}")
        rename_handles.append(handle)

    scene_prompts = []
    frame_map = []
    for kf in keyframes:
        spoken = f"{kf.get('spoken_phrase', '')} {kf.get('spoken_text', '')}".lower()
        sub_refs = list(kf.get("subject_refs") or [])
        if anchors_by_kind["subject"] and not (sub_refs or kf.get("forbidden_refs")):
            sub_refs = [h for h in anchors_by_kind["subject"] if re.search(rf"\b{re.escape(h.lower())}\b", spoken)]
        sty_refs = list(kf.get("style_refs") or [])
        for h in anchors_by_kind["style"]:
            if h not in sty_refs:
                sty_refs.append(h)
        forb_refs = list(kf.get("forbidden_refs") or [])
        for h in anchors_by_kind["subject"]:
            if h not in sub_refs and h not in forb_refs:
                forb_refs.append(h)

        scene_prompts.append(kf.get("prompt_guidance", "").strip())
        frame_map.append({
            "file": kf.get("file"),
            "start": kf.get("start"),
            "end": kf.get("end"),
            "phrase_index": kf.get("phrase_index"),
            "spoken_phrase": kf.get("spoken_phrase"),
            "spoken_text": kf.get("spoken_text"),
            "director_intent": kf.get("director_intent"),
            "shot_type": kf.get("shot_type"),
            "include_hero_prop": kf.get("include_hero_prop", False),
            "subject_refs": sub_refs,
            "style_refs": sty_refs,
            "prompt_refs": sub_refs + sty_refs,
            "forbidden_refs": forb_refs,
        })

    base_args = {
        "aspect_ratio": "1:1",
        "media_type": "image",
        "image_model": image_model,
        "download": True,
        "style_lock": style_lock,
    }
    if project_id:
        base_args["project_id"] = project_id

    anchor_job = {
        **base_args,
        "prompts": anchor_prompts,
        "wait_seconds": 35,
    } if anchor_prompts else None

    scene_job = {
        **base_args,
        "prompts": scene_prompts,
        "prompt_ref_map": [f["prompt_refs"] for f in frame_map],
        "max_per_part": 24,
        "download_concurrency": 8,
        "wait_seconds": 35,
    }

    return {
        "antigem_flow_extension_required": "extension_deepx-google-flow",
        "preflight_steps": [
            "1. Call deepx_doctor; if Flow opened in Agent Side Panel (settingsTrigger=false), close side panel and toggle Flow Agent off once.",
            "2. Ensure ~/flow-media/ is clean (run shortvideo_sync_flow_media or archive existing files) so new numbered downloads never collide.",
            "3. Ask user generation_mode ('agent' vs 'standard') before invoking deepx_generate.",
            "4. Pass ONLY per-beat prompt_refs (Subject + Style) and NEVER attach forbidden_refs from other scenes.",
        ],
        "anchors_by_kind": anchors_by_kind,
        "anchor_job": anchor_job,
        "rename_handles": rename_handles,
        "scene_job": scene_job,
        "frame_count": len(scene_prompts),
        "unique_images_required": len(scene_prompts),
        "estimated_flow_parts": (len(scene_prompts) + 23) // 24 if scene_prompts else 0,
        "frame_map": frame_map,
    }


def sync_flow_media(
    scenes_dir: Path,
    flow_dir: Path | None = None,
    start_index: int = 1,
    order_indices: list[int] | None = None,
    archive_dir: Path | None = None,
    clear_flow_dir: bool = True,
    min_dim: int = 512,
    expected_count: int | None = None,
    clean_corner_badge: bool = False,
) -> dict:
    """Validate numbering order, clean optional corner AI badges, and sync downloads into sequential scene_NNN.png."""
    src_dir = (flow_dir or (Path.home() / "flow-media")).expanduser().resolve()
    dst_dir = scenes_dir.resolve()
    dst_dir.mkdir(parents=True, exist_ok=True)

    exts = {".png", ".jpg", ".jpeg", ".webp"}
    candidates = sorted(
        [p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in exts] if src_dir.exists() else [],
        key=_natural_sort_key,
    )

    if expected_count is not None and len(candidates) != int(expected_count):
        raise ValueError(
            f"Expected {expected_count} downloaded image(s) in {src_dir}, found {len(candidates)} "
            "(aborting sync to prevent silent scene number shift)."
        )

    if order_indices is not None:
        if len(order_indices) != len(candidates) or sorted(order_indices) != list(range(len(candidates))):
            raise ValueError(
                f"order_indices must be a permutation of 0..{len(candidates) - 1}, got {order_indices}"
            )
        candidates = [candidates[i] for i in order_indices]

    warnings = []
    # Check numbered prefix sequence continuity (e.g. 025_, 026_, 028_ missing 027_)
    lead_nums = []
    for p in candidates:
        m = _LEAD_NUM_RE.match(p.name)
        if m:
            lead_nums.append((int(m.group(1)), p.name))
    if len(lead_nums) == len(candidates) and len(lead_nums) >= 2:
        for i in range(1, len(lead_nums)):
            if lead_nums[i][0] != lead_nums[i - 1][0] + 1:
                warnings.append(
                    f"Download numbering gap before '{lead_nums[i][1]}' "
                    f"({lead_nums[i - 1][0]} -> {lead_nums[i][0]}): check if a scene failed in Flow."
                )

    synced = []
    cleaned_badges = 0
    cur_idx = int(start_index)

    for src in candidates:
        with Image.open(src) as im:
            w, h = im.size
            if w < min_dim or h < min_dim:
                warnings.append(f"{src.name} has small dimensions ({w}x{h})")
            if w != h:
                warnings.append(f"{src.name} is non-square ({w}x{h}); renderer will center-crop 1:1")

            out_name = f"scene_{cur_idx:03d}.png"
            out_path = dst_dir / out_name
            if clean_corner_badge:
                cleaned_im, did_clean = clean_ai_corner_badge(im)
                if did_clean:
                    cleaned_badges += 1
                    cleaned_im.save(out_path, format="PNG")
                elif src.suffix.lower() == ".png":
                    shutil.copy2(src, out_path)
                else:
                    im.convert("RGB").save(out_path, format="PNG")
            elif src.suffix.lower() == ".png":
                shutil.copy2(src, out_path)
            else:
                im.convert("RGB").save(out_path, format="PNG")

        synced.append({"source": src.name, "target": out_name, "size": f"{w}x{h}"})
        cur_idx += 1

    if candidates and (archive_dir or clear_flow_dir):
        if archive_dir is not None:
            arc = archive_dir.resolve()
            arc.mkdir(parents=True, exist_ok=True)
            for src in candidates:
                shutil.move(str(src), str(arc / src.name))
        elif clear_flow_dir:
            for src in candidates:
                src.unlink()

    remaining = [p.name for p in src_dir.iterdir() if p.is_file()] if src_dir.exists() else []

    return {
        "flow_dir": str(src_dir),
        "scenes_dir": str(dst_dir),
        "synced_count": len(synced),
        "cleaned_corner_badges": cleaned_badges,
        "start_index": int(start_index),
        "end_index": cur_idx - 1 if synced else int(start_index) - 1,
        "files": synced,
        "warnings": warnings,
        "flow_dir_clean": len(remaining) == 0,
    }


def load_plan_dict(plan_path: Path) -> dict:
    """Load continuity_plan.json safely from disk."""
    return json.loads(plan_path.resolve().read_text(encoding="utf-8"))
