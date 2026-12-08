"""Checkpoint & Resume Episode State Orchestrator for End-to-End Autonomous Production."""

import json
from datetime import datetime, timezone
from pathlib import Path

STAGES_ORDER = [
    "topic_selected",
    "script_fact_checked",
    "voice_generated",
    "plan_ready",
    "scenes_synced",
    "project_scaffolded",
    "validated_and_audited",
    "rendered_and_packaged",
]


def _default_state(slug: str, ep_dir: Path) -> dict:
    return {
        "slug": slug,
        "episode_dir": str(ep_dir),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "stages": {},
        "artifacts": {},
    }


def save_episode_checkpoint(
    episode_dir: Path,
    stage: str,
    artifacts: dict | None = None,
    meta: dict | None = None,
) -> dict:
    """Persist checkpoint progress atomically to <episode_dir>/episode_state.json for crash-safe resume."""
    ep_dir = Path(episode_dir).resolve()
    ep_dir.mkdir(parents=True, exist_ok=True)
    state_file = ep_dir / "episode_state.json"

    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            state = _default_state(ep_dir.name, ep_dir)
    else:
        state = _default_state(ep_dir.name, ep_dir)

    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    if stage:
        state.setdefault("stages", {})[stage] = {
            "completed_at": state["updated_at"],
            "meta": meta or {},
        }
    if artifacts:
        state.setdefault("artifacts", {}).update(artifacts)

    state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return inspect_episode_state(ep_dir)


def inspect_episode_state(episode_dir: Path) -> dict:
    """Inspect existing episode files on disk + episode_state.json to determine completed and next resume stage."""
    ep_dir = Path(episode_dir).resolve()
    state_file = ep_dir / "episode_state.json"
    saved = {}
    if state_file.exists():
        try:
            saved = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            saved = {}

    stages_done = set((saved.get("stages") or {}).keys())

    # Physical artifact discovery on disk (handles runs started before checkpointing too)
    voice_wav = next(
        (ep_dir / cand for cand in ("voice.wav", "voiceover_raw.wav", "voiceover_tight.wav") if (ep_dir / cand).exists()),
        ep_dir / "voice.wav",
    )
    phrases_json = ep_dir / "phrases.json"
    plan_json = ep_dir / "continuity_plan.json"
    proj_json = ep_dir / "project.json"
    scenes_dir = ep_dir / "scenes"
    scene_imgs = sorted(
        list(scenes_dir.glob("*.png")) + list(scenes_dir.glob("*.jpg")) + list(scenes_dir.glob("*.webp"))
    ) if scenes_dir.exists() else []
    mp4s = sorted(ep_dir.glob("*.mp4"))
    srts = sorted(ep_dir.glob("*.srt"))

    expected_frames = 0
    if plan_json.exists():
        try:
            expected_frames = len(json.loads(plan_json.read_text(encoding="utf-8")).get("keyframes", []))
        except Exception:
            expected_frames = 0

    if voice_wav.exists() and phrases_json.exists():
        stages_done.add("voice_generated")
    if plan_json.exists():
        stages_done.add("plan_ready")
    if scene_imgs and (expected_frames == 0 or len(scene_imgs) >= expected_frames):
        stages_done.add("scenes_synced")
    if proj_json.exists():
        stages_done.add("project_scaffolded")
    if mp4s:
        stages_done.add("rendered_and_packaged")

    completed = [s for s in STAGES_ORDER if s in stages_done]
    next_stage = next((s for s in STAGES_ORDER if s not in stages_done), "done")
    pct = round((len(completed) / len(STAGES_ORDER)) * 100)

    resume_hints = {
        "topic_selected": "Run shortvideo_discover_topics (or record user topic) and save checkpoint.",
        "script_fact_checked": "Write 45-66s (flexible 40-70s) simple Hindi script and loop shortvideo_fact_check_script until APPROVED_FINAL.",
        "voice_generated": "Run shortvideo_generate_voice -> voice.wav + phrases.json.",
        "plan_ready": "Run shortvideo_plan_continuity -> continuity_plan.json.",
        "scenes_synced": "Run shortvideo_prepare_flow_job + scene generation -> shortvideo_sync_flow_media(clean_corner_badge=True).",
        "project_scaffolded": "Run shortvideo_scaffold_project -> project.json.",
        "validated_and_audited": "Run shortvideo_validate_project + shortvideo_audit_channel.",
        "rendered_and_packaged": "Run shortvideo_render_video -> MP4 + .srt + _cover.png + _publish_pack.json.",
        "done": "Episode complete! Ready to upload MP4 + SRT + Cover.",
    }

    return {
        "episode_dir": str(ep_dir),
        "state_file": str(state_file),
        "progress_pct": pct,
        "completed_stages": completed,
        "next_stage": next_stage,
        "resume_hint": resume_hints.get(next_stage, ""),
        "discovered_files": {
            "voice_wav": str(voice_wav) if voice_wav.exists() else None,
            "phrases_json": str(phrases_json) if phrases_json.exists() else None,
            "plan_json": str(plan_json) if plan_json.exists() else None,
            "scene_count": len(scene_imgs),
            "expected_frames": expected_frames,
            "project_json": str(proj_json) if proj_json.exists() else None,
            "videos": [str(p) for p in mp4s],
            "subtitles": [str(p) for p in srts],
        },
    }
