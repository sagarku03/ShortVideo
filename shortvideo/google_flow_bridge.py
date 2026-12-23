"""AntiGem Google Flow bridge: timestamp filename mapping, 3-bucket ref routing, corner cleanup, and sync guard."""

import concurrent.futures
import json
import os
import re
import shutil
from pathlib import Path
from PIL import Image

from .image_quality_check import audit_visual_assets, trim_uniform_outer_border
from .storyboard_planner import MASTER_STYLE_LOCK, STRICT_2D_NEGATIVE, STRICT_2D_PREFIX
from .watermark_remover import mark_watermark_cleaned, remove_corner_watermark

_BANNED_STYLE_RE = re.compile(
    r"\b(photorealistic|photo-realistic|hyperrealistic|dslr|live[- ]action|3d\s+render|unreal\s+engine|cgi\s+render|real-life\s+photo)\b",
    re.IGNORECASE,
)


def _enforce_2d_prompt(prompt: str, strict_2d: bool = True) -> str:
    """Reject positive non-2D style requests and enforce explicit 2D flat comic style prefix+suffix."""
    cleaned = str(prompt or "").strip()
    if strict_2d:
        positive_only = re.sub(r"\b(?:no|never|without|zero|avoid)\s+[^.,;()\n]+", "", cleaned, flags=re.IGNORECASE)
        match = _BANNED_STYLE_RE.search(positive_only)
        if match:
            raise ValueError(
                f"Rule violation: banned non-2D style term '{match.group(0)}' in prompt. "
                "Strictly 2D flat cartoon comic illustrations ONLY."
            )
        low = cleaned.lower()
        if "2d flat" not in low and "2d cartoon" not in low:
            cleaned = f"{STRICT_2D_PREFIX}: {cleaned}"
        if "no photorealistic" not in low:
            cleaned = f"{cleaned} ({STRICT_2D_NEGATIVE}).".strip()
    return cleaned

_TS_HMS_RE = re.compile(r"^(\d+)[-_](\d{1,2})[-_](\d{1,2})[._](\d{1,3})(?:\.[^.]+)?$")
_TS_MS_RE = re.compile(r"^(\d+)[-_](\d{1,2})[._](\d{1,3})(?:\.[^.]+)?$")
_TS_SEC_RE = re.compile(r"^(\d+)[-_](\d{1,2})(?:\.[^.]+)?$")
_LEAD_NUM_RE = re.compile(r"^(\d+)[_-]")
_COPY_SUFFIX_RE = re.compile(r"\s*\(\d+\)(\.[^.]+)$")


def _slug_tokens(text: str) -> set[str]:
    """Extract lowercase alphanumeric words >=3 chars for loose filename-vs-manifest checks."""
    return {tok for tok in re.findall(r"[a-z0-9]+", str(text).lower()) if len(tok) >= 3 and not tok.isdigit()}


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
    """Detect and cleanly remove bottom-right corner AI sparkle badge via multi-scale NCC + reverse alpha."""
    cleaned, info = remove_corner_watermark(im)
    return cleaned, info is not None


def _natural_sort_key(path: Path):
    """Sort numbered downloads like 01_scene_01.png, 02_..., 10_... in true numeric order."""
    parts = re.split(r"(\d+)", path.name)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


DEFAULT_FLOW_IMAGE_MODEL = "Nano Banana 2.1"
FLOW_IMAGE_MODEL_FALLBACK_CHAIN: tuple[str, ...] = (
    "Nano Banana 2.1",
    "Nano Banana 2 Lite",
)
_QUOTA_ERR_RE = re.compile(
    r"quota|rate\s*limit|resource[_\s-]*exhausted|limit\s*(?:reached|exceeded|hit)|"
    r"daily\s*limit|too\s*many\s*requests|\b429\b|insufficient.*credits|"
    r"credits.*exceeded|out\s*of\s*credits|generation\s*limit|model\s*limit|"
    r"exceeded.*allowance",
    re.IGNORECASE,
)


def is_quota_limit_error(message: str | None) -> bool:
    """Detect whether a Google Flow error string indicates a model quota, rate, or credit limit."""
    return bool(_QUOTA_ERR_RE.search(str(message or "")))


def next_fallback_image_model(current_model: str | None) -> str | None:
    """Step cleanly down the quota fallback ladder: Nano Banana 2.1 -> Nano Banana 2 Lite (and 3 -> 2.1 if passed explicitly)."""
    cur = str(current_model or DEFAULT_FLOW_IMAGE_MODEL).strip()
    try:
        idx = FLOW_IMAGE_MODEL_FALLBACK_CHAIN.index(cur)
    except ValueError:
        low = cur.lower()
        if "lite" in low:
            return None
        if "2.1" in low or "imagen" in low:
            return "Nano Banana 2 Lite"
        return "Nano Banana 2.1"
    return FLOW_IMAGE_MODEL_FALLBACK_CHAIN[idx + 1] if (idx + 1 < len(FLOW_IMAGE_MODEL_FALLBACK_CHAIN)) else None


REPO_ROOT = Path(__file__).resolve().parent.parent


