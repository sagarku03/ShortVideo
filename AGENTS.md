# AGENTS.md — Universal Agent Instructions (Codex / Antigravity / Universal)

This repository provides a complete **Skill + Plugin + MCP Server + CLI** for producing clean, effect-free 9:16 continuous 2D comic vertical videos (YouTube Shorts, Instagram Reels, Facebook Reels).

1. **Read `SKILL.md` first** for the 5-pillar 360° dynamic consistency pipeline (2–3 World Bibles, neutral `@character`/`@prop` anchors only, non-repeating 360° camera rotation every 0.4s–0.85s, anti-tripod rules, and in-art comic cues).
2. **Use the MCP server (`shortvideo-mcp` / `python3 -m mcp_server`) or CLI (`shortvideo` / `python3 -m shortvideo`)** rather than rewriting rendering logic from scratch:
   - `shortvideo_get_playbook` / `shortvideo playbook`
   - `shortvideo_analyze_audio` / `shortvideo analyze`
   - `shortvideo_tighten_audio` / `shortvideo tighten`
   - `shortvideo_plan_continuity` / `shortvideo plan`
   - `shortvideo_scaffold_project` / `shortvideo scaffold`
   - `shortvideo_validate_project` / `shortvideo validate`
   - `shortvideo_render_video` / `shortvideo render`
3. **Installing in one step:** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp`).
