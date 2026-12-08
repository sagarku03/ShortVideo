---
name: shortvideo
version: 1.0.24
description: Universal Faceless 2D Comic "What If Scenarios" Short & Reel Producer (MCP Server + Skill + CLI). Works across AntiGem/Antigravity, Claude Code, Codex, and Gemini CLI using professional film-director visual planning, 360-degree camera grammar, and clean 1080x1920 9:16 sequential keyframe rendering.
---

# ShortVideo Studio — "What If Scenarios" 2D Comic Reel Producer

Produce **scroll-stopping, high-retention, monetization-safe 9:16 vertical `"What If Scenarios"` videos** for **YouTube Shorts, Instagram Reels, and Facebook Reels** using genuine **film directing craft** instead of repetitive slideshows or post-processing camera effects.

---

## 0. Strict Niche & Channel Lock: `SochWhatIf` (`@SochWhatIf`) — "What If Scenarios" ONLY

- **Official Channel Brand & Watermark:** `SochWhatIf` (`@SochWhatIf` default watermark baked into every `project.json` scaffold).
- **100% Counterfactual / Speculative Scenarios:** Every Short & Reel explores a pure **"What If..."** question (alternate history, Earth/space physics what-ifs, technology/society what-ifs, economy/geopolitics what-ifs) step-by-step from trigger to domino fallout.
- **ZERO Psychology, Mindset Gyan, or Life Lessons:** Never inject psychology theories, self-help advice, lifestyle preaching, motivational endings, or `"Asli zindagi mein bhi..."` moral twists. Stay **100% inside the "What If" scenario** from Scene 1 to the final frame!

---

## 1. Non-Negotiable Visual Philosophy

- **Zero Artificial Video Effects:** Never apply zoom-in, zoom-out, pan, shake, white flash, or synthetic video overlays. Every `1080x1080` square comic image must be shown **clean, crisp, full-frame, and still**.
- **100% Unique Sequential Frames (ZERO Image Repetition):** Every single `1.2s – 2.5s` cut MUST display a fresh, never-before-seen artwork (`1 cut = 1 unique scene_NNN.png`). Strictly NEVER reuse, loop, or ping-pong the same image twice anywhere in the timeline (`shortvideo_validate_project` rejects duplicate scenes).
- **Trigger-Word Millisecond Sync (`-33ms` Perceptual Lead, `>=0.90s` Comprehension Floor):** Concrete spoken nouns/cities/numbers/actions lock onto Cartesia `/tts/sse` word timestamps (or 10ms RMS acoustic energy valleys). Each visual snaps `33ms` ahead of word onset (`V > A` human psychophysics window) while enforcing a minimum `0.90s` (`900ms`) Working Memory + P300 + `3–4` fixation hold (`0.45s` only for explicit `--trigger` lists) so viewers absorb every frame without flash-cut fatigue.
- **Think Like a Film Director First (`1.2s – 2.5s` medium beats, `1.65s` target):** A 55–65s video needs **~32–46 unique sequential frames** (`~1.25s–1.50s` in the 0–3s hook, `1.6s–2.5s` in the core story, up to `3.0s` for complex cutaways). Do NOT paste the same central trigger object (`hero_prop`) into every frame or flash images faster than human comprehension.
- **Zero Hero-Prop Spam (`<= 35%` Cap):** Even if the scenario starts around one object or event, NEVER put that single prop in 70% of frames. Only show it when plot action explicitly requires it (`~20–35%` of frames).

---

## 2. Available Tools (15 MCP Tools & CLI Commands)

Prefer the MCP server (`python3 -m mcp_server` / `shortvideo-mcp`) or CLI (`python3 -m shortvideo` / `shortvideo`):

