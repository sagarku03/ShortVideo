# GEMINI.md — Gemini CLI & Antigravity / AntiGem Instructions

Read `SKILL.md` before producing any Short or Reel.

- **One-step setup:** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp` on Termux/system Python).
- **MCP Tools:** Connect `python3 -m mcp_server` (`cwd` set to repo root) to expose `shortvideo_get_playbook`, `shortvideo_analyze_audio`, `shortvideo_tighten_audio`, `shortvideo_plan_continuity`, `shortvideo_scaffold_project`, `shortvideo_validate_project`, and `shortvideo_render_video`.
- **Film-Director Visual Planning:** Run `shortvideo_plan_continuity` first so frames alternate across the 5 Director Visual Modes (`LITERAL_ACTION`, `REACTION_SHOT`, `INSERT_CUTAWAY`, `METAPHORICAL_SYMBOL`, `CONTRAST_SCALE`), stay under the **35% Hero-Prop Cap** (never paste the main story object into every shot or into Act 3 real-life lessons), use neutral `@character` anchors ONLY (never pass static room photos), and rotate 360° camera angles on every `0.4s–0.85s` beat.
