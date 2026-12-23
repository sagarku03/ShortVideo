"""Spec-compliant MCP stdio JSON-RPC 2.0 server for ShortVideo (clean still sequential mode)."""

import json
import os
import subprocess
import sys
from pathlib import Path

from shortvideo.audio_analysis import (
    align_phrases_to_audio,
    detect_speech_segments,
    load_caption_phrases,
    split_script_into_phrases,
    tighten_pauses,
)
from shortvideo.comment_miner import mine_comments
from shortvideo.channel_compliance_audit import audit_channel_compliance
from shortvideo.script_fact_check import audit_script_loop
from shortvideo.google_flow_bridge import (
    DEFAULT_FLOW_IMAGE_MODEL,
    call_bundled_flow_tool,
    generate_scenes_gemini_api,
    load_bundled_flow_mcp_tools,
    load_plan_dict,
    prepare_flow_job,
    sync_flow_media,
)
from shortvideo.hook_retention_scoring import (
    analyze_retention,
    calculate_social_metrics,
    lint_packaging,
    rank_outliers,
    score_hooks,
    score_script,
)
from shortvideo.published_history import check_topic_duplicate, list_published_videos, mark_video_published
from shortvideo.ad_suitability_check import check_ad_suitability
from shortvideo.video_pipeline import finish_video, inspect_video_state, prep_video, save_video_checkpoint
from shortvideo.video_renderer import build_video, ffmpeg_preflight_info, validate_project
from shortvideo.web_research import deep_research_topic
from shortvideo.scroll_stop_audit import check_scroll_stop
from shortvideo.social_seo import (
    build_multiplatform_seo_pack,
    lint_facebook_post,
    lint_human_copy,
    lint_instagram_caption,
)
from shortvideo.storyboard_planner import DEFAULT_WATERMARK, build_continuity_plan, build_project_scaffold, get_playbook
from shortvideo.topic_discovery import discover_topics
from shortvideo.scene_continuity import check_visual_continuity
from shortvideo.updater import check_for_updates, get_repo_root, update_repository
from shortvideo.voiceover_tts import generate_cartesia_voiceover
from shortvideo.word_timing_sync import sync_phrases_with_groq
from shortvideo.zernio_safety_guard import compute_daily_slots_plan, get_guard_config, get_ledger_stats_today, update_guard_config
from shortvideo.zernio_security import (
    clear_secure_credentials,
    get_credential_security_status,
    save_secure_credentials,
    verify_zernio_webhook_signature,
)
from shortvideo.policy_kb import read_policy_kb, upsert_policy_entry, verify_policy_sources
from shortvideo.repo_memory import (
    append_or_update_lesson,
    get_video_memory_timeline,
    load_repo_memory,
    record_analytics_snapshot,
    record_seo_change,
    record_video_journal,
    reflect_and_persist_memory,
    search_memory_history,
    sync_memory_with_git,
    upsert_memory_note,
)
from shortvideo.zernio_service import (
    complete_connection,
    create_connection,
    create_connection_invite,
    create_profile,
    create_queue,
    create_youtube_playlist,
    delete_account,
    delete_or_unpublish_post,
    delete_profile,
    delete_queue,
    discover_and_bind_accounts,
    edit_published_post,
    edit_youtube_video,
    get_account,
    get_account_capabilities,
    get_account_health,
    get_account_relationship,
    get_connection,
    get_job_status,
    get_messaging_profile,
    get_next_queue_slot,
    get_post,
    get_post_logs,
    get_post_poll,
    get_profile,
    get_publishing_limits,
    get_sound_details,
    get_youtube_captions,
    get_zernio_analytics,
    handle_zernio_automations_and_webhooks,
    handle_zernio_inbox,
    hide_post,
    list_account_destinations,
    list_account_external_posts,
    list_accounts,
    list_collaboration_invites,
    list_connection_invites,
    list_connection_options,
    list_instagram_stories,
    list_post_collaborators,
    list_posts,
    list_profiles,
    list_queue_slots,
    list_queues,
    lookup_profile,
    move_account_profile,
    pin_post,
    prepare_media,
    publish_video_via_zernio,
    publish_or_schedule_post,
    respond_collaboration_invite,
    retry_post,
    review_post,
    search_instagram_audio,
    search_instagram_hashtag,
    set_default_destination,
    setup_daily_queue,
    stop_post_recycling,
    sync_account_external_posts,
    update_account,
    update_messaging_profile,
    update_post,
    update_post_comment_settings,
    update_post_recycling,
    update_profile,
    update_queue,
    validate_media_url,
    verify_auth_and_usage,
)
from . import __version__

PROTOCOL_VERSION = "2024-11-05"

