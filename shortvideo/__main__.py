"""CLI entrypoint for ShortVideo (rules, audio, storyboard, render, research, publishing)."""

import argparse
import getpass
import hmac
import html
import http.server
import json
import secrets
import shutil
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__
from .audio_analysis import (
    align_phrases_to_audio,
    detect_speech_segments,
    load_caption_phrases,
    split_script_into_phrases,
    tighten_pauses,
)
from .comment_miner import mine_comments
from .channel_compliance_audit import audit_channel_compliance
from .script_fact_check import audit_script_loop
from .google_flow_bridge import generate_scenes_gemini_api, inspect_bundled_flow_extension, load_plan_dict, prepare_flow_job, sync_flow_media
from .hook_retention_scoring import HOOK_FORMULAS, analyze_retention, calculate_social_metrics, lint_packaging, rank_outliers, score_hooks, score_script
from .published_history import check_topic_duplicate, list_published_videos, mark_video_published, sync_ledger_to_github
from .ad_suitability_check import check_ad_suitability
from .video_pipeline import finish_video, inspect_video_state, prep_video, save_video_checkpoint
from .video_renderer import build_video, validate_project
from .web_research import deep_research_topic
from .scroll_stop_audit import check_scroll_stop
from .social_seo import build_multiplatform_seo_pack
from .storyboard_planner import DEFAULT_WATERMARK, build_continuity_plan, build_project_scaffold, get_playbook
from .topic_discovery import discover_topics
from .scene_continuity import check_visual_continuity
from .updater import GITHUB_REPO_URL, check_for_updates, update_repository
from .voiceover_tts import format_storytelling_script, generate_cartesia_voiceover
from .watermark_remover import batch_clean_watermarks
from .word_timing_sync import sync_phrases_with_groq
from .zernio_safety_guard import compute_daily_slots_plan, get_guard_config, get_ledger_stats_today, update_guard_config
from .zernio_security import clear_secure_credentials, get_credential_security_status, save_secure_credentials
from .zernio_service import (
    create_connection,
    create_youtube_playlist,
    delete_account,
    discover_and_bind_accounts,
    edit_published_post,
    edit_youtube_video,
    get_account_health,
    get_publishing_limits,
    get_youtube_captions,
    get_zernio_analytics,
    handle_zernio_inbox,
    hide_post,
    list_account_destinations,
    list_accounts,
    list_profiles,
    list_queues,
    pin_post,
    publish_video_via_zernio,
    publish_or_schedule_post,
    set_default_destination,
    setup_daily_queue,
    verify_auth_and_usage,
)


