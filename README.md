# ShortVideo — AI Comic Story & "What If" Short-Form Video Studio

A complete, reusable production playbook and Python + FFmpeg rendering engine for creating **faceless, scroll-stopping 9:16 vertical videos** (YouTube Shorts, Instagram Reels, Facebook Reels) in the **2D bold-outline comic storytelling style** (`@sochozaratv` layout).

Designed so **any AI agent** (AntiGem, Gemini CLI, Claude Code, Codex) can install this repo as a skill and produce consistent, monetization-safe, high-retention videos end-to-end.

## Key Features
- **3-Zone Black Letterbox Layout (`1080x1920`, `30fps`)**:
  - **Top Bar:** 2-line bold White + Yellow (`#FFD400`) hook header with crisp custom emojis.
  - **Center `1:1` Viewport:** Rapid-cut (`1.5–3.5s`) 2D comic scenes with smooth Ken Burns zoom/pan, impact micro-shake, and subtle white-flash cuts (no AI video generation required).
  - **Bottom Bar:** Optional `@handle` watermark + word-by-word Yellow-highlighted Hinglish/English captions synced to voiceover pauses.
- **Audio Silence Analyzer (`scripts/analyze_audio.py`)**: Automatically extracts speech segments from any `.wav`/`.mp3` using `ffprobe` + `ffmpeg silencedetect`.
- **Config-Driven Video Builder (`scripts/build_short_video.py`)**: Reads a single `project.json`, synthesizes a copyright-free 3-act ambient BGM bed + transition whooshes/sub-thuds (or uses custom BGM), renders word-synced captions, and outputs a ready-to-upload MP4.
- **Agent Playbook (`SKILL.md`)**: Includes the complete niche strategy, 4-act script formula, 2025–2026 YPP/Meta monetization safety rules, and **DeepX Google Flow MCP** batch generation workflow.

## Requirements
- Python 3.9+
- `Pillow` (`pip install -r requirements.txt`)
- `ffmpeg` and `ffprobe` available in `PATH`

## Quick Start

1. **Analyze your voiceover timestamps:**
   ```bash
   python3 scripts/analyze_audio.py --audio path/to/voiceover.wav
   ```

2. **Build a video from `project.json`:**
   ```bash
   python3 scripts/build_short_video.py \
     --config examples/tesla_whatif/project.json \
     --output output/final_reel.mp4
   ```

## Installing as an Agent Skill
Clone this repo or point your AI coding/agent assistant to `SKILL.md` (also mirrored at `.agents/skills/shortvideo/SKILL.md`):
```bash
git clone https://github.com/sagarku03/ShortVideo.git
```
Then tell your agent: *"Read `ShortVideo/SKILL.md` and create a new reel in this exact style."*
