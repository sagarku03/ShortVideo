# AGENTS.md — Universal Agent Instructions (Codex / Antigravity / Universal)

This repository provides **@SochWhatIf's** complete **Skill + Plugin + MCP Server + CLI** strictly for **"What If Scenarios"** 9:16 **2D flat comic** vertical videos (YouTube Shorts, Instagram Reels, Facebook Reels).

1. **Read `RULES.md` AND `SKILL.md` + Load GitHub Memory (`shortvideo_sync_memory`) FIRST (Strictly ZERO AI Improvisation):**
   - Before starting any video or topic research in a new chat, call `shortvideo_sync_memory(action="load")` (and `shortvideo_read_production_rules`, which automatically embeds `CHANNEL_MEMORY.md` + active `lessons_ledger.jsonl`). After analytics audits, SEO edits, or bug fixes, persist reusable rules via `shortvideo_sync_memory(action="reflect", ...)` (`chore(memory): ... [skip ci]` zero `VERSION` bump).
   - `RULES.md` is the **Single Source of Truth** containing all non-negotiable owner rules (`2D flat comic art ONLY — NEVER photorealistic or 3D CGI`, `Nano Banana 2.1`, `Title Case header`, `borderless captions`, `Hindi Rohan sonic-3.6 ONLY + Groq 3-digit ms word_timings.vtt sync`, `28–55s / flex 25–66s 7-yr everyday Hindi`, `2K 60fps -> /sdcard/Download/ShortVideos/ + /sdcard/Movies/ShortVideos/ Android Albums sync`, `subtle_drift panel-only motion`, `zero psychology/moralizing`, and `3-platform persistent ledger`).
   - Follow `RULES.md` literally. **Never improvise, inject realistic photos, invoke AntiGem `image-generator` subagent, or add features outside `RULES.md`.** Executable code locks in `shortvideo/enforcement_gates.py` hard-block non-Flow images (`[NON_FLOW_IMAGE_BLOCKED]` via `flow_provenance.json`), out-of-order stages (`[STAGE_LOCK:<stage>]` via `video_state.json`), and invented character names (`[NO_CHARACTER_NAMES]`). Any edits the owner makes to `RULES.md` take immediate effect via `shortvideo_read_production_rules`.
