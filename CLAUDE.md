# CLAUDE.md — Claude Code Instructions

Follow `SKILL.md` for the full 9:16 continuous 2D comic Short/Reel workflow.

- **One-step setup:** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp`) to link the MCP server and skill into Claude Code automatically.
- **MCP Server:** Exposed via `.claude-plugin/plugin.json` (`python3 -m mcp_server`) with tools `shortvideo_get_playbook`, `shortvideo_score_hooks`, `shortvideo_lint_packaging`, `shortvideo_analyze_audio`, `shortvideo_tighten_audio`, `shortvideo_plan_continuity`, `shortvideo_prepare_flow_job`, `shortvideo_sync_flow_media`, `shortvideo_scaffold_project`, `shortvideo_validate_project`, `shortvideo_render_video`, `shortvideo_analyze_retention`, and `shortvideo_rank_outliers`.
- **CLI fallback:** `python3 -m shortvideo --help`.