| Purpose | MCP Tool | CLI Command |
| :--- | :--- | :--- |
| Get director rules, shot ladder, SEO & `style_lock` | `shortvideo_get_playbook` | `shortvideo playbook` |
| Score & rank EN/Hinglish hooks (21 formulas) | `shortvideo_score_hooks` | `shortvideo hooks --hook "..."` |
| Lint Video Title + Top Header pairing | `shortvideo_lint_packaging` | `shortvideo package --title "..." --header "..."` |
| Extract audio duration & speech timestamps | `shortvideo_analyze_audio` | `shortvideo analyze --audio <file>` |
| Compress dead pauses (>0.20s) for tight pacing | `shortvideo_tighten_audio` | `shortvideo tighten --audio <in> --out <wav>` |
| Plan Director Beat Sheet + 360° camera shots | `shortvideo_plan_continuity` | `shortvideo plan --audio <file> --world "..." --out plan.json` |
| Prepare ready AntiGem Google Flow payloads | `shortvideo_prepare_flow_job` | `shortvideo flow-prep --plan plan.json --out flow_jobs.json` |
| Sync & validate `~/flow-media` -> `scenes/` | `shortvideo_sync_flow_media` | `shortvideo flow-sync --scenes-dir ./scenes` |
| Remove corner AI sparkle watermark (NCC + reverse alpha) | `shortvideo_sync_flow_media` (`clean_corner_badge=true`) | `shortvideo clean-wm --dir ./scenes` |
| Scaffold clean `1.2s-2.5s` `project.json` | `shortvideo_scaffold_project` | `shortvideo scaffold --audio <file> --scenes-dir <dir> --out project.json` |
| Validate assets, unique cuts & pacing schema | `shortvideo_validate_project` | `shortvideo validate --config project.json` |
| Render clean effect-free `1080x1920` `30fps` MP4 | `shortvideo_render_video` | `shortvideo render --config project.json --output out.mp4` |
| Analyze YouTube Studio `retention.csv` leaks/cliffs | `shortvideo_analyze_retention` | `shortvideo retention --csv retention.csv` |
| Rank collected niche outliers vs channel median | `shortvideo_rank_outliers` | `shortvideo outliers --json collected.json` |
| Run 10-video YPP diversity & Reused-content audit | `shortvideo_audit_channel` | `shortvideo audit --config project.json` |
| Generate expressive phrase-timed Cartesia TTS WAV | `shortvideo_generate_voice` | `shortvideo voice --script s.txt --out vo.wav` |

---

## 3. Film Director's 5 Visual Modes (Visual Planning Framework)

Before writing a single image prompt, assign each beat in `continuity_plan.json` one of these 5 cinematographic modes:

