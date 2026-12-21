"""Checkpoint & Resume Video State Orchestrator for End-to-End Autonomous Production."""

import json
import os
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
        "video_dir": str(ep_dir),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "stages": {},
        "artifacts": {},
    }


def save_video_checkpoint(
    video_dir: Path,
    stage: str,
    artifacts: dict | None = None,
    meta: dict | None = None,
) -> dict:
    """Persist checkpoint progress atomically to <video_dir>/video_state.json for crash-safe resume."""
    ep_dir = Path(video_dir).resolve()
    ep_dir.mkdir(parents=True, exist_ok=True)
    state_file = ep_dir / "video_state.json"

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
    if stage or meta:
        state["stage_progress"] = {
            "phase": stage or state.get("stage_progress", {}).get("phase", ""),
            "updated_at": state["updated_at"],
            "meta": meta or {},
        }

    tmp_file = ep_dir / ".video_state.tmp"
    tmp_file.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_file, state_file)
    return inspect_video_state(ep_dir)


def inspect_video_state(video_dir: Path) -> dict:
    """Inspect existing video files on disk + video_state.json to determine completed and next resume stage."""
    ep_dir = Path(video_dir).resolve()
    state_file = ep_dir / "video_state.json"
    saved = {}
    if state_file.exists():
        try:
            saved = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            saved = {}

    stages_done = set((saved.get("stages") or {}).keys())

    # Physical artifact discovery on disk (handles runs started before checkpointing too)
    voice_wav = next(
        (ep_dir / cand for cand in ("voiceover.wav", "voice.wav", "voiceover_raw.wav", "voiceover_tight.wav") if (ep_dir / cand).exists()),
        ep_dir / "voiceover.wav",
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
    if "RESEARCH_50_PLUS" in stages_done:
        stages_done.add("topic_selected")
    if "SCRIPT_APPROVED_FINAL" in stages_done:
        stages_done.add("script_fact_checked")
    if "VOICE_SYNCED" in stages_done:
        stages_done.add("voice_generated")
    if "PLAN_READY" in stages_done or plan_json.exists():
        stages_done.add("plan_ready")
    if "FLOW_IMAGES_PROVENANCE_OK" in stages_done or (scene_imgs and (expected_frames == 0 or len(scene_imgs) >= expected_frames)):
        stages_done.add("scenes_synced")
    if proj_json.exists():
        stages_done.add("project_scaffolded")
    if "QA_2D_OK" in stages_done:
        stages_done.add("validated_and_audited")
    if "RENDER_2K_OK" in stages_done or mp4s:
        stages_done.add("rendered_and_packaged")

    completed = [s for s in STAGES_ORDER if s in stages_done]
    next_stage = next((s for s in STAGES_ORDER if s not in stages_done), "done")
    pct = round((len(completed) / len(STAGES_ORDER)) * 100)

    resume_hints = {
        "topic_selected": "Run shortvideo_find_whatif_topics (or record user topic) and save checkpoint.",
        "script_fact_checked": "Write 45-66s (flexible 40-70s) simple Hindi script and loop shortvideo_fact_check_narration_script until APPROVED_FINAL.",
        "voice_generated": "Run shortvideo_generate_voiceover_audio -> voice.wav + phrases.json.",
        "plan_ready": "Run shortvideo_plan_scene_storyboard -> continuity_plan.json.",
        "scenes_synced": "Run shortvideo_build_flow_image_prompts + scene generation -> shortvideo_import_flow_scene_images(clean_corner_badge=True).",
        "project_scaffolded": "Run shortvideo_create_project_config -> project.json.",
        "validated_and_audited": "Run shortvideo_validate_project_config + shortvideo_audit_channel_compliance.",
        "rendered_and_packaged": "Run shortvideo_render_mp4_video -> MP4 + .srt + _cover.png + _publish_pack.json.",
        "done": "Video complete! Ready to upload MP4 + SRT + Cover.",
    }

    return {
        "video_dir": str(ep_dir),
        "state_file": str(state_file),
        "progress_pct": pct,
        "completed_stages": completed,
        "next_stage": next_stage,
        "stage_progress": saved.get("stage_progress", {}),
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


def _derive_hinglish_header(topic: str, script_text: str = "") -> tuple[str, str]:
    """Build crisp 2-line Hinglish top header fallback from topic words cleanly (never generic English placeholders)."""
    import re
    clean = re.sub(r"\s+", " ", str(topic or "").strip()).strip("?!. ")
    words = clean.split()
    if len(words) >= 4:
        mid = min(4, max(2, len(words) // 2))
        l1 = " ".join(words[:mid])
        l2 = " ".join(words[mid : mid + 4]) + ("?" if "?" in str(topic) else "!")
        return l1, l2
    if clean:
        return clean, "Toh Kya Hoga?!"
    return "Agar Aisa Hua", "Toh Kya Hoga?!"


def prep_video(
    video_dir: Path,
    topic: str,
    script_text: str,
    line1_text: str | None = None,
    line2_text: str | None = None,
    worlds: list[str] | None = None,
    anchors: list[dict] | None = None,
    triggers: list[str] | None = None,
    target_frame_sec: float = 1.65,
    narrative_mode: str = "auto",
    project_id: str | None = None,
    safe_batch_size: int = 10,
    voice_id: str | None = None,
    audio_path: Path | str | None = None,
    phrases_path: Path | str | None = None,
    include_web_research: bool = True,
    min_sources: int = 50,
    research_dossier_path: Path | str | None = None,
    agent_sources: list[dict] | None = None,
    allow_unapproved: bool = False,
    force_duplicate: bool = False,
    api_key: str | None = None,
) -> dict:
    """One-shot pre-visual autopilot: duplicate gate + 50+ source research + fact-check + Rohan TTS + 360 plan + strict-2D Flow jobs."""
    from .enforcement_gates import find_forbidden_character_names, update_video_stage
    from .audio_analysis import align_phrases_to_audio, detect_speech_segments, split_script_into_phrases
    from .script_fact_check import audit_script_loop
    from .google_flow_bridge import DEFAULT_FLOW_IMAGE_MODEL, prepare_flow_job
    from .published_history import check_topic_duplicate
    from .repo_memory import load_repo_memory
    from .web_research import deep_research_topic
    from .storyboard_planner import build_continuity_plan
    from .voiceover_tts import DEFAULT_ROHAN_VOICE_ID, generate_cartesia_voiceover
    from .word_timing_sync import sync_phrases_with_groq

    repo_mem_ctx: dict = {}
    try:
        rm = load_repo_memory(recent_videos=5)
        repo_mem_ctx = {
            "channel_memory_notes": rm["channel_memory"]["entries"],
            "active_lessons_count": len(rm["active_lessons"]),
            "videos_total": rm["videos_total"],
        }
    except Exception:
        pass

    ep_dir = Path(video_dir).resolve()
    ep_dir.mkdir(parents=True, exist_ok=True)
    scenes_dir = ep_dir / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    clean_topic = str(topic or "").strip()
    clean_script = str(script_text or "").strip()
    if not clean_script:
        raise ValueError("script_text cannot be empty.")

    bad_names = find_forbidden_character_names(
        clean_script,
        header_text=f"{line1_text or ''} {line2_text or ''}",
    )
    if bad_names and not allow_unapproved:
        return {
            "status": "NEEDS_SCRIPT_FIX",
            "video_dir": str(ep_dir),
            "forbidden_character_names": bad_names,
            "error": (
                f"[NO_CHARACTER_NAMES] Invented character name(s) detected: {bad_names}. "
                "Use strict second-person 'Aap' POV instead of arbitrary names (e.g., Aarav, Rahul)."
            ),
        }

    script_file = ep_dir / "script.txt"
    script_file.write_text(clean_script + "\n", encoding="utf-8")

    dup = check_topic_duplicate(clean_topic) if clean_topic else {"is_duplicate": False}
    if dup.get("is_duplicate") and not force_duplicate:
        return {
            "status": "BLOCKED_DUPLICATE",
            "video_dir": str(ep_dir),
            "duplicate_check": dup,
        }

    dossier_file = Path(research_dossier_path).resolve() if research_dossier_path else (ep_dir / "research_dossier.json")
    if include_web_research and clean_topic:
        need_fetch = not dossier_file.exists()
        if not need_fetch:
            try:
                existing_dos = json.loads(dossier_file.read_text(encoding="utf-8"))
                if int(existing_dos.get("sources_checked_count", 0)) < min_sources:
                    need_fetch = True
            except Exception:
                need_fetch = True
        if need_fetch:
            deep_research_topic(
                clean_topic,
                min_sources=min_sources,
                agent_sources=agent_sources,
                out_path=dossier_file,
            )

    fact_res = audit_script_loop(
        clean_script,
        topic=clean_topic or None,
        iteration=1,
        include_web_research=include_web_research,
        min_sources=min_sources,
        research_dossier_path=dossier_file if include_web_research else None,
        agent_sources=agent_sources,
    )
    if not fact_res.get("approved_for_voice") and not allow_unapproved:
        return {
            "status": "NEEDS_SCRIPT_FIX",
            "video_dir": str(ep_dir),
            "research_dossier_path": str(dossier_file) if dossier_file.exists() else None,
            "fact_check": fact_res,
        }

    if dossier_file.exists() or int(fact_res.get("sources_checked_count", 0)) > 0:
        update_video_stage(
            ep_dir,
            "RESEARCH_50_PLUS",
            evidence={"sources_checked_count": int(fact_res.get("sources_checked_count", 0))},
        )
    if fact_res.get("approved_for_voice"):
        update_video_stage(
            ep_dir,
            "SCRIPT_APPROVED_FINAL",
            evidence={"fact_audit_score": fact_res.get("fact_audit_score")},
        )

    phrases_file = ep_dir / "phrases.json"
    vtt_file = ep_dir / "word_timings.vtt"
    if audio_path and Path(audio_path).exists():
        resolved_audio = Path(audio_path).resolve()
        if phrases_path and Path(phrases_path).exists():
            phrases_data = json.loads(Path(phrases_path).read_text(encoding="utf-8"))
            if isinstance(phrases_data, dict):
                phrases_data = phrases_data.get("phrases") or []
        else:
            split_lines = split_script_into_phrases(clean_script)
            aligned = align_phrases_to_audio(resolved_audio, split_lines)
            phrases_data = aligned["phrases"]
        sync_res = sync_phrases_with_groq(
            resolved_audio,
            phrases_data,
            out_phrases_json=phrases_file,
            out_vtt_path=vtt_file,
            fallback_on_error=True,
        )
        phrases_data = sync_res["phrases"]
        word_sync_source = sync_res.get("word_timestamp_source", "external_audio")
        word_count = sync_res.get("word_count", 0)
        tts_info = {
            "provider": "external_audio",
            "audio_path": str(resolved_audio),
            "phrase_count": len(phrases_data),
            "word_vtt_path": sync_res.get("word_vtt_path"),
            "word_timestamp_source": word_sync_source,
        }
    else:
        resolved_audio = ep_dir / "voiceover.wav"
        tts_info = generate_cartesia_voiceover(
            clean_script,
            resolved_audio,
            api_key=api_key,
            voice_id=voice_id or DEFAULT_ROHAN_VOICE_ID,
            language="hi",
            style="storyteller",
            model_id="sonic-3.6",
            out_phrases_json=phrases_file,
            out_vtt_path=vtt_file,
            continuous=True,
            fallback_gemini=False,
        )
        phrases_data = tts_info.get("phrases") or json.loads(phrases_file.read_text(encoding="utf-8"))
        word_sync_source = tts_info.get("word_timestamp_source", "cartesia_sse_native")
        word_count = tts_info.get("word_count", sum(len(p.get("words") or []) for p in phrases_data))

    ana = detect_speech_segments(resolved_audio)
    plan = build_continuity_plan(
        ana["speech_segments"],
        worlds=worlds,
        target_frame_sec=float(target_frame_sec),
        phrases=phrases_data,
        total_duration=ana["duration"],
        anchors=anchors,
        narrative_mode=narrative_mode,
        seed_text=clean_topic or clean_script[:80],
        explicit_triggers=triggers,
        word_vtt_path=str(vtt_file) if vtt_file.exists() else None,
        word_timestamp_source=word_sync_source,
    )
    plan_file = ep_dir / "continuity_plan.json"
    plan_file.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    flow_job = prepare_flow_job(
        plan,
        anchors=anchors,
        project_id=project_id,
        image_model=DEFAULT_FLOW_IMAGE_MODEL,
        strict_2d=True,
        safe_batch_size=safe_batch_size,
    )
    flow_file = ep_dir / "flow_jobs.json"
    flow_file.write_text(json.dumps(flow_job, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    meta_file = ep_dir / "video_meta.json"
    meta_file.write_text(
        json.dumps(
            {
                "topic": clean_topic,
                "line1_text": line1_text or "",
                "line2_text": line2_text or "",
                "canonical_key": dup.get("candidate_canonical_key") or "",
                "audio_path": str(resolved_audio),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    update_video_stage(
        ep_dir,
        "VOICE_SYNCED",
        evidence={"word_count": word_count, "word_timestamp_source": word_sync_source},
    )
    update_video_stage(
        ep_dir,
        "PLAN_READY",
        evidence={"frame_count": plan["frame_count"], "estimated_flow_parts": flow_job["estimated_flow_parts"]},
    )

    state = save_video_checkpoint(
        ep_dir,
        "plan_ready",
        artifacts={
            "script": str(script_file),
            "audio": str(resolved_audio),
            "phrases": str(phrases_file),
            "word_vtt": str(vtt_file) if vtt_file.exists() else None,
            "plan": str(plan_file),
            "flow_jobs": str(flow_file),
        },
        meta={"topic": clean_topic, "frame_count": plan["frame_count"]},
    )

    return {
        "status": "READY_FOR_FLOW",
        "video_dir": str(ep_dir),
        "topic": clean_topic,
        "duration_sec": round(float(ana["duration"]), 3),
        "frame_count": plan["frame_count"],
        "estimated_flow_parts": flow_job["estimated_flow_parts"],
        "safe_batch_size": flow_job["safe_batch_size"],
        "has_anchors": bool(flow_job.get("anchor_job")),
        "script_path": str(script_file),
        "audio_path": str(resolved_audio),
        "phrases_path": str(phrases_file),
        "word_vtt_path": str(vtt_file) if vtt_file.exists() else None,
        "word_count": word_count,
        "word_timestamp_precision": "3-digit-ms",
        "word_timestamp_source": word_sync_source,
        "plan_path": str(plan_file),
        "flow_jobs_path": str(flow_file),
        "fact_check_score": fact_res["fact_audit_score"],
        "sources_checked_count": fact_res.get("sources_checked_count", 0),
        "research_dossier_path": str(dossier_file) if dossier_file.exists() else None,
        "retention_verdict": fact_res["retention_verdict"],
        "repo_memory_context": repo_mem_ctx,
        "tts": {k: tts_info.get(k) for k in ("provider", "model_id", "phrase_count", "duration") if k in tts_info},
        "state": state,
    }


def finish_video(
    video_dir: Path,
    line1_text: str | None = None,
    line2_text: str | None = None,
    topic: str | None = None,
    flow_dir: Path | None = None,
    sync_from_flow: bool = True,
    clear_flow_dir: bool = True,
    clean_corner_badge: bool = True,
    strict_2d: bool = True,
    expected_count: int | None = None,
    quality: str = "2k",
    fps: int = 60,
    target_frame_sec: float = 1.65,
    output_path: Path | str | None = None,
) -> dict:
    """One-shot post-image autopilot: sync Flow + clean badges + strict 2D QA + scaffold + validate + audit + 2K render."""
    from .enforcement_gates import assert_flow_provenance, update_video_stage
    from .audio_analysis import detect_speech_segments
    from .channel_compliance_audit import audit_channel_compliance
    from .google_flow_bridge import load_plan_dict, sync_flow_media
    from .ad_suitability_check import check_ad_suitability
    from .video_renderer import build_video, validate_project
    from .scroll_stop_audit import check_scroll_stop
    from .storyboard_planner import DEFAULT_WATERMARK, build_project_scaffold

    ep_dir = Path(video_dir).resolve()
    scenes_dir = ep_dir / "scenes"
    plan_file = ep_dir / "continuity_plan.json"
    phrases_file = ep_dir / "phrases.json"
    proj_file = ep_dir / "project.json"
    meta_file = ep_dir / "video_meta.json"

    meta = {}
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            meta = {}

    meta_audio = Path(meta["audio_path"]) if meta.get("audio_path") else None
    audio_cand = (
        meta_audio
        if (meta_audio and meta_audio.exists())
        else next(
            (ep_dir / cand for cand in ("voiceover.wav", "voice.wav", "voiceover_raw.wav", "voiceover_tight.wav") if (ep_dir / cand).exists()),
            None,
        )
    )
    if audio_cand is None:
        raise FileNotFoundError(f"No voiceover WAV found in {ep_dir}")

    sync_res = None
    src_flow = (flow_dir or (Path.home() / "flow-media")).expanduser().resolve()
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    flow_has_files = src_flow.exists() and any(p.is_file() and p.suffix.lower() in exts for p in src_flow.iterdir())
    if sync_from_flow and (flow_has_files or expected_count is not None):
        sync_res = sync_flow_media(
            scenes_dir,
            flow_dir=src_flow,
            clear_flow_dir=clear_flow_dir,
            expected_count=expected_count,
            clean_corner_badge=clean_corner_badge,
            plan_path=plan_file if plan_file.exists() else None,
            strict_2d=strict_2d,
        )
        if not sync_res["visual_qa"]["passed"]:
            return {
                "status": "FAILED_VISUAL_QA",
                "video_dir": str(ep_dir),
                "sync": sync_res,
            }
        update_video_stage(
            ep_dir,
            "FLOW_IMAGES_PROVENANCE_OK",
            evidence={
                "synced_count": sync_res.get("synced_count"),
                "provenance_verified": sync_res.get("provenance_verified"),
            },
        )
        update_video_stage(
            ep_dir,
            "QA_2D_OK",
            evidence={"visual_qa_passed": True},
        )
        save_video_checkpoint(ep_dir, "scenes_synced", meta={"scene_count": sync_res.get("synced_count")})
    elif scenes_dir.exists():
        existing_scene_files = sorted(
            p.name for p in scenes_dir.iterdir()
            if p.is_file() and p.suffix.lower() in exts
        )
        if existing_scene_files:
            prov_res = assert_flow_provenance(
                scenes_dir,
                existing_scene_files,
                stage="finish_and_render_video",
            )
            update_video_stage(
                ep_dir,
                "FLOW_IMAGES_PROVENANCE_OK",
                evidence={"scene_count": len(existing_scene_files), "verified": len(prov_res.get("verified") or [])},
            )

    dossier_topic = ""
    dossier_file = ep_dir / "research_dossier.json"
    if dossier_file.exists():
        try:
            dossier_topic = str(json.loads(dossier_file.read_text(encoding="utf-8")).get("topic") or "").strip()
        except Exception:
            dossier_topic = ""
    cli_header_topic = " ".join(part.strip() for part in (line1_text or "", line2_text or "") if part and part.strip()).strip()
    resolved_topic = (
        topic
        or meta.get("topic")
        or dossier_topic
        or cli_header_topic
        or ep_dir.name.replace("_", " ").strip().title()
    ).strip()
    def_l1, def_l2 = _derive_hinglish_header(resolved_topic)
    l1 = line1_text or meta.get("line1_text") or def_l1
    l2 = line2_text or meta.get("line2_text") or def_l2

    ana = detect_speech_segments(audio_cand)
    plan_obj = load_plan_dict(plan_file) if plan_file.exists() else {}
    raw_phrases = json.loads(phrases_file.read_text(encoding="utf-8")) if phrases_file.exists() else plan_obj.get("aligned_phrases")
    phrases_data = raw_phrases.get("phrases") or [] if isinstance(raw_phrases, dict) else raw_phrases

    cfg = build_project_scaffold(
        l1,
        l2,
        str(audio_cand),
        str(scenes_dir),
        ana["speech_segments"],
        watermark=DEFAULT_WATERMARK,
        target_frame_sec=target_frame_sec,
        phrases=phrases_data,
        total_duration=float(plan_obj.get("duration") or ana["duration"]),
        narrative_mode=plan_obj.get("narrative_mode", "auto"),
        clean_ai_corner_badge=clean_corner_badge,
        quality=quality,
        fps=fps,
        topic=resolved_topic,
        canonical_key=meta.get("canonical_key") or None,
    )
    if not strict_2d:
        cfg["allow_non_2d"] = True
    if plan_obj.get("keyframes"):
        cfg["scenes"] = [
            {
                "file": k["file"],
                "start": k["start"],
                "end": k["end"],
                **({"trigger_word": k["trigger_word"]} if k.get("trigger_word") else {}),
                **({"trigger_time": k["trigger_time"]} if k.get("trigger_time") is not None else {}),
            }
            for k in plan_obj["keyframes"]
        ]
    proj_file.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    val = validate_project(proj_file)
    if not val["valid"]:
        return {
            "status": "FAILED_VALIDATION",
            "video_dir": str(ep_dir),
            "project_json": str(proj_file),
            "sync": sync_res,
            "validation": val,
        }

    from concurrent.futures import ThreadPoolExecutor

    def _run_vis_cont():
        try:
            from .scene_continuity import check_visual_continuity
            return check_visual_continuity(config_path=proj_file, harmonize=False)
        except Exception as exc:
            return {"warning": str(exc)}

    with ThreadPoolExecutor(max_workers=4) as qa_pool:
        f_scroll = qa_pool.submit(check_scroll_stop, proj_file)
        f_ads = qa_pool.submit(check_ad_suitability, config_path=proj_file)
        f_audit = qa_pool.submit(audit_channel_compliance, proj_file)
        f_vis = qa_pool.submit(_run_vis_cont)
        scroll = f_scroll.result()
        ads = f_ads.result()
        audit = f_audit.result()
        vis_cont = f_vis.result()
    save_video_checkpoint(
        ep_dir,
        "validated_and_audited",
        artifacts={"project_json": str(proj_file)},
        meta={"scroll_stop": scroll.get("scroll_stop_score"), "ad_score": ads.get("ad_suitability_score")},
    )
    render_res = build_video(
        proj_file,
        output_path=output_path,
        quality_override=quality,
        fps_override=fps,
        skip_validation=True,
    )
    update_video_stage(
        ep_dir,
        "QA_2D_OK",
        evidence={"validation_passed": bool(val.get("valid"))},
    )
    update_video_stage(
        ep_dir,
        "RENDER_2K_OK",
        evidence={"output_path": render_res.get("output_path"), "render_sec": render_res.get("render_sec")},
    )
    if render_res.get("multiplatform_seo"):
        update_video_stage(
            ep_dir,
            "SEO_9BLOCK_OK",
            evidence={"has_multiplatform_seo": True},
        )
    state = save_video_checkpoint(
        ep_dir,
        "rendered_and_packaged",
        artifacts={
            "project_json": str(proj_file),
            "video": render_res.get("output_path"),
            "movies_mirror": render_res.get("movies_mirror_path"),
        },
        meta={
            "render_sec": render_res.get("render_sec"),
            "verified": (render_res.get("render_verification") or {}).get("verified"),
        },
    )
    quality_warnings = []
    if int(scroll.get("scroll_stop_score") or 0) < 75:
        quality_warnings.append(f"LOW_SCROLL_STOP ({scroll.get('scroll_stop_score')}): improve contrast or first-frame focus.")
    if int(ads.get("ad_suitability_score") or 0) < 75:
        quality_warnings.append(f"AD_SUITABILITY_RISK ({ads.get('icon_prediction')}): review flagged words.")
    if str(audit.get("risk_level", "")).upper() not in ("", "LOW"):
        quality_warnings.append(f"CHANNEL_DIVERSITY_RISK ({audit.get('risk_level')}): rotate theme/hook.")

    sync_summary = dict(sync_res) if isinstance(sync_res, dict) else sync_res
    if isinstance(sync_summary, dict) and sync_summary.get("watermarks_cleaned") is None:
        wm_c = sync_summary.get("watermark_removed_count")
        if wm_c is None:
            wm_c = (sync_summary.get("visual_qa") or {}).get("watermarks_cleaned")
        sync_summary["watermarks_cleaned"] = wm_c

    vis_passed = vis_cont.get("passed")
    if vis_passed is None and isinstance(vis_cont, dict):
        vis_passed = (vis_cont.get("warning") is None) and (len(vis_cont.get("drift_outliers") or []) == 0)

    return {
        "status": "RENDERED_READY",
        "video_dir": str(ep_dir),
        "project_json": str(proj_file),
        "sync": sync_summary,
        "validation": val,
        "scroll_stop": {"score": scroll.get("scroll_stop_score"), "wcag": scroll.get("contrast_checks")},
        "ad_suitability": {"score": ads.get("ad_suitability_score"), "prediction": ads.get("icon_prediction")},
        "channel_audit": {"score": audit.get("monetization_readiness_score"), "risk": audit.get("risk_level")},
        "visual_continuity": {
            "passed": vis_passed,
            "drift_outliers": vis_cont.get("drift_outliers", []),
        },
        "quality_warnings": quality_warnings,
        "multiplatform_seo": render_res.get("multiplatform_seo"),
        "render": render_res,
        "state": state,
    }
