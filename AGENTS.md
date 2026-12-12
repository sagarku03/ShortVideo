# AGENTS.md — Universal Agent Instructions (Codex / Antigravity / Universal)

This repository provides **@SochWhatIf's** complete **Skill + Plugin + MCP Server + CLI** strictly for **"What If Scenarios"** 9:16 **2D flat comic** vertical videos (YouTube Shorts, Instagram Reels, Facebook Reels).

1. **Read `RULES.md` AND `SKILL.md` FIRST (Strictly ZERO AI Improvisation):**
   - `RULES.md` is the **Single Source of Truth** containing all non-negotiable owner rules (`2D flat comic art ONLY — NEVER photorealistic or 3D CGI`, `Nano Banana 2.1`, `Title Case header`, `borderless captions`, `Hindi Rohan sonic-3.6 ONLY + Groq 3-digit ms word_timings.vtt sync`, `28–55s / flex 25–66s 7-yr everyday Hindi`, `2K 60fps -> /sdcard/Download/ShortVideos/ + /sdcard/Movies/ShortVideos/ Android Albums sync`, `subtle_drift panel-only motion`, `zero psychology/moralizing`, and `3-platform persistent ledger`).
   - Follow `RULES.md` literally. **Never improvise, inject realistic photos, or add features outside `RULES.md`.** Any edits the owner makes to `RULES.md` take immediate effect via `shortvideo_get_playbook`.
2. **Use the unified 127-tool MCP server (`shortvideo-mcp` / `python3 -m mcp_server`: 33 `shortvideo_*` + 94 bundled `deepx_*`/`flow_*` Google Flow Nano Banana 2.1 tools) or CLI (`shortvideo` / `python3 -m shortvideo`)** rather than rewriting logic from scratch (HARDCORE RESEARCH RULE: NEVER script from AI model memory alone — run BOTH the agent's native web search tool + `shortvideo_research_topic` checking `>= 50` live TODAY-dated sources BEFORE scripting, then loop `shortvideo_fact_check_script` until `APPROVED_FINAL`, prefer `shortvideo_prep_episode` + Google Flow `scene_job_parts` `<=10` prompts/batch + `shortvideo_finish_episode`):
   - `shortvideo_prep_episode` / `shortvideo prep-episode`
   - `shortvideo_finish_episode` / `shortvideo finish-episode`
   - `shortvideo_get_playbook` / `shortvideo playbook`
   - `shortvideo_discover_topics` / `shortvideo topics`
   - `shortvideo_research_topic` / `shortvideo research`
   - `shortvideo_check_duplicate` / `shortvideo check-duplicate`
   - `shortvideo_list_published` / `shortvideo ledger`
   - `shortvideo_mark_published` / `shortvideo mark-published`
   - `shortvideo_mine_comments` / `shortvideo mine-comments`
   - `shortvideo_score_hooks` / `shortvideo hooks`
   - `shortvideo_score_script` / `shortvideo score-script`
   - `shortvideo_fact_check_script` / `shortvideo fact-check`
   - `shortvideo_check_ad_suitability` / `shortvideo check-ads`
   - `shortvideo_lint_packaging` / `shortvideo package`
   - `shortvideo_lint_social_seo` / `shortvideo seo-pack`
   - `shortvideo_analyze_audio` / `shortvideo analyze`
   - `shortvideo_sync_word_timings` / `shortvideo word-sync`
   - `shortvideo_tighten_audio` / `shortvideo tighten`
   - `shortvideo_plan_continuity` / `shortvideo plan`
   - `shortvideo_prepare_flow_job` / `shortvideo flow-prep`
   - `shortvideo_generate_scenes` / `shortvideo gen-scenes`
   - `shortvideo_sync_flow_media` / `shortvideo flow-sync` (plus `shortvideo clean-wm`)
   - `shortvideo_check_visual_continuity` / `shortvideo check-continuity`
   - `shortvideo_check_scroll_stop` / `shortvideo check-scroll`
   - `shortvideo_scaffold_project` / `shortvideo scaffold`
   - `shortvideo_validate_project` / `shortvideo validate`
   - `shortvideo_render_video` / `shortvideo render`
   - `shortvideo_episode_state` / `shortvideo episode-state`
   - `shortvideo_analyze_retention` / `shortvideo retention`
   - `shortvideo_rank_outliers` / `shortvideo outliers`
   - `shortvideo_analyze_social_metrics` / `shortvideo social-metrics`
   - `shortvideo_audit_channel` / `shortvideo audit`
   - `shortvideo_generate_voice` / `shortvideo voice`
3. **Installing in one step (Zero external dependencies & zero manual Settings):** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp`) to install `ShortVideo` MCP (`127` unified tools)/CLI/Skills and build `~/.config/shortvideo/deepx-google-flow-nano-banana-3.zip`. Then, whenever `webview_extension_install` / `webview_extension_set_enabled` MCP tools are available, the agent MUST immediately call `webview_extension_install(zip_path="~/.config/shortvideo/deepx-google-flow-nano-banana-3.zip", extension_id="deepx-google-flow")` and `webview_extension_set_enabled(extension_id="deepx-google-flow", enabled=true)` so the live WebView worker starts with zero manual clicks in Settings.
