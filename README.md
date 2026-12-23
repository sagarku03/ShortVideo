# ShortVideo

Universal **Skill + Plugin + MCP Server + Clean Rendering Engine** dedicated strictly to **"What If Scenarios"** faceless, high-retention **9:16 2D comic vertical videos** for **YouTube Shorts, Instagram Reels, and Facebook Reels**.

Compatible with **AntiGem / Antigravity, Claude Code, OpenAI Codex, Gemini CLI, and Cursor**.

---

## Owner Rules & Core Style Philosophy (`RULES.md`)
Read [`RULES.md`](./RULES.md) before making any changes or generating videos — it is the **Single Source of Truth** loaded live by `shortvideo_read_production_rules` and `shortvideo rules`. AI agents must strictly follow only what is in `RULES.md` without improvising unrequested styles or effects:
- **Strictly 2D Flat Comic Artwork ONLY (Zero Realistic/3D Images):** Clean 2D flat cartoon comic illustrations with uniform bold black ink outlines and flat cel-shading (`Nano Banana 2.1` ONLY). Strictly NO photorealistic photos, NO 3D CGI, and automated `NON_2D_STYLE` rejection in `image_quality_check.py` / `sync_flow_media` / `validate_project`.
- **Smooth Panel-Only Micro-Motion (`subtle_drift`):** Zero cheesy shakes, white flashes, or distortion overlays. Each borderless `3:4` portrait panel uses clean `1.05x` panel-only Ken-Burns drift (or optional `still` mode) while the `#000000` canvas, Top Header, Captions, and Watermark remain rock-steady stationary.
- **Strict Niche Lock (`"What If Scenarios"` ONLY):** Focused 100% on speculative cause-and-effect `"What If"` scenarios (alternate history, Earth/space physics, economy, society) — strictly NO psychology lectures, NO self-help moralizing, and NO unrelated tutorials.
- **Film-Director Visual Planning (`<= 35%` Hero-Prop Cap + 100% Unique Cuts):** Every beat is directed across 5 narrative visual modes — `LITERAL_ACTION`, `REACTION_SHOT` (Kuleshov emotion), `INSERT_CUTAWAY` (telling details/stakes), `METAPHORICAL_SYMBOL`, and `CONTRAST_SCALE` — with 1 unique artwork per cut (zero repeated frames) and Act 3 scaling into 2nd/3rd-order scenario fallout.
- **360° Dynamic Camera Continuity (Zero Static Tripod):** Lock **2–3 World Bibles** and neutral-backdrop `@character` anchors ONLY (never attach a single-angle front room photo across shots) while rotating camera angle + shot size on **every single cut** (`Side Wide` → `OTS` → `90° Top-Down` → `180° Reverse` → `POV` → `Macro` → `Worm's-Eye` → `Profile` → `Dutch Action` → `Rear Aftermath`).
- **Medium Readable Storytelling (`1.2s – 2.5s` per frame, `1.65s` target):** Voiceover lines are broken into `~32–46` directed beats per 60s video (`>=0.90s` human Working-Memory comprehension floor, `~1.3s` hook cuts, `-33ms` trigger-word onset lead) using drawn in-art cues (`?`/`!!`, white arrows, shadow bars, slash streaks).

---