2. **Use the unified 110-tool MCP server (`shortvideo-mcp` / `python3 -m mcp_server`: 38 `shortvideo_*` + 6 `zernio_*` + 66 bundled `flow_*` Google Flow Nano Banana 2.1 tools) or CLI (`shortvideo` / `python3 -m shortvideo`)** rather than rewriting logic from scratch (MANDATORY TOPIC RULE: NEVER suggest topics from AI memory — ALWAYS call `shortvideo_list_published_videos(status="all")` + `shortvideo_find_whatif_topics(mode="categorized", per_category=10, geo="IN")` for 10 fresh unseen topics per category; HARDCORE RESEARCH RULE: NEVER script from AI model memory alone — run BOTH `search_web` + `shortvideo_research_topic_web` checking `>= 50` live TODAY-dated sources BEFORE scripting, loop `shortvideo_fact_check_narration_script` until `APPROVED_FINAL`, prefer `shortvideo_prepare_video_pipeline` + Google Flow `scene_job_parts` `<=10` prompts/batch + `shortvideo_finish_and_render_video` which auto-saves `topic` + `script_text` to GitHub `registry/published_videos.json` `[skip ci]`):
   - `shortvideo_prepare_video_pipeline` / `shortvideo prepare-video`
   - `shortvideo_finish_and_render_video` / `shortvideo finish-video`
   - `shortvideo_read_production_rules` / `shortvideo rules`
   - `shortvideo_find_whatif_topics` / `shortvideo find-topics`
   - `shortvideo_research_topic_web` / `shortvideo research-topic`
   - `shortvideo_check_topic_already_published` / `shortvideo check-duplicate`
   - `shortvideo_list_published_videos` / `shortvideo list-published`
   - `shortvideo_mark_video_published` / `shortvideo mark-published`
   - `shortvideo_mine_viewer_comments` / `shortvideo mine-comments`
   - `shortvideo_score_opening_hooks` / `shortvideo score-hooks`
   - `shortvideo_score_narration_script` / `shortvideo score-script`
   - `shortvideo_fact_check_narration_script` / `shortvideo fact-check`
   - `shortvideo_check_youtube_ad_safety` / `shortvideo check-ad-safety`
   - `shortvideo_check_title_and_hook_fit` / `shortvideo check-title-fit`
   - `shortvideo_generate_social_seo_pack` / `shortvideo generate-seo-pack`
   - `shortvideo_analyze_voiceover_timing` / `shortvideo analyze-audio`
   - `shortvideo_generate_word_timings_vtt` / `shortvideo sync-words`
   - `shortvideo_trim_voiceover_silences` / `shortvideo trim-silences`
   - `shortvideo_plan_scene_storyboard` / `shortvideo plan-storyboard`
   - `shortvideo_build_flow_image_prompts` / `shortvideo build-flow-prompts`
   - `shortvideo_generate_scenes_gemini_backup` / `shortvideo generate-scenes-gemini`
   - `shortvideo_import_flow_scene_images` / `shortvideo import-flow-scenes` (plus `shortvideo clean-watermarks`)
   - `shortvideo_check_scene_color_consistency` / `shortvideo check-scene-colors`
   - `shortvideo_check_first_frame_contrast` / `shortvideo check-first-frame`
   - `shortvideo_create_project_config` / `shortvideo create-project`
   - `shortvideo_validate_project_config` / `shortvideo validate-project`
   - `shortvideo_render_mp4_video` / `shortvideo render-video`
   - `shortvideo_manage_video_progress` / `shortvideo video-progress`
   - `shortvideo_analyze_retention_csv` / `shortvideo analyze-retention`
   - `shortvideo_rank_outlier_videos` / `shortvideo rank-outliers`
   - `shortvideo_calculate_post_engagement` / `shortvideo social-metrics`
   - `shortvideo_audit_channel_compliance` / `shortvideo audit-channel`
   - `shortvideo_generate_voiceover_audio` / `shortvideo generate-voice`
   - `shortvideo_check_for_updates` / `shortvideo check-update` (checks `https://github.com/sagarku03/ShortVideo` and asks *"Kya aapko update karna hai?"* before updating)
   - `shortvideo_update_repository` / `shortvideo update --yes` (pulls GitHub + refreshes CLI, skills, MCP configs & Flow ZIP)
   - `shortvideo_read_policy_kb` (source-verified official YouTube/IG/FB/Zernio Policy KB in `knowledge/policies/`)
   - `shortvideo_verify_policy_sources` (live ping checker for official primary policy URLs)
   - `shortvideo_sync_memory` (Hermes-style GitHub memory in `memory/` — `chore(memory): ... [skip ci]` zero `VERSION` bump)
   - `zernio_auth_security` (supports encrypted multi-workspace `platform_api_keys` e.g. `{facebook: "..."}` alongside primary IG+YT key)
3. **Installing in one step (Zero external plugins):** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp`) to install the unified `105`-tool `ShortVideo` MCP server (`python3 -m mcp_server`), CLI, Skills (including OpenCode `~/.config/opencode/skills`), and `~/.config/shortvideo/shortvideo-google-flow.zip`. All `flow_*` Google Flow tools route directly to `ShortVideo`'s own `shortvideo-google-flow` WebView extension (if not yet loaded in `webview_extension_list`, call `webview_extension_install(zip_path="~/.config/shortvideo/shortvideo-google-flow.zip")` once for 1-time user Install approval; never use external `google-flow`). **MANDATORY SEO CHAT DELIVERY RULE:** Always output `multiplatform_seo["copy_paste_markdown"]` verbatim (9 blocks: `YouTube Shorts` Title/Description/Tags/Pinned Comment, `Instagram Reels` Caption-only, `Facebook Reels` Title/Description/Tags/Pinned Comment), each in its **OWN separate 1-click ```` ```text ```` code block** — NEVER glue multiple fields into one code block!
