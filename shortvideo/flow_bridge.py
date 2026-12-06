"""AntiGem Google Flow (extension_deepx-google-flow) preparation and media synchronization bridge."""

import json
import re
import shutil
from pathlib import Path
from PIL import Image

from .templates import MASTER_STYLE_LOCK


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
    """Build ready-to-dispatch extension_deepx-google-flow payloads from a ShortVideo continuity plan."""
    keyframes = plan.get("keyframes", [])
    style_lock = plan.get("style_lock", MASTER_STYLE_LOCK)

    anchor_prompts = []
    rename_handles = []
    for item in anchors or []:
        handle = str(item.get("handle", "")).strip().lstrip("@")
        desc = str(item.get("description", "")).strip()
        kind = str(item.get("kind", "character")).strip().lower()
        if not handle or not desc:
            continue
        prefix = "Object anchor sheet (centered on plain dark backdrop, zero text):" if kind == "prop" else (
            "Character anchor sheet (front and 3/4 view on plain cream backdrop, zero text):"
        )
        anchor_prompts.append(f"{prefix} {desc}")
        rename_handles.append(handle)

    scene_prompts = []
    frame_map = []
    for kf in keyframes:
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
            "4. Generate ALL unique scene prompts (1 cut = 1 unique image; never stretch fewer images by repeating scenes across cuts).",
        ],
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
) -> dict:
    """Validate, reorder, and sync downloaded ~/flow-media images into sequential scenes/scene_NNN.png."""
    src_dir = (flow_dir or (Path.home() / "flow-media")).expanduser().resolve()
    dst_dir = scenes_dir.resolve()
    dst_dir.mkdir(parents=True, exist_ok=True)

    exts = {".png", ".jpg", ".jpeg", ".webp"}
    candidates = sorted(
        [p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in exts] if src_dir.exists() else [],
        key=_natural_sort_key,
    )

    if order_indices is not None:
        if len(order_indices) != len(candidates) or sorted(order_indices) != list(range(len(candidates))):
            raise ValueError(
                f"order_indices must be a permutation of 0..{len(candidates) - 1}, got {order_indices}"
            )
        candidates = [candidates[i] for i in order_indices]

    synced = []
    warnings = []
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
            if src.suffix.lower() == ".png":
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
        "start_index": int(start_index),
        "end_index": cur_idx - 1 if synced else int(start_index) - 1,
        "files": synced,
        "warnings": warnings,
        "flow_dir_clean": len(remaining) == 0,
    }


def load_plan_dict(plan_path: Path) -> dict:
    """Load continuity_plan.json safely from disk."""
    return json.loads(plan_path.resolve().read_text(encoding="utf-8"))
