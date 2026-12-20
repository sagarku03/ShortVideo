"""Hard Fail-Closed Enforcement Gates for ShortVideo (Google Flow Provenance, Stage Locks & Character-Name Guard).

Turns prose rules in RULES.md into executable code locks that stop AI agents from taking shortcuts:
1. Google Flow Provenance Lock: Every scene image entering sync/validate/render MUST be backed by
   ``flow_provenance.json`` written by Google Flow (Python driver or bundled WebView extension).
   Owner-only legacy test bypass: ``ALLOW_LEGACY_NON_FLOW=1`` or ``SHORTVIDEO_ALLOW_LEGACY_NON_FLOW=1``
   environment variable (NEVER exposed as an MCP tool argument).
2. Video State-Machine Lock (``video_state.json``): Enforces ordered stage completion before
   downstream tools advance.
3. No-Character-Name Guard: Blocks arbitrary protagonist names (e.g. Aarav, Rahul) inside spoken
   scripts and top headers so stories strictly follow second-person ``"Aap"`` POV.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROVENANCE_FILENAME = "flow_provenance.json"
VIDEO_STATE_FILENAME = "video_state.json"

VIDEO_STAGES: tuple[str, ...] = (
    "RESEARCH_50_PLUS",
    "SCRIPT_APPROVED_FINAL",
    "VOICE_SYNCED",
    "PLAN_READY",
    "FLOW_IMAGES_PROVENANCE_OK",
    "QA_2D_OK",
    "RENDER_2K_OK",
    "SEO_9BLOCK_OK",
)

# Common invented Indian protagonist names prohibited in @SochWhatIf scripts/headers (strict 'Aap' POV).
# NOTE: Public figures (Modi, Trump, Kohli, etc.) are intentionally excluded here — ad_suitability_check handles them.
_FORBIDDEN_CHARACTER_NAMES: tuple[str, ...] = (
    "aarav", "vivaan", "aditya", "vihaan", "arjun", "reyansh", "ayan", "krishna", "ishaan", "shaurya",
    "atharv", "advik", "pranav", "kabir", "anirudh", "rahul", "rohit", "aman", "ankit", "akash",
    "amit", "sumit", "vikram", "vikas", "deepak", "karan", "nikhil", "siddharth", "shubham", "gaurav",
    "manish", "sandeep", "rakesh", "mukesh", "dinesh", "suresh", "ramesh", "mahesh", "rajesh", "kunal",
    "varun", "tushar", "mohit", "saurabh", "pankaj", "nitin", "harish", "ajay", "vijay", "sanjay",
    "arvind", "ashish", "harsh", "aryan", "devansh", "priya", "ananya", "riya", "neha", "pooja",
    "sneha", "kavya", "diya", "meera", "aisha", "tanya", "simran", "shruti", "anjali", "nikita",
    "swati", "shreya", "aditi", "rohan", "sameer", "sahil", "tarun", "yash", "kartik", "raghav",
    "pratik", "abhishek", "nitesh", "prashant", "chintu", "bunty", "bablu", "pappu", "munna", "raju",
)
_FORBIDDEN_NAMES_RE = re.compile(
    r"\b(" + "|".join(re.escape(n) for n in _FORBIDDEN_CHARACTER_NAMES) + r")\b",
    re.I,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def is_legacy_non_flow_allowed() -> bool:
    """Owner-only environment override for legacy test fixtures; never exposed as an MCP parameter."""
    return (
        os.environ.get("ALLOW_LEGACY_NON_FLOW", "").strip() == "1"
        or os.environ.get("SHORTVIDEO_ALLOW_LEGACY_NON_FLOW", "").strip() == "1"
    )


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _atomic_write_json(path: Path, data: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def load_flow_provenance(directory: Path | str) -> dict[str, Any]:
    d = Path(directory).expanduser().resolve()
    data = _load_json_dict(d / PROVENANCE_FILENAME)
    if not data:
        return {"schema_version": 1, "source": "google_flow", "updated_at": None, "by_sha256": {}, "by_filename": {}}
    data.setdefault("by_sha256", {})
    raw_by_name = data.get("by_filename") or {}
    # Normalize any '~/flow-media/01_scene.png' keys emitted by older WebView extension builds to basename
    norm_by_name: dict[str, Any] = {}
    if isinstance(raw_by_name, dict):
        for k, v in raw_by_name.items():
            bn = Path(str(k)).name
            if bn:
                if isinstance(v, dict):
                    rec = dict(v)
                    rec["filename"] = bn
                    norm_by_name[bn] = rec
                else:
                    norm_by_name[bn] = v
    data["by_filename"] = norm_by_name
    return data


def record_flow_provenance(
    target_dir: Path | str,
    entries: list[dict[str, Any]],
    *,
    job_id: str = "",
    mode: str = "standard",
    model: str = "Nano Banana 2.1",
    source_driver: str = "flow_browser_driver",
) -> Path:
    """Persist verifiable Google Flow provenance entries into ``<target_dir>/flow_provenance.json``."""
    d = Path(target_dir).expanduser().resolve()
    d.mkdir(parents=True, exist_ok=True)
    manifest = load_flow_provenance(d)
    by_sha: dict[str, dict[str, Any]] = dict(manifest.get("by_sha256") or {})
    by_name: dict[str, dict[str, Any]] = dict(manifest.get("by_filename") or {})
    now = _now_iso()

    for raw in entries:
        if not isinstance(raw, dict):
            continue
        fname = str(raw.get("filename") or "").strip()
        fpath = Path(str(raw.get("path") or (d / fname))).expanduser()
        if not fname and fpath.name:
            fname = fpath.name
        if not fname:
            continue

        sha = str(raw.get("sha256") or "").strip().lower()
        size_bytes = raw.get("size_bytes")
        if fpath.exists() and fpath.is_file():
            if not sha:
                sha = compute_sha256(fpath)
            if size_bytes is None:
                size_bytes = fpath.stat().st_size

        rec = {
            "source": "google_flow",
            "source_driver": str(raw.get("source_driver") or source_driver),
            "filename": fname,
            "media_id": str(raw.get("media_id") or "").strip(),
            "job_id": str(raw.get("job_id") or job_id).strip(),
            "mode": str(raw.get("mode") or mode).strip(),
            "model": str(raw.get("model") or model).strip(),
            "sha256": sha,
            "raw_sha256": str(raw.get("raw_sha256") or sha).strip().lower(),
            "size_bytes": int(size_bytes) if size_bytes is not None else None,
            "recorded_at": str(raw.get("recorded_at") or now),
        }
        if sha:
            by_sha[sha] = rec
        by_name[fname] = rec

    manifest["schema_version"] = 1
    manifest["source"] = "google_flow"
    manifest["updated_at"] = now
    manifest["by_sha256"] = by_sha
    manifest["by_filename"] = by_name
    return _atomic_write_json(d / PROVENANCE_FILENAME, manifest)


def verify_flow_provenance(
    directory: Path | str,
    filenames: list[str],
    *,
    allow_legacy_env: bool = True,
) -> dict[str, Any]:
    """Verify every listed image file originates from Google Flow (SHA-256 or Flow-ext manifest match)."""
    d = Path(directory).expanduser().resolve()
    manifest_path = d / PROVENANCE_FILENAME
    manifest = load_flow_provenance(d)
    by_sha: dict[str, dict[str, Any]] = manifest.get("by_sha256") or {}
    by_name: dict[str, dict[str, Any]] = manifest.get("by_filename") or {}

    if allow_legacy_env and is_legacy_non_flow_allowed():
        return {
            "valid": True,
            "bypassed_legacy_env": True,
            "manifest_path": str(manifest_path),
            "verified": list(filenames),
            "missing": [],
            "records": {},
        }

    verified: list[str] = []
    missing: list[str] = []
    matched_records: dict[str, dict[str, Any]] = {}

    for fname in filenames:
        fp = d / fname
        if not fp.exists() or not fp.is_file():
            missing.append(f"{fname} (file missing)")
            continue
        sha = compute_sha256(fp)
        rec = by_sha.get(sha)
        if isinstance(rec, dict) and rec.get("source") == "google_flow":
            verified.append(fname)
            matched_records[fname] = rec
            continue

        # Support JS WebView extension manifests that record filename + media_id + size_bytes + job_id
        # before Python computes the authoritative SHA-256 on import.
        name_rec = by_name.get(fname)
        if isinstance(name_rec, dict) and name_rec.get("source") == "google_flow":
            rec_has_flow_id = bool(str(name_rec.get("media_id") or "").strip() or str(name_rec.get("job_id") or "").strip())
            rec_size = name_rec.get("size_bytes")
            size_ok = (rec_size is None) or (int(rec_size) == fp.stat().st_size)
            rec_sha = str(name_rec.get("sha256") or "").strip().lower()
            sha_ok = (not rec_sha) or (rec_sha == sha)
            if rec_has_flow_id and size_ok and sha_ok:
                enriched = dict(name_rec)
                enriched["sha256"] = sha
                verified.append(fname)
                matched_records[fname] = enriched
                continue

        missing.append(fname)

    return {
        "valid": len(missing) == 0,
        "bypassed_legacy_env": False,
        "manifest_path": str(manifest_path),
        "verified": verified,
        "missing": missing,
        "records": matched_records,
    }


def assert_flow_provenance(
    directory: Path | str,
    filenames: list[str],
    *,
    stage: str = "import",
    allow_legacy_env: bool = True,
) -> dict[str, Any]:
    """Fail-closed hard gate: raise RuntimeError([NON_FLOW_IMAGE_BLOCKED]) on any non-Flow image."""
    res = verify_flow_provenance(directory, filenames, allow_legacy_env=allow_legacy_env)
    if not res["valid"]:
        sample = ", ".join(res["missing"][:8])
        raise RuntimeError(
            f"[NON_FLOW_IMAGE_BLOCKED] Stage '{stage}' rejected {len(res['missing'])} image(s) without valid "
            f"Google Flow provenance in {res['manifest_path']}: [{sample}]. "
            "NEVER invoke AntiGem image-generator subagent or drop arbitrary non-Flow files — "
            "generate exclusively via Google Flow (flow_generate_media_smart / flow_run_agent_mode_bulk_queue)."
        )
    return res


def load_video_state(video_dir: Path | str) -> dict[str, Any]:
    ep = Path(video_dir).expanduser().resolve()
    data = _load_json_dict(ep / VIDEO_STATE_FILENAME)
    if not data:
        return {"schema_version": 1, "video_dir": str(ep), "updated_at": None, "stages": {}}
    data.setdefault("stages", {})
    return data


def update_video_stage(
    video_dir: Path | str,
    stage: str,
    *,
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Mark one canonical video state-machine stage passed with timestamp & evidence."""
    if stage not in VIDEO_STAGES:
        raise ValueError(f"Unknown video stage '{stage}'. Valid: {VIDEO_STAGES}")
    ep = Path(video_dir).expanduser().resolve()
    state = load_video_state(ep)
    state["video_dir"] = str(ep)
    state["updated_at"] = _now_iso()
    stages = dict(state.get("stages") or {})
    stages[stage] = {
        "passed": True,
        "at": state["updated_at"],
        "evidence": dict(evidence or {}),
    }
    state["stages"] = stages
    state["latest_stage"] = stage
    _atomic_write_json(ep / VIDEO_STATE_FILENAME, state)
    return state


