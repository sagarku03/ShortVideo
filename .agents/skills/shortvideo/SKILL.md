---
name: shortvideo
description: End-to-end Faceless 2D Comic Storytelling & "What If" Alternate History Reel/Short Producer (@sochozaratv visual layout). Use when the user asks to create a viral YouTube Short, Instagram Reel, or Facebook Reel using static AI 2D comic illustrations, voiceover sync, word-by-word yellow captions, and copyright-free ambient BGM/SFX.
---

# ShortVideo — Master 2D Comic Reel & Short Producer

You are producing **scroll-stopping, high-retention, monetization-safe 9:16 vertical videos** designed to be cross-posted across **YouTube Shorts, Instagram Reels, and Facebook Reels** without watermarks.

---

## 1. Niche & Storytelling Playbook (Format B: "What If" & System-Exposing Stories)

### Best Cross-Platform Niches
1. **"What If" Alternate History & Time-Travel Mashups** (e.g., Nikola Tesla's Free Wireless Electricity, Ancient vs Modern tech twists).
2. **Dark Psychology & Consumer Traps** (e.g., Overjustification Effect, retail/pricing traps).
3. **Everyday Legal / Consumer Rights & Hidden Engineering Secrets**.

### 4-Act Viral Script Structure (~135–160 words for 50–65s)
1. **Act 1 — Instant Hook (0–3s):** Start straight inside the story or shocking premise. Never say *"Hello dosto"* or *"Welcome back"*.
2. **Act 2 — Rising Curiosity & Twist (3–35s):** Short punchy lines (`1.5–3.5s` each) that force a new visual angle every 2 seconds.
3. **Act 3 — Psychological / Life Reframe (35–55s):** Connect the story to a named psychology concept or deep real-life truth (*"Samjhe? Duniya hamesha..."*). This triggers **Saves & Shares** on IG/FB.
4. **Act 4 — Thought-Provoking Closing / Loop:** End with an open reflective question that connects cleanly back to the opening visual.

### 2025–2026 Monetization Safety Checklist (YouTube YPP + Meta CMP)
- **Never** make a lazy 5-image slideshow with robotic TTS (triggers YouTube *Inauthentic Content* rejection).
- Always generate **20–25+ distinct scene illustrations** (new camera angle every `1.5–3.5s`: wide shot, close-up eye reflection, POV, reaction shot).
- Always use an **expressive human or high-grade neural voiceover** (Cartesia / ElevenLabs / real mic) + sound design (ambient pad + cut whooshes + impact sub-thuds).
- Apply **dynamic motion** on every static image (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `shake_zoom` + subtle white flash on dramatic cuts).
- Remind the user to enable platform **AI disclosure labels** (`Altered Content` on YouTube, `AI Info` on Meta) when uploading realistic/historical AI visuals.

---

## 2. Exact `@sochozaratv`-Style Visual & Typography Specification

- **Canvas:** `1080x1920` (9:16), `30fps`, `#000000` pure black background.
- **Zone 1 — Top Header (`y = 0..410`):**
  - 2-line bold condensed sans-serif title (`BarlowSemiCondensed-ExtraBold`), `74px`.
  - White `#FFFFFF` text with key emotional/curiosity words highlighted in **Yellow `#FFD400`** + crisp emoji icon (`⚡`, `💀`, `🔥`, `👊`, `💡`, `🧠`, `⚠️`).
- **Zone 2 — Center `1:1` Comic Frame (`1080x1080` at `y = 410..1490`):**
  - **Master `style_lock` Prompt (use verbatim for visual consistency):**
    > `Clean 2D comic book / graphic novel illustration style matching @sochozaratv, bold black ink outlines, flat cel-shading, warm dramatic high-contrast colors, expressive minimalist cartoon characters with dot/oval eyes and thick expressive eyebrows, NO embedded text, NO watermarks, NO speech text, 1:1 square aspect ratio.`
  - Define consistent character descriptions (hair, clothing, build, age) and repeat them across scenes.
- **Zone 3 — Bottom Caption Zone (`y = 1490..1920`):**
  - Optional subtle `@handle` watermark centered just below the artwork (`y = 1502`).
  - Word-by-word animated captions (`54px` Bold) in groups of **2–3 words (max ~24 chars)** at `y = 1615`: active spoken word highlighted in **Yellow `#FFD400`**, other words in **White `#FFFFFF`** with subtle dark drop-shadow.

---

## 3. Step-by-Step Agent Production Workflow

### Step 1: Write Script & 20–24 Scene Prompts
- Write the voiceover script with clear commas `,` and ellipsis `...` for natural AI voice pacing.
- Ask the user to generate/record the `.wav` or `.mp3` voiceover (or use user-provided audio).

### Step 2: Analyze Exact Audio Timestamps
Run `scripts/analyze_audio.py` on the voiceover file:
```bash
python3 scripts/analyze_audio.py --audio /path/to/voiceover.wav
```
Use the exact `speech_segments` (`start`, `end`) to align `phrases[]` and `scenes[]` with zero guesswork.

### Step 3: Generate All `1:1` Comic Scenes (DeepX Google Flow MCP)
If `extension_deepx-google-flow` (DeepX Flow MCP) is active:
1. Call `deepx_check_login` first. If `logged_in: false`, stop and ask user to sign in.
2. Ask the user **one** multiple-choice question: **Agent Mode** (recommended for `>5` scenes) vs **Standard Mode**.
3. Call `deepx_generate` once with:
   - `generation_mode`: `"agent"` (or user choice)
   - `media_type`: `"image"`
   - `aspect_ratio`: `"1:1"`
   - `image_model`: `"Nano Banana 2.1"`
   - `prompts`: array of all 20–24 scene prompts (≤24 fits in 1 Agent part)
   - `style_lock`: the Master `style_lock` above
   - `autopilot`: `true`, `download`: `true`, `download_concurrency`: `8`
4. Poll `deepx_job_status` until `status == "done"`, then map `items[i].files[0].path` in exact order to `scene_01.png` ... `scene_NN.png`.
5. Spot-check at least 3–4 generated PNGs visually before rendering.

### Step 4: Configure & Render Final MP4
Create a `project.json` (see `examples/tesla_whatif/project.json` for schema) and run:
```bash
python3 scripts/build_short_video.py --config project.json --output output/final_reel.mp4
```

### Step 5: Inspect Before Delivering
Always view/listen to the rendered MP4 (`read_file` or frame/audio check) to verify:
- Header emojis and Yellow highlights render cleanly.
- Every scene cut and word-by-word caption aligns with the voiceover.
- Audio mix (`voiceover + BGM/SFX`) is clean and unclipped.