def get_bundled_flow_extension_dir() -> Path:
    """Return path to the Nano Banana 3 shortvideo-google-flow plugin bundled inside ShortVideo."""
    return REPO_ROOT / "extensions" / "shortvideo-google-flow"


def load_bundled_flow_mcp_tools() -> list[dict]:
    """Load all 61 unique flow_* mcp_tools schemas directly from bundled extensions/shortvideo-google-flow/manifest.json."""
    manifest_p = get_bundled_flow_extension_dir() / "manifest.json"
    if not manifest_p.exists():
        return []
    try:
        data = json.loads(manifest_p.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    seen = set()
    for t in data.get("mcp_tools") or []:
        name = str(t.get("name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        schema = t.get("inputSchema") or {"type": "object", "properties": {}, "additionalProperties": False}
        out.append({
            "name": name,
            "description": str(t.get("description") or f"Flow Studio Google Flow tool: {name}"),
            "inputSchema": schema,
        })
    return out


def _resolve_antigem_flow_candidates() -> tuple[list[tuple[str, str]], str | None]:
    """Return ordered [(backend_kind, mcp_url)] for the repo-bundled shortvideo-google-flow WebView extension."""
    env_url = os.environ.get("SHORTVIDEO_FLOW_MCP_URL") or os.environ.get("ANTIGEM_FLOW_MCP_URL")
    env_dev = os.environ.get("ANTIGEM_DEVICE_ID") or os.environ.get("X_DEVICE_ID")
    if env_url and env_dev:
        u = env_url.strip()
        kind = "google-flow" if ("extension=google-flow" in u and "shortvideo-google-flow" not in u) else "shortvideo-google-flow"
        return [(kind, u)], env_dev.strip()

    home = Path.home()
    cfg_paths = [
        home / ".gemini" / "config" / "mcp_config.json",
        home / ".gemini" / "antigravity-cli" / "mcp_config.json",
        home / ".gemini" / "antigravity" / "mcp_config.json",
    ]
    found_dev: str | None = env_dev
    found_bundled_url: str | None = env_url.strip() if env_url else None
    found_port = "8867"

    for p in cfg_paths:
        if not p.exists():
            continue
        try:
            servers = json.loads(p.read_text(encoding="utf-8")).get("mcpServers") or {}
        except Exception:
            continue
        for srv_name, srv in servers.items():
            if not isinstance(srv, dict):
                continue
            s_url = str(srv.get("serverUrl") or "")
            hdrs = srv.get("headers") or {}
            dev_id = hdrs.get("X-Device-Id") or hdrs.get("x-device-id")
            if dev_id and not found_dev:
                found_dev = str(dev_id).strip()
            if "127.0.0.1:" in s_url and "/mcp?extension=" in s_url:
                m_port = re.search(r"127\.0\.0\.1:(\d+)", s_url)
                if m_port:
                    found_port = m_port.group(1)
            if not srv.get("disabled") and not found_bundled_url and (
                "extension=shortvideo-google-flow" in s_url or srv_name == "extension_shortvideo-google-flow"
            ):
                found_bundled_url = s_url

    if not found_bundled_url:
        found_bundled_url = f"http://127.0.0.1:{found_port}/mcp?extension=shortvideo-google-flow"
    return [("shortvideo-google-flow", found_bundled_url)], found_dev


def _translate_for_builtin_google_flow(tool_name: str, args: dict) -> tuple[str, dict]:
    """Translate clean bundled flow_* tools into built-in AntiGem google-flow (v2.1) fallback payloads."""
    raw = dict(args or {})
    if tool_name == "flow_generate_media_smart":
        media_type = str(raw.get("media_type") or "image").strip().lower()
        is_video = media_type == "video"
        model = raw.get("image_model") or raw.get("video_model") or raw.get("model") or DEFAULT_FLOW_IMAGE_MODEL
        aspect = raw.get("aspect_ratio") or ("9:16" if is_video else "3:4")
        prompts = raw.get("prompts") or []
        ref_map = raw.get("prompt_ref_map") or []
        items = raw.get("items") or []
        if not items and prompts:
            built_items = []
            for idx, pr in enumerate(prompts):
                if isinstance(pr, dict):
                    built_items.append(dict(pr))
                else:
                    entry: dict = {"prompt": str(pr)}
                    refs = ref_map[idx] if idx < len(ref_map) else raw.get("references")
                    if refs:
                        entry["references"] = list(refs)
                    built_items.append(entry)
            items = built_items
        out: dict = {
            "mode": "textToVideo" if is_video else "textToImage",
            "model": model,
            "aspect_ratio": aspect,
            "auto_download": bool(raw.get("download", True)),
            "concurrent_prompts": min(8, max(1, int(raw.get("download_concurrency") or 6))),
            "wait_seconds": min(50, max(0, int(raw.get("wait_seconds") or 40))),
        }
        if items:
            out["items"] = items
        elif raw.get("prompt"):
            out["prompt"] = raw["prompt"]
            if raw.get("references"):
                out["references"] = list(raw["references"])
        for opt_k in ("project_id", "dry_run", "count", "wait_for_completion", "max_credits", "download_folder"):
            if opt_k in raw and raw[opt_k] is not None:
                out[opt_k] = raw[opt_k]
        return "flow_batch_generate", out
    if tool_name in ("flow_generate_images_standard", "flow_generate_videos_standard"):
        is_video = tool_name == "flow_generate_videos_standard"
        model = raw.get("image_model") or raw.get("video_model") or raw.get("model") or ("Omni Flash 1.2" if is_video else DEFAULT_FLOW_IMAGE_MODEL)
        out = {
            "prompt": raw.get("prompt", ""),
            "model": model,
            "aspect_ratio": raw.get("aspect_ratio") or ("9:16" if is_video else "3:4"),
            "wait_seconds": min(50, max(0, int(raw.get("wait_seconds") or 40))),
        }
        for opt_k in ("project_id", "dry_run", "count", "references", "download_folder", "filename", "duration", "resolution", "start_frame", "end_frame"):
            if opt_k in raw and raw[opt_k] is not None:
                out[opt_k] = raw[opt_k]
        return ("flow_generate_video" if is_video else "flow_generate_image"), out
    if tool_name == "flow_batch_generate_standard":
        return "flow_batch_generate", raw
    if tool_name == "flow_get_job_status":
        out = {"wait_seconds": min(50, max(0, int(raw.get("wait_seconds") or 30)))}
        if raw.get("job_id"):
            out["job_id"] = raw["job_id"]
        if raw.get("job_ids"):
            out["job_ids"] = raw["job_ids"]
        return "flow_get_job", out
    if tool_name == "flow_check_video_render_status":
        return "flow_video_status", {"media_ids": [raw["media_id"]] if raw.get("media_id") else raw.get("media_ids", []), "download": raw.get("download", True)}
    if tool_name in ("flow_get_connection_status", "flow_get_tab_status", "flow_get_agent_mode_status", "flow_check_google_login"):
        return "flow_status", {}
    if tool_name == "flow_rename_project":
        return "flow_rename_project", {"project_id": raw.get("project_id", ""), "title": raw.get("new_name") or raw.get("title", "")}
    if tool_name == "flow_upload_local_media":
        return "flow_upload_media", {"file_paths": [raw["file_path"]] if raw.get("file_path") else raw.get("file_paths", []), "project_id": raw.get("project_id")}
    if tool_name == "flow_cancel_generation_job":
        cid = raw.get("job_id") or raw.get("batch_id")
        return "flow_cancel", ({"job_id": cid} if cid else raw)
    builtin_name_map = {
        "flow_fetch_live_models": "flow_list_models",
        "flow_upscale_latest_media": "flow_upscale_image",
        "flow_get_composer_settings": "flow_get_settings",
        "flow_get_model_and_prompt_guide": "flow_get_options",
        "flow_list_project_media": "flow_list_media",
        "flow_download_single_media": "flow_get_media",
        "flow_get_latest_project_media": "flow_get_last_media",
        "flow_rename_project_media": "flow_rename_media",
        "flow_trash_project_media": "flow_trash_media",
        "flow_restore_trashed_media": "flow_restore_media",
        "flow_combine_video_clips": "flow_combine_videos",
        "flow_export_video_to_gif": "flow_video_to_gif",
        "flow_extract_video_frame": "flow_extract_frame",
        "flow_create_video_timeline_scene": "flow_create_scene",
        "flow_edit_existing_video": "flow_edit_video",
        "flow_edit_existing_image": "flow_edit_image",
        "flow_extend_omni_video": "flow_extend_video",
        "flow_lock_browser_tab": "flow_lock_tab",
        "flow_break_script_into_storyboard": "flow_analyze_script",
        "flow_run_storyboard_pipeline": "flow_storyboard",
        "flow_run_character_asset_pipeline": "flow_character_pipeline",
        "flow_list_saved_characters": "flow_list_characters",
        "flow_generate_character_reference": "flow_generate_character",
        "flow_upload_character_reference": "flow_upload_character",
        "flow_rename_character_reference": "flow_rename_character",
        "flow_attach_prompt_references": "flow_attach_references",
        "flow_chain_next_video_scene": "flow_chain_scene",
        "flow_download_media_files": "flow_download_media",
        "flow_run_page_javascript": "flow_eval_script",
        "flow_search_project_assets": "flow_search_assets",
        "flow_set_agent_mode_enabled": "flow_agent_toggle",
        "flow_configure_agent_mode_settings": "flow_agent_configure",
        "flow_set_agent_custom_instructions": "flow_agent_set_instructions",
        "flow_approve_agent_credit_prompts": "flow_agent_approve_all",
        "flow_run_agent_mode_storyboard": "flow_agent_dispatch",
        "flow_run_agent_mode_bulk_queue": "flow_agent_batch_queue",
        "flow_open_agent_chat_panel": "flow_agent_open_chat",
        "flow_get_model_status": "flow_get_options",
        "flow_report_quota_and_fallback": "flow_report_quota_and_fallback",
        "flow_get_ui_diagnostics": "flow_get_ui_diagnostics",
        "flow_highlight_controls": "flow_highlight_controls",
        "flow_open_character_studio": "flow_open_character_studio",
    }
    if tool_name in builtin_name_map:
        return builtin_name_map[tool_name], raw
    return tool_name, raw


def call_bundled_flow_tool(tool_name: str, args: dict | None = None, timeout: float = 190.0) -> dict:
    """Proxy bundled flow_* tools directly to ShortVideo's own shortvideo-google-flow WebView extension (zero external plugins)."""
    import urllib.error
    import urllib.request

    raw_args = dict(args or {})
    candidates, device_id = _resolve_antigem_flow_candidates()
    if not candidates or not device_id:
        return {
            "isError": True,
            "content": [{
                "type": "text",
                "text": (
                    f"Cannot execute '{tool_name}': AntiGem WebView X-Device-Id was not found in "
                    "~/.gemini/config/mcp_config.json."
                ),
            }],
        }

    data = None
    last_404_url = None
    last_err = None
    for backend_kind, url in candidates:
        mapped_name, mapped_args = (
            _translate_for_builtin_google_flow(tool_name, raw_args)
            if backend_kind == "google-flow"
            else (tool_name, raw_args)
        )
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": mapped_name, "arguments": mapped_args},
        }).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "X-Device-Id": device_id},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            break
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:400]
            except Exception:
                pass
            if exc.code == 404:
                last_404_url = url
                continue
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"ShortVideo Flow WebView HTTP {exc.code} calling {mapped_name}: {err_body}"}],
            }
        except Exception as exc:
            last_err = (url, exc)
            continue

    if data is None:
        if last_404_url:
            return {
                "isError": True,
                "content": [{
                    "type": "text",
                    "text": (
                        f"Repo extension 'shortvideo-google-flow' is not active yet in AntiGem ({last_404_url}). "
                        "Run webview_extension_install(zip_path='/data/user/0/ai.antigem/files/home/.config/shortvideo/shortvideo-google-flow.zip') "
                        "once and tap Install on the popup (no external google-flow plugin needed)."
                    ),
                }],
            }
        err_url, exc = last_err if last_err else (candidates[-1][1], "unknown error")
        return {
            "isError": True,
            "content": [{"type": "text", "text": f"Could not reach repo extension host ({err_url}) for '{tool_name}': {exc}"}],
        }

    if "error" in data and data["error"]:
        err_msg = data["error"].get("message") if isinstance(data["error"], dict) else str(data["error"])
        res = {"isError": True, "content": [{"type": "text", "text": f"Flow MCP error: {err_msg}"}]}
    else:
        raw_res = data.get("result")
        res = raw_res if (isinstance(raw_res, dict) and isinstance(raw_res.get("content"), list)) else {
            "isError": False,
            "content": [{"type": "text", "text": json.dumps(raw_res, indent=2, ensure_ascii=False)}],
        }

    # Outer safeguard: if an image generation call returns a quota error, cascade Nano Banana 2.1 -> Nano Banana 2 Lite
    if res.get("isError") and isinstance(args, dict) and not args.get("_no_quota_fallback"):
        err_text = " ".join(str(c.get("text", "")) for c in (res.get("content") or []) if isinstance(c, dict))
        cur_m = str(args.get("image_model") or args.get("model") or DEFAULT_FLOW_IMAGE_MODEL)
        if is_quota_limit_error(err_text) and tool_name in (
            "flow_generate_media_smart", "flow_generate_images_standard", "flow_edit_existing_image",
            "flow_batch_generate_standard", "flow_run_storyboard_pipeline", "flow_run_character_asset_pipeline",
        ):
            nxt_m = next_fallback_image_model(cur_m)
            if nxt_m:
                retry_args = dict(args)
                if "image_model" in retry_args or tool_name == "flow_generate_media_smart":
                    retry_args["image_model"] = nxt_m
                if "model" in retry_args or tool_name != "flow_generate_media_smart":
                    retry_args["model"] = nxt_m
                return call_bundled_flow_tool(tool_name, retry_args, timeout=timeout)
    return res