def require_video_stage(
    video_dir: Path | str,
    required_stage: str,
    *,
    allow_legacy_env: bool = True,
) -> dict[str, Any]:
    """Fail-closed gate requiring an earlier video stage to be verified in ``video_state.json``."""
    if required_stage not in VIDEO_STAGES:
        raise ValueError(f"Unknown video stage '{required_stage}'.")
    if allow_legacy_env and is_legacy_non_flow_allowed():
        return {"passed": True, "bypassed_legacy_env": True, "stage": required_stage}
    state = load_video_state(video_dir)
    rec = (state.get("stages") or {}).get(required_stage)
    if not (isinstance(rec, dict) and rec.get("passed")):
        raise RuntimeError(
            f"[STAGE_LOCK:{required_stage}] Cannot proceed — stage '{required_stage}' has not passed in "
            f"{Path(video_dir) / VIDEO_STATE_FILENAME}. Complete prior pipeline stages in order."
        )
    return {"passed": True, "bypassed_legacy_env": False, "stage": required_stage, "record": rec}


def find_forbidden_character_names(script_text: str, *, header_text: str = "") -> list[str]:
    """Detect arbitrary invented protagonist names violating @SochWhatIf's strict 'Aap' 2nd-person POV rule."""
    blob = f"{header_text or ''} {script_text or ''}".strip()
    if not blob:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for m in _FORBIDDEN_NAMES_RE.finditer(blob):
        nm = m.group(1)
        low = nm.lower()
        if low not in seen:
            seen.add(low)
            found.append(nm)
    return found
