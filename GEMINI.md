# GEMINI.md — Gemini CLI & Antigravity / AntiGem Instructions

Read `SKILL.md` before producing any Short or Reel.

- **One-step setup:** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp` on Termux/system Python).
- **13 MCP Tools (`shortvideo`):** Connect `python3 -m mcp_server` (`cwd` set to repo root) to expose `shortvideo_get_playbook`, `shortvideo_score_hooks`, `shortvideo_lint_packaging`, `shortvideo_analyze_audio`, `shortvideo_tighten_audio`, `shortvideo_plan_continuity`, `shortvideo_prepare_flow_job`, `shortvideo_sync_flow_media`, `shortvideo_scaffold_project`, `shortvideo_validate_project`, `shortvideo_render_video`, `shortvideo_analyze_retention`, and `shortvideo_rank_outliers`.
- **AntiGem Google Flow Bridge:** Keep AntiGem's built-in `extension_deepx-google-flow` enabled (it runs inside the AntiGem browser session). Use `shortvideo_prepare_flow_job` to generate ready-to-dispatch `deepx_generate` payloads (`anchor_job` + `scene_job`), check `deepx_doctor` first (`settingsTrigger: true`), generate **100% unique rotating-angle scenes (`1 cut = 1 unique image`, ZERO repeated scenes)** in one multi-part pipelined job, and run `shortvideo_sync_flow_media` to validate, order, number into `scenes/`, and clear `~/flow-media/` before `shortvideo_validate_project` and `shortvideo_render_video`.
