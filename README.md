# ShortVideo

Universal **Skill + Plugin + MCP Server + Rendering Engine** for creating faceless, high-retention **9:16 2D comic-style vertical videos** for **YouTube Shorts, Instagram Reels, and Facebook Reels**.

Compatible with **AntiGem / Antigravity, Claude Code, OpenAI Codex, Gemini CLI, and Cursor**.

---

## What's Inside
- **Pure-Python MCP Server (`mcp_server/server.py`)**: Stdio JSON-RPC 2.0 server (no external MCP SDK required) exposing 5 tools:
  - `shortvideo_get_playbook`
  - `shortvideo_analyze_audio`
  - `shortvideo_scaffold_project`
  - `shortvideo_validate_project`
  - `shortvideo_render_video`
- **Universal Agent Skills & Plugin Manifests**:
  - `SKILL.md` + `.agents/skills/shortvideo/SKILL.md`
  - `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`
  - `plugin.json`, `.claude-plugin/plugin.json`
- **CLI & Python Library (`shortvideo/`)**:
  - `1080x1920` `30fps` black letterbox renderer with White/Yellow hook titles, supersampled emojis, Ken Burns zoom/pan/impact-shake/white-flash transitions, word-by-word Yellow captions, optional `@handle` watermark, and synthesized copyright-free 3-act BGM + transition SFX.
- **Automatic Semantic Versioning (`.github/workflows/auto-version.yml`)**:
  - Starts at `1.0.0` and automatically bumps patch (`1.0.0` → `1.0.1` → `1.0.2`), commits, tags `vX.Y.Z`, and creates a GitHub Release on every push to `main` (supports `[minor]` / `[major]` in commit messages).

---

## Prerequisites
- **Python 3.9+**
- **FFmpeg & FFprobe** in `PATH`:
  - **Termux (Android):** `pkg install python ffmpeg`
  - **Ubuntu / Debian:** `sudo apt update && sudo apt install -y python3 python3-venv ffmpeg`
  - **macOS:** `brew install python ffmpeg`

---

## One-Command Installation (Everything Installed Together)

```bash
git clone https://github.com/sagarku03/ShortVideo.git
cd ShortVideo
./install.sh
```

Or run the cross-platform Python installer directly (add `--register-mcp` to also write MCP entries into supported agent configs automatically):

```bash
python3 install.py --register-mcp
```

`install.py` automatically:
1. Verifies Python 3.9+, `ffmpeg`, and `ffprobe`.
2. Creates `.venv` (or uses active Python) and installs `ShortVideo` + `Pillow` (`pip install -e .`).
3. Installs the `shortvideo` skill into `~/.agents/skills/shortvideo/`, `~/.claude/skills/shortvideo/`, `~/.codex/skills/shortvideo/`, and `~/.gemini/config/skills/shortvideo/` (where applicable).
4. Prints the exact ready-to-use MCP configuration JSON for Claude Code, Codex, Gemini CLI / Antigravity, and Cursor.

---

## Manual MCP Configuration

Add to your agent's MCP config (`~/.claude.json`, `.mcp.json`, `~/.codex/config.toml`, or Antigravity/Gemini `mcpServers`):

```json
{
  "mcpServers": {
    "shortvideo": {
      "command": "/ABSOLUTE/PATH/TO/ShortVideo/.venv/bin/python",
      "args": ["-m", "mcp_server"]
    }
  }
}
```

---

## CLI Usage

```bash
# 1. Print playbook & master style_lock
shortvideo playbook

# 2. Analyze voiceover pauses & duration
shortvideo analyze --audio voiceover.wav --out audio_map.json

# 3. Scaffold a blank project.json aligned to voiceover
shortvideo scaffold \
  --audio voiceover.wav \
  --scenes-dir ./scenes \
  --line1 "Hook Line One" \
  --line2 "Hook Line Two" \
  --out project.json

# 4. Validate project.json & all scene images
shortvideo validate --config project.json

# 5. Render final 9:16 MP4
shortvideo render --config project.json --output output/final.mp4
```

---

## `project.json` Schema

```json
{
  "title_lines": [
    [
      {"text": "Top Line ", "color": "WHITE"},
      {"text": "HIGHLIGHT", "color": "YELLOW"},
      {"text": " ", "color": "WHITE"},
      {"text": "⚡", "type": "emoji"}
    ],
    [
      {"text": "Second Line", "color": "YELLOW"},
      {"text": " continuation ", "color": "WHITE"},
      {"text": "💀", "type": "emoji"}
    ]
  ],
  "watermark": "@your_handle",
  "audio_path": "voiceover.wav",
  "scenes_dir": "scenes",
  "bgm_volume": 0.85,
  "scenes": [
    {"file": "scene_01.png", "start": 0.0, "end": 2.4, "motion": "zoom_in", "flash": false},
    {"file": "scene_02.png", "start": 2.4, "end": 5.1, "motion": "shake_zoom", "flash": true}
  ],
  "phrases": [
    {"start": 0.05, "end": 2.1, "text": "Opening hook sentence."},
    {"start": 2.4, "end": 4.9, "text": "Second punchy line."}
  ]
}
```

Supported `motion` modes: `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `shake_zoom`.
Supported header `emoji` tokens: `⚡`, `💀`, `🔥`, `💡`, `⚠️`, `👊`, `🧠`, `✅`, `❌` (plus `NotoColorEmoji` fallback).