def main():
    parser = argparse.ArgumentParser(prog="shortvideo", description="ShortVideo Clean Sequential 2D Comic Reel Studio CLI")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("rules", help="Print the clean sequential production rules playbook and master style_lock JSON")

    p_ana = sub.add_parser("analyze-audio", help="Extract duration and speech segments from voiceover audio")
    p_ana.add_argument("--audio", required=True)
    p_ana.add_argument("--noise-db", default="-35dB")
    p_ana.add_argument("--min-silence", type=float, default=0.15)
    p_ana.add_argument("--out")

    p_tig = sub.add_parser("trim-silences", help="Compress long silence pauses in voiceover for tighter pacing")
    p_tig.add_argument("--audio", required=True)
    p_tig.add_argument("--out", required=True)
    p_tig.add_argument("--max-pause", type=float, default=0.20)
    p_tig.add_argument("--noise-db", default="-35dB")
    p_tig.add_argument("--min-silence", type=float, default=0.22)

    p_plan = sub.add_parser("plan-storyboard", help="Generate a locked-world, frame-to-frame chained keyframe storyboard plan")
    p_plan.add_argument("--audio", required=True)
    p_plan.add_argument("--world", action="append", dest="worlds", help="Locked world description (pass 2-3 times)")
    p_plan.add_argument("--frame-sec", type=float, default=1.65, help="Target seconds per frame (1.2-2.5 medium comprehension pacing, default 1.65)")
    p_plan.add_argument("--script", default=None, help="Optional script text file to lock beats strictly to spoken sentences")
    p_plan.add_argument("--captions", default=None, help="Optional .srt/.vtt/.json transcript for exact phrase timestamps")
    p_plan.add_argument("--narrative-mode", default="auto", help="Narrative structure ('auto' or domino_cascade/countdown_clock/myth_vs_reality/parallel_worlds/case_investigation)")
    p_plan.add_argument("--trigger", action="append", dest="triggers", help="Explicit trigger keyword/entity to force a dedicated visual cut on onset (repeatable)")
    p_plan.add_argument("--seed", default=None, help="Optional topic seed for non-repeating preset selection")
    p_plan.add_argument("--out")

    p_scaf = sub.add_parser("create-project", help="Create a 1.2s-2.5s medium-paced sequential project.json aligned to voiceover audio")
    p_scaf.add_argument("--audio", required=True)
    p_scaf.add_argument("--scenes-dir", required=True)
    p_scaf.add_argument("--line1", default="Hook Line One")
    p_scaf.add_argument("--line2", default="Hook Line Two")
    p_scaf.add_argument("--watermark", default=DEFAULT_WATERMARK)
    p_scaf.add_argument("--frame-sec", type=float, default=1.65, help="Target seconds per frame (1.2-2.5 medium comprehension pacing, default 1.65)")
    p_scaf.add_argument("--plan", default=None, help="Optional continuity_plan.json to lock exact scenes and aligned_phrases")
    p_scaf.add_argument("--script", default=None, help="Optional script text file to align captions and scene cuts")
    p_scaf.add_argument("--captions", default=None, help="Optional .srt/.vtt/.json transcript file")
    p_scaf.add_argument("--voice-fx", default="auto", help="Voice EQ preset ('auto', 'clarity', 'broadcast', 'warm_story', 'compress', 'bass', 'radio', 'none')")
    p_scaf.add_argument("--layout-theme", default="auto", help="Visual layout ('auto', 'cinema_dark', 'slate_editorial', 'paper_comic', 'noir_gold', 'full_bleed_panel')")
    p_scaf.add_argument("--caption-style", default="auto", help="Borderless caption style ('auto', 'yellow_white', 'cyan_white', 'mint_white', 'amber_white')")
    p_scaf.add_argument("--bgm-mood", default="auto", help="BGM mood ('auto', 'suspense_piano', 'urgent_pulse', 'cosmic_ambient', 'clockwork_mystery', 'dramatic_orchestral')")
    p_scaf.add_argument("--narrative-mode", default="auto", help="Narrative mode ('auto' or specific mode)")
    p_scaf.add_argument("--kicker", default=None, help="Optional small top kicker pill label above header")
    p_scaf.add_argument("--auto-sfx", action=argparse.BooleanOptionalAction, default=True, help="Enable restrained procedural micro-SFX (default true)")
    p_scaf.add_argument("--no-duck", action="store_true", help="Disable sidechain BGM ducking during voiceover")
    p_scaf.add_argument("--encoder", default="auto", help="H.264 encoder ('auto' or 'libx264')")
    p_scaf.add_argument("--clean-badge", action=argparse.BooleanOptionalAction, default=True, help="Clean bottom-right corner AI sparkle badge (default true)")
    p_scaf.add_argument("--motion-mode", choices=["still", "subtle_drift"], default="subtle_drift", help="Motion mode ('subtle_drift' smooth panel-only Ken-Burns drift default, or 'still' static concat)")
    p_scaf.add_argument("--quality", choices=["720p", "1080p", "1080p_hq", "2k", "4k"], default="2k", help="Output resolution preset (default '2k' = 1440x2560)")
    p_scaf.add_argument("--fps", type=int, default=60, help="Frame rate (default 60)")
    p_scaf.add_argument("--bgm", default=None, help="Optional custom BGM wav/mp3 path")
    p_scaf.add_argument("--topic", default=None, help="Optional full topic prompt for packaging SEO & ledger tracking")
    p_scaf.add_argument("--canonical-key", default=None, help="Optional persistent canonical duplicate key")
    p_scaf.add_argument("--out", required=True)

    p_val = sub.add_parser("validate-project", help="Validate project.json before rendering")
    p_val.add_argument("--config", required=True)

    p_ren = sub.add_parser("render-video", help="Render mobile-safe 9:16 2K 60fps MP4 from project.json (defaults to Download/ShortVideos)")
    p_ren.add_argument("--config", required=True)
    p_ren.add_argument("--output", default=None, help="Output MP4 file path (omit or pass filename to save in /sdcard/Download/ShortVideos/)")
    p_ren.add_argument("--quality", choices=["720p", "1080p", "1080p_hq", "2k", "4k"], default=None, help="Optional resolution override (default project/2k)")
    p_ren.add_argument("--fps", type=int, default=None, help="Optional FPS override (default project/60)")
    p_ren.add_argument("--max-duration", type=float, default=None)
    p_ren.add_argument("--clean-badge", action="store_true", help="Remove corner AI sparkle watermarks on render")

    p_fprep = sub.add_parser("build-flow-prompts", help="Build ready-to-dispatch Google Flow image prompt payloads from continuity_plan.json")
    p_fprep.add_argument("--plan", required=True)
    p_fprep.add_argument("--project-id", default=None)
    p_fprep.add_argument("--out", default=None)

    p_fsync = sub.add_parser("import-flow-scenes", help="Validate, number, and move ~/flow-media downloads into scenes/ safely")
    p_fsync.add_argument("--scenes-dir", required=True)
    p_fsync.add_argument("--flow-dir", default=None)
    p_fsync.add_argument("--start-index", type=int, default=1)
    p_fsync.add_argument("--archive-dir", default=None)
    p_fsync.add_argument("--expected-count", type=int, default=None)
    p_fsync.add_argument("--plan", default=None, help="Optional continuity_plan.json to verify prompt/slug filename ordering")
    p_fsync.add_argument("--strict-conflicts", action="store_true", help="Abort sync if any duplicate suffix or manifest conflict is found")
    p_fsync.add_argument("--clean-badge", action="store_true", help="Clean faint corner AI sparkle badge during sync")
    p_fsync.add_argument("--keep-source", action="store_true")

    p_hooks = sub.add_parser("score-hooks", help="Score EN/Hinglish opening hooks against 21 viral hook formulas")
    p_hooks.add_argument("--hook", action="append", dest="hooks", help="Hook line to score (pass multiple times)")
    p_hooks.add_argument("--file", default=None, help="Text file with one hook per line")
    p_hooks.add_argument("--mode", choices=["shorts", "long"], default="shorts")
    p_hooks.add_argument("--closing", default=None, help="Optional final line to verify seamless loop handoff back into hook")
    p_hooks.add_argument("--header", default=None, help="Optional Top Header text to verify 3-component non-duplication")
    p_hooks.add_argument("--visual-prompt", default=None, help="Optional Scene 1 visual prompt")
    p_hooks.add_argument("--list-formulas", action="store_true")

    p_script = sub.add_parser("score-script", help="Audit full narration script for tight high-retention Shorts (28-55s sweet spot / flex 25-66s, 7-yr-old simple Hindi, re-hooks, infinite loop)")
    p_script.add_argument("--script", required=True, help="Script file path or inline script text")
    p_script.add_argument("--wpm", type=float, default=170.0)
    p_script.add_argument("--closing", default=None, help="Optional closing line override")
    p_script.add_argument("--mode", choices=["shorts", "long"], default="shorts")

    p_top = sub.add_parser("find-topics", help="Autonomously find & rank Categorized / Trending-Hybrid / Evergreen / Outlier What-If topics")
    p_top.add_argument("--mode", choices=["auto", "categorized", "trending", "evergreen", "outliers", "comments"], default="auto")
    p_top.add_argument("--geo", default="IN", help="Google Trends primary country code (default IN; also checks US/GB)")
    p_top.add_argument("--count", type=int, default=5)
    p_top.add_argument("--per-category", type=int, default=None, help="Topics per category in categorized mode (e.g. 10)")
    p_top.add_argument("--category", action="append", dest="categories", help="Optional category filter (repeatable)")
    p_top.add_argument("--no-cooldown", action="store_true", help="Do not rotate out recently suggested topics from earlier chats")
    p_top.add_argument("--no-record", action="store_true", help="Do not save returned suggestions into cooldown ring-buffer")
    p_top.add_argument("--projects-dir", default=None, help="Optional folder of prior *_project dirs to avoid repeats")
    p_top.add_argument("--outliers-json", default=None, help="Optional collected competitor videos JSON")
    p_top.add_argument("--comments-json", default=None, help="Optional viewer comments .json/.csv/.txt to mine AUDIENCE_DEMAND topics")
    p_top.add_argument("--topic", default=None, help="Optional explicit user topic to evaluate instead of auto-discovering")
    p_top.add_argument("--offline", action="store_true", help="Skip live network trend fetches and use local curated bank only")

    p_fc = sub.add_parser("fact-check", help="Run 50+ source consensus web audit + retention self-correction loop gate")
    p_fc.add_argument("--script", required=True, help="Script file path or inline script text")
    p_fc.add_argument("--topic", default=None, help="Optional topic premise for cross-check")
    p_fc.add_argument("--iteration", type=int, default=1)
    p_fc.add_argument("--max-iterations", type=int, default=4)
    p_fc.add_argument("--wpm", type=float, default=170.0)
    p_fc.add_argument("--closing", default=None)
    p_fc.add_argument("--min-sources", type=int, default=50)
    p_fc.add_argument("--dossier", default=None, help="Optional research_dossier.json path")
    p_fc.add_argument("--offline", action="store_true")

    p_rs = sub.add_parser("research-topic", help="Run real-time 50+ source multi-engine deep web research anchored to today's date")
    p_rs.add_argument("--topic", required=True, help="Topic or question to research")
    p_rs.add_argument("--min-sources", type=int, default=50)
    p_rs.add_argument("--max-pages", type=int, default=28)
    p_rs.add_argument("--geo", default="IN")
    p_rs.add_argument("--out", default=None, help="Optional JSON dossier output path")

    p_pkg = sub.add_parser("check-title-fit", help="Check video Title + Top Header + IG/FB captions compatibility")
    p_pkg.add_argument("--title", required=True)
    p_pkg.add_argument("--header", default=None)
    p_pkg.add_argument("--caption-ig", default=None)
    p_pkg.add_argument("--caption-fb", default=None)

    p_seo = sub.add_parser("generate-seo-pack", help="Generate & lint multi-platform YouTube Shorts + IG Reels + FB Reels SEO bundle")
    p_seo.add_argument("--config", default=None, help="Optional video project.json")
    p_seo.add_argument("--topic", default=None)
    p_seo.add_argument("--title", default=None)
    p_seo.add_argument("--script", default=None, help="Optional script text or file path")
    p_seo.add_argument("--caption-ig", default=None, help="Optional custom Instagram caption to lint")
    p_seo.add_argument("--caption-fb", default=None, help="Optional custom Facebook caption to lint")
    p_seo.add_argument("--target-keyword", action="append", dest="target_keywords", help="Optional target SEO keyword (repeatable)")
    p_seo.add_argument("--out", default=None)

    p_smm = sub.add_parser("social-metrics", help="Analyze IG/YT/FB engagement rate, save/share rates & CTR from JSON")
    p_smm.add_argument("--json", required=True, help="JSON file containing list of post metrics")
    p_smm.add_argument("--no-memory", action="store_true")

    p_ret = sub.add_parser("analyze-retention", help="Analyze YouTube Studio retention CSV export for Hook Leak, Cliffs & Slide")
    p_ret.add_argument("--csv", required=True)
    p_ret.add_argument("--transcript", default=None)
    p_ret.add_argument("--duration", type=float, default=None)
    p_ret.add_argument("--long", action="store_true", help="Use 30s long-form hook cutoff instead of 5s Shorts cutoff")

    p_out = sub.add_parser("rank-outliers", help="Rank collected niche videos by channel-median multiple")
    p_out.add_argument("--json", required=True)
    p_out.add_argument("--min", type=float, default=1.5)

    p_cwm = sub.add_parser("clean-watermarks", help="Detect & remove corner AI sparkle watermarks in a directory via multi-shape NCC + reverse alpha")
    p_cwm.add_argument("--dir", required=True, help="Directory of PNG/JPG images")
    p_cwm.add_argument("--threshold", type=float, default=0.43)
    p_cwm.add_argument("--dry-run", action="store_true")

    p_aud = sub.add_parser("audit-channel", help="Run YPP 10-video diversity, Reused-content overlap & monetization compliance audit")
    p_aud.add_argument("--config", required=True, help="Path to project.json")
    p_aud.add_argument("--projects-dir", default=None, help="Optional parent folder containing past *_project directories")
    p_aud.add_argument("--ref", action="append", dest="refs", help="Optional competitor/source transcript file or text to test Reused overlap")

    p_voi = sub.add_parser("generate-voice", help="Generate expressive phrase-timed Cartesia AI narration WAV + aligned phrases JSON")
    p_voi.add_argument("--script", required=True, help="Script text file path or inline text")
    p_voi.add_argument("--out", required=True, help="Output WAV path")
    p_voi.add_argument("--out-phrases", default=None, help="Optional path to save sample-accurate aligned phrases JSON")
    p_voi.add_argument("--out-vtt", default=None, help="Optional path to save 1-word-per-cue 3-digit ms WebVTT")
    p_voi.add_argument("--voice-id", default=None, help="Cartesia voice UUID (defaults to Hindi Rohan)")
    p_voi.add_argument("--language", default="hi")
    p_voi.add_argument("--style", default="storyteller", choices=["storyteller", "urgent", "mysterious", "dramatic", "documentary"])
    p_voi.add_argument("--model-id", default="sonic-3.6")
    p_voi.add_argument("--no-continuous", action="store_true", help="Use phrase-by-phrase synthesis instead of continuous full-context prosody")
    p_voi.add_argument("--no-groq-sync", action="store_true", help="Disable Groq Whisper 3-digit ms word alignment")
    p_voi.add_argument("--api-key", default=None, help="Cartesia API key (or set CARTESIA_API_KEY env var)")

    p_ws = sub.add_parser("sync-words", help="Generate 3-digit ms 1-word-per-cue WebVTT + aligned phrases.json via Groq Whisper STT")
    p_ws.add_argument("--audio", required=True, help="Input WAV or MP3 audio path")
    p_ws.add_argument("--script", default=None, help="Optional script file path or inline text to preserve exact spelling")
    p_ws.add_argument("--phrases", default=None, help="Optional existing phrases.json/.srt/.vtt")
    p_ws.add_argument("--out-vtt", default=None, help="Output WebVTT path (defaults to word_timings.vtt beside audio)")
    p_ws.add_argument("--out-phrases", default=None, help="Optional synced phrases JSON output path")
    p_ws.add_argument("--api-key", default=None, help="Optional Groq API key (defaults to GROQ_API_KEY / ~/.bashrc)")

    p_vf = sub.add_parser("voice-format", help="Preview cleaned natural punctuation / Sonic-3.6 narration text for a script")
    p_vf.add_argument("--script", required=True, help="Script file path or inline text")
    p_vf.add_argument("--style", default="storyteller", choices=["storyteller", "urgent", "mysterious", "dramatic", "documentary"])
    p_vf.add_argument("--model-id", default="sonic-3.6")

    p_ep = sub.add_parser("video-progress", help="Inspect or update checkpoint/resume state inside an video directory")
    p_ep.add_argument("--dir", required=True, help="Video directory path")
    p_ep.add_argument("--mark-stage", default=None, help="Optional stage name to checkpoint as done")

    p_gs = sub.add_parser("generate-scenes-gemini", help="Headless Gemini API scene generator fallback from continuity_plan.json")
    p_gs.add_argument("--plan", required=True)
    p_gs.add_argument("--scenes-dir", required=True)
    p_gs.add_argument("--model", default="gemini-nano-banana-2.1")
    p_gs.add_argument("--api-key", default=None)

    p_ads = sub.add_parser("check-ad-safety", help="Scan script + title/header for YouTube Yellow-Icon ad-suitability triggers & EDSA framing")
    p_ads.add_argument("--script", default=None, help="Script file path or inline script text")
    p_ads.add_argument("--title", default=None)
    p_ads.add_argument("--header", default=None)
    p_ads.add_argument("--config", default=None, help="Optional project.json path")

    p_vc = sub.add_parser("check-scene-colors", help="Audit dHash similarity, 32-bin RGB palette drift, and optionally FFmpeg-harmonize scenes")
    p_vc.add_argument("--scenes-dir", default=None)
    p_vc.add_argument("--config", default=None)
    p_vc.add_argument("--harmonize", action="store_true", help="Apply FFmpeg eq brightness/contrast/saturation normalization to outlier scenes")
    p_vc.add_argument("--out-dir", default=None)
    p_vc.add_argument("--in-place", action="store_true")

    p_ss = sub.add_parser("check-first-frame", help="Simulate 0.5s scroll-stop saliency, WCAG header contrast, and Dark/Light UI readability")
    p_ss.add_argument("--config", default=None)
    p_ss.add_argument("--image", default=None, help="Optional Scene 1 or Cover image path")
    p_ss.add_argument("--line1", default=None)
    p_ss.add_argument("--line2", default=None)
    p_ss.add_argument("--theme", default="cinema_dark")

    p_mc = sub.add_parser("mine-comments", help="Harvest viewer questions, Part-2 demand & objections into ranked What-If topics")
    p_mc.add_argument("--file", default=None, help="Comments .json/.csv/.txt file")
    p_mc.add_argument("--video-id", default=None, help="Optional YouTube video ID or URL (uses YOUTUBE_API_KEY or zero-key yt-dlp fallback)")
    p_mc.add_argument("--api-key", default=None)
    p_mc.add_argument("--max-results", type=int, default=50)
    p_mc.add_argument("--top", type=int, default=10)

    p_mp = sub.add_parser("mark-published", help="Mark a video as uploaded/published across Instagram, YouTube & Facebook and sync GitHub ledger ([skip ci])")
    p_mp.add_argument("--topic", default=None, help="Topic text (omit to auto-mark latest rendered video)")
    p_mp.add_argument("--title", default=None, help="Video title override")
    p_mp.add_argument("--key", default=None, help="Explicit canonical_key")
    p_mp.add_argument("--config", default=None, help="Optional project.json path")
    p_mp.add_argument("--platforms", default="instagram,youtube,facebook", help="Comma-separated platforms (default: instagram,youtube,facebook)")
    p_mp.add_argument("--instagram-url", default=None)
    p_mp.add_argument("--youtube-url", default=None)
    p_mp.add_argument("--facebook-url", default=None)
    p_mp.add_argument("--notes", default=None)
    p_mp.add_argument("--no-push", action="store_true", help="Update ledger locally without git push")

    p_lg = sub.add_parser("list-published", help="List tracked built/rendered and published videos from cross-platform persistent memory")
    p_lg.add_argument("--status", default="all", choices=["all", "published", "rendered", "archived"])
    p_lg.add_argument("--no-scripts", action="store_true", help="Omit full script_text from output")

    p_cd = sub.add_parser("check-duplicate", help="Check if a Hinglish/Hindi/English topic overlaps a previously published video")
    p_cd.add_argument("topic", help="Candidate topic text")
    p_cd.add_argument("--title", default="", help="Optional candidate title")

    p_sm = sub.add_parser("sync-memory", help="Sync merged persistent published ledger to GitHub ([skip ci], no version bump)")
    p_sm.add_argument("--no-push", action="store_true")

    p_pe = sub.add_parser("prepare-video", help="One-shot duplicate guard + fact-check + Rohan TTS + plan + strict-2D Flow batch jobs")
    p_pe.add_argument("--dir", required=True)
    p_pe.add_argument("--topic", required=True)
    p_pe.add_argument("--script", required=True, help="Script text or file path")
    p_pe.add_argument("--line1", default=None)
    p_pe.add_argument("--line2", default=None)
    p_pe.add_argument("--world", action="append", dest="worlds")
    p_pe.add_argument("--project-id", default=None)
    p_pe.add_argument("--batch-size", "--safe-batch-size", dest="batch_size", type=int, default=10)
    p_pe.add_argument("--frame-sec", "--target-frame-sec", dest="frame_sec", type=float, default=1.65)
    p_pe.add_argument("--min-sources", dest="min_sources", type=int, default=50)
    p_pe.add_argument("--audio", default=None)
    p_pe.add_argument("--phrases", default=None)
    p_pe.add_argument("--no-web", action="store_true")

    p_fe = sub.add_parser("finish-video", help="One-shot Flow sync + dual badge clean + 2D QA + project config + validate + 2K render")
    p_fe.add_argument("--dir", required=True)
    p_fe.add_argument("--line1", default=None)
    p_fe.add_argument("--line2", default=None)
    p_fe.add_argument("--flow-dir", default=None)
    p_fe.add_argument("--expected-count", type=int, default=None)
    p_fe.add_argument("--quality", default="2k")
    p_fe.add_argument("--fps", type=int, default=60)
    p_fe.add_argument("--output", default=None)

    p_cu = sub.add_parser("check-update", help="Check installed ShortVideo version vs official GitHub repository")
    p_cu.add_argument("--branch", default="main")
    p_cu.add_argument("--offline", action="store_true", help="Inspect local repo only without querying GitHub")

    p_up = sub.add_parser("update", help="Pull latest ShortVideo from GitHub, preserve memory, and reinstall skills/MCP/CLI")
    p_up.add_argument("--branch", default="main")
    p_up.add_argument("-y", "--yes", action="store_true", help="Confirm applying the update without interactive prompt")
    p_up.add_argument("--no-reinstall", action="store_true", help="Pull git only without running install.py")
    p_up.add_argument("--no-register-mcp", action="store_true", help="Skip refreshing MCP client configs during install.py")

    sub.add_parser("doctor", help="Check ffmpeg, skills, GitHub repo link, and MCP server registration across agents")

    p_za = sub.add_parser("zernio-auth", help="Manage ShortVideo encrypted Zernio vault (~/.config/shortvideo/secrets.enc.json)")
    p_za.add_argument("--action", choices=["status", "save", "clear", "guard-config", "verify", "discover", "web-setup"], default="status")
    p_za.add_argument("--api-key", default=None)
    p_za.add_argument("--account-id", default=None)
    p_za.add_argument("--profile-id", default=None)
    p_za.add_argument("--youtube-id", default=None)
    p_za.add_argument("--facebook-id", default=None)
    p_za.add_argument("--webhook-secret", default=None)
    p_za.add_argument("--daily-target", type=int, default=None)
    p_za.add_argument("--min-gap", type=int, default=None)
    p_za.add_argument("--prompt", action="store_true", help="Read API key interactively (hidden input, not stored in bash history)")
    p_za.add_argument("--auto-discover", action="store_true", help="After saving API key, auto-verify and bind default profile/Instagram/YouTube IDs")
    p_za.add_argument("--timeout", type=float, default=300.0, help="Localhost web-setup auto-close timeout in seconds")

    p_zac = sub.add_parser("zernio-accounts", help="Inspect & manage Zernio v2 profiles, OAuth connections, YT playlists/captions & queues")
    p_zac.add_argument(
        "--action",
        choices=[
            "discover-accounts", "list-profiles", "list-accounts", "connect", "list-playlists", "create-playlist",
            "set-default-playlist", "youtube-captions", "delete-account",
            "list-queues", "daily-slots-plan", "setup-daily-queue", "publishing-limits", "account-health",
        ],
        default="list-accounts",
    )
    p_zac.add_argument("--platform", default="")
    p_zac.add_argument("--profile-id", default="")
    p_zac.add_argument("--account-id", default="")
    p_zac.add_argument("--name", default="sochwhatif-daily")
    p_zac.add_argument("--description", default="")
    p_zac.add_argument("--login-method", default="", help="OAuth login method e.g. instagram_login or facebook_login")
    p_zac.add_argument("--video-id", default="", help="YouTube videoId for captions")
    p_zac.add_argument("--destination-id", default="", help="YouTube playlist/destination ID")
    p_zac.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    p_zac.add_argument("--language", default="", help="Caption language code e.g. hi or en")
    p_zac.add_argument("--refresh", action="store_true")

    p_zp = sub.add_parser("zernio-publish", help="1-shot Zernio v2 publish/schedule/edit/hide/pin from video dir, _publish_pack.json, or media path")
    p_zp.add_argument("--action", choices=["publish", "edit-post", "edit-youtube", "hide-post", "pin-post"], default="publish")
    p_zp.add_argument("--dir", default=None, help="Video directory containing project.json / MP4 / _publish_pack.json")
    p_zp.add_argument("--pack", default=None, help="Path to *_publish_pack.json")
    p_zp.add_argument("--config", default=None, help="Path to project.json")
    p_zp.add_argument("--post-id", default=None, help="Zernio postId (for edit-post / hide-post / pin-post)")
    p_zp.add_argument("--video-id", default=None, help="YouTube videoId (for edit-youtube)")
    p_zp.add_argument("--media", default=None, help="Direct local MP4/PNG/JPG media path")
    p_zp.add_argument("--cover", default=None)
    p_zp.add_argument("--srt", default=None)
    p_zp.add_argument("--platforms", nargs="+", default=["instagram"], help="Platforms (e.g. instagram youtube facebook)")
    p_zp.add_argument("--account-id", default=None)
    p_zp.add_argument("--profile-id", default=None)
    p_zp.add_argument("--caption", default="")
    p_zp.add_argument("--title", default="")
    p_zp.add_argument("--youtube-visibility", default="", choices=["", "public", "unlisted", "private"])
    p_zp.add_argument("--playlist-id", default="")
    p_zp.add_argument("--category-id", default="")
    p_zp.add_argument("--made-for-kids", action="store_true")
    p_zp.add_argument("--unpin", action="store_true")
    p_zp.add_argument("--schedule", default=None, help="ISO 8601 timestamp")
    p_zp.add_argument("--now", action="store_true")
    p_zp.add_argument("--trial", action="store_true")
    p_zp.add_argument("--draft", action="store_true")
    p_zp.add_argument("--validate", action="store_true")
    p_zp.add_argument("--no-auto-space", action="store_true")
    p_zp.add_argument("--bypass-safety", action="store_true")
    p_zp.add_argument("--sync-git", action="store_true")

    p_zan = sub.add_parser("zernio-analytics", help="Fetch native Zernio v2 Instagram & YouTube analytics")
    p_zan.add_argument(
        "--action",
        choices=[
            "post_metrics", "account_metrics", "ig_insights", "yt_channel_insights",
            "ig_account_breakdown", "ig_online_followers", "follower_history", "demographics",
            "story_insights", "yt_daily_views", "yt_video_retention", "metrics_catalog",
            "share_card", "inbox_metrics", "best_time", "format_breakdown", "content_decay",
            "daily_metrics", "external_posts",
        ],
        default="post_metrics",
    )
    p_zan.add_argument("--platform", default="")
    p_zan.add_argument("--account-id", default="")
    p_zan.add_argument("--profile-id", default="")
    p_zan.add_argument("--post-id", default="")
    p_zan.add_argument("--platform-post-id", default="")
    p_zan.add_argument("--story-id", default="")
    p_zan.add_argument("--period", default="30d")
    p_zan.add_argument("--from-date", default="")
    p_zan.add_argument("--to-date", default="")
    p_zan.add_argument("--group-by", default="")
    p_zan.add_argument("--limit", type=int, default=50)

    p_zin = sub.add_parser("zernio-inbox", help="Manage Zernio v2 Unified Inbox comments, moderation, IG mentions & DMs")
    p_zin.add_argument(
        "--action",
        required=True,
        choices=[
            "list_comments", "create_comment", "reply_comment", "private_reply", "moderate_comment",
            "delete_comment", "like_post", "unlike_post", "list_mentions", "sync_mentions", "reply_mention",
            "list_conversations", "get_messages", "search_messages", "send_dm", "mark_read", "typing_indicator",
        ],
    )
    p_zin.add_argument("--platform", default="instagram")
    p_zin.add_argument("--account-id", default="")
    p_zin.add_argument("--post-id", default="")
    p_zin.add_argument("--comment-id", default="")
    p_zin.add_argument("--conversation-id", default="")
    p_zin.add_argument("--mention-id", default="")
    p_zin.add_argument("--message", default="")
    p_zin.add_argument("--query-text", default="")
    p_zin.add_argument("--moderation-status", default="", choices=["", "published", "heldForReview", "rejected"])
    p_zin.add_argument("--ban-author", action="store_true")
    p_zin.add_argument("--hidden", action="store_true")
    p_zin.add_argument("--liked", action="store_true")
    p_zin.add_argument("--limit", type=int, default=25)

    args = parser.parse_args()

    if args.cmd == "rules":
        print(json.dumps(get_playbook(), indent=2, ensure_ascii=False))
    elif args.cmd == "analyze-audio":
        res = detect_speech_segments(args.audio, args.noise_db, args.min_silence)
        txt = json.dumps(res, indent=2, ensure_ascii=False)
        if args.out:
            Path(args.out).write_text(txt + "\n", encoding="utf-8")
        print(txt)
    elif args.cmd == "trim-silences":
        res = tighten_pauses(args.audio, args.out, args.max_pause, args.noise_db, args.min_silence)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "plan-storyboard":
        ana = detect_speech_segments(args.audio)
        timed_phrases = None
        vtt_path = None
        word_src = None
        if args.captions:
            timed_phrases = load_caption_phrases(args.captions)
            cp = Path(args.captions).resolve()
            vtt_path = str(cp) if cp.suffix.lower() == ".vtt" else None
            word_src = "captions_file"
        elif args.script:
            raw_txt = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
            texts = split_script_into_phrases(raw_txt)
            if texts:
                base_p = align_phrases_to_audio(args.audio, texts)["phrases"]
                vtt_out = Path(args.out).resolve().with_name("word_timings.vtt") if args.out else Path(args.audio).resolve().with_name("word_timings.vtt")
                sync_res = sync_phrases_with_groq(args.audio, base_p, out_vtt_path=vtt_out, fallback_on_error=True)
                timed_phrases = sync_res["phrases"]
                vtt_path = sync_res.get("word_vtt_path")
                word_src = sync_res.get("word_timestamp_source")
        plan = build_continuity_plan(
            ana["speech_segments"],
            worlds=args.worlds,
            target_frame_sec=args.frame_sec,
            phrases=timed_phrases,
            total_duration=ana["duration"],
            narrative_mode=args.narrative_mode,
            seed_text=args.seed,
            explicit_triggers=args.triggers,
            word_vtt_path=vtt_path,
            word_timestamp_source=word_src,
        )
        txt = json.dumps(plan, indent=2, ensure_ascii=False)
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(txt + "\n", encoding="utf-8")
        print(txt)
    elif args.cmd == "create-project":
        ana = detect_speech_segments(args.audio)
        timed_phrases = None
        if args.captions:
            timed_phrases = load_caption_phrases(args.captions)
        elif args.script:
            raw_txt = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
            texts = split_script_into_phrases(raw_txt)
            if texts:
                base_p = align_phrases_to_audio(args.audio, texts)["phrases"]
                timed_phrases = sync_phrases_with_groq(args.audio, base_p, fallback_on_error=True)["phrases"]
        scaf_common = dict(
            watermark=args.watermark,
            target_frame_sec=args.frame_sec,
            voice_fx=args.voice_fx,
            auto_sfx=args.auto_sfx,
            duck_bgm=not args.no_duck,
            encoder=args.encoder,
            clean_ai_corner_badge=args.clean_badge,
            bgm_path=args.bgm,
            layout_theme=args.layout_theme,
            caption_style=args.caption_style,
            bgm_mood=args.bgm_mood,
            narrative_mode=args.narrative_mode,
            header_kicker=args.kicker,
            motion_mode=args.motion_mode,
            quality=args.quality,
            fps=args.fps,
            topic=args.topic,
            canonical_key=args.canonical_key,
        )
        if args.plan:
            plan_obj = load_plan_dict(Path(args.plan))
            if not args.narrative_mode or args.narrative_mode == "auto":
                scaf_common["narrative_mode"] = plan_obj.get("narrative_mode", "auto")
            cfg = build_project_scaffold(
                args.line1,
                args.line2,
                args.audio,
                args.scenes_dir,
                ana["speech_segments"],
                phrases=timed_phrases or plan_obj.get("aligned_phrases"),
                total_duration=float(plan_obj.get("duration") or ana["duration"]),
                **scaf_common,
            )
            if plan_obj.get("keyframes") and not args.captions:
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
        else:
            cfg = build_project_scaffold(
                args.line1,
                args.line2,
                args.audio,
                args.scenes_dir,
                ana["speech_segments"],
                phrases=timed_phrases,
                total_duration=ana["duration"],
                **scaf_common,
            )
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({
            "project_config": str(out_p),
            "scenes": len(cfg["scenes"]),
            "duration": cfg["duration"],
            "layout_theme": cfg.get("layout_theme"),
            "caption_style": cfg.get("caption_style"),
            "bgm_mood": cfg.get("bgm_mood"),
            "narrative_mode": cfg.get("narrative_mode"),
        }, indent=2))
    elif args.cmd == "validate-project":
        print(json.dumps(validate_project(Path(args.config).resolve()), indent=2))
    elif args.cmd == "render-video":
        res = build_video(
            Path(args.config).resolve(),
            args.output,
            args.max_duration,
            clean_badge_override=True if args.clean_badge else None,
            quality_override=args.quality,
            fps_override=args.fps,
        )
        print(json.dumps(res, indent=2))
    elif args.cmd == "build-flow-prompts":
        job = prepare_flow_job(load_plan_dict(Path(args.plan)), project_id=args.project_id)
        txt = json.dumps(job, indent=2, ensure_ascii=False)
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(txt + "\n", encoding="utf-8")
        print(txt)
    elif args.cmd == "import-flow-scenes":
        res = sync_flow_media(
            Path(args.scenes_dir),
            flow_dir=Path(args.flow_dir) if args.flow_dir else None,
            start_index=args.start_index,
            archive_dir=Path(args.archive_dir) if args.archive_dir else None,
            clear_flow_dir=not args.keep_source,
            expected_count=args.expected_count,
            clean_corner_badge=args.clean_badge,
            plan_path=Path(args.plan) if args.plan else None,
            strict_conflicts=args.strict_conflicts,
        )
        print(json.dumps(res, indent=2))
    elif args.cmd == "score-hooks":
        lines = list(args.hooks or [])
        if args.file:
            lines.extend(l.strip() for l in Path(args.file).read_text(encoding="utf-8").splitlines() if l.strip())
        if args.list_formulas and not lines:
            print(json.dumps({"count": len(HOOK_FORMULAS), "formulas": HOOK_FORMULAS}, indent=2, ensure_ascii=False))
        else:
            print(json.dumps(score_hooks(lines, mode=args.mode, include_formulas=args.list_formulas, closing_line=args.closing, header_text=args.header, visual_prompt=args.visual_prompt), indent=2, ensure_ascii=False))
    elif args.cmd == "score-script":
        raw_script = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
        print(json.dumps(score_script(raw_script, wpm=args.wpm, closing_line=args.closing, mode=args.mode), indent=2, ensure_ascii=False))
    elif args.cmd == "find-topics":
        res = discover_topics(
            mode=args.mode,
            geo=args.geo,
            count=args.count,
            per_category=args.per_category,
            categories=args.categories,
            exclude_recently_suggested=not args.no_cooldown,
            record_suggestions=False if args.no_record else None,
            projects_dir=Path(args.projects_dir).resolve() if args.projects_dir else None,
            outliers_path=Path(args.outliers_json).resolve() if args.outliers_json else None,
            comments_path=Path(args.comments_json).resolve() if args.comments_json else None,
            include_live_trends=not args.offline,
            topic=args.topic,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "fact-check":
        raw_script = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
        res = audit_script_loop(
            raw_script,
            topic=args.topic,
            iteration=args.iteration,
            max_iterations=args.max_iterations,
            wpm=args.wpm,
            closing_line=args.closing,
            include_web_research=not args.offline,
            min_sources=args.min_sources,
            research_dossier_path=args.dossier,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "research-topic":
        res = deep_research_topic(
            topic=args.topic,
            min_sources=args.min_sources,
            max_web_pages=args.max_pages,
            out_path=args.out,
            geo=args.geo,
        )
        res.pop("_evidence_texts", None)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "check-title-fit":
        print(json.dumps(lint_packaging(args.title, args.header, caption_ig=args.caption_ig, caption_fb=args.caption_fb), indent=2, ensure_ascii=False))
    elif args.cmd == "generate-seo-pack":
        from .social_seo import lint_facebook_post, lint_human_copy, lint_instagram_caption

        cfg = json.loads(Path(args.config).resolve().read_text(encoding="utf-8")) if args.config else {}
        if args.topic:
            cfg["topic"] = args.topic
        if args.title:
            cfg["title"] = args.title
        if args.script:
            raw_sc = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
            cfg["phrases"] = [{"start": 0.0, "end": 3.0, "text": ln.strip()} for ln in raw_sc.splitlines() if ln.strip()]
        out_vid = Path(cfg.get("output_path") or (Path(args.config).resolve().with_suffix(".mp4") if args.config else "output.mp4"))
        res = build_multiplatform_seo_pack(cfg, out_vid, out_json=Path(args.out).resolve() if args.out else None)
        if args.caption_ig:
            res["custom_ig_lint"] = lint_instagram_caption(args.caption_ig, target_keywords=args.target_keywords or res.get("seo_seed_keywords", [])[:3])
            res["custom_ig_humanizer"] = lint_human_copy(args.caption_ig)
        if args.caption_fb:
            res["custom_fb_lint"] = lint_facebook_post(args.caption_fb)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "social-metrics":
        loaded = json.loads(Path(args.json).resolve().read_text(encoding="utf-8"))
        rows = loaded.get("posts", loaded) if isinstance(loaded, dict) else loaded
        print(json.dumps(calculate_social_metrics(rows, persist_memory=not args.no_memory), indent=2, ensure_ascii=False))
    elif args.cmd == "analyze-retention":
        res = analyze_retention(
            Path(args.csv).resolve(),
            transcript_path=Path(args.transcript).resolve() if args.transcript else None,
            duration=args.duration,
            short_form=not args.long,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "rank-outliers":
        print(json.dumps(rank_outliers(Path(args.json).resolve(), min_multiple=args.min), indent=2, ensure_ascii=False))
    elif args.cmd == "clean-watermarks":
        res = batch_clean_watermarks(Path(args.dir).resolve(), threshold=args.threshold, dry_run=args.dry_run)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "audit-channel":
        ref_texts = []
        for r in args.refs or []:
            rp = Path(r)
            ref_texts.append(rp.read_text(encoding="utf-8") if rp.exists() and rp.is_file() else r)
        res = audit_channel_compliance(
            Path(args.config).resolve(),
            projects_dir=Path(args.projects_dir).resolve() if args.projects_dir else None,
            reference_transcripts=ref_texts or None,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "generate-voice":
        raw_script = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
        res = generate_cartesia_voiceover(
            raw_script,
            Path(args.out),
            api_key=args.api_key,
            voice_id=args.voice_id,
            language=args.language,
            style=args.style,
            model_id=args.model_id,
            out_phrases_json=Path(args.out_phrases) if args.out_phrases else None,
            out_vtt_path=Path(args.out_vtt) if args.out_vtt else None,
            continuous=not args.no_continuous,
            sync_groq_words=not args.no_groq_sync,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "sync-words":
        audio_p = Path(args.audio).resolve()
        if args.phrases:
            base_phrases = load_caption_phrases(args.phrases)
        elif args.script:
            raw_sc = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
            texts = split_script_into_phrases(raw_sc)
            base_phrases = align_phrases_to_audio(audio_p, texts)["phrases"] if texts else []
        else:
            base_phrases = None
        out_vtt = Path(args.out_vtt).resolve() if args.out_vtt else audio_p.with_name("word_timings.vtt")
        out_pj = Path(args.out_phrases).resolve() if args.out_phrases else None
        res = sync_phrases_with_groq(
            audio_p,
            base_phrases,
            out_phrases_json=out_pj,
            out_vtt_path=out_vtt,
            api_key=args.api_key,
            fallback_on_error=False if args.api_key else True,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "voice-format":
        raw_script = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
        print(json.dumps(format_storytelling_script(raw_script, style=args.style, model_id=args.model_id), indent=2, ensure_ascii=False))
    elif args.cmd == "video-progress":
        if args.mark_stage:
            res = save_video_checkpoint(Path(args.dir), args.mark_stage)
        else:
            res = inspect_video_state(Path(args.dir))
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "generate-scenes-gemini":
        plan_obj = load_plan_dict(Path(args.plan))
        res = generate_scenes_gemini_api(plan_obj, Path(args.scenes_dir), api_key=args.api_key, model=args.model)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "check-ad-safety":
        raw_script = (Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script) if args.script else None
        res = check_ad_suitability(
            script_text=raw_script,
            title=args.title,
            header_text=args.header,
            config_path=Path(args.config).resolve() if args.config else None,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "check-scene-colors":
        res = check_visual_continuity(
            scenes_dir=Path(args.scenes_dir).resolve() if args.scenes_dir else None,
            config_path=Path(args.config).resolve() if args.config else None,
            harmonize=args.harmonize,
            out_dir=Path(args.out_dir).resolve() if args.out_dir else None,
            in_place=args.in_place,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "check-first-frame":
        t_lines = [x for x in (args.line1, args.line2) if x] or None
        res = check_scroll_stop(
            config_path=Path(args.config).resolve() if args.config else None,
            image_path=Path(args.image).resolve() if args.image else None,
            title_lines=t_lines,
            layout_theme=args.theme,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "mine-comments":
        res = mine_comments(
            comments_path=Path(args.file).resolve() if args.file else None,
            video_id=args.video_id,
            api_key=args.api_key,
            max_results=args.max_results,
            top_n=args.top,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "mark-published":
        urls = {}
        if args.instagram_url:
            urls["instagram"] = args.instagram_url
        if args.youtube_url:
            urls["youtube"] = args.youtube_url
        if args.facebook_url:
            urls["facebook"] = args.facebook_url
        res = mark_video_published(
            topic=args.topic,
            title=args.title,
            canonical_key=args.key,
            config_path=Path(args.config).resolve() if args.config else None,
            platforms=args.platforms,
            platform_urls=urls or None,
            notes=args.notes,
            sync_git=not args.no_push,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "list-published":
        print(json.dumps(list_published_videos(status=args.status, include_scripts=not args.no_scripts), indent=2, ensure_ascii=False))
    elif args.cmd == "check-duplicate":
        print(json.dumps(check_topic_duplicate(args.topic, title=args.title), indent=2, ensure_ascii=False))
    elif args.cmd == "sync-memory":
        print(json.dumps(sync_ledger_to_github(push=not args.no_push), indent=2, ensure_ascii=False))
    elif args.cmd == "prepare-video":
        raw_sc = Path(args.script).read_text(encoding="utf-8") if Path(args.script).exists() else args.script
        res = prep_video(
            Path(args.dir),
            topic=args.topic,
            script_text=raw_sc,
            line1_text=args.line1,
            line2_text=args.line2,
            worlds=args.worlds,
            project_id=args.project_id,
            safe_batch_size=args.batch_size,
            target_frame_sec=args.frame_sec,
            min_sources=args.min_sources,
            audio_path=args.audio,
            phrases_path=args.phrases,
            include_web_research=not args.no_web,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "finish-video":
        res = finish_video(
            Path(args.dir),
            line1_text=args.line1,
            line2_text=args.line2,
            flow_dir=Path(args.flow_dir) if args.flow_dir else None,
            expected_count=args.expected_count,
            quality=args.quality,
            fps=args.fps,
            output_path=args.output,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "check-update":
        print(json.dumps(check_for_updates(branch=args.branch, check_remote=not args.offline), indent=2, ensure_ascii=False))
    elif args.cmd == "update":
        confirm = bool(args.yes)
        if not confirm and sys.stdin.isatty():
            chk = check_for_updates(branch=args.branch, check_remote=True)
            print(chk.get("summary", ""))
            if not chk.get("update_available"):
                print(json.dumps(chk, indent=2, ensure_ascii=False))
                return
            ans = input("Update ShortVideo from GitHub now? [y/N]: ").strip().lower()
            confirm = ans in {"y", "yes"}
        res = update_repository(
            branch=args.branch,
            confirm=confirm,
            reinstall=not args.no_reinstall,
            register_mcp=not args.no_register_mcp,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "doctor":
        home = Path.home()
        mcp_files = {}
        for p in [
            home / ".gemini" / "antigravity-cli" / "mcp_config.json",
            home / ".gemini" / "antigravity" / "mcp_config.json",
            home / ".gemini" / "config" / "mcp_config.json",
            home / ".claude.json",
            home / ".cursor" / "mcp.json",
        ]:
            if p.exists():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    mcp_files[str(p)] = "shortvideo" in data.get("mcpServers", {})
                except Exception as exc:
                    mcp_files[str(p)] = f"error: {exc}"
        opencode_cfg = home / ".config" / "opencode" / "opencode.jsonc"
        if opencode_cfg.exists():
            try:
                oc_data = json.loads(opencode_cfg.read_text(encoding="utf-8"))
                mcp_files[str(opencode_cfg)] = "shortvideo" in (oc_data.get("mcp") or {}).get("servers", {})
            except Exception as exc:
                mcp_files[str(opencode_cfg)] = f"error: {exc}"
        local_info = check_for_updates(check_remote=False)
        print(json.dumps({
            "version": __version__,
            "github_repo_url": GITHUB_REPO_URL,
            "local_repo": local_info.get("local_repo"),
            "ffmpeg": shutil.which("ffmpeg"),
            "ffprobe": shutil.which("ffprobe"),
            "shortvideo_cli": shutil.which("shortvideo"),
            "shortvideo_mcp": shutil.which("shortvideo-mcp"),
            "mcp_registered": mcp_files,
            "bundled_flow_extension": inspect_bundled_flow_extension(),
        }, indent=2))
    elif args.cmd == "zernio-auth":
        if args.action == "verify":
            res = verify_auth_and_usage()
        elif args.action == "discover":
            res = discover_and_bind_accounts()
        elif args.action == "web-setup":
            res = _run_local_vault_setup_server(timeout_sec=float(args.timeout))
        elif args.action == "save":
            api_key_val = args.api_key
            if args.prompt and not api_key_val:
                api_key_val = getpass.getpass("Zernio API Key (hidden, never saved in shell history): ").strip() or None
            acct_map = {}
            if args.account_id:
                acct_map["instagram"] = args.account_id
            if args.youtube_id:
                acct_map["youtube"] = args.youtube_id
            if args.facebook_id:
                acct_map["facebook"] = args.facebook_id
            res = save_secure_credentials(
                zernio_api_key=api_key_val,
                zernio_default_account_id=args.account_id,
                zernio_default_profile_id=args.profile_id,
                zernio_default_accounts=acct_map or None,
                zernio_webhook_secret=args.webhook_secret,
            )
            if args.daily_target is not None or args.min_gap is not None:
                res["guardConfig"] = update_guard_config({
                    **({"dailyTarget": args.daily_target} if args.daily_target is not None else {}),
                    **({"minGapMinutes": args.min_gap} if args.min_gap is not None else {}),
                })
            if args.auto_discover or args.prompt:
                try:
                    res["autoDiscovered"] = discover_and_bind_accounts()
                except Exception as exc:
                    res["autoDiscoverWarning"] = str(exc)
        elif args.action == "clear":
            res = clear_secure_credentials()
        elif args.action == "guard-config":
            patch = {
                **({"dailyTarget": args.daily_target} if args.daily_target is not None else {}),
                **({"minGapMinutes": args.min_gap} if args.min_gap is not None else {}),
            }
            res = {"guardConfig": update_guard_config(patch) if patch else get_guard_config(), "todayStats": get_ledger_stats_today()}
        else:
            from .updater import get_repo_root as _grr
            res = get_credential_security_status(repo_dir=_grr())
            res["guardConfig"] = get_guard_config()
            res["todayStats"] = get_ledger_stats_today()
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "zernio-accounts":
        if args.action == "discover-accounts":
            res = discover_and_bind_accounts()
        elif args.action == "list-profiles":
            res = list_profiles()
        elif args.action == "list-accounts":
            res = list_accounts(platform=args.platform, profile_id=args.profile_id)
        elif args.action == "connect":
            res = create_connection(
                platform=args.platform or "instagram",
                profile_id=args.profile_id or None,
                login_method=args.login_method,
            )
        elif args.action == "list-playlists":
            res = list_account_destinations(account_id=args.account_id or None, refresh=bool(args.refresh))
        elif args.action == "create-playlist":
            res = create_youtube_playlist(
                account_id=args.account_id or None,
                name=args.name,
                description=args.description,
                privacy=args.privacy,
            )
        elif args.action == "set-default-playlist":
            res = set_default_destination(
                account_id=args.account_id or None,
                destination_id=args.destination_id,
                name=args.name,
            )
        elif args.action == "youtube-captions":
            res = get_youtube_captions(
                account_id=args.account_id or None,
                video_id=args.video_id,
                language=args.language,
                refresh=bool(args.refresh),
            )
        elif args.action == "delete-account":
            res = delete_account(account_id=args.account_id)
        elif args.action == "list-queues":
            res = list_queues(profile_id=args.profile_id or None)
        elif args.action == "daily-slots-plan":
            res = compute_daily_slots_plan()
        elif args.action == "setup-daily-queue":
            res = setup_daily_queue(profile_id=args.profile_id or None, name=args.name)
        elif args.action == "publishing-limits":
            res = get_publishing_limits(account_id=args.account_id or None)
        else:
            res = get_account_health(account_id=args.account_id)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "zernio-publish":
        yt_opts = {
            **({"title": args.title} if args.title else {}),
            **({"visibility": args.youtube_visibility} if args.youtube_visibility else {}),
            **({"playlistId": args.playlist_id} if args.playlist_id else {}),
            **({"categoryId": args.category_id} if args.category_id else {}),
            **({"madeForKids": True} if args.made_for_kids else {}),
        } or None
        if args.action == "edit-post":
            res = edit_published_post(
                post_id=args.post_id or "",
                platform=args.platforms[0] if args.platforms else "youtube",
                account_id=args.account_id,
                content=args.caption or None,
                youtube_options=yt_opts,
            )
        elif args.action == "edit-youtube":
            res = edit_youtube_video(
                account_id=args.account_id,
                video_id=args.video_id or "",
                content=args.caption or None,
                youtube_options=yt_opts,
                cover_path=args.cover,
                srt_path=args.srt,
            )
        elif args.action == "hide-post":
            res = hide_post(post_id=args.post_id or "")
        elif args.action == "pin-post":
            res = pin_post(
                post_id=args.post_id or "",
                platform=args.platforms[0] if args.platforms else "facebook",
                account_id=args.account_id or "",
                pin=not args.unpin,
            )
        elif args.dir or args.pack or args.config:
            res = publish_video_via_zernio(
                video_dir=args.dir,
                publish_pack_path=args.pack,
                project_path=args.config,
                video_path=args.media,
                cover_path=args.cover,
                srt_path=args.srt,
                platforms=args.platforms,
                profile_id=args.profile_id,
                publish_now=args.now,
                scheduled_for=args.schedule,
                auto_space_schedule=not args.no_auto_space,
                bypass_safety_guard=args.bypass_safety,
                is_draft=args.draft,
                is_trial=args.trial,
                validate_only=args.validate,
                sync_git=args.sync_git,
                youtube_options=yt_opts,
            )
        else:
            res = publish_or_schedule_post(
                account_id=args.account_id,
                profile_id=args.profile_id,
                platform=args.platforms[0] if args.platforms else "instagram",
                content=args.caption,
                title=args.title,
                media_path=args.media,
                cover_path=args.cover,
                publish_now=args.now,
                scheduled_for=args.schedule,
                is_draft=args.draft,
                validate_only=args.validate,
                auto_space_schedule=not args.no_auto_space,
                bypass_safety_guard=args.bypass_safety,
                is_trial=args.trial,
                youtube_options=yt_opts,
            )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "zernio-analytics":
        res = get_zernio_analytics(
            action=args.action,
            account_id=args.account_id,
            profile_id=args.profile_id,
            platform=args.platform,
            post_id=args.post_id,
            platform_post_id=args.platform_post_id,
            story_id=args.story_id,
            from_date=args.from_date,
            to_date=args.to_date,
            period=args.period,
            group_by=args.group_by,
            limit=args.limit,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "zernio-inbox":
        res = handle_zernio_inbox(
            action=args.action,
            account_id=args.account_id,
            platform=args.platform,
            post_id=args.post_id,
            comment_id=args.comment_id,
            conversation_id=args.conversation_id,
            mention_id=args.mention_id,
            message=args.message,
            query_text=args.query_text,
            moderation_status=args.moderation_status,
            ban_author=args.ban_author,
            hidden=(True if args.hidden else None),
            liked=(True if args.liked else None),
            limit=args.limit,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))


def _run_local_vault_setup_server(*, timeout_sec: float = 300.0) -> dict:
    """Start a 127.0.0.1-only one-time vault form so user never sends Zernio keys in chat or shell history."""
    session_tok = secrets.token_urlsafe(24)
    done_ev = threading.Event()
    outcome: dict = {"saved": False, "timedOut": True}

    class _VaultHandler(http.server.BaseHTTPRequestHandler):
        def _send_html(self, code: int, body: str):
            raw = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if u.path != "/" or not hmac.compare_digest((qs.get("token") or [""])[0], session_tok):
                return self._send_html(403, "<h2>Forbidden — invalid setup token.</h2>")
            tok_esc = html.escape(session_tok, quote=True)
            self._send_html(
                200,
                f"""<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
<title>ShortVideo Zernio Encrypted Vault Setup</title>
<style>body{{font-family:system-ui,sans-serif;background:#0e1116;color:#f3f4f6;margin:0;padding:24px}}
.card{{max-width:480px;margin:0 auto;background:#171c24;border:1px solid #2b3445;border-radius:14px;padding:20px}}
h1{{font-size:18px;margin:0 0 8px}}p{{font-size:13px;color:#9ca3af;line-height:1.5}}
label{{display:block;font-size:13px;margin:14px 0 6px}}input{{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #374151;background:#0b0e13;color:#fff;font-size:15px}}
button{{margin-top:16px;width:100%;padding:13px;border:0;border-radius:10px;background:#2563eb;color:#fff;font-size:15px;font-weight:600;cursor:pointer}}
.note{{margin-top:12px;font-size:12px;color:#60a5fa}}</style></head><body><div class='card'>
<h1>ShortVideo Zernio Vault Setup</h1>
<p>Key sirf aapke mobile ke encrypted vault (<code>~/.config/shortvideo/secrets.enc.json</code>, AES-256-GCM, mode <code>0600</code>) me save hogi — Git repo ya chat log me kabhi nahi jayegi.</p>
<form method='POST' action='/save'>
<input type='hidden' name='token' value='{tok_esc}'>
<label>Zernio API Key</label>
<input type='password' name='api_key' autocomplete='off' required placeholder='Zernio API key yahan paste karein'>
<label>Webhook Secret (Optional)</label>
<input type='password' name='webhook_secret' autocomplete='off' placeholder='Optional whsec_...'>
<button type='submit'>Encrypt On Mobile & Auto-Connect IG + YouTube</button>
</form><div class='note'>Submit karne ke baad yeh temporary server turant band ho jayega.</div></div></body></html>""",
            )

        def do_POST(self):
            if urlparse(self.path).path != "/save":
                return self._send_html(404, "<h2>Not Found</h2>")
            ln = min(int(self.headers.get("Content-Length", "0") or 0), 16384)
            form = parse_qs(self.rfile.read(ln).decode("utf-8", "replace"))
            if not hmac.compare_digest((form.get("token") or [""])[0], session_tok):
                return self._send_html(403, "<h2>Invalid CSRF token.</h2>")
            api_key_in = (form.get("api_key") or [""])[0].strip()
            wh_in = (form.get("webhook_secret") or [""])[0].strip() or None
            if not api_key_in:
                return self._send_html(400, "<h2>Zernio API key empty hai. Back jaakar paste karein.</h2>")
            saved = save_secure_credentials(zernio_api_key=api_key_in, zernio_webhook_secret=wh_in)
            try:
                disc = discover_and_bind_accounts()
            except Exception as exc:
                disc = {"discovered": False, "warning": str(exc)}
            outcome.clear()
            outcome.update({"saved": True, "timedOut": False, "vault": saved, "autoDiscovered": disc})
            accts_html = "".join(
                f"<li><b>{html.escape(str(a.get('platform', '')).upper())}</b>: {html.escape(str(a.get('username') or a.get('id')))} (profile: {html.escape(str(a.get('profileId') or 'default'))})</li>"
                for a in (disc.get("accounts") or [])
            ) or "<li>Saved! Koi connected account abhi nahi mila — connect karne ke liye Zernio OAuth use karein.</li>"
            self._send_html(
                200,
                f"""<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
<style>body{{font-family:system-ui,sans-serif;background:#0e1116;color:#f3f4f6;padding:24px}}.card{{max-width:480px;margin:0 auto;background:#171c24;border:1px solid #166534;border-radius:14px;padding:20px}}h1{{color:#4ade80;font-size:18px}}ul{{padding-left:20px;font-size:14px;line-height:1.7}}</style>
</head><body><div class='card'><h1>Encrypted & Connected!</h1>
<p>Key mask: <code>{html.escape(str(saved.get('zernioKeyMask')))}</code><br>Vault: <code>0600 AES-256-GCM</code></p>
<ul>{accts_html}</ul><p>Yeh page ab band kar sakte hain — server automatically stop ho gaya hai.</p></div></body></html>""",
            )
            done_ev.set()

        def log_message(self, *args):
            return

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _VaultHandler)
    thr = threading.Thread(target=srv.serve_forever, daemon=True)
    thr.start()
    url = f"http://127.0.0.1:{srv.server_port}/?token={session_tok}"
    print(f"LOCAL_VAULT_SETUP_URL={url}", file=sys.stderr, flush=True)
    done_ev.wait(timeout=max(5.0, float(timeout_sec)))
    srv.shutdown()
    srv.server_close()
    return outcome


if __name__ == "__main__":
    main()
