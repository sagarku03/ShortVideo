# GEMINI.md — Gemini CLI & Antigravity / AntiGem Instructions

Read `SKILL.md` before producing any Short or Reel.

- **One-step setup:** Run `./install.sh` or `python3 install.py`.
- **MCP Tools:** Connect `python3 -m mcp_server` (cwd set to repo root or installed via `pip install -e .`) to expose `shortvideo_get_playbook`, `shortvideo_analyze_audio`, `shortvideo_scaffold_project`, `shortvideo_validate_project`, and `shortvideo_render_video`.
- **Image Generation:** When DeepX Flow MCP or any image tool is available, generate 20–25+ `1:1` 2D bold-outline comic scenes using `master_style_lock` from `shortvideo_get_playbook`, then pass the mapped scenes + audio to `shortvideo_render_video`.
