---
name: shortvideo
version: 1.0.2
description: Universal Faceless 2D Comic Storytelling Short & Reel Producer (MCP Server + Skill + CLI). Works across AntiGem/Antigravity, Claude Code, Codex, and Gemini CLI to create monetization-safe 1080x1920 9:16 vertical videos for YouTube Shorts, Instagram Reels, and Facebook Reels.
---

# ShortVideo Studio — Universal 2D Comic Reel & Short Producer

Produce **scroll-stopping, high-retention, monetization-safe 9:16 vertical videos** designed for simultaneous cross-posting across **YouTube Shorts, Instagram Reels, and Facebook Reels** without watermarks.

---

## 1. Available Tools (MCP Server & CLI)

Prefer the MCP server (`python3 -m mcp_server` / `shortvideo-mcp`) or CLI (`python3 -m shortvideo` / `shortvideo`):

| Purpose | MCP Tool | CLI Command |
| :--- | :--- | :--- |
| Get visual specs, script rules & `style_lock` | `shortvideo_get_playbook` | `shortvideo playbook` |
| Extract audio duration & speech timestamps | `shortvideo_analyze_audio` | `shortvideo analyze --audio <file>` |
| Compress dead pauses (>0.20s) for tight pacing | `shortvideo_tighten_audio` | `shortvideo tighten --audio <in> --out <wav>` |
| Scaffold generic `project.json` from audio | `shortvideo_scaffold_project` | `shortvideo scaffold --audio <file> --scenes-dir <dir> --out project.json` |
| Validate `project.json` & scene assets | `shortvideo_validate_project` | `shortvideo validate --config project.json` |
| Render final `1080x1920` `30fps` MP4 | `shortvideo_render_video` | `shortvideo render --config project.json --output out.mp4` |

---

## 2. Content & Retention Strategy

### High-Retention Cross-Platform Niches
1. **"What If" Alternate History & Time-Travel Mashups**
2. **Dark Psychology & Consumer/System Traps**
3. **Everyday Legal / Consumer Rights & Hidden Engineering Secrets**

### 4-Act Script Structure (~135–160 words for 50–65s)
1. **Act 1 — Instant Hook (0–3s):** Start directly inside the tension or premise. Never open with *"Hello"* or *"Welcome back"*.
2. **Act 2 — Visual Twist & Escalation (3–35s):** Short punchy lines (`1.2–2.4s` cuts) that shift camera angles or escalate stakes every cut.
3. **Act 3 — Psychological / Universal Takeaway (35–55s):** Reframe the story into a named psychology concept or deep life truth to drive **Saves & Shares**.
4. **Act 4 — Open Reflective Closing:** End on a sharp thought-provoking question or seamless loop back to Scene 1.

### Monetization & Quality Checklist (YouTube YPP & Meta CMP)
- Never churn out a slow 5-image slideshow with flat robotic TTS (risks *Inauthentic Content* demonetization).
- Aim for **30–42 fast cuts** (`1.2–2.4s` each) by combining **20–25+ distinct 2D flat-cartoon illustrations** with `focal_box` close-up crops (wide shot → character face → object detail).
- Always run `shortvideo_tighten_audio` when raw voiceover has long pauses (`>0.25s`), and layer `overlay` (`sparks`, `speed_lines`, `red_tension`, `glow_ring`) + `sfx` (`whoosh`, `impact`, `zap`, `snip`, `crash`, `chime`) + musical 3-act BGM normalized to `-16 LUFS`.
- Remind the user to enable platform **AI disclosure labels** (`Altered Content` on YouTube, `AI Info` on Meta) when publishing.

---

## 3. Exact Visual & Layout Spec (`1080x1920`, `30fps`)

- **Background:** `#000000` pure black letterbox.
- **Top Header (`y = 212..390`):** 2-line bold condensed sans-serif title (`74px`) tightly positioned right above the artwork. Mix **White `#FFFFFF`** with key words in **Yellow `#FFD400`** and crisp emoji tokens (`⚡`, `💀`, `🔥`, `💡`, `⚠️`, `👊`, `🧠`, `✅`, `❌`).
- **Center `1:1` Comic Frame (`1080x1080` at `y = 430..1510`):**
  - Shared `style_lock` prompt:
    > `Clean 2D flat cartoon comic illustration style, bold uniform black ink outlines, cozy cel-shading, warm high-contrast colors, expressive minimalist cartoon characters with simple dot eyes and thick expressive eyebrows, NO embedded text, NO watermarks, NO corner logos, 1:1 square aspect ratio.`
  - Enable `"crop_corner_badge": true` (default) when using AI image generators that place small corner icons.
- **Bottom Caption Zone (`y = 1554`):**
  - Word-by-word animated captions (`60px` Bold, `65px` active pop, `4px` black stroke) in chunks of **1–3 words (max 22 chars)** right below the artwork: active spoken word in **Yellow `#FFD400`**, other words in **White `#FFFFFF`**.
  - Spoken digit sequences (`1901`, `2026`) are automatically weighted for spoken syllable duration.

---

## 4. End-to-End Execution Pipeline

1. **Script & Voiceover:** Write the hook, 4-act voiceover script, and 20–25+ scene prompts. Obtain the `.wav`/`.mp3` voiceover.
2. **Tighten & Analyze Audio:** Run `shortvideo_tighten_audio` (if pauses >0.25s) or `shortvideo_analyze_audio` to get exact `speech_segments`.
3. **Scaffold & Customize `project.json`:** Call `shortvideo_scaffold_project`, customize `title_lines`, split any long (>2.5s) segments into fast multi-angle `scenes[]` using `focal_box`, `overlay`, `punch`, and `sfx`, and populate exact `phrases[].text`.
4. **Generate Scenes:** Generate all `1:1` 2D flat-cartoon comic images using `master_style_lock` and save as `scene_01.png` ... `scene_NN.png`. Spot-check visually.
5. **Validate & Render:** Run `shortvideo_validate_project`, then `shortvideo_render_video`. Inspect the final MP4 before delivering.