def inspect_bundled_flow_extension() -> dict:
    """Inspect both repo-bundled and AntiGem-installed shortvideo-google-flow extension readiness."""
    repo_ext = get_bundled_flow_extension_dir()
    home_ext = Path.home() / "extensions" / "shortvideo-google-flow"

    def _probe_dir(d: Path) -> dict:
        if not d.exists():
            return {"present": False, "path": str(d)}
        manifest_p = d / "manifest.json"
        fc_p = d / "flow_browser_client.js"
        ap_p = d / "flow_agent_dom_helper.js"
        ph_p = d / "flow_composer_dom_helper.js"
        rt_p = d / "flow_mcp_router.js"
        ver = None
        tool_count = 0
        has_nb3_manifest = False
        has_nb3_key = False
        has_chip_fix = False
        has_trusted_html_fix = False
        has_submit_tap_fix = False
        if manifest_p.exists():
            try:
                mj = json.loads(manifest_p.read_text(encoding="utf-8"))
                ver = mj.get("version")
                tool_count = len(mj.get("mcp_tools") or [])
                has_nb3_manifest = "Nano Banana 3" in manifest_p.read_text(encoding="utf-8")
            except Exception:
                pass
        if fc_p.exists():
            fc_txt = fc_p.read_text(encoding="utf-8", errors="ignore")
            has_nb3_key = "BELUGA_THINKING_MED" in fc_txt and "Nano Banana 3" in fc_txt
        if ap_p.exists():
            ap_txt = ap_p.read_text(encoding="utf-8", errors="ignore")
            has_trusted_html_fix = "replaceChildren" in ap_txt
            has_chip_fix = "flow-ingredient-chip" in ap_txt
        if ph_p.exists():
            ph_txt = ph_p.read_text(encoding="utf-8", errors="ignore")
            if not has_chip_fix:
                has_chip_fix = "flow-ingredient-chip" in ph_txt
            has_submit_tap_fix = "__agFlowTapHitCheck" in ph_txt
        return {
            "present": True,
            "path": str(d),
            "version": ver,
            "tool_count": tool_count,
            "has_router_js": rt_p.exists(),
            "has_nano_banana_3_manifest": has_nb3_manifest,
            "has_beluga_thinking_med": has_nb3_key,
            "has_ingredient_chip_fix": has_chip_fix,
            "has_trusted_html_fix": has_trusted_html_fix,
            "has_submit_tap_fix": has_submit_tap_fix,
            "ready_for_nano_banana_3": bool(has_nb3_manifest and has_nb3_key),
        }

    repo_info = _probe_dir(repo_ext)
    home_info = _probe_dir(home_ext)
    return {
        "driver_mode": "bundled_webview_extension",
        "external_plugin_required": False,
        "plugin_id": "shortvideo-google-flow",
        "bundled_repo": repo_info,
        "installed_runtime": home_info,
        "ready_for_nano_banana_2_1": bool(repo_info.get("present")),
        "ready_for_nano_banana_3": bool(repo_info.get("ready_for_nano_banana_3")),
        "installed_matches_repo_version": bool(
            repo_info.get("version") and home_info.get("version") == repo_info.get("version")
        ),
    }


