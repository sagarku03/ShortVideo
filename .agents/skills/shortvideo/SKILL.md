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
2. **Act 2 — Visual Twist & Escalation (3–35s):** Short punchy lines (`1.5–3.5s` each) that shift camera angles or escalate stakes every cut.
3. **Act 3 — Psychological / Universal Takeaway (35–55s):** Reframe the story into a named psychology concept or deep life truth to drive **Saves & Shares**.
4. **Act 4 — Open Reflective Closing:** End on a sharp thought-provoking question or seamless loop back to Scene 1.

### Monetization Safety Rules (YouTube YPP & Meta CMP)
- Never churn out a 5-image slideshow with flat robotic TTS (risks *Inauthentic Content* demonetization).
- Use **20–25+ distinct scene illustrations** per minute (wide shot, eye close-up, over-the-shoulder, reaction shot, symbolic metaphor).
- Use an **expressive human or high-grade neural voiceover** + dynamic Ken Burns motion (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `shake_zoom` + white flash on impact cuts) + ambient BGM & transition SFX.
- Remind the user to enable platform **AI disclosure labels** (`Altered Content` on YouTube, `AI Info` on Meta) when publishing.

---

## 3. Exact Visual & Layout Spec (`1080x1920`, `30fps`)

- **Background:** `#000000` pure black letterbox.
- **Top Header (`y = 0..410`):** 2-line bold condensed sans-serif title (`74px`). Mix **White `#FFFFFF`** with key curiosity words in **Yellow `#FFD400`** and crisp emoji tokens (`⚡`, `💀`, `🔥`, `💡`, `⚠️`, `👊`, `🧠`, `✅`, `❌`).
- **Center `1:1` Comic Frame (`1080x1080` at `y = 410..1490`):**
  - Shared `style_lock` prompt for image generators:
    > `Clean 2D comic book / graphic novel illustration style, bold black ink outlines, flat cel-shading, warm dramatic high-contrast colors, expressive minimalist cartoon characters with dot/oval eyes and thick expressive eyebrows, NO embedded text, NO watermarks, NO speech text, 1:1 square aspect ratio.`
  - Define consistent character traits (hair, outfit, build, age) and keep them identical across all scene prompts.
- **Bottom Caption Zone (`y = 1490..1920`):**
  - Optional subtle `@handle` watermark at `y = 1504`.
  - Word-by-word animated captions (`54px` Bold) in chunks of **1–3 words (max 24 chars)** at `y = 1615`: active spoken word highlighted in **Yellow `#FFD400`**, other words in **White `#FFFFFF`**.

---

## 4. End-to-End Execution Pipeline

1. **Script:** Write the hook, 4-act voiceover script (with `,` and `...` for natural pauses), and 20–25 scene prompts. Obtain the `.wav`/`.mp3` voiceover from the user or TTS tool.
2. **Analyze Audio:** Run `shortvideo_analyze_audio` to capture exact duration and `speech_segments`.
3. **Scaffold Config:** Call `shortvideo_scaffold_project` to generate `project.json`, then customize `title_lines` (split white/yellow/emoji tokens) and populate `phrases[].text` with the exact spoken lines.
4. **Generate Scenes:** Generate all `1:1` 2D comic images (via Flow/image MCP or image generator) using `master_style_lock` and save as `scene_01.png` ... `scene_NN.png` inside `scenes_dir`. Spot-check images visually.
5. **Validate & Render:** Run `shortvideo_validate_project`, then `shortvideo_render_video`. Inspect the final MP4 before delivering.
