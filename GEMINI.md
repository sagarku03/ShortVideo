# GEMINI.md — Gemini CLI & Antigravity / AntiGem Instructions

Read `SKILL.md` before producing any Short or Reel.

- **One-step setup:** Run `./install.sh --register-mcp` (or `python3 install.py --system-python --register-mcp` on Termux/system Python).
- **MCP Tools:** Connect `python3 -m mcp_server` (`cwd` set to repo root) to expose `shortvideo_get_playbook`, `shortvideo_analyze_audio`, `shortvideo_tighten_audio`, `shortvideo_plan_continuity`, `shortvideo_scaffold_project`, `shortvideo_validate_project`, and `shortvideo_render_video`.
- **Film-Director Visual Planning & Fast Execution:** Run `shortvideo_plan_continuity` first (`<=35%` hero-prop cap, 5 Director Modes, Act 3 real-life swap). To keep total production around **10–15 minutes**, generate `48–60` unique rotating-angle scenes in **one pipelined multi-part `deepx_generate` job** (use Shot-Reverse-Shot intercutting for `80–95` `0.4s–0.85s` cuts), ensure Flow UI is out of Agent Side Panel (`settingsTrigger: true`) before starting, and let the fast state-cached `shortvideo_render_video` finish in ~1 minute.
