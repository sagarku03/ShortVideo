# ShortVideo

Universal **Skill + Plugin + MCP Server + Clean Rendering Engine** for creating faceless, high-retention **9:16 2D comic-style vertical videos** for **YouTube Shorts, Instagram Reels, and Facebook Reels**.

Compatible with **AntiGem / Antigravity, Claude Code, OpenAI Codex, Gemini CLI, and Cursor**.

---

## Core Style Philosophy
- **Zero Artificial Effects:** No zoom-in, no zoom-out, no pan, no shake, no white flashes, and no distracting overlays. Every `1:1` illustration is displayed **still, crisp, and full-frame**.
- **Rapid Sequential Storytelling (`0.4s – 0.8s` per frame):** Voiceover lines are broken into short micro-action beats (~60–100+ frames per 60s video) so visual progression feels naturally animated.
- **Strict Character & Topic Consistency:** Character Reference Sheets are generated first and attached as references across every sequential scene frame.

---

## What's Inside
- **Pure-Python MCP Server (`mcp_server/server.py`)**: Stdio JSON-RPC 2.0 server (zero external MCP SDK required) exposing 6 tools:
  - `shortvideo_get_playbook`
  - `shortvideo_analyze_audio`
  - `shortvideo_tighten_audio`
  - `shortvideo_scaffold_project`
  - `shortvideo_validate_project`
  - `shortvideo_render_video`
- **Universal Agent Skills & Plugin Manifests**:
  - `SKILL.md` + `.agents/skills/shortvideo/SKILL.md`
  - `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`
  - `plugin.json`, `.claude-plugin/plugin.json`
- **CLI & Python Library (`shortvideo/`)**:
  - `1080x1920` `30fps` black letterbox renderer with tight White/Yellow hook titles, supersampled emojis, steady full-frame `1:1` sequential scenes, word-by-word Yellow/White captions, optional `@handle` watermark, and subtle `-16 LUFS` background music mix.
- **Automatic Semantic Versioning (`.github/workflows/auto-version.yml`)**:
  - Automatically bumps patch (`1.0.0` → `1.0.1` → `1.0.2`), commits, tags `vX.Y.Z`, and creates a GitHub Release on every push to `main` (supports `[minor]` / `[major]` in commit messages).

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
./install.sh --register-mcp
```

---

## CLI Usage

```bash
# 1. Print playbook & master style_lock
shortvideo playbook

# 2. Tighten dead voiceover pauses & inspect timestamps
shortvideo tighten --audio voiceover.wav --out voiceover_tight.wav

# 3. Scaffold a 0.4s-0.8s sequential project.json aligned to voiceover
shortvideo scaffold \
  --audio voiceover_tight.wav \
  --scenes-dir ./scenes \
  --line1 "Hook Line One" \
  --line2 "Hook Line Two" \
  --frame-sec 0.6 \
  --out project.json

# 4. Validate project.json & all scene images
shortvideo validate --config project.json

# 5. Render clean effect-free 9:16 MP4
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
  "bgm_volume": 0.65,
  "scenes": [
    {"file": "scene_001.png", "start": 0.0, "end": 0.55},
    {"file": "scene_002.png", "start": 0.55, "end": 1.15}
  ],
  "phrases": [
    {"start": 0.0, "end": 1.15, "text": "Opening hook line."}
  ]
}
```