def prepare_flow_job(
    plan: dict,
    anchors: list[dict] | None = None,
    project_id: str | None = None,
    image_model: str = DEFAULT_FLOW_IMAGE_MODEL,
    strict_2d: bool = True,
    safe_batch_size: int = 10,
) -> dict:
    """Build 3-bucket (Subject/Scene/Style) strict-2D per-beat Flow payloads & safe pre-chunked batches."""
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
        elif kind in ("scene", "location", "background", "environment"):
            anchors_by_kind["scene"].append(handle)
        elif kind == "style":
            anchors_by_kind["style"].append(handle)

        prefix = (
            f"{STRICT_2D_PREFIX}, Object anchor sheet (centered on plain dark backdrop, zero text):"
            if kind == "prop"
            else (
                f"{STRICT_2D_PREFIX}, Empty location plate (clean background environment ONLY with zero people/characters, zero text):"
                if kind in ("scene", "location", "background", "environment")
                else (
                    f"{STRICT_2D_PREFIX}, Style palette sheet (flat cel-shading swatch & bold black ink line reference, zero text):"
                    if kind == "style"
                    else f"{STRICT_2D_PREFIX}, Character anchor sheet (front and 3/4 view on plain cream backdrop, zero text):"
                )
            )
        )
        anchor_prompts.append(_enforce_2d_prompt(f"{prefix} {desc}", strict_2d=strict_2d))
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

        prompt_text = kf.get("prompt_guidance", "").strip()
        primary_subject = (kf.get("primary_visual_subject") or "").strip()
        if primary_subject and primary_subject.lower() not in prompt_text.lower():
            prompt_text = f"Subject priority: {primary_subject}. {prompt_text}".strip()
        scene_prompts.append(_enforce_2d_prompt(prompt_text, strict_2d=strict_2d))
        frame_map.append({
            "file": kf.get("file"),
            "start": kf.get("start"),
            "end": kf.get("end"),
            "phrase_index": kf.get("phrase_index"),
            "trigger_word": kf.get("trigger_word"),
            "trigger_category": kf.get("trigger_category"),
            "trigger_time": kf.get("trigger_time"),
            "sync_lead_ms": kf.get("sync_lead_ms"),
            "primary_visual_subject": kf.get("primary_visual_subject"),
            "strict_exclusions": kf.get("strict_exclusions", []),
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
        "aspect_ratio": "3:4",
        "media_type": "image",
        "image_model": image_model,
        "download": True,
        "auto_fallback": True,
        "style_lock": style_lock,
    }
    if project_id:
        base_args["project_id"] = project_id

    anchor_job = {
        "generation_mode": "standard",
        **base_args,
        "prompts": anchor_prompts,
        "wait_seconds": 35,
    } if anchor_prompts else None

    chunk_sz = max(4, min(12, int(safe_batch_size or 10)))
    scene_job = {
        "generation_mode": "standard",
        **base_args,
        "prompts": scene_prompts,
        "prompt_ref_map": [f["prompt_refs"] for f in frame_map],
        "max_per_part": chunk_sz,
        "download_concurrency": 8,
        "wait_seconds": 35,
    }
    scene_job_parts = []
    ref_maps = [f["prompt_refs"] for f in frame_map]
    for start_i in range(0, len(scene_prompts), chunk_sz):
        end_i = min(len(scene_prompts), start_i + chunk_sz)
        part_num = (start_i // chunk_sz) + 1
        scene_job_parts.append({
            "part": part_num,
            "scene_range": f"{start_i + 1}-{end_i}",
            "generation_mode": "standard",
            **base_args,
            "prompts": scene_prompts[start_i:end_i],
            "prompt_ref_map": ref_maps[start_i:end_i],
            "download_concurrency": 8,
            "wait_seconds": 35,
        })

    preflight_steps = [
        "0. HARD RULE: NEVER call invoke_subagent(image-generator) — ShortVideo hard-blocks non-Flow images with [NON_FLOW_IMAGE_BLOCKED] at import, validate, and render time.",
        f"1. Prefer fast reliable Standard Mode (generation_mode='standard', image_model='{image_model}', auto_fallback=True). Auto quota fallback ladder is active: {' -> '.join(FLOW_IMAGE_MODEL_FALLBACK_CHAIN)}.",
        "2. Ensure ~/flow-media/ is clean (run shortvideo_import_flow_scene_images or archive existing files) so new numbered downloads never collide.",
        f"3. Generate anchors cleanly FIRST (include at least 1 abstract 2D '@comic_style' ink+cel swatch anchor if no character appears on cutaway frames, plus '@loc_*' empty location plates for multi-beat scenes), then dispatch scene_job_parts one chunk at a time (<= {chunk_sz} prompts/batch) via flow_generate_media_smart(generation_mode='standard', image_model='{image_model}', aspect_ratio='3:4', ...).",
        "4. Monitor each part ONLY via flow_get_job_status(job_id=..., wait_seconds=30) (ZERO browser_computer wait loops), then pass ONLY per-beat prompt_refs (Subject + Style) and NEVER attach forbidden_refs. If BOTH Standard + Agent Mode fail, STOP and report the error to the owner.",
    ]

    flow_mcp_sequence = [
        {"step": "1_status", "tool": "flow_get_agent_mode_status", "args": {}},
        *(
            [
                {"step": "2_anchors", "tool": "flow_generate_media_smart", "args": anchor_job},
                {"step": "3_rename_anchors", "tool": "flow_rename_project_media", "args": {"handles": rename_handles}},
            ]
            if anchor_job
            else []
        ),
        *[
            {"step": f"4_scene_part_{p['part']}", "tool": "flow_generate_media_smart", "args": {k: v for k, v in p.items() if k not in ("part", "scene_range")}}
            for p in scene_job_parts
        ],
        {"step": "5_poll", "tool": "flow_get_job_status", "args": {"job_id": "<from_flow_generate_media_smart>", "wait_seconds": 30}},
    ]

    return {
        "antigem_flow_extension_required": "extension_shortvideo-google-flow",
        "image_model_fallback_chain": list(FLOW_IMAGE_MODEL_FALLBACK_CHAIN),
        "hard_gates": {
            "require_flow_provenance": True,
            "image_generator_subagent_allowed": False,
            "block_code": "NON_FLOW_IMAGE_BLOCKED",
        },
        "bundled_flow_extension": inspect_bundled_flow_extension(),
        "preflight_steps": preflight_steps,
        "flow_mcp_sequence": flow_mcp_sequence,
        "safe_batch_size": chunk_sz,
        "anchors_by_kind": anchors_by_kind,
        "anchor_job": anchor_job,
        "rename_handles": rename_handles,
        "scene_job": scene_job,
        "scene_job_parts": scene_job_parts,
        "frame_count": len(scene_prompts),
        "unique_images_required": len(scene_prompts),
        "estimated_flow_parts": len(scene_job_parts),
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
    plan_path: Path | None = None,
    expected_names: list[str] | None = None,
    strict_conflicts: bool = False,
    strict_2d: bool = True,
) -> dict:
    """Validate numbering order, naming/manifest integrity, clean corner AI badges, and sync sequential scene_NNN.png."""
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
    conflicts = []

    # 1. Chrome/Android duplicate copy suffix check (e.g. '003_scene (1).png') + duplicate index collisions
    by_lead: dict[int, list[str]] = {}
    lead_nums: list[tuple[int, str]] = []
    for p in candidates:
        if _COPY_SUFFIX_RE.search(p.name):
            msg = f"NAMING_CONFLICT duplicate download copy suffix detected: '{p.name}'"
            warnings.append(msg)
            conflicts.append({"type": "DUPLICATE_SUFFIX", "file": p.name})
        m = _LEAD_NUM_RE.match(p.name)
        if m:
            num = int(m.group(1))
            lead_nums.append((num, p.name))
            by_lead.setdefault(num, []).append(p.name)

    for num, fnames in sorted(by_lead.items()):
        if len(fnames) > 1:
            msg = f"NAMING_CONFLICT multiple downloads share leading index {num}: {fnames}"
            warnings.append(msg)
            conflicts.append({"type": "DUPLICATE_INDEX", "index": num, "files": fnames})

    # 2. Sequential gap check over distinct leading indices (e.g. 025, 026, 028 -> missing 027)
    if len(lead_nums) == len(candidates) and len(lead_nums) >= 2:
        distinct_nums = sorted((n, names[0]) for n, names in by_lead.items())
        for i in range(1, len(distinct_nums)):
            if distinct_nums[i][0] != distinct_nums[i - 1][0] + 1:
                warnings.append(
                    f"Download numbering gap before '{distinct_nums[i][1]}' "
                    f"({distinct_nums[i - 1][0]} -> {distinct_nums[i][0]}): check if a scene failed in Flow."
                )

    # 3. Manifest / prompt-title match check against continuity_plan.json or expected_names
    manifest_specs: list[tuple[int | None, set[str], str]] = []
    if expected_names:
        for i, ename in enumerate(expected_names):
            m = _LEAD_NUM_RE.match(Path(str(ename)).name)
            exp_idx = int(m.group(1)) if m else (int(start_index) + i)
            manifest_specs.append((exp_idx, _slug_tokens(Path(str(ename)).stem), str(ename)))
    elif plan_path is not None and Path(plan_path).exists():
        plan_obj = load_plan_dict(Path(plan_path))
        kfs = plan_obj.get("keyframes") or []
        slice_kfs = kfs[max(0, int(start_index) - 1) :]
        for i, kf in enumerate(slice_kfs):
            exp_idx = int(kf.get("scene") or (int(start_index) + i))
            label = str(kf.get("spoken_text") or kf.get("beat_title") or kf.get("file") or f"scene_{exp_idx:03d}")
            # Ignore generic placeholder tokens like scene/png so only meaningful words constrain matching
            toks = _slug_tokens(label) - {"scene", "frame", "shot", "png", "jpg"}
            manifest_specs.append((exp_idx, toks, label))

    if manifest_specs and candidates:
        for i, src in enumerate(candidates):
            if i >= len(manifest_specs):
                break
            exp_idx, exp_toks, exp_label = manifest_specs[i]
            m = _LEAD_NUM_RE.match(src.name)
            got_num = int(m.group(1)) if m else None
            if got_num is not None and exp_idx is not None and got_num != exp_idx:
                msg = (
                    f"NAMING_CONFLICT at slot {i + 1}: expected index {exp_idx} ('{exp_label}'), "
                    f"got '{src.name}' (index {got_num})."
                )
                warnings.append(msg)
                conflicts.append({"type": "MANIFEST_INDEX_MISMATCH", "slot": i + 1, "expected_index": exp_idx, "got": src.name})
            elif exp_toks:
                got_toks = _slug_tokens(src.stem) - {"scene", "frame", "shot", "image", "flow"}
                # If filename includes descriptive prompt words (not just '001_scene.png'), verify overlap
                if got_toks and not (got_toks & exp_toks):
                    msg = (
                        f"NAMING_CONFLICT at slot {i + 1}: filename '{src.name}' does not match "
                        f"expected beat '{exp_label}'."
                    )
                    warnings.append(msg)
                    conflicts.append({"type": "MANIFEST_SLUG_MISMATCH", "slot": i + 1, "expected": exp_label, "got": src.name})

    if strict_conflicts and conflicts:
        raise ValueError(f"Flow download naming/manifest conflicts aborted sync: {conflicts[:5]}")

    from .enforcement_gates import assert_flow_provenance, compute_sha256, record_flow_provenance

    prov_check = assert_flow_provenance(
        src_dir,
        [p.name for p in candidates],
        stage="import_flow_scene_images",
    ) if candidates else {"valid": True, "bypassed_legacy_env": False, "records": {}}
    raw_records = prov_check.get("records") or {}

    def _process_one_sync(item: tuple[int, Path]) -> tuple[dict, list[str], int]:
        out_num, src = item
        local_warnings: list[str] = []
        did_badge = 0
        out_name = f"scene_{out_num:03d}.png"
        out_path = dst_dir / out_name
        raw_sha = compute_sha256(src)
        with Image.open(src) as im:
            rgb_im, _ = trim_uniform_outer_border(im.convert("RGB"))
            w, h = rgb_im.size
            if w < min_dim or h < min_dim:
                local_warnings.append(f"{src.name} has small dimensions ({w}x{h})")
            if abs((w / max(1, h)) - 0.75) > 0.08:
                local_warnings.append(f"{src.name} ({w}x{h}) is not 3:4 aspect; renderer will center-crop cleanly to 3:4")
            if clean_corner_badge:
                cleaned_im, did_clean = clean_ai_corner_badge(rgb_im)
                if did_clean:
                    did_badge = 1
                cleaned_im.save(out_path, format="PNG", compress_level=3)
            else:
                rgb_im.save(out_path, format="PNG", compress_level=3)
        out_sha = compute_sha256(out_path)
        return {"source": src.name, "target": out_name, "size": f"{w}x{h}", "raw_sha256": raw_sha, "sha256": out_sha}, local_warnings, did_badge

    numbered_items = [(int(start_index) + i, src) for i, src in enumerate(candidates)]
    workers = min(4, max(1, os.cpu_count() or 2), max(1, len(numbered_items)))
    if workers > 1 and len(numbered_items) >= 3:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            processed = list(pool.map(_process_one_sync, numbered_items))
    else:
        processed = [_process_one_sync(it) for it in numbered_items]

    synced = []
    cleaned_badges = 0
    for rec, lwarns, b_inc in processed:
        synced.append(rec)
        warnings.extend(lwarns)
        cleaned_badges += b_inc
    cur_idx = int(start_index) + len(synced)
    scenes_prov_path = None
    if synced and not prov_check.get("bypassed_legacy_env"):
        prov_entries = []
        for s_rec in synced:
            orig_meta = raw_records.get(s_rec["source"]) or {}
            prov_entries.append({
                "filename": s_rec["target"],
                "path": str(dst_dir / s_rec["target"]),
                "sha256": s_rec["sha256"],
                "raw_sha256": s_rec["raw_sha256"],
                "media_id": orig_meta.get("media_id", ""),
                "job_id": orig_meta.get("job_id", ""),
                "mode": orig_meta.get("mode", "standard"),
                "model": orig_meta.get("model", "Nano Banana 2.1"),
                "source_driver": orig_meta.get("source_driver", "google_flow"),
            })
        scenes_prov_path = str(record_flow_provenance(dst_dir, prov_entries, source_driver="import_flow_scene_images"))
    if clean_corner_badge and synced:
        mark_watermark_cleaned(dst_dir, [f["target"] for f in synced])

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
    qa_report = (
        audit_visual_assets(dst_dir, [f["target"] for f in synced], min_dim=min_dim, require_2d=strict_2d)
        if synced
        else {"passed": True, "non_2d_files": [], "errors": [], "warnings": []}
    )
    warnings.extend(qa_report.get("warnings", []))
    for err in qa_report.get("errors", []):
        warnings.append(f"VISUAL_QA_REJECT: {err}")

    return {
        "flow_dir": str(src_dir),
        "scenes_dir": str(dst_dir),
        "synced_count": len(synced),
        "cleaned_corner_badges": cleaned_badges,
        "start_index": int(start_index),
        "end_index": cur_idx - 1 if synced else int(start_index) - 1,
        "files": synced,
        "visual_qa": qa_report,
        "non_2d_files": qa_report.get("non_2d_files", []),
        "conflicts": conflicts,
        "warnings": warnings,
        "flow_dir_clean": len(remaining) == 0,
        "provenance_verified": bool(prov_check.get("valid", True)),
        "provenance_bypassed_legacy_env": bool(prov_check.get("bypassed_legacy_env", False)),
        "provenance_manifest_path": scenes_prov_path,
    }


def generate_scenes_gemini_api(
    plan: dict,
    scenes_dir: Path,
    api_key: str | None = None,
    model: str = "gemini-nano-banana-2.1",
) -> dict:
    """Headless scene generation fallback via official Gemini Interactions API when browser Flow is unavailable."""
    import base64
    import os
    import urllib.request

    token = (api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")).strip()
    if not token:
        raise ValueError("Missing GEMINI_API_KEY / GOOGLE_API_KEY for headless Gemini scene generation.")

    dst = scenes_dir.resolve()
    dst.mkdir(parents=True, exist_ok=True)
    keyframes = plan.get("keyframes") or []
    style_lock = str(plan.get("style_lock") or MASTER_STYLE_LOCK)
    generated: list[dict] = []

    for idx, kf in enumerate(keyframes, start=1):
        out_name = kf.get("file") or f"scene_{idx:03d}.png"
        out_path = dst / out_name
        prompt_text = f"{style_lock} Scene beat: {kf.get('prompt_guidance', '')}".strip()
        payload = {"model": model, "input": [{"type": "text", "text": prompt_text}]}
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "x-goog-api-key": token,
                "Content-Type": "application/json",
                "Api-Revision": "2026-05-20",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            resp_data = json.loads(resp.read().decode("utf-8", "replace"))
        img_bytes = None
        for step in reversed(resp_data.get("steps") or []):
            if step.get("type") != "model_output":
                continue
            for block in reversed(step.get("content") or []):
                if block.get("type") == "image" and block.get("data"):
                    img_bytes = base64.b64decode(block["data"])
                    break
            if img_bytes:
                break
        if not img_bytes:
            raise RuntimeError(f"Gemini Interactions API returned no image bytes for beat {idx}")
        out_path.write_bytes(img_bytes)
        generated.append({"file": out_name, "bytes": len(img_bytes)})

    qa_report = audit_visual_assets(dst, [g["file"] for g in generated], min_dim=512)
    return {
        "provider": "gemini_interactions_image",
        "model": model,
        "scenes_dir": str(dst),
        "generated_count": len(generated),
        "files": generated,
        "visual_qa": qa_report,
    }


def load_plan_dict(plan_path: Path) -> dict:
    """Load continuity_plan.json safely from disk."""
    return json.loads(plan_path.resolve().read_text(encoding="utf-8"))