CORE_TOOLS = [
    {
        "name": "shortvideo_read_production_rules",
        "description": (
            "Return the ShortVideo 'What If Scenarios' 2D comic playbook: strict What-If niche lock, 5 narrative visual modes, "
            "<=35% hero-prop discipline rules, 360-degree anti-tripod camera ladder, 1080x1920 layout, and master style_lock."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "shortvideo_analyze_voiceover_timing",
        "description": (
            "Analyze a voiceover audio file (.wav, .mp3, .m4a) using ffprobe and ffmpeg silencedetect "
            "to return exact duration and non-silent speech segments."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_path": {"type": "string", "description": "Absolute path to voiceover audio file."},
                "noise_db": {"type": "string", "description": "Silence threshold (default -35dB)."},
                "min_silence": {"type": "number", "description": "Minimum pause length in seconds (default 0.15)."},
            },
            "required": ["audio_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_trim_voiceover_silences",
        "description": (
            "Compress dead silence pauses above max_pause (default 0.20s) in a voiceover file "
            "and return the new exact duration and speech_segments."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_path": {"type": "string", "description": "Input voiceover file."},
                "output_wav": {"type": "string", "description": "Output tightened .wav file path."},
                "max_pause": {"type": "number", "description": "Max silence pause in seconds (default 0.20)."},
            },
            "required": ["audio_path", "output_wav"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_plan_scene_storyboard",
        "description": (
            "Generate a Film-Director 'What If Scenarios' Beat Sheet + 360-degree rotating-angle storyboard from voiceover: "
            "assigns Literal Action, Reaction, Cutaway, Metaphor, and Contrast intents, enforces <=35% hero-prop cap, "
            "Scenario Escalation (zero psychology/moralizing), and prevents repeated camera positions per 1.2s-2.5s medium-paced frame."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_path": {"type": "string", "description": "Path to voiceover audio file."},
                "worlds": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Up to 3 locked visual world descriptions for the video.",
                },
                "target_frame_sec": {"type": "number", "description": "Target seconds per frame (1.2-2.5 medium comprehension pacing, default 1.65; ~1.3s in first 3s hook)."},
                "script_text": {"type": "string", "description": "Optional raw voiceover script text to split and align strictly to spoken pauses."},
                "phrases": {
                    "type": "array",
                    "description": "Optional list of ordered spoken strings or pre-timed {start, end, text} objects to lock cuts cleanly to spoken sentences.",
                },
                "captions_path": {"type": "string", "description": "Optional .srt, .vtt, or Whisper/Cartesia .json transcript for exact phrase timestamps."},
                "narrative_mode": {
                    "type": "string",
                    "description": "Narrative pacing structure ('auto' to rotate automatically, or domino_cascade/countdown_clock/myth_vs_reality/parallel_worlds/case_investigation).",
                },
                "anchors": {
                    "type": "array",
                    "description": "Optional 3-bucket anchor specs ({handle, description, kind: character|prop|subject|scene|style}) for per-beat reference routing.",
                },
                "triggers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional explicit trigger words/entities (e.g. ['Delhi', 'Hyderabad', 'Chennai']) to force millisecond-locked visual cuts on exact word onset.",
                },
                "seed_text": {"type": "string", "description": "Optional topic seed text for non-repeating narrative/theme selection."},
                "output_plan_path": {"type": "string", "description": "Optional path to save continuity_plan.json."},
            },
            "required": ["audio_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_create_project_config",
        "description": (
            "Generate a generic project.json subdividing voiceover segments into 1.2s-2.5s sequential comic frames "
            "(zero zoom/pan/overlay effects) and optionally save it to disk."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_path": {"type": "string", "description": "Path to voiceover audio file."},
                "scenes_dir": {"type": "string", "description": "Directory containing sequential 3:4 (or cropped 1:1) scene images."},
                "line1_text": {"type": "string", "description": "Header line 1 text in crisp Hinglish Title Case (primary color White)."},
                "line2_text": {"type": "string", "description": "Header line 2 text in crisp Hinglish Title Case (highlighted with topic subject color, default Yellow)."},
                "watermark": {"type": "string", "description": "Optional @handle watermark inside bottom artwork edge (default @SochWhatIf)."},
                "target_frame_sec": {"type": "number", "description": "Target seconds per frame (1.2-2.5 medium comprehension pacing, default 1.65)."},
                "plan_path": {"type": "string", "description": "Optional continuity_plan.json path to lock exact synced scene cuts and aligned_phrases."},
                "script_text": {"type": "string", "description": "Optional voiceover script text to align directly to audio captions and scene cuts."},
                "phrases": {"type": "array", "description": "Optional ordered spoken strings or {start, end, text} phrase dicts."},
                "captions_path": {"type": "string", "description": "Optional .srt, .vtt, or transcript .json path for exact spoken timestamps."},
                "voice_fx": {"description": "Voice EQ preset ('auto', 'clarity', 'broadcast', 'warm_story', 'compress', 'bass', 'radio', 'none'). Default 'auto'."},
                "layout_theme": {"type": "string", "description": "Visual theme ('auto' to avoid 10-video template clones, or cinema_dark/slate_editorial/paper_comic/noir_gold/full_bleed_panel)."},
                "caption_style": {"type": "string", "description": "Borderless caption palette ('auto', 'yellow_white', 'cyan_white', 'mint_white', 'amber_white'). Zero rounded box."},
                "bgm_mood": {"type": "string", "description": "Background music mood ('auto', 'suspense_piano', 'urgent_pulse', 'cosmic_ambient', 'clockwork_mystery', 'dramatic_orchestral')."},
                "narrative_mode": {"type": "string", "description": "Narrative pacing mode ('auto' or specific mode)."},
                "header_kicker": {"type": "string", "description": "Deprecated no-op (top kicker pills removed for clean header layout)."},
                "auto_sfx": {"type": "boolean", "description": "Auto-place subtle procedural micro-SFX on '?'/'!'/act switches (default true)."},
                "duck_bgm": {"type": "boolean", "description": "Duck BGM automatically during speech via sidechain compression (default true)."},
                "encoder": {"type": "string", "description": "H.264 encoder ('auto' GPU probe with libx264 fallback, or 'libx264')."},
                "clean_ai_corner_badge": {"type": "boolean", "description": "Remove bottom-right AI sparkle watermark during render (default true)."},
                "motion_mode": {"type": "string", "enum": ["still", "subtle_drift"], "description": "Use 'subtle_drift' (default) for smooth panel-only micro-motion with rock-steady header/captions, or 'still' for zero-motion concat."},
                "quality": {"type": "string", "enum": ["720p", "1080p", "1080p_hq", "2k", "4k"], "description": "Video resolution preset (default '2k' = 1440x2560 QHD)."},
                "fps": {"type": "integer", "description": "Video frame rate (default 60)."},
                "bgm_path": {"type": "string", "description": "Optional custom background music WAV/MP3 path."},
                "topic": {"type": "string", "description": "Optional full topic prompt for packaging SEO & ledger tracking."},
                "canonical_key": {"type": "string", "description": "Optional persistent canonical duplicate key."},
                "output_config_path": {"type": "string", "description": "Optional path to save project.json."},
            },
            "required": ["audio_path", "scenes_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_validate_project_config",
        "description": "Validate project.json before rendering: checks schema, audio path, pacing stats, and strictly enforces unique non-repeated scene images per cut.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "Path to project.json."},
            },
            "required": ["config_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_render_mp4_video",
        "description": (
            "Render a mobile-player-safe 2K (1440x2560) 60fps H.264 High@L5.1 MP4 Short/Reel from project.json, "
            "auto-save topic+script to GitHub memory ([skip ci]), and save in Download/ShortVideos/ with .srt, _cover.png & "
            "9-block multiplatform_seo.copy_paste_markdown (output verbatim so YT Title/Description/Tags/Pinned Comment, IG Caption-only, and FB Title/Description/Tags/Pinned Comment stay in separate 1-click ```text blocks)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "Path to project.json."},
                "output_path": {"type": "string", "description": "Optional output MP4 path or filename (omitting or passing relative name saves in Download/ShortVideos/)."},
                "quality": {"type": "string", "enum": ["720p", "1080p", "1080p_hq", "2k", "4k"], "description": "Optional resolution override (default '2k' 1440x2560)."},
                "fps": {"type": "integer", "description": "Optional FPS override (default 60)."},
                "max_duration": {"type": "number", "description": "Optional max seconds cap for preview renders."},
            },
            "required": ["config_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_build_flow_image_prompts",
        "description": (
            "AntiGem Google Flow bridge: turn continuity_plan.json (or audio + worlds) into ready-to-dispatch "
            "anchor_job and multi-part scene_job payloads (Nano Banana 2.1 default, auto quota fallback -> Nano Banana 2 Lite) "
            "via ShortVideo's unified Flow tools (auto-routes across bundled shortvideo-google-flow or AntiGem built-in google-flow)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_path": {"type": "string", "description": "Path to continuity_plan.json (optional if audio_path given)."},
                "audio_path": {"type": "string", "description": "Voiceover audio path (used if plan_path is omitted)."},
                "worlds": {"type": "array", "items": {"type": "string"}, "description": "Up to 3 locked World Bibles."},
                "anchors": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "handle": {"type": "string"},
                            "description": {"type": "string"},
                            "kind": {"type": "string", "enum": ["character", "prop", "subject", "scene", "style"]},
                        },
                        "required": ["handle", "description"],
                    },
                    "description": "Character/prop anchor definitions to generate first.",
                },
                "project_id": {"type": "string", "description": "Optional Google Flow project ID."},
                "image_model": {"type": "string", "description": "Google Flow image model (default Nano Banana 2.1; auto quota fallback -> Nano Banana 2 Lite)."},
                "strict_2d": {"type": "boolean", "description": "Enforce strict 2D flat comic prompts and reject photorealistic/3D keywords (default true)."},
                "safe_batch_size": {"type": "integer", "description": "Max prompts per safe Google Flow Agent batch chunk inside scene_job_parts (4-12, default 10)."},
                "output_job_path": {"type": "string", "description": "Optional path to save flow_jobs.json."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_import_flow_scene_images",
        "description": (
            "AntiGem Google Flow bridge: validate, reorder, copy ~/flow-media downloads into sequential "
            "scenes/scene_NNN.png files, and safely clear ~/flow-media so subsequent batches never collide."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes_dir": {"type": "string", "description": "Target directory for scene_001.png ... scene_NNN.png."},
                "flow_dir": {"type": "string", "description": "Source Flow download directory (default ~/flow-media)."},
                "start_index": {"type": "integer", "description": "Starting scene number (default 1)."},
                "order_indices": {"type": "array", "items": {"type": "integer"}, "description": "Optional 0-based permutation order."},
                "archive_dir": {"type": "string", "description": "Optional backup directory to move processed Flow downloads."},
                "clear_flow_dir": {"type": "boolean", "description": "Remove processed files from flow_dir after syncing (default true)."},
                "expected_count": {"type": "integer", "description": "Optional strict count guard aborting sync if any download was skipped/missing."},
                "plan_path": {"type": "string", "description": "Optional continuity_plan.json path to verify filename indices and slugs match expected beats."},
                "expected_names": {"type": "array", "items": {"type": "string"}, "description": "Optional ordered expected filenames/slugs to verify downloaded order."},
                "strict_conflicts": {"type": "boolean", "description": "Abort sync with an error if any duplicate suffix or manifest naming conflict is detected (default false)."},
                "clean_corner_badge": {"type": "boolean", "description": "Detect & cleanly remove bottom-right AI corner sparkle badge via NCC + reverse alpha (default false)."},
                "strict_2d": {"type": "boolean", "description": "Detect and reject photorealistic/3D non-2D images during visual QA (default true)."},
            },
            "required": ["scenes_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_score_opening_hooks",
        "description": (
            "Score and rank opening video hooks (English, Hinglish, Hindi) against 21 What-If formulas, 5 retention properties "
            "(Specificity, Address, Stakes, Curiosity, Brevity), optional seamless loop_bridge, and 3-component Visual+Spoken+Header non-duplication."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "hooks": {"type": "array", "items": {"type": "string"}, "description": "List of 1-10 opening hook lines to score and rank."},
                "mode": {"type": "string", "enum": ["shorts", "long"], "description": "Hook length band: 'shorts' (6-22 words) or 'long' (9-24 words)."},
                "include_formulas": {"type": "boolean", "description": "Include all 21 hook formula definitions in response."},
                "closing_line": {"type": "string", "description": "Optional final voiceover line to test grammatical seamless-loop handoff back into the top hook."},
                "header_text": {"type": "string", "description": "Optional Top Header text to verify non-duplication against spoken hook."},
                "visual_prompt": {"type": "string", "description": "Optional Scene 1 visual prompt to verify 3-component hook complementarity."},
            },
            "required": ["hooks"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_check_title_and_hook_fit",
        "description": (
            "Lint a video Title paired with Top Header, optional Instagram 125-char '...more' caption & 5-hashtag check, "
            "Facebook 40-80 char punch check, YouTube humanizer check, and 3-component Hook non-duplication."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Video upload title."},
                "header_text": {"type": "string", "description": "Optional Top Header 2-line text or thumbnail text to check against title."},
                "caption_ig": {"type": "string", "description": "Optional Instagram Reels caption to lint against 125-char fold, 5-hashtag cap & search keywords."},
                "caption_fb": {"type": "string", "description": "Optional Facebook Reels caption to lint against 40-80 char target & 1-2 hashtag cap."},
                "description_yt": {"type": "string", "description": "Optional YouTube description to run AI-slop humanizer & spam-tag check on."},
                "target_keywords": {"type": "array", "items": {"type": "string"}, "description": "Optional target search phrases expected in IG caption body."},
                "spoken_hook": {"type": "string", "description": "Optional 0-3s spoken hook line for 3-component header complementarity check."},
                "visual_prompt": {"type": "string", "description": "Optional Scene 1 visual action prompt."},
            },
            "required": ["title"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_analyze_retention_csv",
        "description": (
            "Analyze a YouTube Studio audience-retention CSV export (plus optional .srt/.vtt/.json transcript) "
            "to isolate Hook Leak, steep drop Cliffs, and middle Slide bleed."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_path": {"type": "string", "description": "Path to exported retention CSV file."},
                "transcript_path": {"type": "string", "description": "Optional .srt, .vtt, or Whisper .json transcript to map spoken words at each cliff."},
                "duration": {"type": "number", "description": "Optional total video duration in seconds when CSV x-axis is percentage."},
                "short_form": {"type": "boolean", "description": "True for Shorts/Reels 5s hook window (default), false for 30s long-form window."},
            },
            "required": ["csv_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_rank_outlier_videos",
        "description": (
            "Rank collected niche videos by views/channel-median multiple (requiring >=4 videos per channel) "
            "and classify winning title formulas against the 21 hook formulas."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "videos": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {channel, title, views, url, duration} records (optional if json_path provided).",
                },
                "json_path": {"type": "string", "description": "Path to collected videos JSON file (optional if videos array provided)."},
                "min_multiple": {"type": "number", "description": "Minimum views/median outlier multiple (default 1.5)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_audit_channel_compliance",
        "description": (
            "Run pre-upload YouTube YPP anti-template and Reused Content compliance check across up to 10 recent sibling "
            "projects: inspects layout/BGM/caption/narrative diversity, Swap-the-Title similarity, script overlap, and AI persona risks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "Path to target project.json to audit."},
                "projects_dir": {"type": "string", "description": "Optional parent folder containing sibling *_project directories."},
                "reference_transcripts": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional reference/competitor transcripts to check for >22% 3-gram paraphrasing overlap.",
                },
            },
            "required": ["config_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_generate_voiceover_audio",
        "description": (
            "Generate expressive phrase-by-phrase Cartesia AI narration WAV with natural punctuation pauses and "
            "sample-accurate timestamps JSON (reads CARTESIA_API_KEY env var unless api_key is passed; requires Pro+ for commercial use)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script_text": {"type": "string", "description": "Full voiceover script text."},
                "output_wav": {"type": "string", "description": "Output WAV file path."},
                "output_phrases_path": {"type": "string", "description": "Optional path to write exact timed phrases JSON."},
                "output_vtt_path": {"type": "string", "description": "Optional path to write 1-word-per-cue 3-digit millisecond WebVTT (defaults to word_timings.vtt next to output)."},
                "voice_id": {"type": "string", "description": "Cartesia voice UUID (defaults to Hindi Rohan)."},
                "language": {"type": "string", "description": "BCP-47 language code (default 'hi')."},
                "style": {"type": "string", "enum": ["storyteller", "urgent", "mysterious", "dramatic", "documentary"]},
                "model_id": {"type": "string", "description": "Cartesia model ID (default 'sonic-3.6' optimized for clear Hindi/Hinglish Rohan narration)."},
                "continuous": {"type": "boolean", "description": "Synthesize entire annotated script in one continuous context request for natural prosody (default true)."},
                "sync_groq_words": {"type": "boolean", "description": "Align exact 3-digit ms word start/end timings via Groq Whisper STT (uses GROQ_API_KEY, default true)."},
                "api_key": {"type": "string", "description": "Optional Cartesia API key (prefer CARTESIA_API_KEY env var)."},
            },
            "required": ["script_text", "output_wav"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_score_narration_script",
        "description": (
            "Audit an entire What-If narration script before recording for tight high-retention Shorts (28-55s sweet spot / flex 25-66s, 75-190w), "
            "7-year-old simple everyday Hindi clarity, <=14w spoken syntax, dual re-hooks, and satisfied Peak-End conceptual loop."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script_text": {"type": "string", "description": "Full spoken voiceover script text."},
                "wpm": {"type": "number", "description": "Assumed speaking speed in words per minute (default 170)."},
                "closing_line": {"type": "string", "description": "Optional explicit closing line override."},
                "mode": {"type": "string", "enum": ["shorts", "long"], "description": "Retention profile (default 'shorts')."},
            },
            "required": ["script_text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_find_whatif_topics",
        "description": (
            "MANDATORY What-If topic engine (NEVER brainstorm topics from AI memory alone). "
            "Fetches 120+ live India & Global signals in parallel, hard-blocks ALL previously built/rendered/published "
            "videos in GitHub memory (registry/published_videos.json), rotates out recently suggested topics across chats "
            "so fresh chats NEVER repeat the same ideas, and supports: "
            "(A) explicit user 'topic' scoring, (B) mode='auto' #1 hybrid pick, or "
            "(C) mode='categorized' returning 10 fresh unseen topics PER category across ALL 10 categories "
            "(india_trending, global_trending, evergreen_classics, science_space, earth_nature, economy, "
            "technology, human_body, history, society_paradox)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["auto", "categorized", "trending", "evergreen", "outliers", "comments"], "description": "Discovery mode: use 'categorized' whenever user asks for topic suggestions (returns 10 per category); 'auto' for #1 winner."},
                "topic": {"type": "string", "description": "Optional explicit user topic to evaluate & package directly instead of auto-discovering."},
                "geo": {"type": "string", "description": "Primary country code for live Google Trends (default 'IN'; also checks global US/GB)."},
                "count": {"type": "integer", "description": "Number of summary ranked topics to return (default 5 for auto, 10-100; ignored cap in categorized mode where per_category applies)."},
                "per_category": {"type": "integer", "description": "Topics returned PER category when mode='categorized' (default 10, max 15)."},
                "categories": {"type": "array", "items": {"type": "string"}, "description": "Optional category subset IDs (default: all 10 categories)."},
                "exclude_recently_suggested": {"type": "boolean", "description": "Rotate out recently suggested topics from previous chats so ideas never repeat (default true)."},
                "record_suggestions": {"type": "boolean", "description": "Save returned suggestions to local cooldown history (default true for live runs)."},
                "variety_seed": {"type": "string", "description": "Optional rotation seed (auto-generated fresh entropy per call when omitted)."},
                "projects_dir": {"type": "string", "description": "Optional folder of prior *_project directories to avoid repeating past topics."},
                "outliers_path": {"type": "string", "description": "Optional path to collected competitor videos JSON."},
                "comments_path": {"type": "string", "description": "Optional path to exported viewer comments (.json/.csv/.txt) to convert Part-2/question demand into AUDIENCE_DEMAND candidates."},
                "include_live_trends": {"type": "boolean", "description": "Fetch live Google Trends IN/US/GB, News RSS, Wikimedia EN/HI, HN, Reddit & YT Autocomplete (default true)."},
                "run_deep_research": {"type": "boolean", "description": "Execute 50+ source real-time deep web research for explicit/top-1 selected topic (default true)."},
                "min_sources": {"type": "integer", "description": "Minimum live web sources to verify (default 50)."},
                "agent_sources": {"type": "array", "items": {"type": "object"}, "description": "Optional verified sources gathered by the agent's native web search tool ({title, url, snippet, published_date, full_text})."},
                "seed_trends": {"type": "array", "items": {"type": "object"}, "description": "Optional extra live India/Global trend seeds found via native search_web."},
                "seed_keywords": {"type": "array", "items": {"type": "string"}, "description": "Optional extra search queries for live YouTube Autocomplete."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_research_topic_web",
        "description": (
            "MANDATORY pre-script 50+ source real-time deep web research tool anchored to TODAY's date. "
            "Searches Google News RSS (7d/30d), DuckDuckGo, Wikipedia full articles + primary citations, "
            "Wikidata, OpenAlex, Crossref, arXiv, PubMed & HN; reads full web page text & publish dates, "
            "merges agent native search_web results, and returns cross-checked consensus facts + stale warnings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Topic or question to research across 50+ live web sources."},
                "focus_claims": {"type": "array", "items": {"type": "string"}, "description": "Optional specific claims or stats to cross-check."},
                "min_sources": {"type": "integer", "description": "Minimum unique sources to inspect (default 50)."},
                "max_web_pages": {"type": "integer", "description": "Maximum full HTML web pages to crawl & read in parallel (default 28)."},
                "agent_sources": {"type": "array", "items": {"type": "object"}, "description": "Optional evidence collected via the agent's native web search tool."},
                "out_path": {"type": "string", "description": "Optional path to save full research_dossier.json."},
                "geo": {"type": "string", "description": "Country context (default 'IN')."},
            },
            "required": ["topic"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_fact_check_narration_script",
        "description": (
            "Run strict 50+ source multi-domain consensus, freshness & retention verification loop. "
            "Blocks unverified/contradicted stats, wrong years, stale data, and <50 source coverage. "
            "Repeat Check->Fix->Re-Check iterations until loop_status == 'APPROVED_FINAL'."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script_text": {"type": "string", "description": "Full What-If script text to audit."},
                "topic": {"type": "string", "description": "Optional topic premise for entity/timeline alignment."},
                "iteration": {"type": "integer", "description": "Current verification loop pass (1, 2, 3...)."},
                "max_iterations": {"type": "integer", "description": "Max self-correction passes (default 4)."},
                "wpm": {"type": "number", "description": "Assumed speaking speed WPM (default 170)."},
                "closing_line": {"type": "string", "description": "Optional closing line override."},
                "include_web_research": {"type": "boolean", "description": "Run live 50+ source multi-domain web verification (default true)."},
                "min_sources": {"type": "integer", "description": "Minimum verified web sources required (default 50)."},
                "research_dossier_path": {"type": "string", "description": "Optional saved research_dossier.json path."},
                "agent_sources": {"type": "array", "items": {"type": "object"}, "description": "Optional evidence collected via agent's native web search tool."},
            },
            "required": ["script_text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_manage_video_progress",
        "description": (
            "Inspect or save checkpoint/resume progress inside an video project folder so interrupted workflows "
            "resume cleanly from the next unfinished stage."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_dir": {"type": "string", "description": "Absolute path to the video folder."},
                "mark_stage": {"type": "string", "description": "Optional completed stage name to record in checkpoint."},
                "artifacts": {"type": "object", "description": "Optional artifact paths dict to persist."},
            },
            "required": ["video_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_generate_scenes_gemini_backup",
        "description": (
            "Headless backup scene generator using the official Gemini Interactions API (GEMINI_API_KEY) "
            "when browser Google Flow is unavailable, automatically running pre-render Visual QA checks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_path": {"type": "string", "description": "Path to continuity_plan.json."},
                "scenes_dir": {"type": "string", "description": "Target directory to save scene_001.png ... scene_NNN.png."},
                "model": {"type": "string", "description": "Gemini image model (default 'gemini-nano-banana-2.1')."},
                "api_key": {"type": "string", "description": "Optional GEMINI_API_KEY (prefer environment variable)."},
            },
            "required": ["plan_path", "scenes_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_check_youtube_ad_safety",
        "description": (
            "Scan script, title, and header against YouTube Advertiser-Friendly Yellow-Icon risk categories, "
            "detect EDSA educational framing, recommend safe alternatives, and output Studio self-certification guidance."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script_text": {"type": "string", "description": "Spoken script text to scan."},
                "title": {"type": "string", "description": "Video title to check."},
                "header_text": {"type": "string", "description": "Top 2-line header text to check."},
                "config_path": {"type": "string", "description": "Optional project.json path to extract title_lines + phrases automatically."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_check_scene_color_consistency",
        "description": (
            "Audit sequential scenes using 64-bit dHash near-duplicate detection, 32-bin RGB palette histogram drift, "
            "exposure jumps, and optional FFmpeg eq palette harmonization."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes_dir": {"type": "string", "description": "Directory of scene_001.png ... scene_NNN.png images."},
                "config_path": {"type": "string", "description": "Optional project.json path to use ordered active scenes."},
                "harmonize": {"type": "boolean", "description": "Run FFmpeg eq brightness/contrast/saturation normalization on outlier scenes (default false)."},
                "out_dir": {"type": "string", "description": "Optional output directory for harmonized scenes."},
                "in_place": {"type": "boolean", "description": "Overwrite outlier scenes in place when harmonize=true (default false)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_check_first_frame_contrast",
        "description": (
            "Simulate 0.5s mobile scroll-stop thumb strength: center-45% visual saliency, 216px thumbnail edge clarity, "
            "WCAG header text contrast, and YouTube Dark vs Instagram Light feed legibility."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "Optional project.json path (analyzes scenes[0] + title_lines + layout_theme)."},
                "image_path": {"type": "string", "description": "Optional direct path to Scene 1 or Cover PNG/JPG."},
                "title_lines": {"type": "array", "items": {"type": "string"}, "description": "Optional 2-line top header strings."},
                "layout_theme": {"type": "string", "description": "Theme preset (default 'cinema_dark')."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_mine_viewer_comments",
        "description": (
            "Mine audience comments (inline list, .json/.csv/.txt export, or YouTube Data API video_id) for viewer questions, "
            "Part-2 sequel demand, and myth objections into ranked What-If follow-up topic candidates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "comments": {"type": "array", "description": "Optional inline list of comment strings or {text, likes, replies} objects."},
                "comments_path": {"type": "string", "description": "Optional path to .json, .csv, or .txt comments export."},
                "video_id": {"type": "string", "description": "Optional YouTube video ID or URL (uses YOUTUBE_API_KEY or zero-key yt-dlp fallback)."},
                "api_key": {"type": "string", "description": "Optional YouTube Data API key."},
                "max_results": {"type": "integer", "description": "Max YouTube comments to fetch when video_id is passed (default 50)."},
                "top_n": {"type": "integer", "description": "Max follow-up topic clusters to return (default 10)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_mark_video_published",
        "description": (
            "Record a rendered/finished video as PUBLISHED across Instagram, YouTube, and Facebook (all 3 platforms by default), "
            "write bilingual Hinglish/English duplicate-prevention fingerprints into registry/published_videos.json + /sdcard mirror, "
            "and automatically git commit+push memory with [skip ci] so repository VERSION never bumps."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Topic text (optional: omit to auto-mark the latest rendered video in ledger)."},
                "title": {"type": "string", "description": "Optional video hook title override."},
                "canonical_key": {"type": "string", "description": "Optional explicit canonical_key."},
                "config_path": {"type": "string", "description": "Optional path to project.json."},
                "platforms": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["instagram", "youtube", "facebook"]},
                    "description": "Published platforms (default: ['instagram', 'youtube', 'facebook']).",
                },
                "platform_urls": {
                    "type": "object",
                    "description": "Optional dict of URLs per platform, e.g. {'instagram': '...', 'youtube': '...', 'facebook': '...'}.",
                },
                "aliases": {"type": "array", "items": {"type": "string"}, "description": "Optional Hinglish/English alternate phrasings to block future duplicates."},
                "notes": {"type": "string", "description": "Optional notes."},
                "sync_git": {"type": "boolean", "description": "Auto commit & push registry/published_videos.json with [skip ci] (default true)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_list_published_videos",
        "description": (
            "Return all tracked built/rendered & published videos from the persistent GitHub + /sdcard + ~/.config memory "
            "(registry/published_videos.json), including topic, title, full saved script_text, specs, and IG/YT/FB platform counts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["all", "published", "rendered", "archived"], "description": "Filter status (default 'all')."},
                "include_scripts": {"type": "boolean", "description": "Include full saved script_text for every video (default true)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_check_topic_already_published",
        "description": (
            "Check whether a candidate Hindi/Hinglish/English topic matches or overlaps any previously published or rendered "
            "channel video before starting script or image generation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Candidate topic text in English, Hindi, or Hinglish."},
                "title": {"type": "string", "description": "Optional candidate title."},
                "include_rendered": {"type": "boolean", "description": "Also block rendered-but-not-yet-uploaded videos (default true)."},
            },
            "required": ["topic"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_prepare_video_pipeline",
        "description": (
            "Fast 1-call pre-Flow pipeline: runs duplicate gate, live fact-check, Cartesia Sonic-3.6 Hindi Rohan voiceover "
            "(or existing audio_path), 360-degree continuity plan, and strict-2D Google Flow Nano Banana 2.1 pre-chunked batch payloads."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_dir": {"type": "string", "description": "Video working folder path."},
                "topic": {"type": "string", "description": "Topic title/question."},
                "script_text": {"type": "string", "description": "Full spoken Hindi/Hinglish narration script."},
                "line1_text": {"type": "string", "description": "Optional Top Header Line 1."},
                "line2_text": {"type": "string", "description": "Optional Top Header Line 2."},
                "worlds": {"type": "array", "items": {"type": "string"}, "description": "Up to 3 locked World Bibles."},
                "anchors": {"type": "array", "items": {"type": "object"}, "description": "Subject/Style @anchors."},
                "triggers": {"type": "array", "items": {"type": "string"}, "description": "Explicit visual trigger words."},
                "target_frame_sec": {"type": "number", "description": "Target cut interval (default 1.65s)."},
                "narrative_mode": {"type": "string", "description": "Narrative mode ('auto' default)."},
                "project_id": {"type": "string", "description": "Google Flow project ID."},
                "safe_batch_size": {"type": "integer", "description": "Prompts per Flow batch part (4-12, default 10)."},
                "audio_path": {"type": "string", "description": "Optional pre-generated WAV path to skip TTS."},
                "phrases_path": {"type": "string", "description": "Optional phrases JSON paired with audio_path."},
                "include_web_research": {"type": "boolean", "description": "Enforce 50+ source live web research & claim consensus gate (default true)."},
                "min_sources": {"type": "integer", "description": "Minimum verified sources required (default 50)."},
                "research_dossier_path": {"type": "string", "description": "Optional saved research_dossier.json path."},
                "agent_sources": {"type": "array", "items": {"type": "object"}, "description": "Optional sources collected via agent's native web search tool."},
                "allow_unapproved": {"type": "boolean", "description": "Proceed even if fact-check flags warnings (default false)."},
                "force_duplicate": {"type": "boolean", "description": "Bypass duplicate topic lock (default false)."},
                "api_key": {"type": "string", "description": "Optional Cartesia API key override."},
            },
            "required": ["video_dir", "topic", "script_text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_finish_and_render_video",
        "description": (
            "Fast 1-call post-Flow pipeline: syncs ~/flow-media in parallel, cleans dual corner watermarks, enforces "
            "NON_2D_STYLE strict-2D QA, scaffolds project.json, validates, audits, auto-saves topic+script to GitHub ([skip ci]), "
            "renders 2K 60fps MP4, and returns 9-block multiplatform_seo.copy_paste_markdown (present VERBATIM so YT Title/Description/Tags/Pinned Comment, IG Caption-only, and FB Title/Description/Tags/Pinned Comment each keep their own 1-click ```text code block; NEVER combine fields)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_dir": {"type": "string", "description": "Video working folder path."},
                "line1_text": {"type": "string", "description": "Optional Top Header Line 1 override."},
                "line2_text": {"type": "string", "description": "Optional Top Header Line 2 override."},
                "topic": {"type": "string", "description": "Optional topic override."},
                "flow_dir": {"type": "string", "description": "Source Flow downloads folder (default ~/flow-media)."},
                "sync_from_flow": {"type": "boolean", "description": "Sync & clean from flow_dir when files exist (default true)."},
                "clear_flow_dir": {"type": "boolean", "description": "Clear synced files from flow_dir (default true)."},
                "clean_corner_badge": {"type": "boolean", "description": "Auto-remove Flow + Nano Banana corner sparkles (default true)."},
                "strict_2d": {"type": "boolean", "description": "Reject photorealistic/3D non-2D scenes (default true)."},
                "expected_count": {"type": "integer", "description": "Optional strict Flow download count guard."},
                "quality": {"type": "string", "enum": ["720p", "1080p", "1080p_hq", "2k", "4k"], "description": "Output preset (default '2k')."},
                "fps": {"type": "integer", "description": "Frame rate (default 60)."},
                "target_frame_sec": {"type": "number", "description": "Fallback frame duration if no plan exists."},
                "output_path": {"type": "string", "description": "Optional explicit MP4 path."},
            },
            "required": ["video_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_generate_social_seo_pack",
        "description": (
            "Generate & lint unified YouTube Shorts, Instagram Reels, and Facebook Reels SEO pack + 9-block copy_paste_markdown "
            "(YT: Title, Description, Tags, Pinned Comment | IG: Caption only | FB: Title, Description, Tags, Pinned Comment — "
            "each in its own 1-click ```text code block; always present copy_paste_markdown verbatim instead of merging fields)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "Optional path to video project.json."},
                "topic": {"type": "string", "description": "Topic text (required if config_path not provided)."},
                "title": {"type": "string", "description": "Optional base title."},
                "script_text": {"type": "string", "description": "Optional full narration script."},
                "caption_ig": {"type": "string", "description": "Optional custom Instagram Reels caption to lint."},
                "caption_fb": {"type": "string", "description": "Optional custom Facebook Reels caption to lint."},
                "target_keywords": {"type": "array", "items": {"type": "string"}, "description": "Optional search keywords for Instagram body audit."},
                "out_json": {"type": "string", "description": "Optional output path to save _publish_pack.json."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_calculate_post_engagement",
        "description": (
            "Calculate cross-platform Engagement Rate ((likes+comments+shares+saves)/reach), Save Rate, Share Rate & CTR "
            "across Instagram, YouTube Shorts & Facebook posts and persist winning platform/pillar stats into channel_memory.json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "posts": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {platform, pillar/category, title, views/reach, impressions, clicks, likes, comments, shares, saves} objects.",
                },
                "json_path": {"type": "string", "description": "Optional path to JSON list of post metrics."},
                "persist_memory": {"type": "boolean", "description": "Persist metrics to ~/.config/shortvideo/channel_memory.json (default true)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_generate_word_timings_vtt",
        "description": (
            "Generate strict 1-word-per-cue 3-digit millisecond (HH:MM:SS.mmm) WebVTT and script-aligned phrases.json "
            "using Groq Whisper (whisper-large-v3) + phonetic/numeric DP alignment so visual planning locks to exact word onsets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_path": {"type": "string", "description": "Input audio file (.wav or .mp3)."},
                "script_text": {"type": "string", "description": "Full script text to preserve exact Hinglish/Hindi spelling."},
                "phrases_path": {"type": "string", "description": "Optional existing phrases.json / .srt / .vtt path."},
                "output_vtt_path": {"type": "string", "description": "Output 3-digit ms WebVTT path (defaults to word_timings.vtt beside audio)."},
                "output_phrases_path": {"type": "string", "description": "Optional output path for synced phrases.json."},
                "api_key": {"type": "string", "description": "Optional Groq API key (prefer GROQ_API_KEY env var / ~/.bashrc)."},
            },
            "required": ["audio_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_check_for_updates",
        "description": (
            "Check currently installed ShortVideo version/commit vs the official GitHub repository "
            "(https://github.com/sagarku03/ShortVideo). Reports installed vs latest version, release notes, "
            "and commits behind. If update_available=true, ALWAYS show the changes to the user and ask "
            "'Kya aapko update karna hai?' BEFORE calling shortvideo_update_repository."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "branch": {"type": "string", "description": "GitHub branch to check (default 'main')."},
                "check_remote": {"type": "boolean", "description": "Query GitHub API and git fetch (default true)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_update_repository",
        "description": (
            "Update ShortVideo directly from https://github.com/sagarku03/ShortVideo after user confirmation: "
            "pulls latest commits/release safely while preserving channel video memory, runs install.py to refresh "
            "CLI/MCP/skills/Flow extension ZIP, and refreshes running MCP tools from disk."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "branch": {"type": "string", "description": "GitHub branch to pull (default 'main')."},
                "confirm": {"type": "boolean", "description": "Must be true after user confirms they want to update."},
                "reinstall": {"type": "boolean", "description": "Re-run install.py to sync skills, CLI, and Flow ZIP (default true)."},
                "register_mcp": {"type": "boolean", "description": "Refresh MCP registrations across AntiGem/Claude/Codex/Gemini/OpenCode (default true)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zernio_auth_security",
        "description": (
            "Securely store, check, verify, or clear ShortVideo's own Zernio API key, per-platform default account IDs "
            "(Instagram/YouTube/Facebook), profile ID, webhook secret & safety-guard config in an AES-256-GCM encrypted "
            "vault outside git (~/.config/shortvideo/secrets.enc.json, 0600 perms). Supports verify_auth for live Zernio "
            "API key + usage/plan check. Never returns plaintext secrets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["status", "save", "clear", "guard_config", "verify_auth", "discover_accounts"], "default": "status"},
                "zernio_api_key": {"type": "string", "description": "Primary Zernio API key (e.g. IG+YT workspace; saved encrypted at 0600 outside Git)."},
                "platform_api_keys": {
                    "type": "object",
                    "description": "Optional per-platform secondary Zernio API keys stored encrypted in the same vault, e.g. {facebook: '<key_2>'} for a separate Zernio workspace.",
                },
                "default_account_id": {"type": "string", "description": "Default primary Zernio accountId (e.g. Instagram)."},
                "default_profile_id": {"type": "string", "description": "Default Zernio profileId."},
                "default_accounts": {
                    "type": "object",
                    "description": "Optional per-platform account map: {instagram: '...', youtube: '...', facebook: '...'}",
                },
                "default_profiles": {
                    "type": "object",
                    "description": "Optional per-platform profile map when IG & YouTube sit in separate Zernio profiles: {instagram: '...', youtube: '...'}",
                },
                "webhook_secret": {"type": "string", "description": "Optional webhook signing secret (whsec_...)."},
                "ig_user_id": {"type": "string", "description": "Optional Meta IG User ID for Graph API fallback."},
                "ig_access_token": {"type": "string", "description": "Optional Meta Graph API access token (stored encrypted)."},
                "daily_target": {"type": "number", "description": "Safety Guard max posts/day (default 3)."},
                "min_gap_minutes": {"type": "number", "description": "Safety Guard min gap in minutes (default 240 / 4h)."},
                "window_start_ist": {"type": "string", "description": "Daily IST schedule start HH:MM (default 08:00)."},
                "window_end_ist": {"type": "string", "description": "Daily IST schedule end HH:MM (default 22:00)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zernio_accounts_and_queues",
        "description": (
            "Manage Zernio v2 profiles, OAuth connections (Instagram Login / Facebook Login / YouTube / invite links), "
            "connected IG/YouTube/Facebook accounts, YouTube playlists/destinations & captions/transcripts, capabilities, "
            "health checks, 24h limits, staggered IST queues, IG audio/sound/hashtag/profile/relationship/collaborator research, "
            "collaboration invites, messaging profile ice-breakers, and Stories/external posts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "discover_accounts", "list_profiles", "get_profile", "create_profile", "update_profile", "delete_profile",
                        "list_accounts", "get_account", "update_account", "delete_account", "move_account_profile",
                        "create_connection", "get_connection", "list_connection_options", "complete_connection",
                        "list_connection_invites", "create_connection_invite",
                        "list_destinations", "create_youtube_playlist", "set_default_destination", "get_youtube_captions",
                        "account_capabilities", "account_health", "publishing_limits",
                        "search_audio", "sound_details", "list_stories",
                        "list_queues", "create_queue", "update_queue", "delete_queue", "list_queue_slots",
                        "next_queue_slot", "setup_daily_queue", "setup_daily_10_queue", "daily_slots_plan",
                        "search_hashtag", "lookup_profile", "account_relationship", "post_collaborators",
                        "list_collabs", "respond_collab", "get_messaging_profile",
                        "update_messaging_profile", "external_posts", "sync_external_posts",
                    ],
                    "default": "list_accounts",
                },
                "account_id": {"type": "string"},
                "profile_id": {"type": "string"},
                "queue_id": {"type": "string"},
                "connection_id": {"type": "string"},
                "destination_id": {"type": "string", "description": "YouTube playlist/destination ID"},
                "video_id": {"type": "string", "description": "YouTube videoId for captions/edits"},
                "post_id": {"type": "string"},
                "sound_id": {"type": "string"},
                "user_id": {"type": "string"},
                "platform": {"type": "string"},
                "status": {"type": "string"},
                "name": {"type": "string", "description": "Profile, playlist, or queue name"},
                "display_name": {"type": "string"},
                "description": {"type": "string"},
                "color": {"type": "string"},
                "privacy": {"type": "string", "enum": ["private", "unlisted", "public"], "default": "private"},
                "login_method": {"type": "string", "description": "OAuth login method e.g. instagram_login or facebook_login"},
                "force_reauth": {"type": "boolean", "default": False},
                "redirect_url": {"type": "string"},
                "phone_handoff": {"type": "boolean", "default": False},
                "reconnect_account_id": {"type": "string"},
                "selected_ids": {"type": "array", "items": {"type": "string"}},
                "language": {"type": "string"},
                "fmt": {"type": "string", "default": "json"},
                "refresh": {"type": "boolean", "default": False},
                "timezone": {"type": "string", "default": "Asia/Kolkata"},
                "slots": {
                    "type": "array",
                    "description": "Queue weekly slots: [{ dayOfWeek: 0..6, time: 'HH:MM' }]",
                    "items": {"type": "object"},
                },
                "slot_times": {"type": "array", "items": {"type": "string"}, "description": "Optional HH:MM IST slot list"},
                "count": {"type": "number", "default": 10},
                "query": {"type": "string"},
                "audio_type": {"type": "string", "enum": ["music", "original", "original_sound"], "default": "music"},
                "hashtag": {"type": "string"},
                "username": {"type": "string"},
                "url": {"type": "string"},
                "media_id": {"type": "string"},
                "accept": {"type": "boolean", "default": True},
                "ice_breakers": {"type": "array", "items": {"type": "object"}},
                "persistent_menu": {"type": "array", "items": {"type": "object"}},
                "live_check": {"type": "boolean", "default": False},
                "limit": {"type": "number", "default": 50},
                "record_snapshot": {"type": "boolean", "default": True, "description": "Automatically append IST analytics snapshot & delta to memory/analytics_snapshots.jsonl."},
                "canonical_key": {"type": "string"},
                "cursor": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zernio_publish_or_schedule",
        "description": (
            "Safety-guarded Zernio API v2 publisher & post manager for ShortVideo: auto-upload local MP4/PNG/SRT via presign, "
            "1-shot 'publish_video' across Instagram+YouTube+Facebook (v2 thumbnailUrl, playlists, synthetic-media flag, "
            "localizations, auto-updating published_videos.json), live YouTube video & published post edits, hide/pin, "
            "logs, async job status, and daily safety guard (3/day, >=240m / 4h gap, 14-day duplicate protection)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "publish_or_schedule", "publish_video", "validate_post", "list_posts", "get_post",
                        "update_post", "edit_published_post", "edit_youtube_video", "hide_post", "pin_post",
                        "get_post_logs", "get_job", "update_recycling", "stop_recycling", "review_post",
                        "get_poll", "toggle_comments", "retry_post", "unpublish_or_delete",
                        "prepare_media", "validate_media",
                    ],
                    "default": "publish_or_schedule",
                },
                "video_dir": {"type": "string", "description": "ShortVideo video folder (for publish_video)"},
                "publish_pack_path": {"type": "string", "description": "Path to *_publish_pack.json (for publish_video)"},
                "project_path": {"type": "string", "description": "Path to project.json (for publish_video)"},
                "platforms": {"type": "array", "items": {"type": "string"}, "description": "Targets for publish_video, e.g. ['instagram', 'youtube', 'facebook']"},
                "account_ids": {"type": "object", "description": "Per-platform accountId overrides: {instagram, youtube, facebook}"},
                "account_id": {"type": "string"},
                "profile_id": {"type": "string"},
                "post_id": {"type": "string"},
                "video_id": {"type": "string", "description": "Live YouTube videoId (for edit_youtube_video)"},
                "job_id": {"type": "string", "description": "Async Zernio v2 jobId (for get_job)"},
                "queue_id": {"type": "string"},
                "platform": {"type": "string", "default": "instagram"},
                "additional_platforms": {"type": "array", "items": {"type": "object"}},
                "content": {"type": "string"},
                "title": {"type": "string"},
                "hashtags": {"type": "array", "items": {"type": "string"}},
                "tags": {"type": "array", "items": {"type": "string"}},
                "media_path": {"type": "string"},
                "media_paths": {"type": "array", "items": {"type": "string"}},
                "media_url": {"type": "string"},
                "media_urls": {"type": "array", "items": {"type": "string"}},
                "cover_path": {"type": "string"},
                "cover_url": {"type": "string"},
                "srt_path": {"type": "string"},
                "srt_language": {"type": "string", "default": "hi"},
                "alt_text": {"type": "string"},
                "subtitles": {"type": "array", "items": {"type": "object"}},
                "publish_now": {"type": "boolean", "default": False},
                "scheduled_for": {"type": "string"},
                "timezone": {"type": "string", "default": "Asia/Kolkata"},
                "queued_from_profile": {"type": "string"},
                "is_draft": {"type": "boolean", "default": False},
                "requires_approval": {"type": "boolean", "default": False},
                "auto_space_schedule": {"type": "boolean", "default": True},
                "bypass_safety_guard": {"type": "boolean", "default": False},
                "song_name": {"type": "string"},
                "is_trial": {"type": "boolean", "default": False},
                "upload_subtitles": {
                    "type": "boolean",
                    "default": False,
                    "description": "Default false (burned-in captions only; prevents YouTube from auto-enabling duplicate SRT CC tracks).",
                },
                "auto_first_comment": {
                    "type": "boolean",
                    "default": False,
                    "description": "Default false (never auto-post firstComment / pinned comment during publish unless explicitly requested).",
                },
                "mark_published_in_ledger": {"type": "boolean", "default": True},
                "sync_git": {"type": "boolean", "default": False},
                "wait": {"type": "boolean", "default": True},
                "pin": {"type": "boolean", "default": True},
                "include": {"type": "string", "default": "platformOptions"},
                "recycle_enabled": {"type": "boolean", "default": True},
                "interval_days": {"type": "number", "default": 30},
                "max_repeats": {"type": "number", "default": 3},
                "decision": {"type": "string", "enum": ["approve", "reject"], "default": "approve"},
                "note": {"type": "string"},
                "comments_enabled": {"type": "boolean", "default": True},
                "instagram_options": {"type": "object"},
                "youtube_options": {
                    "type": "object",
                    "description": "Zernio v2 YouTube options: title, visibility, madeForKids, containsSyntheticMedia, notifySubscribers, categoryId, playlistId, tags, thumbnailUrl, defaultLanguage, defaultAudioLanguage, localizations, firstComment, subtitles",
                },
                "status": {"type": "string"},
                "limit": {"type": "number", "default": 25},
                "record_snapshot": {"type": "boolean", "default": True, "description": "Automatically append IST analytics snapshot & delta to memory/analytics_snapshots.jsonl."},
                "canonical_key": {"type": "string"},
                "cursor": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zernio_analytics",
        "description": (
            "Read native Zernio v2 analytics (/metrics/posts, /metrics/accounts, /metrics/insights, /metrics/catalog, "
            "/metrics/share-card, /metrics/inbox): IG insights & online followers & Story insights, YouTube channel insights "
            "& daily views & retention curves, best-time heatmaps, format breakdown, content decay, follower history, demographics, "
            "and external IG/YT posts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "post_metrics", "account_metrics", "ig_insights", "yt_channel_insights",
                        "ig_account_breakdown", "ig_online_followers", "follower_history",
                        "demographics", "story_insights", "yt_daily_views", "yt_video_retention",
                        "metrics_catalog", "share_card", "inbox_metrics",
                        "best_time", "format_breakdown", "content_decay", "daily_metrics", "external_posts",
                    ],
                    "default": "post_metrics",
                },
                "account_id": {"type": "string"},
                "profile_id": {"type": "string"},
                "platform": {"type": "string", "default": "instagram"},
                "post_id": {"type": "string"},
                "platform_post_id": {"type": "string"},
                "story_id": {"type": "string"},
                "from_date": {"type": "string"},
                "to_date": {"type": "string"},
                "period": {"type": "string", "default": "30d"},
                "granularity": {"type": "string", "default": "day"},
                "group_by": {"type": "string"},
                "breakdown": {"type": "string"},
                "metrics": {"type": "string"},
                "sort": {"type": "string"},
                "include": {"type": "string"},
                "sync_status": {"type": "string"},
                "origin": {"type": "string"},
                "entity": {"type": "string", "default": "posts"},
                "limit": {"type": "number", "default": 50},
                "record_snapshot": {"type": "boolean", "default": True, "description": "Automatically append IST analytics snapshot & delta to memory/analytics_snapshots.jsonl."},
                "canonical_key": {"type": "string"},
                "cursor": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zernio_inbox_and_comments",
        "description": (
            "Manage Zernio v2 Unified Inbox for Instagram & YouTube: list/create/reply/moderate/delete comments "
            "(incl. YouTube moderationStatus heldForReview|rejected|published & ban_author), like/unlike posts, "
            "list/sync/reply IG @mentions, send 7-day private replies, search/list DMs, typing indicators, and thread handover."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "list_comments", "create_comment", "reply_comment", "private_reply", "moderate_comment",
                        "delete_comment", "like_post", "unlike_post", "list_mentions", "sync_mentions", "reply_mention",
                        "list_conversations", "get_messages", "search_messages", "send_dm", "mark_read",
                        "typing_indicator", "thread_control",
                    ],
                },
                "account_id": {"type": "string"},
                "profile_id": {"type": "string"},
                "platform": {"type": "string", "default": "instagram"},
                "post_id": {"type": "string"},
                "comment_id": {"type": "string"},
                "conversation_id": {"type": "string"},
                "mention_id": {"type": "string"},
                "message": {"type": "string"},
                "query_text": {"type": "string", "description": "Search text for search_messages"},
                "media_urls": {"type": "array", "items": {"type": "string"}},
                "attachment_url": {"type": "string"},
                "buttons": {"type": "array", "items": {"type": "object"}},
                "quick_replies": {"type": "array", "items": {"type": "object"}},
                "sticker": {"type": "string"},
                "shared_media_id": {"type": "string"},
                "message_tag": {"type": "string"},
                "to": {"type": "string"},
                "to_username": {"type": "string"},
                "hidden": {"type": "boolean"},
                "liked": {"type": "boolean"},
                "moderation_status": {"type": "string", "enum": ["published", "heldForReview", "rejected"]},
                "ban_author": {"type": "boolean", "default": False},
                "thread_action": {"type": "string", "enum": ["pass", "take", "release", "request"]},
                "target_app_id": {"type": "string"},
                "limit": {"type": "number", "default": 25},
                "record_snapshot": {"type": "boolean", "default": True, "description": "Automatically append IST analytics snapshot & delta to memory/analytics_snapshots.jsonl."},
                "canonical_key": {"type": "string"},
                "cursor": {"type": "string"},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zernio_automations_and_webhooks",
        "description": (
            "Manage Zernio v2 unified /automations (Comment-to-DM, Live Comment, Story Reply/Mention, Follow Gate, "
            "automation templates, execution runs, dry-run) and Standard Webhooks v2 (CRUD, deliveries, redeliver, "
            "auto-securing signing secrets in encrypted vault)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "list_automations", "get_automation", "create_automation", "delete_automation",
                        "list_comment_automations", "create_comment_automation", "toggle_comment_automation",
                        "list_workflows", "create_workflow", "activate_workflow",
                        "activate_automation", "pause_automation", "dry_run_automation", "list_automation_runs",
                        "list_templates", "install_template", "export_collected_contacts",
                        "list_webhooks", "create_webhook", "update_webhook", "delete_webhook",
                        "test_webhook", "list_webhook_deliveries", "redeliver_webhook",
                        "verify_webhook_signature",
                    ],
                },
                "account_id": {"type": "string"},
                "profile_id": {"type": "string"},
                "automation_id": {"type": "string"},
                "workflow_id": {"type": "string"},
                "webhook_id": {"type": "string"},
                "delivery_id": {"type": "string"},
                "template_id": {"type": "string"},
                "name": {"type": "string"},
                "kind": {"type": "string", "default": "comment"},
                "trigger": {"type": "string", "description": "Trigger type (comment, live_comment, story_reply, story_mention)", "default": "comment"},
                "graph": {"type": "object", "description": "Full Zernio v2 automation graph {nodes, edges}"},
                "platform_post_id": {"type": "string"},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "match_mode": {"type": "string", "enum": ["word", "contains", "exact"], "default": "word"},
                "dm_message": {"type": "string"},
                "comment_reply": {"type": "string"},
                "public_reply_policy": {"type": "string", "enum": ["after_dm", "always"], "default": "after_dm"},
                "repeat_policy": {"type": "object"},
                "follow_gate": {"type": "object"},
                "is_active": {"type": "boolean", "default": True},
                "nodes": {"type": "array", "items": {"type": "object"}},
                "edges": {"type": "array", "items": {"type": "object"}},
                "webhook_url": {"type": "string"},
                "webhook_events": {"type": "array", "items": {"type": "string"}},
                "headers": {"type": "object"},
                "raw_body": {"type": "string"},
                "limit": {"type": "number", "default": 50},
                "record_snapshot": {"type": "boolean", "default": True, "description": "Automatically append IST analytics snapshot & delta to memory/analytics_snapshots.jsonl."},
                "canonical_key": {"type": "string"},
                "cursor": {"type": "string"},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_read_policy_kb",
        "description": (
            "Read ShortVideo's source-verified official platform Policy Knowledge Base (YouTube YPP/Inauthentic Content/"
            "AI Disclosure/Shorts API, Instagram Recommendations/AI Info/India monetization, Facebook Content Monetization/"
            "Reels API, Zernio v2 limits). Flags stale rules > max_age_days. Can also upsert strictly verified official entries."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["read", "upsert"], "default": "read"},
                "platform": {"type": "string", "description": "Optional filter: youtube, instagram, facebook, meta, zernio."},
                "topic": {"type": "string", "description": "Optional topic filter (e.g. ai_disclosure, monetization_ai, api_limits)."},
                "max_age_days": {"type": "number", "default": 30},
                "include_docs": {"type": "boolean", "default": False},
                "entry": {"type": "object", "description": "Official policy entry for action='upsert' (must cite allowed primary HTTPS domain)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_verify_policy_sources",
        "description": (
            "Ping primary official policy documentation URLs referenced by knowledge/policies/policy_registry.json "
            "to detect moved, dead, or bot-gated platform policy pages without mutating repo files."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string", "description": "Optional platform filter."},
                "timeout_sec": {"type": "number", "default": 8},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_sync_memory",
        "description": (
            "Hermes-inspired GitHub-backed persistent channel memory inside memory/ (CREATOR_PROFILE.md, CHANNEL_MEMORY.md, "
            "CONTENT_STRATEGY.md, videos_journal.jsonl, lessons_ledger.jsonl, analytics_snapshots.jsonl, seo_changes.jsonl). "
            "Supports load, search, history, note, lesson, video, analytics_snapshot, seo_change, reflect, git_status, pull, and push ('[skip ci]')."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "load", "search", "history", "note", "lesson", "video",
                        "analytics_snapshot", "seo_change", "reflect", "git_status", "pull", "push",
                    ],
                    "default": "load",
                },
                "query": {"type": "string"},
                "canonical_key": {"type": "string"},
                "post_id": {"type": "string"},
                "platform_post_id": {"type": "string"},
                "snapshot": {"type": "object"},
                "seo_change": {"type": "object"},
                "target": {"type": "string", "enum": ["profile", "channel", "strategy"], "default": "channel"},
                "note_action": {"type": "string", "enum": ["add", "patch", "remove"], "default": "add"},
                "content": {"type": "string"},
                "old_text": {"type": "string"},
                "rule_id": {"type": "string"},
                "domain": {"type": "string"},
                "rule": {"type": "string"},
                "why": {"type": "string"},
                "fix": {"type": "string"},
                "video": {"type": "object"},
                "lesson": {"type": "object"},
                "memory_note": {"type": "object"},
                "strategy_text": {"type": "string"},
                "push_git": {"type": "boolean", "default": False},
                "commit_message": {"type": "string"},
                "recent_videos": {"type": "number", "default": 10},
                "limit": {"type": "number", "default": 10},
            },
            "additionalProperties": False,
        },
    },
]

_CORE_NAMES = {t["name"] for t in CORE_TOOLS}
_BUNDLED_FLOW_TOOLS = [t for t in load_bundled_flow_mcp_tools() if t["name"] not in _CORE_NAMES]
_BUNDLED_FLOW_NAMES = {t["name"] for t in _BUNDLED_FLOW_TOOLS}
TOOLS = CORE_TOOLS + _BUNDLED_FLOW_TOOLS


def _read_disk_repo_marker() -> tuple[str, int, int]:
    """Read code-only mtime/version marker so memory-ledger [skip ci] commits don't trigger slow subprocess reloads."""
    root = get_repo_root()
    ver = ""
    try:
        vf = root / "VERSION"
        if vf.exists():
            ver = vf.read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        pass
    latest_ns = 0
    file_count = 0
    try:
        candidates = [root / "mcp_server" / "server.py", root / "extensions" / "shortvideo-google-flow" / "manifest.json"]
        pkg_dir = root / "shortvideo"
        if pkg_dir.is_dir():
            candidates.extend(sorted(pkg_dir.glob("*.py")))
        for p in candidates:
            if p.is_file():
                file_count += 1
                ns = p.stat().st_mtime_ns
                if ns > latest_ns:
                    latest_ns = ns
    except Exception:
        pass
    return (ver, file_count, latest_ns)


_BOOT_REPO_MARKER = _read_disk_repo_marker()
_CODE_UPDATED_IN_PROCESS = False


def _disk_code_changed() -> bool:
    """Return True when disk repo version/commit changed after this MCP process started."""
    if os.environ.get("SHORTVIDEO_MCP_ONESHOT") == "1":
        return False
    return _CODE_UPDATED_IN_PROCESS or (_read_disk_repo_marker() != _BOOT_REPO_MARKER)


def _refresh_tools_from_disk() -> bool:
    """Reload TOOLS list in a clean subprocess after self-update so tools/list reflects new schemas."""
    global TOOLS, _CORE_NAMES, _BUNDLED_FLOW_NAMES
    try:
        root = get_repo_root()
        proc = subprocess.run(
            [sys.executable, "-c", "import json; from mcp_server.server import TOOLS; print(json.dumps(TOOLS))"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=15.0,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            refreshed = json.loads(proc.stdout.strip())
            if isinstance(refreshed, list) and refreshed:
                TOOLS = refreshed
                _CORE_NAMES = {t["name"] for t in refreshed if not str(t.get("name", "")).startswith("flow_")}
                _BUNDLED_FLOW_NAMES = {t["name"] for t in refreshed if str(t.get("name", "")).startswith("flow_")}
                return True
    except Exception:
        pass
    return False


def _delegate_tool_call_to_fresh_subprocess(name: str, args: dict) -> dict:
    """Execute tool call in a clean subprocess so updated disk code runs without stale bytecode."""
    root = get_repo_root()
    env = dict(os.environ)
    env["SHORTVIDEO_MCP_ONESHOT"] = "1"
    env["PYTHONPATH"] = str(root)
    proc = subprocess.run(
        [sys.executable, "-m", "mcp_server", "--call-tool", name],
        cwd=str(root),
        input=json.dumps(args or {}, ensure_ascii=False),
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip() or f"Subprocess tool call failed ({proc.returncode})")
    return json.loads(proc.stdout.strip())


def _resolve_timed_phrases_with_meta(
    audio_path: str,
    args: dict,
    out_vtt_path: Path | None = None,
) -> tuple[list[dict] | None, str | None, str | None]:
    """Resolve explicit {start, end, text} phrases plus optional Groq word VTT path and timestamp source."""
    if args.get("captions_path"):
        cp = Path(args["captions_path"]).resolve()
        return load_caption_phrases(cp), (str(cp) if cp.suffix.lower() == ".vtt" else None), "captions_file"
    raw_phrases = args.get("phrases")
    if raw_phrases:
        if all(isinstance(it, dict) and "start" in it and "end" in it for it in raw_phrases):
            return raw_phrases, None, "provided_phrases"
        texts = [it["text"] if isinstance(it, dict) else str(it) for it in raw_phrases]
        return align_phrases_to_audio(audio_path, texts)["phrases"], None, "acoustic_rms_aligner"
    if args.get("script_text"):
        texts = split_script_into_phrases(args["script_text"])
        if texts:
            base = align_phrases_to_audio(audio_path, texts)["phrases"]
            sync_res = sync_phrases_with_groq(audio_path, base, out_vtt_path=out_vtt_path, fallback_on_error=True)
            return sync_res["phrases"], sync_res.get("word_vtt_path"), sync_res.get("word_timestamp_source")
    return None, None, None


def _resolve_timed_phrases(audio_path: str, args: dict) -> list[dict] | None:
    """Resolve explicit {start, end, text} phrases from captions_path, phrases, or script_text."""
    phrases, _, _ = _resolve_timed_phrases_with_meta(audio_path, args)
    return phrases


def handle_tool_call(name: str, args: dict) -> dict:
    """Dispatch MCP tool invocation to shared shortvideo modules (delegating to disk code after self-update)."""
    global _CODE_UPDATED_IN_PROCESS

    if _disk_code_changed() and name != "shortvideo_update_repository":
        return _delegate_tool_call_to_fresh_subprocess(name, args)

    if name == "shortvideo_read_production_rules":
        return {"version": __version__, **get_playbook()}

    if name == "shortvideo_analyze_voiceover_timing":
        return detect_speech_segments(
            args["audio_path"],
            args.get("noise_db", "-35dB"),
            float(args.get("min_silence", 0.15)),
        )

    if name == "shortvideo_trim_voiceover_silences":
        return tighten_pauses(
            args["audio_path"],
            args["output_wav"],
            float(args.get("max_pause", 0.20)),
        )

    if name == "shortvideo_plan_scene_storyboard":
        ana = detect_speech_segments(args["audio_path"])
        out_plan = args.get("output_plan_path")
        vtt_target = Path(out_plan).resolve().with_name("word_timings.vtt") if out_plan else Path(args["audio_path"]).resolve().with_name("word_timings.vtt")
        timed_phrases, vtt_path, word_src = _resolve_timed_phrases_with_meta(
            args["audio_path"],
            args,
            out_vtt_path=vtt_target if args.get("script_text") else None,
        )
        plan = build_continuity_plan(
            ana["speech_segments"],
            worlds=args.get("worlds"),
            target_frame_sec=float(args.get("target_frame_sec", 1.65)),
            phrases=timed_phrases,
            total_duration=ana["duration"],
            anchors=args.get("anchors"),
            narrative_mode=str(args.get("narrative_mode", "auto")),
            seed_text=args.get("seed_text"),
            explicit_triggers=args.get("triggers"),
            word_vtt_path=vtt_path,
            word_timestamp_source=word_src,
        )
        if out_plan:
            p = Path(out_plan).resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return plan

    if name == "shortvideo_create_project_config":
        ana = detect_speech_segments(args["audio_path"])
        timed_phrases = _resolve_timed_phrases(args["audio_path"], args)
        plan_path = args.get("plan_path")
        scaf_common = dict(
            watermark=args.get("watermark", DEFAULT_WATERMARK),
            target_frame_sec=float(args.get("target_frame_sec", 1.65)),
            voice_fx=args.get("voice_fx", "auto"),
            auto_sfx=bool(args.get("auto_sfx", True)),
            duck_bgm=bool(args.get("duck_bgm", True)),
            encoder=str(args.get("encoder", "auto")),
            clean_ai_corner_badge=bool(args.get("clean_ai_corner_badge", True)),
            bgm_path=args.get("bgm_path"),
            layout_theme=str(args.get("layout_theme", "auto")),
            caption_style=str(args.get("caption_style", "auto")),
            bgm_mood=str(args.get("bgm_mood", "auto")),
            narrative_mode=str(args.get("narrative_mode", "auto")),
            header_kicker=args.get("header_kicker"),
            motion_mode=str(args.get("motion_mode", "subtle_drift")),
            quality=str(args.get("quality", "2k")),
            fps=int(args.get("fps", 60)),
            topic=args.get("topic"),
            canonical_key=args.get("canonical_key"),
        )
        if plan_path:
            plan_obj = load_plan_dict(Path(plan_path))
            kfs = plan_obj.get("keyframes", [])
            resolved_phrases = timed_phrases or plan_obj.get("aligned_phrases")
            if not args.get("narrative_mode") or args.get("narrative_mode") == "auto":
                scaf_common["narrative_mode"] = plan_obj.get("narrative_mode", "auto")
            cfg = build_project_scaffold(
                args.get("line1_text", "Agar Aisa Hua"),
                args.get("line2_text", "Toh Kya Hoga?!"),
                args["audio_path"],
                args["scenes_dir"],
                ana["speech_segments"],
                phrases=resolved_phrases,
                total_duration=float(plan_obj.get("duration") or ana["duration"]),
                **scaf_common,
            )
            if kfs and not args.get("captions_path"):
                cfg["scenes"] = [
                    {
                        "file": k["file"],
                        "start": k["start"],
                        "end": k["end"],
                        **({"trigger_word": k["trigger_word"]} if k.get("trigger_word") else {}),
                        **({"trigger_time": k["trigger_time"]} if k.get("trigger_time") is not None else {}),
                    }
                    for k in kfs
                ]
        else:
            cfg = build_project_scaffold(
                args.get("line1_text", "Agar Aisa Hua"),
                args.get("line2_text", "Toh Kya Hoga?!"),
                args["audio_path"],
                args["scenes_dir"],
                ana["speech_segments"],
                phrases=timed_phrases,
                total_duration=ana["duration"],
                **scaf_common,
            )
        out_cfg = args.get("output_config_path")
        if out_cfg:
            p = Path(out_cfg).resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return cfg

    if name == "shortvideo_validate_project_config":
        res = validate_project(Path(args["config_path"]).resolve())
        res["ffmpeg_preflight"] = ffmpeg_preflight_info()
        return res

    if name == "shortvideo_render_mp4_video":
        return build_video(
            Path(args["config_path"]).resolve(),
            args.get("output_path"),
            args.get("max_duration"),
            quality_override=args.get("quality"),
            fps_override=int(args["fps"]) if args.get("fps") is not None else None,
        )

    if name == "shortvideo_build_flow_image_prompts":
        if args.get("plan_path"):
            plan = load_plan_dict(Path(args["plan_path"]))
        elif args.get("audio_path"):
            ana = detect_speech_segments(args["audio_path"])
            plan = build_continuity_plan(
                ana["speech_segments"],
                worlds=args.get("worlds"),
                total_duration=ana["duration"],
                anchors=args.get("anchors"),
            )
        else:
            raise ValueError("Either plan_path or audio_path is required")
        job = prepare_flow_job(
            plan,
            anchors=args.get("anchors"),
            project_id=args.get("project_id"),
            image_model=args.get("image_model") or DEFAULT_FLOW_IMAGE_MODEL,
            strict_2d=bool(args.get("strict_2d", True)),
            safe_batch_size=int(args.get("safe_batch_size", 10)),
        )
        out_job = args.get("output_job_path")
        if out_job:
            p = Path(out_job).resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(job, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return job

    if name == "shortvideo_import_flow_scene_images":
        return sync_flow_media(
            Path(args["scenes_dir"]),
            flow_dir=Path(args["flow_dir"]) if args.get("flow_dir") else None,
            start_index=int(args.get("start_index", 1)),
            order_indices=args.get("order_indices"),
            archive_dir=Path(args["archive_dir"]) if args.get("archive_dir") else None,
            clear_flow_dir=bool(args.get("clear_flow_dir", True)),
            expected_count=int(args["expected_count"]) if args.get("expected_count") is not None else None,
            clean_corner_badge=bool(args.get("clean_corner_badge", False)),
            plan_path=Path(args["plan_path"]) if args.get("plan_path") else None,
            expected_names=args.get("expected_names"),
            strict_conflicts=bool(args.get("strict_conflicts", False)),
            strict_2d=bool(args.get("strict_2d", True)),
        )

    if name == "shortvideo_score_opening_hooks":
        return score_hooks(
            args["hooks"],
            mode=args.get("mode", "shorts"),
            include_formulas=bool(args.get("include_formulas", False)),
            closing_line=args.get("closing_line"),
            header_text=args.get("header_text"),
            visual_prompt=args.get("visual_prompt"),
        )

    if name == "shortvideo_check_title_and_hook_fit":
        return lint_packaging(
            args["title"],
            header_text=args.get("header_text"),
            caption_ig=args.get("caption_ig"),
            caption_fb=args.get("caption_fb"),
            description_yt=args.get("description_yt"),
            target_keywords=args.get("target_keywords"),
            spoken_hook=args.get("spoken_hook"),
            visual_prompt=args.get("visual_prompt"),
        )

    if name == "shortvideo_analyze_retention_csv":
        return analyze_retention(
            Path(args["csv_path"]).resolve(),
            transcript_path=Path(args["transcript_path"]).resolve() if args.get("transcript_path") else None,
            duration=float(args["duration"]) if args.get("duration") is not None else None,
            short_form=bool(args.get("short_form", True)),
        )

    if name == "shortvideo_rank_outlier_videos":
        source = Path(args["json_path"]).resolve() if args.get("json_path") else args.get("videos")
        if source is None:
            raise ValueError("Either videos array or json_path is required")
        return rank_outliers(source, min_multiple=float(args.get("min_multiple", 1.5)))

    if name == "shortvideo_audit_channel_compliance":
        return audit_channel_compliance(
            Path(args["config_path"]).resolve(),
            projects_dir=Path(args["projects_dir"]).resolve() if args.get("projects_dir") else None,
            reference_transcripts=args.get("reference_transcripts"),
        )

    if name == "shortvideo_generate_voiceover_audio":
        return generate_cartesia_voiceover(
            args["script_text"],
            Path(args["output_wav"]),
            api_key=args.get("api_key"),
            voice_id=args.get("voice_id"),
            language=args.get("language", "hi"),
            style=args.get("style", "storyteller"),
            model_id=args.get("model_id", "sonic-3.6"),
            out_phrases_json=Path(args["output_phrases_path"]) if args.get("output_phrases_path") else None,
            out_vtt_path=Path(args["output_vtt_path"]) if args.get("output_vtt_path") else None,
            continuous=bool(args.get("continuous", True)),
            sync_groq_words=bool(args.get("sync_groq_words", True)),
        )

    if name == "shortvideo_score_narration_script":
        return score_script(
            args["script_text"],
            wpm=float(args.get("wpm", 170.0)),
            closing_line=args.get("closing_line"),
            mode=args.get("mode", "shorts"),
        )

    if name == "shortvideo_find_whatif_topics":
        return discover_topics(
            mode=args.get("mode", "auto"),
            geo=args.get("geo", "IN"),
            count=int(args.get("count", 5)),
            per_category=int(args["per_category"]) if args.get("per_category") is not None else None,
            categories=args.get("categories"),
            exclude_recently_suggested=bool(args.get("exclude_recently_suggested", True)),
            record_suggestions=args.get("record_suggestions"),
            variety_seed=args.get("variety_seed"),
            projects_dir=Path(args["projects_dir"]).resolve() if args.get("projects_dir") else None,
            outliers_path=Path(args["outliers_path"]).resolve() if args.get("outliers_path") else None,
            comments_path=Path(args["comments_path"]).resolve() if args.get("comments_path") else None,
            include_live_trends=bool(args.get("include_live_trends", True)),
            seed_trends=args.get("seed_trends"),
            seed_keywords=args.get("seed_keywords"),
            topic=args.get("topic"),
            run_deep_research=bool(args.get("run_deep_research", True)),
            min_sources=int(args.get("min_sources", 50)),
            agent_sources=args.get("agent_sources"),
        )

    if name == "shortvideo_research_topic_web":
        res = deep_research_topic(
            topic=args["topic"],
            focus_claims=args.get("focus_claims"),
            min_sources=int(args.get("min_sources", 50)),
            max_web_pages=int(args.get("max_web_pages", 28)),
            agent_sources=args.get("agent_sources"),
            out_path=args.get("out_path"),
            geo=str(args.get("geo", "IN")),
        )
        res.pop("_evidence_texts", None)
        return res

    if name == "shortvideo_fact_check_narration_script":
        return audit_script_loop(
            args["script_text"],
            topic=args.get("topic"),
            iteration=int(args.get("iteration", 1)),
            max_iterations=int(args.get("max_iterations", 4)),
            wpm=float(args.get("wpm", 170.0)),
            closing_line=args.get("closing_line"),
            include_web_research=bool(args.get("include_web_research", True)),
            min_sources=int(args.get("min_sources", 50)),
            research_dossier_path=args.get("research_dossier_path"),
            agent_sources=args.get("agent_sources"),
        )

    if name == "shortvideo_manage_video_progress":
        ep_dir = Path(args["video_dir"]).resolve()
        if args.get("mark_stage"):
            return save_video_checkpoint(ep_dir, args["mark_stage"], artifacts=args.get("artifacts"))
        return inspect_video_state(ep_dir)

    if name == "shortvideo_generate_scenes_gemini_backup":
        plan_obj = load_plan_dict(Path(args["plan_path"]).resolve())
        return generate_scenes_gemini_api(
            plan_obj,
            Path(args["scenes_dir"]).resolve(),
            api_key=args.get("api_key"),
            model=args.get("model", "gemini-nano-banana-2.1"),
        )

    if name == "shortvideo_check_youtube_ad_safety":
        return check_ad_suitability(
            script_text=args.get("script_text"),
            title=args.get("title"),
            header_text=args.get("header_text"),
            config_path=Path(args["config_path"]).resolve() if args.get("config_path") else None,
        )

    if name == "shortvideo_check_scene_color_consistency":
        return check_visual_continuity(
            scenes_dir=Path(args["scenes_dir"]).resolve() if args.get("scenes_dir") else None,
            config_path=Path(args["config_path"]).resolve() if args.get("config_path") else None,
            harmonize=bool(args.get("harmonize", False)),
            out_dir=Path(args["out_dir"]).resolve() if args.get("out_dir") else None,
            in_place=bool(args.get("in_place", False)),
        )

    if name == "shortvideo_check_first_frame_contrast":
        return check_scroll_stop(
            config_path=Path(args["config_path"]).resolve() if args.get("config_path") else None,
            image_path=Path(args["image_path"]).resolve() if args.get("image_path") else None,
            title_lines=args.get("title_lines"),
            layout_theme=str(args.get("layout_theme", "cinema_dark")),
        )

    if name == "shortvideo_mine_viewer_comments":
        return mine_comments(
            comments=args.get("comments"),
            comments_path=Path(args["comments_path"]).resolve() if args.get("comments_path") else None,
            video_id=args.get("video_id"),
            api_key=args.get("api_key"),
            max_results=int(args.get("max_results", 50)),
            top_n=int(args.get("top_n", 10)),
        )

    if name == "shortvideo_mark_video_published":
        return mark_video_published(
            topic=args.get("topic"),
            title=args.get("title"),
            canonical_key=args.get("canonical_key"),
            config_path=Path(args["config_path"]).resolve() if args.get("config_path") else None,
            platforms=args.get("platforms"),
            platform_urls=args.get("platform_urls"),
            aliases=args.get("aliases"),
            notes=args.get("notes"),
            sync_git=bool(args.get("sync_git", True)),
        )

    if name == "shortvideo_list_published_videos":
        return list_published_videos(
            status=str(args.get("status", "all")),
            include_scripts=bool(args.get("include_scripts", True)),
        )

    if name == "shortvideo_check_topic_already_published":
        return check_topic_duplicate(
            args["topic"],
            title=str(args.get("title", "")),
            include_rendered=bool(args.get("include_rendered", True)),
        )

    if name == "shortvideo_prepare_video_pipeline":
        return prep_video(
            Path(args["video_dir"]),
            topic=args["topic"],
            script_text=args["script_text"],
            line1_text=args.get("line1_text"),
            line2_text=args.get("line2_text"),
            worlds=args.get("worlds"),
            anchors=args.get("anchors"),
            triggers=args.get("triggers"),
            target_frame_sec=float(args.get("target_frame_sec", 1.65)),
            narrative_mode=str(args.get("narrative_mode", "auto")),
            project_id=args.get("project_id"),
            safe_batch_size=int(args.get("safe_batch_size", 10)),
            audio_path=args.get("audio_path"),
            phrases_path=args.get("phrases_path"),
            include_web_research=bool(args.get("include_web_research", True)),
            min_sources=int(args.get("min_sources", 50)),
            research_dossier_path=args.get("research_dossier_path"),
            agent_sources=args.get("agent_sources"),
            allow_unapproved=bool(args.get("allow_unapproved", False)),
            force_duplicate=bool(args.get("force_duplicate", False)),
            api_key=args.get("api_key"),
        )

    if name == "shortvideo_finish_and_render_video":
        return finish_video(
            Path(args["video_dir"]),
            line1_text=args.get("line1_text"),
            line2_text=args.get("line2_text"),
            topic=args.get("topic"),
            flow_dir=Path(args["flow_dir"]) if args.get("flow_dir") else None,
            sync_from_flow=bool(args.get("sync_from_flow", True)),
            clear_flow_dir=bool(args.get("clear_flow_dir", True)),
            clean_corner_badge=bool(args.get("clean_corner_badge", True)),
            strict_2d=bool(args.get("strict_2d", True)),
            expected_count=int(args["expected_count"]) if args.get("expected_count") is not None else None,
            quality=args.get("quality", "2k"),
            fps=int(args.get("fps", 60)),
            target_frame_sec=float(args.get("target_frame_sec", 1.65)),
            output_path=args.get("output_path"),
        )

    if name == "shortvideo_generate_social_seo_pack":
        cfg = {}
        out_vid = Path("output.mp4")
        if args.get("config_path"):
            cp = Path(args["config_path"]).resolve()
            cfg = json.loads(cp.read_text(encoding="utf-8"))
            out_vid = Path(cfg.get("output_path") or cp.with_suffix(".mp4"))
        if args.get("topic"):
            cfg["topic"] = args["topic"]
        if args.get("title"):
            cfg["title"] = args["title"]
        if args.get("script_text"):
            cfg["phrases"] = [{"start": 0.0, "end": 3.0, "text": ln.strip()} for ln in args["script_text"].splitlines() if ln.strip()]
        out_json_p = Path(args["out_json"]).resolve() if args.get("out_json") else None
        pack = build_multiplatform_seo_pack(cfg, out_vid, out_json=out_json_p)
        if args.get("caption_ig"):
            pack["custom_ig_lint"] = lint_instagram_caption(args["caption_ig"], target_keywords=args.get("target_keywords") or pack.get("seo_seed_keywords", [])[:3])
            pack["custom_ig_humanizer"] = lint_human_copy(args["caption_ig"])
        if args.get("caption_fb"):
            pack["custom_fb_lint"] = lint_facebook_post(args["caption_fb"])
        return pack

    if name == "shortvideo_calculate_post_engagement":
        rows = args.get("posts")
        if rows is None and args.get("json_path"):
            loaded = json.loads(Path(args["json_path"]).resolve().read_text(encoding="utf-8"))
            rows = loaded.get("posts", loaded) if isinstance(loaded, dict) else loaded
        if not rows:
            raise ValueError("Provide posts array or json_path.")
        return calculate_social_metrics(rows, persist_memory=bool(args.get("persist_memory", True)))

    if name == "shortvideo_generate_word_timings_vtt":
        audio_p = Path(args["audio_path"]).resolve()
        if args.get("phrases_path"):
            base_phrases = load_caption_phrases(args["phrases_path"])
        elif args.get("script_text"):
            texts = split_script_into_phrases(args["script_text"])
            base_phrases = align_phrases_to_audio(audio_p, texts)["phrases"] if texts else []
        else:
            base_phrases = None
        out_vtt = Path(args["output_vtt_path"]).resolve() if args.get("output_vtt_path") else audio_p.with_name("word_timings.vtt")
        out_pj = Path(args["output_phrases_path"]).resolve() if args.get("output_phrases_path") else None
        return sync_phrases_with_groq(
            audio_p,
            base_phrases,
            out_phrases_json=out_pj,
            out_vtt_path=out_vtt,
            api_key=args.get("api_key"),
            fallback_on_error=False if args.get("api_key") else True,
        )

    if name == "shortvideo_check_for_updates":
        return check_for_updates(
            branch=str(args.get("branch", "main")),
            check_remote=bool(args.get("check_remote", True)),
        )

    if name == "shortvideo_update_repository":
        res = update_repository(
            branch=str(args.get("branch", "main")),
            confirm=bool(args.get("confirm", True)),
            reinstall=bool(args.get("reinstall", True)),
            register_mcp=bool(args.get("register_mcp", True)),
        )
        if res.get("updated"):
            _CODE_UPDATED_IN_PROCESS = True
            res["tools_refreshed_in_memory"] = _refresh_tools_from_disk()
        return res

    if name == "shortvideo_read_policy_kb":
        act = str(args.get("action") or "read").strip().lower()
        if act == "upsert":
            return upsert_policy_entry(args.get("entry") or {})
        return read_policy_kb(
            platform=args.get("platform", ""),
            topic=args.get("topic", ""),
            max_age_days=int(args.get("max_age_days", 30)),
            include_docs=bool(args.get("include_docs", False)),
        )

    if name == "shortvideo_verify_policy_sources":
        return verify_policy_sources(
            platform=args.get("platform", ""),
            timeout_sec=float(args.get("timeout_sec", 8.0)),
        )

    if name == "shortvideo_sync_memory":
        act = str(args.get("action") or "load").strip().lower()
        if act == "load":
            return load_repo_memory(recent_videos=int(args.get("recent_videos", 10)))
        if act == "search":
            return search_memory_history(args.get("query", ""), limit=int(args.get("limit", 10)))
        if act == "history":
            return get_video_memory_timeline(
                query=args.get("query", ""),
                canonical_key=args.get("canonical_key", ""),
                post_id=args.get("post_id", ""),
                platform_post_id=args.get("platform_post_id", ""),
                limit=int(args.get("limit", 20)),
            )
        if act == "analytics_snapshot":
            sn = args.get("snapshot") or {}
            return record_analytics_snapshot(
                canonical_key=sn.get("canonical_key") or args.get("canonical_key", ""),
                platform=sn.get("platform", "youtube"),
                post_id=sn.get("post_id") or args.get("post_id", ""),
                platform_post_id=sn.get("platform_post_id") or args.get("platform_post_id", ""),
                title=sn.get("title", ""),
                action=sn.get("action", "manual_check"),
                metrics=sn.get("metrics") or sn,
            )
        if act == "seo_change":
            sc = args.get("seo_change") or {}
            return record_seo_change(
                canonical_key=sc.get("canonical_key") or args.get("canonical_key", ""),
                platform=sc.get("platform", "youtube"),
                post_id=sc.get("post_id") or args.get("post_id", ""),
                video_id=sc.get("video_id") or args.get("platform_post_id", ""),
                before=sc.get("before"),
                after=sc.get("after"),
                baseline_metrics=sc.get("baseline_metrics"),
                reason=sc.get("reason", ""),
            )
        if act == "note":
            return upsert_memory_note(
                target=args.get("target", "channel"),
                action=args.get("note_action", "add"),
                content=args.get("content", ""),
                old_text=args.get("old_text", ""),
            )
        if act == "lesson":
            return append_or_update_lesson(
                rule_id=args.get("rule_id", ""),
                domain=args.get("domain", "general"),
                rule=args.get("rule", ""),
                why=args.get("why", ""),
                fix=args.get("fix", ""),
            )
        if act == "video":
            return record_video_journal(args.get("video") or {})
        if act == "reflect":
            return reflect_and_persist_memory(
                video=args.get("video"),
                lesson=args.get("lesson"),
                memory_note=args.get("memory_note"),
                strategy_text=args.get("strategy_text", ""),
                push_git=bool(args.get("push_git", False)),
                commit_message=args.get("commit_message", ""),
            )
        if act == "git_status":
            return sync_memory_with_git(action="status")
        if act == "pull":
            return sync_memory_with_git(action="pull")
        if act == "push":
            return sync_memory_with_git(action="push", message=args.get("commit_message", ""))
        raise ValueError(f"Unknown action for shortvideo_sync_memory: {act}")

    if name == "zernio_auth_security":
        act = str(args.get("action") or "status").strip().lower()
        if act == "verify_auth":
            return verify_auth_and_usage()
        if act == "discover_accounts":
            return discover_and_bind_accounts()
        if act == "save":
            res = save_secure_credentials(
                zernio_api_key=args.get("zernio_api_key"),
                zernio_platform_api_keys=args.get("platform_api_keys"),
                zernio_default_account_id=args.get("default_account_id"),
                zernio_default_profile_id=args.get("default_profile_id"),
                zernio_default_accounts=args.get("default_accounts"),
                zernio_default_profiles=args.get("default_profiles"),
                zernio_webhook_secret=args.get("webhook_secret"),
                ig_user_id=args.get("ig_user_id"),
                ig_access_token=args.get("ig_access_token"),
            )
            if any(k in args for k in ("daily_target", "min_gap_minutes", "window_start_ist", "window_end_ist")):
                patch = {
                    **({"dailyTarget": args["daily_target"]} if args.get("daily_target") is not None else {}),
                    **({"minGapMinutes": args["min_gap_minutes"]} if args.get("min_gap_minutes") is not None else {}),
                    **({"windowStartIst": args["window_start_ist"]} if args.get("window_start_ist") else {}),
                    **({"windowEndIst": args["window_end_ist"]} if args.get("window_end_ist") else {}),
                }
                res["guardConfig"] = update_guard_config(patch)
            return res
        if act == "clear":
            return clear_secure_credentials()
        if act == "guard_config":
            patch = {
                **({"dailyTarget": args["daily_target"]} if args.get("daily_target") is not None else {}),
                **({"minGapMinutes": args["min_gap_minutes"]} if args.get("min_gap_minutes") is not None else {}),
                **({"windowStartIst": args["window_start_ist"]} if args.get("window_start_ist") else {}),
                **({"windowEndIst": args["window_end_ist"]} if args.get("window_end_ist") else {}),
            }
            cfg_now = update_guard_config(patch) if patch else get_guard_config()
            return {"guardConfig": cfg_now, "todayStats": get_ledger_stats_today()}
        status = get_credential_security_status(repo_dir=get_repo_root())
        status["guardConfig"] = get_guard_config()
        status["todayStats"] = get_ledger_stats_today()
        return status

    if name == "zernio_accounts_and_queues":
        act = str(args.get("action") or "list_accounts").strip()
        if act == "discover_accounts":
            return discover_and_bind_accounts()
        if act == "list_profiles":
            return list_profiles()
        if act == "get_profile":
            return get_profile(profile_id=args.get("profile_id"))
        if act == "create_profile":
            return create_profile(
                name=args.get("name", ""),
                description=args.get("description", ""),
                color=args.get("color", ""),
            )
        if act == "update_profile":
            return update_profile(
                profile_id=args.get("profile_id"),
                name=args.get("name", ""),
                description=args.get("description"),
                color=args.get("color"),
            )
        if act == "delete_profile":
            return delete_profile(profile_id=args.get("profile_id", ""))
        if act == "list_accounts":
            return list_accounts(
                platform=args.get("platform", ""),
                profile_id=args.get("profile_id", ""),
                status=args.get("status", ""),
                limit=int(args.get("limit", 50)),
                cursor=args.get("cursor", ""),
            )
        if act == "get_account":
            return get_account(account_id=args.get("account_id"))
        if act == "update_account":
            return update_account(
                account_id=args.get("account_id"),
                display_name=args.get("display_name", ""),
                username=args.get("username", ""),
            )
        if act == "delete_account":
            return delete_account(account_id=args.get("account_id", ""))
        if act == "move_account_profile":
            return move_account_profile(
                account_id=args.get("account_id", ""),
                profile_id=args.get("profile_id", ""),
            )
        if act == "create_connection":
            return create_connection(
                platform=args.get("platform", "instagram"),
                profile_id=args.get("profile_id"),
                login_method=args.get("login_method", ""),
                force_reauth=bool(args.get("force_reauth", False)),
                redirect_url=args.get("redirect_url", ""),
                phone_handoff=bool(args.get("phone_handoff", False)),
                reconnect_account_id=args.get("reconnect_account_id", ""),
            )
        if act == "get_connection":
            return get_connection(connection_id=args.get("connection_id", ""))
        if act == "list_connection_options":
            return list_connection_options(connection_id=args.get("connection_id", ""))
        if act == "complete_connection":
            return complete_connection(
                connection_id=args.get("connection_id", ""),
                selected_ids=args.get("selected_ids"),
            )
        if act == "list_connection_invites":
            return list_connection_invites(
                profile_id=args.get("profile_id", ""),
                limit=int(args.get("limit", 50)),
                cursor=args.get("cursor", ""),
            )
        if act == "create_connection_invite":
            return create_connection_invite(
                platform=args.get("platform", "instagram"),
                profile_id=args.get("profile_id"),
                login_method=args.get("login_method", ""),
            )
        if act == "list_destinations":
            return list_account_destinations(
                account_id=args.get("account_id"),
                refresh=bool(args.get("refresh", False)),
                limit=int(args.get("limit", 50)),
                cursor=args.get("cursor", ""),
            )
        if act == "create_youtube_playlist":
            return create_youtube_playlist(
                account_id=args.get("account_id"),
                name=args.get("name", ""),
                description=args.get("description", ""),
                privacy=args.get("privacy", "private"),
            )
        if act == "set_default_destination":
            return set_default_destination(
                account_id=args.get("account_id"),
                destination_id=args.get("destination_id", ""),
                name=args.get("name", ""),
            )
        if act == "get_youtube_captions":
            return get_youtube_captions(
                account_id=args.get("account_id"),
                video_id=args.get("video_id", ""),
                language=args.get("language", ""),
                fmt=args.get("fmt", "json"),
                refresh=bool(args.get("refresh", False)),
            )
        if act == "account_capabilities":
            return get_account_capabilities(account_id=args.get("account_id"))
        if act == "account_health":
            return get_account_health(account_id=args.get("account_id", ""), live_check=bool(args.get("live_check", False)))
        if act == "publishing_limits":
            return get_publishing_limits(account_id=args.get("account_id"))
        if act == "search_audio":
            return search_instagram_audio(
                account_id=args.get("account_id"),
                query=args.get("query", ""),
                audio_type=args.get("audio_type", "music"),
            )
        if act == "sound_details":
            return get_sound_details(
                account_id=args.get("account_id"),
                sound_id=args.get("sound_id", ""),
            )
        if act == "list_stories":
            return list_instagram_stories(account_id=args.get("account_id"))
        if act == "list_queues":
            return list_queues(profile_id=args.get("profile_id"), platform=args.get("platform", ""))
        if act == "create_queue":
            return create_queue(
                profile_id=args.get("profile_id"),
                platform=args.get("platform", ""),
                name=args.get("name", ""),
                timezone=args.get("timezone", "Asia/Kolkata"),
                slots=args.get("slots"),
            )
        if act == "update_queue":
            return update_queue(
                profile_id=args.get("profile_id"),
                platform=args.get("platform", ""),
                queue_id=args.get("queue_id", ""),
                name=args.get("name", ""),
                timezone=args.get("timezone", ""),
                slots=args.get("slots"),
            )
        if act == "delete_queue":
            return delete_queue(
                profile_id=args.get("profile_id"),
                platform=args.get("platform", ""),
                queue_id=args.get("queue_id", ""),
            )
        if act == "list_queue_slots":
            return list_queue_slots(
                profile_id=args.get("profile_id"),
                platform=args.get("platform", ""),
                queue_id=args.get("queue_id", ""),
                count=int(args.get("count", 10)),
            )
        if act == "next_queue_slot":
            return get_next_queue_slot(
                profile_id=args.get("profile_id"),
                platform=args.get("platform", ""),
                queue_id=args.get("queue_id", ""),
            )
        if act in ("setup_daily_queue", "setup_daily_10_queue"):
            return setup_daily_queue(
                profile_id=args.get("profile_id"),
                platform=args.get("platform", ""),
                name=args.get("name") or "sochwhatif-daily",
                timezone=args.get("timezone") or "Asia/Kolkata",
                slot_times=args.get("slot_times"),
            )
        if act == "daily_slots_plan":
            return compute_daily_slots_plan()
        if act == "search_hashtag":
            return search_instagram_hashtag(
                account_id=args.get("account_id"),
                hashtag=args.get("hashtag", ""),
                limit=int(args.get("limit", 20)),
            )
        if act == "lookup_profile":
            return lookup_profile(
                account_id=args.get("account_id"),
                username=args.get("username", ""),
                url=args.get("url", ""),
            )
        if act == "account_relationship":
            return get_account_relationship(
                account_id=args.get("account_id"),
                user_id=args.get("user_id", ""),
            )
        if act == "post_collaborators":
            return list_post_collaborators(
                account_id=args.get("account_id"),
                post_id=args.get("post_id", ""),
            )
        if act == "list_collabs":
            return list_collaboration_invites(account_id=args.get("account_id"))
        if act == "respond_collab":
            return respond_collaboration_invite(
                account_id=args.get("account_id"),
                media_id=args.get("media_id", ""),
                accept=bool(args.get("accept", True)),
            )
        if act == "get_messaging_profile":
            return get_messaging_profile(account_id=args.get("account_id"))
        if act == "update_messaging_profile":
            return update_messaging_profile(
                account_id=args.get("account_id"),
                ice_breakers=args.get("ice_breakers"),
                persistent_menu=args.get("persistent_menu"),
            )
        if act == "external_posts":
            return list_account_external_posts(
                account_id=args.get("account_id"),
                limit=int(args.get("limit", 25)),
                cursor=args.get("cursor", ""),
            )
        if act == "sync_external_posts":
            return sync_account_external_posts(
                account_id=args.get("account_id"),
                post_id=args.get("post_id", ""),
                url=args.get("url", ""),
            )
        raise ValueError(f"Unknown action for zernio_accounts_and_queues: {act}")

    if name == "zernio_publish_or_schedule":
        act = str(args.get("action") or "publish_or_schedule").strip()
        if act == "publish_video":
            return publish_video_via_zernio(
                video_dir=args.get("video_dir"),
                publish_pack_path=args.get("publish_pack_path"),
                project_path=args.get("project_path"),
                video_path=args.get("media_path"),
                cover_path=args.get("cover_path"),
                srt_path=args.get("srt_path"),
                platforms=args.get("platforms"),
                account_ids=args.get("account_ids"),
                profile_id=args.get("profile_id"),
                publish_now=bool(args.get("publish_now", False)),
                scheduled_for=args.get("scheduled_for"),
                timezone=args.get("timezone", "Asia/Kolkata"),
                auto_space_schedule=bool(args.get("auto_space_schedule", True)),
                bypass_safety_guard=bool(args.get("bypass_safety_guard", False)),
                is_draft=bool(args.get("is_draft", False)),
                is_trial=bool(args.get("is_trial", False)),
                upload_subtitles=bool(args.get("upload_subtitles", False)),
                auto_first_comment=bool(args.get("auto_first_comment", False)),
                mark_published_in_ledger=bool(args.get("mark_published_in_ledger", True)),
                sync_git=bool(args.get("sync_git", False)),
                instagram_options=args.get("instagram_options"),
                youtube_options=args.get("youtube_options"),
            )
        if act in ("publish_or_schedule", "validate_post"):
            return publish_or_schedule_post(
                account_id=args.get("account_id"),
                profile_id=args.get("profile_id"),
                platform=args.get("platform", "instagram"),
                additional_platforms=args.get("additional_platforms"),
                content=args.get("content", ""),
                title=args.get("title", ""),
                hashtags=args.get("hashtags"),
                tags=args.get("tags"),
                media_path=args.get("media_path"),
                media_paths=args.get("media_paths"),
                media_url=args.get("media_url"),
                media_urls=args.get("media_urls"),
                cover_path=args.get("cover_path"),
                cover_url=args.get("cover_url"),
                alt_text=args.get("alt_text", ""),
                subtitles=args.get("subtitles"),
                publish_now=bool(args.get("publish_now", False)),
                scheduled_for=args.get("scheduled_for"),
                timezone=args.get("timezone", "Asia/Kolkata"),
                queued_from_profile=args.get("queued_from_profile"),
                queue_id=args.get("queue_id"),
                is_draft=bool(args.get("is_draft", False)),
                requires_approval=bool(args.get("requires_approval", False)),
                validate_only=(act == "validate_post"),
                auto_space_schedule=bool(args.get("auto_space_schedule", False)),
                bypass_safety_guard=bool(args.get("bypass_safety_guard", False)),
                song_name=args.get("song_name"),
                is_trial=bool(args.get("is_trial", False)),
                instagram_options=args.get("instagram_options"),
                youtube_options=args.get("youtube_options"),
            )
        if act == "list_posts":
            return list_posts(
                account_id=args.get("account_id", ""),
                profile_id=args.get("profile_id", ""),
                status=args.get("status", ""),
                platform=args.get("platform", ""),
                limit=int(args.get("limit", 25)),
                cursor=args.get("cursor", ""),
                include=args.get("include", "platformOptions"),
            )
        if act == "get_post":
            return get_post(post_id=args.get("post_id", ""), include=args.get("include", "platformOptions"))
        if act == "update_post":
            return update_post(
                post_id=args.get("post_id", ""),
                content=args.get("content"),
                title=args.get("title"),
                scheduled_for=args.get("scheduled_for"),
                timezone=args.get("timezone"),
                hashtags=args.get("hashtags"),
                is_draft=args.get("is_draft"),
            )
        if act == "edit_published_post":
            return edit_published_post(
                post_id=args.get("post_id", ""),
                platform=args.get("platform", "youtube"),
                account_id=args.get("account_id"),
                content=args.get("content"),
                youtube_options=args.get("youtube_options"),
                thumbnail_url=args.get("cover_url"),
                wait=bool(args.get("wait", True)),
                sync_git=bool(args.get("sync_git", False)),
            )
        if act == "edit_youtube_video":
            return edit_youtube_video(
                account_id=args.get("account_id"),
                video_id=args.get("video_id", ""),
                content=args.get("content"),
                title=args.get("title"),
                tags=args.get("tags"),
                youtube_options=args.get("youtube_options"),
                cover_path=args.get("cover_path"),
                srt_path=args.get("srt_path"),
                srt_language=args.get("srt_language", "hi"),
                wait=bool(args.get("wait", True)),
                sync_git=bool(args.get("sync_git", False)),
            )
        if act == "hide_post":
            return hide_post(post_id=args.get("post_id", ""))
        if act == "pin_post":
            return pin_post(
                post_id=args.get("post_id", ""),
                platform=args.get("platform", "facebook"),
                account_id=args.get("account_id", ""),
                pin=bool(args.get("pin", True)),
            )
        if act == "get_post_logs":
            return get_post_logs(post_id=args.get("post_id", ""))
        if act == "get_job":
            return get_job_status(job_id=args.get("job_id", ""))
        if act == "update_recycling":
            return update_post_recycling(
                post_id=args.get("post_id", ""),
                enabled=bool(args.get("recycle_enabled", True)),
                interval_days=int(args.get("interval_days", 30)),
                max_repeats=int(args.get("max_repeats", 3)),
                queue_id=args.get("queue_id", ""),
            )
        if act == "stop_recycling":
            return stop_post_recycling(post_id=args.get("post_id", ""))
        if act == "review_post":
            return review_post(
                post_id=args.get("post_id", ""),
                decision=args.get("decision", "approve"),
                note=args.get("note", ""),
            )
        if act == "get_poll":
            return get_post_poll(post_id=args.get("post_id", ""))
        if act == "toggle_comments":
            return update_post_comment_settings(
                post_id=args.get("post_id", ""),
                enabled=bool(args.get("comments_enabled", True)),
            )
        if act == "retry_post":
            return retry_post(post_id=args.get("post_id", ""), wait=bool(args.get("wait", True)))
        if act == "unpublish_or_delete":
            return delete_or_unpublish_post(post_id=args.get("post_id", ""), platform=args.get("platform", ""))
        if act == "prepare_media":
            return prepare_media(url=args.get("media_url", ""), target=args.get("platform", "instagram"), wait=bool(args.get("wait", True)))
        if act == "validate_media":
            return validate_media_url(url=args.get("media_url", ""))
        raise ValueError(f"Unknown action for zernio_publish_or_schedule: {act}")

    if name == "zernio_analytics":
        return get_zernio_analytics(
            action=args.get("action", "post_metrics"),
            account_id=args.get("account_id", ""),
            profile_id=args.get("profile_id", ""),
            platform=args.get("platform", ""),
            post_id=args.get("post_id", ""),
            platform_post_id=args.get("platform_post_id", ""),
            story_id=args.get("story_id", ""),
            from_date=args.get("from_date", ""),
            to_date=args.get("to_date", ""),
            period=args.get("period", "30d"),
            granularity=args.get("granularity", "day"),
            group_by=args.get("group_by", ""),
            breakdown=args.get("breakdown", ""),
            metrics=args.get("metrics", ""),
            sort=args.get("sort", ""),
            include=args.get("include", ""),
            sync_status=args.get("sync_status", ""),
            origin=args.get("origin", ""),
            entity=args.get("entity", "posts"),
            limit=int(args.get("limit", 50)),
            cursor=args.get("cursor", ""),
            record_snapshot=bool(args.get("record_snapshot", True)),
            canonical_key=args.get("canonical_key", ""),
        )

    if name == "zernio_inbox_and_comments":
        return handle_zernio_inbox(
            action=args["action"],
            account_id=args.get("account_id", ""),
            profile_id=args.get("profile_id", ""),
            platform=args.get("platform", "instagram"),
            post_id=args.get("post_id", ""),
            comment_id=args.get("comment_id", ""),
            conversation_id=args.get("conversation_id", ""),
            mention_id=args.get("mention_id", ""),
            message=args.get("message", ""),
            media_urls=args.get("media_urls"),
            attachment_url=args.get("attachment_url", ""),
            buttons=args.get("buttons"),
            quick_replies=args.get("quick_replies"),
            sticker=args.get("sticker", ""),
            shared_media_id=args.get("shared_media_id", ""),
            message_tag=args.get("message_tag", ""),
            to=args.get("to", ""),
            to_username=args.get("to_username", ""),
            hidden=args.get("hidden"),
            liked=args.get("liked"),
            moderation_status=args.get("moderation_status", ""),
            ban_author=bool(args.get("ban_author", False)),
            query_text=args.get("query_text", ""),
            thread_action=args.get("thread_action", ""),
            target_app_id=args.get("target_app_id", ""),
            limit=int(args.get("limit", 25)),
            cursor=args.get("cursor", ""),
        )

    if name == "zernio_automations_and_webhooks":
        act = args["action"]
        if act == "verify_webhook_signature":
            return verify_zernio_webhook_signature(
                headers=args.get("headers") or {},
                raw_body=args.get("raw_body") or "",
            )
        return handle_zernio_automations_and_webhooks(
            action=act,
            account_id=args.get("account_id", ""),
            profile_id=args.get("profile_id", ""),
            automation_id=args.get("automation_id", ""),
            workflow_id=args.get("workflow_id", ""),
            webhook_id=args.get("webhook_id", ""),
            delivery_id=args.get("delivery_id", ""),
            template_id=args.get("template_id", ""),
            kind=args.get("kind", "comment"),
            name=args.get("name", ""),
            trigger=args.get("trigger", "comment"),
            graph=args.get("graph"),
            platform_post_id=args.get("platform_post_id", ""),
            keywords=args.get("keywords"),
            match_mode=args.get("match_mode", "word"),
            dm_message=args.get("dm_message", ""),
            comment_reply=args.get("comment_reply", ""),
            public_reply_policy=args.get("public_reply_policy", "after_dm"),
            repeat_policy=args.get("repeat_policy"),
            follow_gate=args.get("follow_gate"),
            is_active=args.get("is_active"),
            nodes=args.get("nodes"),
            edges=args.get("edges"),
            webhook_url=args.get("webhook_url", ""),
            webhook_events=args.get("webhook_events"),
            limit=int(args.get("limit", 50)),
            cursor=args.get("cursor", ""),
        )

    if name in _BUNDLED_FLOW_NAMES:
        return call_bundled_flow_tool(name, args)

    raise ValueError(f"Unknown tool: {name}")


def _read_message():
    """Read either newline-delimited JSON-RPC or Content-Length framed JSON-RPC."""
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None, False
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = sys.stdin.buffer.readline()
                if not hdr or hdr.strip() == b"":
                    break
            body = sys.stdin.buffer.read(length)
            return json.loads(body.decode("utf-8")), True
        return json.loads(stripped.decode("utf-8")), False


def _write_message(payload: dict, framed: bool):
    """Write JSON-RPC response in matching framing mode."""
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if framed:
        sys.stdout.buffer.write(f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)
    else:
        sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


def serve():
    """Run the MCP stdio loop (or --call-tool single invocation)."""
    if len(sys.argv) >= 3 and sys.argv[1] == "--call-tool":
        t_name = sys.argv[2]
        raw_stdin = sys.stdin.read().strip()
        t_args = json.loads(raw_stdin) if raw_stdin else {}
        out = handle_tool_call(t_name, t_args)
        print(json.dumps(out, ensure_ascii=False))
        return

    while True:
        msg, framed = _read_message()
        if msg is None:
            break

        msg_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}

        if msg_id is None:
            continue

        try:
            notify_tools_changed = False
            if method == "initialize":
                result = {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": True}},
                    "serverInfo": {"name": "shortvideo-mcp", "version": __version__},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                if _disk_code_changed():
                    _refresh_tools_from_disk()
                result = {"tools": TOOLS}
            elif method == "tools/call":
                t_name = params.get("name", "")
                t_args = params.get("arguments") or {}
                out = handle_tool_call(t_name, t_args)
                if t_name == "shortvideo_update_repository" and isinstance(out, dict) and out.get("updated"):
                    notify_tools_changed = True
                if isinstance(out, dict) and isinstance(out.get("content"), list):
                    result = {
                        "content": out["content"],
                        "isError": bool(out.get("isError", False)),
                    }
                else:
                    result = {
                        "content": [{"type": "text", "text": json.dumps(out, indent=2, ensure_ascii=False)}],
                        "isError": False,
                    }
            else:
                _write_message(
                    {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}},
                    framed,
                )
                continue

            _write_message({"jsonrpc": "2.0", "id": msg_id, "result": result}, framed)
            if notify_tools_changed:
                _write_message({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}, framed)
        except Exception as exc:
            if method == "tools/call":
                _write_message(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
                    },
                    framed,
                )
            else:
                _write_message(
                    {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32000, "message": str(exc)}},
                    framed,
                )


if __name__ == "__main__":
    serve()
