# AGENTS.md — Universal Agent Instructions (Codex / Antigravity / Universal)

This repository provides a complete **Skill + Plugin + MCP Server + CLI** for producing 9:16 2D comic-style vertical videos (YouTube Shorts, Instagram Reels, Facebook Reels).

1. **Read `SKILL.md` first** for the exact 4-act script formula, 2025–2026 monetization rules, 1080x1920 3-zone visual spec, and `style_lock` prompt.
2. **Use the MCP server (`shortvideo-mcp` / `python3 -m mcp_server`) or CLI (`shortvideo` / `python3 -m shortvideo`)** rather than rewriting rendering logic from scratch:
   - `shortvideo_get_playbook` / `shortvideo playbook`
   - `shortvideo_analyze_audio` / `shortvideo analyze`
   - `shortvideo_scaffold_project` / `shortvideo scaffold`
   - `shortvideo_validate_project` / `shortvideo validate`
   - `shortvideo_render_video` / `shortvideo render`
3. **Installing in one step:** Run `./install.sh` (or `python3 install.py`).
