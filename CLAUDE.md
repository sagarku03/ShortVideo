# CLAUDE.md — Claude Code Instructions

Follow `SKILL.md` for the full `@SochWhatIf` 9:16 continuous 2D comic Short/Reel workflow (`1.2s–2.5s` readable medium pacing with `-33ms` trigger-word onset sync).

- **One-step setup:** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp`) to link the MCP server and skill into Claude Code automatically.
- **20-Tool MCP Server:** Exposed via `.claude-plugin/plugin.json` (`python3 -m mcp_server`) with tools `shortvideo_get_playbook`, `shortvideo_discover_topics`, `shortvideo_score_hooks`, `shortvideo_score_script`, `shortvideo_fact_check_script`, `shortvideo_lint_packaging`, `shortvideo_analyze_audio`, `shortvideo_tighten_audio`, `shortvideo_plan_continuity`, `shortvideo_prepare_flow_job`, `shortvideo_generate_scenes`, `shortvideo_sync_flow_media`, `shortvideo_scaffold_project`, `shortvideo_validate_project`, `shortvideo_render_video`, `shortvideo_episode_state`, `shortvideo_analyze_retention`, `shortvideo_rank_outliers`, `shortvideo_audit_channel`, and `shortvideo_generate_voice`. Handle all 3 user modes cleanly, loop `shortvideo_fact_check_script` until `APPROVED_FINAL`, and synthesize expressive `sonic-3` storytelling narration (with Gemini backup & checkpoint resume).
- **CLI fallback:** `python3 -m shortvideo --help`.
