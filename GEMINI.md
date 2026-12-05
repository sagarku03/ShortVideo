# GEMINI.md — Gemini CLI & Antigravity / AntiGem Instructions

Read `SKILL.md` before producing any Short or Reel.

- **One-step setup:** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp` on Termux/system Python).
- **MCP Tools:** Connect `python3 -m mcp_server` (`cwd` set to repo root) to expose `shortvideo_get_playbook`, `shortvideo_analyze_audio`, `shortvideo_tighten_audio`, `shortvideo_plan_continuity`, `shortvideo_scaffold_project`, `shortvideo_validate_project`, and `shortvideo_render_video`.
- **Frame-to-Frame Continuous Image Generation:** Lock **max 2–3 visual worlds** across the video, create Character + World Anchor Sheets first, plan `65–100+` chained `0.4s–0.85s` keyframes with `shortvideo_plan_continuity`, and pass both character/world refs and the previous keyframe (`Frame N-1`) into every generation call using `master_style_lock` + `continuity_prompt_suffix` (zero video zoom/pan/overlays).