1. **`LITERAL_ACTION` (What Happens):** Shows exact spoken action (e.g., *"soldiers guarding"*, *"lawyers arguing"*). Show only the characters/props relevant to that sentence.
2. **`REACTION_SHOT` (Kuleshov Effect — Zero Hero Prop):** Often **seeing a character's reaction is stronger than showing the object again**. Cut directly to trembling empty hands, widened eyes, clenched jaw, or slumped shoulders **without** the central prop in frame.
3. **`INSERT_CUTAWAY` (Rhythm & World Stakes — Zero Hero Prop):** Cut to an unmistakable spoken detail: court gavel slamming, ticking midnight clock, locked steel padlock, radar screen, empty dinner chair, or street traffic — punctuating rhythm and grounding reality.
4. **`METAPHORICAL_SYMBOL` (Show, Don't Tell — Zero Literal Prop):** Translate inner feelings into cinema symbols: window-blind shadows forming prison bars across a face, a cracked mirror, a glowing red heart trapped in a cage, or a tipped balance scale.
5. **`CONTRAST_SCALE` (Scale & Lighting Tension):** Contrast a tiny lonely figure against a vast dark room, or a cold blue interior against a warm golden family window outside.

### Mandatory Hero-Prop & Scenario Escalation Rules
- **Illustrate Exact Spoken Domino Beats:** If a line talks about *courts arguing*, *24-hour army security*, *flooding cities*, or *power grid failure*, illustrate the judges/soldiers/rising water/dark skyline — NOT the same hero object sitting on a table again.
- **Act 3 Escalated Fallout (Stay Inside the Scenario — Zero Psychology):** When moving into Act 3, **scale out to broader 2nd/3rd-order consequences** inside the exact same `"What If"` timeline (national maps, global supply chains, alternate future skylines, treaty outcomes) while carrying color mood/shadow continuity from Act 1. **Never break character into psychology or preachy life advice.**

---

## 4. 360° Camera & Consistency Rules (Anti-Tripod)

1. **Neutral-Backdrop Character Sheets ONLY:** Generate `@character` anchor sheets on plain cream backgrounds. Attach `@prop` sheet **ONLY** on frames where `include_hero_prop == true` (`<= 35%`). **NEVER pass a single-angle empty room photo (`@world_room`) across shots** — that locks the camera on one static tripod!
2. **Rotate 360° Around Every World Bible:** Define **2–3 World Bibles** (`floor`, `North/East/South/West walls`, `lighting`, `palette`), and move the lens on every consecutive cut:
   `Low Side Wide` → `Over-The-Shoulder` → `90° Bird's-Eye Top-Down` → `180° Reverse` → `1st-Person POV Between Hands` → `Extreme Eye Macro` → `Floor Worm's-Eye Up` → `90° Profile` → `Thought Cutaway` → `Dutch Action` → `Foreground Peek` → `Rear Aftermath`.
3. **In-Art Comic Cues (Zero Video FX):** Draw directional arrows, `?` / `!!`, shadow bars, cracked glass, and ink impact lines directly inside the artwork.
4. **Prompt Hygiene & Mute Test:** Watch scenes in order with sound muted — each frame must convey a fresh emotion or plot turn cleanly, with **zero** multi-panel grids, turnaround sheets, white borders, or faces on inanimate objects.

---

## 5. Exact 3-Zone Layout Spec (`1080x1920`, `30fps`)

- **Background:** `#000000` pure black letterbox.
- **Top Header (`y = 212..390`):** 2-line bold condensed sans-serif hook title (`74px`, White `#FFFFFF` + Yellow `#FFD400` + supersampled emojis `⚡`, `💀`, `🔥`, `💡`, `⚠️`, `👊`, `🧠`, `✅`, `❌`).
- **Center `1:1` Comic Frame (`1080x1080` at `y = 430..1510`):** Shared `master_style_lock` (`1:1` full-bleed still images, bold ink outlines, cozy flat cel-shading).
- **Bottom Caption Zone (`y = 1554`):** Clean 1–3 word chunks (`56px` Bold, `4px` black stroke): active word `#FFD400`, others `#FFFFFF`, spoken-digit weighted.
- **Render & Audio Mix:** Fast unique-state `-f concat` I/O + `-movflags +faststart` + `-progress pipe:1`, 5 rotating `layout_theme` designs (`cinema_dark`, `slate_editorial`, `paper_comic`, `noir_gold`, `full_bleed_panel`), 4 `caption_style` themes (`yellow_white`, `cyan_white`, `mint_white`, `boxed_comic`), 5 `bgm_mood` procedural scores, auto H.264 GPU probe with `libx264` fallback, `voice_fx` EQ (`clarity`/`broadcast`/`warm_story`/`compress`/`bass`/`radio`), sidechain BGM ducking, procedural micro-SFX, `-16 LUFS` normalization, `MM-SS.mmm` filenames, and `shortvideo audit` YPP 10-video anti-template check.

---

## 6. End-to-End Fast Director Pipeline (~10–15 Min Target)

1. **What-If Hook Lab + 5-Stage Seamless-Loop Script & Voiceover:**
   - Generate 5 opening `"What If"` hook options off the 21 bilingual EN/Hinglish formulas, write your **closing bridge sentence FIRST** (`"Aur isliye..."`, `"isi wajah se..."`, `"leaving you wondering..."`), and validate both with `shortvideo_score_hooks(..., closing_line="...")` (`verdict >= 72` + `loop_bridge.seamless == true`) plus `shortvideo_lint_packaging` (`<=40` chars mobile fit).
   - **5-Stage Retention Arc (Strict "What If Scenarios" ONLY — ZERO psychology/moralizing/Subscribe CTAs):**
     1. **`0–3s` In Media Res Hook:** Jump straight into the impossible/counterfactual flip (`0` greetings, brisk readable cuts `~1.25–1.50s`).
     2. **`3–12s` Minute-1 Fallout + Open Loop:** Break the obvious assumption (*"Lagta hai sirf X hoga, par pehle 10 second mein hi..."*).
     3. **`12–34s` Causal Domino Chain + Mid Re-Hook (`~15s`):** Chain concrete consequences sentence-by-sentence (`isliye` / `as a result`), hitting a mid-point twist/re-hook (*"Par asli tabahi tab shuru hoti hai jab..."*).
     4. **`34–48s` Macro Systemic Fallout:** Scale out to global/national/timeline consequences inside the SAME What-If world.
     5. **`48–58s` Syntactic Sandwich Loop Bridge:** Never close with a hard full stop or "Subscribe/Like". End on a dangling bridge connector that merges directly with **Word 1 of your Hook** while `seamless_loop: true` wraps BGM seamlessly into Scene 1's matching palette/pose.
2. **Tighten, Align Script & Analyze Audio:** Run `shortvideo_tighten_audio` (if pauses >0.20s) to get crisp speech timestamps.
3. **Generate Phrase-Locked Director Shot List (`shortvideo_plan_continuity`):** Always pass **`script_text`**, **`phrases`**, or **`captions_path`** (`.srt`/`.vtt`/`.json`) + optional 3-bucket **`anchors`** (`subject` / `scene` / `style`) so every beat is subdivided strictly inside its spoken phrase window (`cross_phrase_bleed_cuts == 0`) with explicit `[SPOKEN NOW]` + per-beat `subject_refs` / `forbidden_refs` locks.
4. **Fast AntiGem Google Flow Bridge (1 Cut = 1 Unique Scene, ZERO Reuse):**
   - Pick readable `1.2s–2.5s` medium pacing (default `target_frame_sec = 1.65` -> ~`32–46` beats for a 60s Short, `>=0.90s` human comprehension floor) and generate **100% unique artwork for every single beat** (`len(generated_images) == len(scenes)`), passing ONLY per-beat `prompt_refs` from `shortvideo_prepare_flow_job` and depicting ONLY what is spoken in `[SPOKEN NOW]`. **Strictly NEVER repeat or Shot-Reverse-Shot recycle any already-shown image across cuts.**
   - In AntiGem app, keep built-in `extension_deepx-google-flow` enabled; `ShortVideo` MCP handles all preparation and syncing via `shortvideo_prepare_flow_job` + `shortvideo_sync_flow_media`.
   - Run pre-flight check (`deepx_doctor`): if Flow opened in Agent Side Panel (`settingsTrigger: false`), close side panel & toggle `Flow Agent` off once before generating.
   - Generate neutral `@character` anchors first (`anchor_job`), rename with `flow_rename_media`, then run `shortvideo_sync_flow_media` (`~/flow-media` clear) before dispatching ALL unique `scene_job` prompts (`<=24` per part).
   - Run `shortvideo_sync_flow_media(..., expected_count=N, clean_corner_badge=True)` after download to verify count integrity, detect numbering gaps, clean any faint corner AI sparkle badge, number `scenes/scene_001.png...`, and clear `~/flow-media/`.
   - Maintain strict **1-to-1 cut mapping** (`scene_001.png -> cut 1`, `scene_002.png -> cut 2`, ..., `scene_NNN.png -> cut N`) so zero scenes ever repeat later in the video.
5. **Fast Validate & Render:** Run `shortvideo_validate_project` (`valid == true`, `duplicate_scene_count == 0`, `cross_phrase_bleed_cuts == 0`, `flash_scenes_under_0_85s == 0`, `slow_scenes_over_3_5s == 0`), render via `shortvideo_render_video` (auto H.264 encoder probe + `libx264` fallback, `voice_fx`, sidechain BGM ducking, and optional `sfx`), and watch the final MP4 before delivering.