## What's Inside
- **Pure-Python Unified MCP Server (`mcp_server/server.py`)**: Stdio JSON-RPC 2.0 server exposing **110 tools** in one connection (**38 `shortvideo_*` tools + 6 `zernio_*` publishing/analytics/inbox/automation suite tools + all 66 bundled `flow_*` Google Flow Nano Banana 2.1 tools** proxied cleanly to AntiGem's live WebView worker):
  - `shortvideo_research_topic_web` *(Real-time 50+ source TODAY-dated deep web research + full page reading + consensus cross-checking)*
  - `shortvideo_prepare_video_pipeline` *(Fast 1-call pre-Flow autopilot: duplicate gate, fact-check, Rohan `sonic-3.6` TTS, 360° plan & chunked `<=10` `Nano Banana 2.1` Flow jobs)*
  - `shortvideo_finish_and_render_video` *(Fast 1-call post-Flow autopilot: parallel sync, dual corner-badge cleanup, `NON_2D_STYLE` QA, project config, audit & 2K 60fps render)*
  - `shortvideo_read_production_rules`
  - `shortvideo_find_whatif_topics` *(3-way engine: user topic evaluator, #1 live Trending-Hybrid + Evergreen selector, viewer `AUDIENCE_DEMAND`, or 10-20 MMR-diversified suggestions with published-video duplicate blocking)*
  - `shortvideo_check_topic_already_published` *(Cross-lingual Hindi/Hinglish/English duplicate detector against persistent repo + `/sdcard` published ledger)*
  - `shortvideo_list_published_videos` *(Lists all published & rendered videos with Instagram/YouTube/Facebook counts)*
  - `shortvideo_mark_video_published` *(Marks uploaded across Instagram+YouTube+Facebook & git-pushes `registry/published_videos.json` with `[skip ci]` — zero version bump)*
  - `shortvideo_mine_viewer_comments` *(Harvests viewer questions, Part-2 sequel demand, & myth objections from exports or YouTube Data API)*
  - `shortvideo_score_opening_hooks` *(21 bilingual EN/Hinglish hook formulas + 5-property scorer)*
  - `shortvideo_score_narration_script` *(full-script retention auditor: 28–55s tight sweet spot / flexible 25–66s, 7-year-old simple everyday Hindi clarity, <=14w CLT syntax, dual re-hooks, Peak-End loop)*
  - `shortvideo_fact_check_narration_script` *(FActScore + CRITIC atomic claim verification loop via Wikipedia REST, Wikidata & OpenAlex until `APPROVED_FINAL`)*
  - `shortvideo_check_youtube_ad_safety` *(YPP Yellow-Icon trigger scanner + EDSA educational framing + Studio Self-Certification guide)*
  - `shortvideo_check_title_and_hook_fit` *(Title + Top Header truncation, IG/FB caption & duplicate linter)*
  - `shortvideo_generate_social_seo_pack` *(Multi-platform Reels/Facebook/Shorts SEO, 5 CTR title angles, AI-slop humanizer & YouTube GEO pack)*
  - `shortvideo_analyze_voiceover_timing`
  - `shortvideo_generate_word_timings_vtt` *(Groq Whisper `whisper-large-v3` 3-digit ms `HH:MM:SS.mmm` 1-word-per-cue `.vtt` + phonetic/numeric DP script aligner for pixel-locked visual planning)*
  - `shortvideo_trim_voiceover_silences`
  - `shortvideo_plan_scene_storyboard` *(Trigger-word onset sync + 1.2s–2.5s readable pacing)*
  - `shortvideo_build_flow_image_prompts` *(AntiGem Google Flow bridge — defaults to `Nano Banana 2.1` with automatic `2 Lite` quota fallback)*
  - `shortvideo_generate_scenes_gemini_backup` *(Headless Gemini Interactions API fallback scene generator)*
  - `shortvideo_import_flow_scene_images` *(Auto-validate, Visual QA check, clean corner AI watermarks & sync `~/flow-media` -> `scenes/`)*
  - `shortvideo_check_scene_color_consistency` *(64-bit dHash similarity + 32-bin RGB histogram drift + FFmpeg `eq` palette harmonizer)*
  - `shortvideo_check_first_frame_contrast` *(0.5s center-45% saliency, 216px thumbnail clarity, WCAG header contrast, & Dark/Light UI simulator)*
  - `shortvideo_create_project_config` *(Auto-rotating themes, safe-zone captions, BGM moods, De-essed Voice EQ & `subtle_drift` option)*
  - `shortvideo_validate_project_config` *(Strictly enforces unique non-repeated scenes, Visual QA blank/2x2 grid checks, & sync)*
  - `shortvideo_render_mp4_video` *(Fast `.ppm` concat + `0.15s` Scene-Last→Scene-1 loop cross-dissolve + parabolic zero-click BGM loop + `BT.709` + `-14 LUFS @ 48 kHz` + auto `.srt`, `_cover.png` & SEO pack)*
  - `shortvideo_manage_video_progress` *(Checkpoint & crash-safe resume tracker per video folder)*
  - `shortvideo_analyze_retention_csv` *(YouTube Studio CSV diagnostics + closed-loop channel memory update)*
  - `shortvideo_rank_outlier_videos` *(Channel-median outlier tracker, swipe bank saver & closed-loop memory tuning)*
  - `shortvideo_calculate_post_engagement` *(Instagram/YouTube/Facebook engagement, save rate, share rate & CTR calculator)*
  - `shortvideo_audit_channel_compliance` *(10-video anti-template diversity & YPP compliance scorer)*
  - `shortvideo_generate_voiceover_audio` *(Cartesia Sonic-3.6 continuous Hindi Rohan narration with Gemini 3.8 TTS fallback)*
  - **Full Zernio API v2 Instagram + YouTube Management Suite (`zernio_*`)**: `zernio_auth_security` *(AES-256-GCM encrypted vault in `~/.config/shortvideo/secrets.enc.json` + live `verify_auth`)*, `zernio_accounts_and_queues` *(v2 OAuth connections for IG Login / FB Login / YouTube / invite links, Profile & Account CRUD, YouTube playlists/destinations & captions/transcripts, staggered `3/day` `240m` IST queues, IG sounds/hashtags/relationships/collabs)*, `zernio_publish_or_schedule` *(1-shot `publish_video`, v2 `thumbnailUrl`, full `youtube_options` incl. `madeForKids`/`containsSyntheticMedia`/`playlistId`/`localizations`, live `edit_youtube_video` & `edit_published_post`, hide/pin, logs & async job status)*, `zernio_analytics` *(native v2 `/metrics/posts`, `/metrics/accounts`, `/metrics/insights` for YT retention curves/daily views/channel insights & IG online followers/breakdowns/Story insights/demographics/best-time)*, `zernio_inbox_and_comments` *(IG + YT comment moderation incl. `heldForReview`/`rejected`/`ban_author`, delete, like/unlike, IG `@mentions`, DMs + search)*, and `zernio_automations_and_webhooks` *(unified v2 `/automations` w/ templates & runs + Standard Webhooks v2 deliveries & redeliver)*
- **Bundled Google Flow WebView Extension (`extensions/shortvideo-google-flow/` + `antigem-plugins.json`)**:
  - Self-contained `shortvideo-google-flow` v1.3.1 (`Nano Banana 2.1` default -> `Nano Banana 2 Lite` quota fallback -> Agent Mode fallback, explicit `Nano Banana 3` thinking/14-ratio support, verified Android submit taps, Character Studio, UI diagnostics, `3:4` dropdown fix, `/asb/` chip tracking, `TrustedHTML` CSP safety).
  - Packaged cleanly to `~/.config/shortvideo/shortvideo-google-flow.zip` via `./install.sh --register-mcp` (one-time Install approval, zero external plugins).
- **Universal Agent Skills & Plugin Manifests**:
  - `SKILL.md` + `.agents/skills/shortvideo/SKILL.md`
  - `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`
  - `plugin.json`, `.claude-plugin/plugin.json`
- **Fast Multi-Threaded Rendering Engine (`shortvideo/`)**:
  - `2K (1440x2560)` `60fps` mobile-safe (`H.264 High@L5.1 yuv420p` + `AAC 48kHz stereo` -> `/sdcard/Download/ShortVideos/` + `/sdcard/Movies/ShortVideos/` Android gallery sync) Shorts+Reels renderer (`BT.709`, parallel resize & PPM state compositing, `.wm_cleaned.json` skip cache, Devanagari `LAYOUT_RAQM`, optional `subtle_drift`, de-essed Voice EQ, `-14 LUFS @ 48 kHz` audio, and automatic `.srt` + `_cover.png` + SEO publish bundle).
- **Automatic Semantic Versioning (`.github/workflows/auto-version.yml`)**:
  - Automatically bumps patch (`1.0.0` → `1.0.1` → `1.0.2`), commits, tags `vX.Y.Z`, and creates a GitHub Release on code pushes to `main` (while skipping `registry/**` / `[skip ci]` published-video memory syncs so publishing videos never triggers unnecessary releases).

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
# 1. Print production rules & master style_lock
shortvideo rules

# 2. Trim dead voiceover silences & inspect timestamps
shortvideo trim-silences --audio voiceover.wav --out voiceover_tight.wav

# 3. Plan 2-3 locked visual worlds & frame-to-frame chained keyframes
shortvideo plan-storyboard \
  --audio voiceover_tight.wav \
  --world "World 1: Trigger Baseline Arena" \
  --world "World 2: Macro Domino Fallout World" \
  --frame-sec 1.65 \
  --out continuity_plan.json

# 4. Create a 1.2s-2.5s medium-paced sequential project.json aligned to voiceover
shortvideo create-project \
  --audio voiceover_tight.wav \
  --scenes-dir ./scenes \
  --line1 "Hook Line One" \
  --line2 "Hook Line Two" \
  --frame-sec 1.65 \
  --out project.json

# 5. Validate project.json, scene pacing stats & all scene images
shortvideo validate-project --config project.json

# 6. Render clean effect-free 2K 60fps 9:16 MP4 -> /sdcard/Download/ShortVideos/
shortvideo render-video --config project.json

# 7. After uploading across Instagram, YouTube & Facebook, sync persistent memory (zero version bump)
shortvideo mark-published --config project.json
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
  "watermark": "@SochWhatIf",
  "audio_path": "voiceover.wav",
  "scenes_dir": "scenes",
  "bgm_volume": 0.65,
  "scenes": [
    {"file": "scene_001.png", "start": 0.0, "end": 1.35},
    {"file": "scene_002.png", "start": 1.35, "end": 2.95}
  ],
  "phrases": [
    {"start": 0.0, "end": 2.95, "text": "Opening hook line."}
  ]
}
```
