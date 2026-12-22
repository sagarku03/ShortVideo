---
name: shortvideo
version: 1.1.65
description: Universal Faceless 2D Comic "What If Scenarios" Short & Reel Producer (MCP Server + Skill + CLI). Works across AntiGem/Antigravity, Claude Code, Codex, and Gemini CLI using professional film-director visual planning, 360-degree camera grammar, and mobile-safe 2K (1440x2560) 60fps 9:16 sequential keyframe rendering saved into /sdcard/Download/ShortVideos.
---

# ShortVideo Studio — "What If Scenarios" 2D Comic Reel Producer

Produce **scroll-stopping, high-retention, monetization-safe 9:16 vertical `"What If Scenarios"` videos** for **YouTube Shorts, Instagram Reels, and Facebook Reels** using strictly **2D flat cartoon comic illustrations**, genuine **film directing craft**, and **exact owner rules**.

> **NON-NEGOTIABLE OWNER RULES (`RULES.md`):** Before running any step, read [`RULES.md`](./RULES.md) (or inspect `owner_rules` returned by `shortvideo_read_production_rules`). **Strictly follow only what is defined in `RULES.md` — NEVER improvise, mix styles, insert photorealistic/3D photos, add video zoom/pan/pill-boxes/kicker badges, switch away from Hindi Rohan (`sonic-3.6`), or switch to `Nano Banana 3` (use `Nano Banana 2.1` ONLY).** Any edits the owner makes to `RULES.md` override defaults automatically.

---

## 0. Strict Niche & Channel Lock: `SochWhatIf` (`@SochWhatIf`) — "What If Scenarios" ONLY

- **Official Channel Brand & Watermark:** `SochWhatIf` (`@SochWhatIf` default watermark baked into every `project.json` scaffold).
- **100% Counterfactual / Speculative Scenarios:** Every Short & Reel explores a pure **"What If..."** question (alternate history, Earth/space physics what-ifs, technology/society what-ifs, economy/geopolitics what-ifs) step-by-step from trigger to domino fallout.
- **ZERO Psychology, Mindset Gyan, or Life Lessons:** Never inject psychology theories, self-help advice, lifestyle preaching, motivational endings, or `"Asli zindagi mein bhi..."` moral twists. Stay **100% inside the "What If" scenario** from Scene 1 to the final frame!

---

## 1. Non-Negotiable Visual Philosophy (Strictly 2D Flat Comic ONLY)

- **100% 2D Flat Cartoon Comic Art + Hard Google Flow Provenance Lock (`[NON_FLOW_IMAGE_BLOCKED]`):** Every scene (`scene_001.png ... scene_NNN.png`) MUST be clean 2D flat cartoon comic artwork with bold black ink outlines and flat cel-shading generated EXCLUSIVELY via Google Flow **`Nano Banana 2.1`**. **NEVER** invoke AntiGem `image-generator` subagents (`invoke_subagent`), photorealistic photos, live-action skin/street shots, or 3D CGI. `shortvideo_import_flow_scene_images`, `shortvideo_validate_project_config`, `shortvideo_render_mp4_video` (even with `skip_validation=True`), and `shortvideo_finish_and_render_video` all verify `flow_provenance.json` (`SHA-256` / `media_id` + `job_id` + `size_bytes`) and reject `NON_2D_STYLE` or non-Flow images fail-closed. Standard batch mode submits ALL prompts back-to-back in 3 parallel phases (submit all -> round-robin collect -> parallel download + provenance stamp), retrying transient `"Flow did not issue a generation request"` with 1x tab reload before escalating remaining items into ONE clean bulk Agent Mode batch.
- **Zero Artificial Video Effects:** Never apply zoom-in, zoom-out, pan, shake, white flash, or synthetic video overlays. Every `3:4` edge-to-edge portrait comic image (`1440x1920` at 2K) fills `panel_w = width` cleanly with **zero borders**, using `subtle_drift` panel-only micro-motion while Top Header, Captions, and Watermark stay stationary.
- **100% Unique Sequential Frames (ZERO Image Repetition):** Every single `1.2s – 2.5s` cut MUST display a fresh, never-before-seen artwork (`1 cut = 1 unique scene_NNN.png`). Strictly NEVER reuse, loop, or ping-pong the same image twice anywhere in the timeline (`shortvideo_validate_project_config` rejects duplicate scenes).
- **Trigger-Word Millisecond Sync (`-33ms` Perceptual Lead, `>=0.90s` Comprehension Floor):** When `GROQ_API_KEY` is present (env / `~/.bashrc`), word start/end timings are locked to **Groq Whisper (`whisper-large-v3`) 3-digit millisecond (`HH:MM:SS.mmm`)** timestamps aligned 1-to-1 with exact `script.txt` words (with Cartesia `/tts/sse` + 10ms RMS fallback), saved into `phrases.json`, `word_timings.vtt`, and per-beat `word_timings` in `continuity_plan.json`. Each visual snaps `33ms` ahead of trigger word onset (`V > A` human psychophysics window) while enforcing a minimum `0.90s` (`900ms`) Working Memory + P300 + `3–4` fixation hold (`0.45s` only for explicit `--trigger` lists) so viewers absorb every frame without flash-cut fatigue.
- **Think Like a Film Director First (`1.2s – 2.5s` medium beats, `1.65s` target):** A 55–65s video needs **~32–46 unique sequential frames** (`~1.25s–1.50s` in the 0–3s hook, `1.6s–2.5s` in the core story, up to `3.0s` for complex cutaways). Always anchor **`scene_001.png`** (`0–1.3s`) on a **medium-close expressive human reaction face + immediate trigger** (never distant crowd/lifeless object wide shots), and do NOT paste the same central trigger object (`hero_prop`) into every frame or flash images faster than human comprehension.
- **Publish Spacing Guard:** Aim for **1–2 high-impact uploads/day** (`>= 4–6h` gap, peak IST slots `11:30 AM` & `05:30 PM IST`) to prevent seed-pool cannibalization across Instagram Reels & YouTube Shorts.
- **Zero Hero-Prop Spam (`<= 35%` Cap):** Even if the scenario starts around one object or event, NEVER put that single prop in 70% of frames. Only show it when plot action explicitly requires it (`~20–35%` of frames).

---

## 2. Available Tools (105 Unified MCP Tools: 38 `shortvideo_*` + 6 `zernio_*` + 61 Bundled Google Flow `flow_*`)

Prefer the MCP server (`python3 -m mcp_server` / `shortvideo-mcp`) or CLI (`python3 -m shortvideo` / `shortvideo`):

| Purpose | MCP Tool | CLI Command |
| :--- | :--- | :--- |
| Fast 1-call pre-Flow autopilot (fact-check + Rohan TTS + plan + chunked Flow jobs) | `shortvideo_prepare_video_pipeline` | `shortvideo prepare-video --dir <ep> --topic "..." --script s.txt` |
| Fast 1-call post-Flow autopilot (parallel sync + dual-WM clean + 2D QA + 2K render) | `shortvideo_finish_and_render_video` | `shortvideo finish-video --dir <ep>` |
| Get director rules, shot ladder, SEO & `style_lock` | `shortvideo_read_production_rules` | `shortvideo rules` |
| Auto-discover, evaluate user topic, or list 10-20 topics | `shortvideo_find_whatif_topics` | `shortvideo find-topics --mode auto --count 15` |
| Deep live 50+ source TODAY-dated web research + consensus dossier | `shortvideo_research_topic_web` | `shortvideo research-topic --topic "..." --min-sources 50` |
| Check bilingual Hinglish/English duplicate against history | `shortvideo_check_topic_already_published` | `shortvideo check-duplicate "..."` |
| List all published & rendered videos in persistent ledger | `shortvideo_list_published_videos` | `shortvideo list-published --status all` |
| Mark uploaded across IG/YT/FB & push memory (`[skip ci]`) | `shortvideo_mark_video_published` | `shortvideo mark-published` |
| Mine viewer comments (Part-2/questions/objections) | `shortvideo_mine_viewer_comments` | `shortvideo mine-comments --file comments.json` |
| Score & rank EN/Hinglish hooks (21 formulas) | `shortvideo_score_opening_hooks` | `shortvideo score-hooks --hook "..."` |
| Audit full script (40-70s, 7-yr Hindi, dual re-hooks) | `shortvideo_score_narration_script` | `shortvideo score-script --script s.txt` |
| Fact-check claims (50+ live web sources consensus) & loop gate | `shortvideo_fact_check_narration_script` | `shortvideo fact-check --script s.txt --min-sources 50` |
| Scan Yellow-Icon ad-suitability & EDSA framing | `shortvideo_check_youtube_ad_safety` | `shortvideo check-ad-safety --config project.json` |
| Lint Video Title + Top Header pairing & 3-component hook | `shortvideo_check_title_and_hook_fit` | `shortvideo check-title-fit --title "..." --header "..."` |
| Generate Reels/FB/Shorts SEO, 5 title angles, humanizer & GEO pack | `shortvideo_generate_social_seo_pack` | `shortvideo generate-seo-pack --topic "..." --title "..."` |
| Extract audio duration & speech timestamps | `shortvideo_analyze_voiceover_timing` | `shortvideo analyze-audio --audio <file>` |
| Sync 3-digit ms word start/end `.vtt` + `phrases.json` (Groq Whisper STT) | `shortvideo_generate_word_timings_vtt` | `shortvideo sync-words --audio <file> --script s.txt` |
| Compress excessive pauses (>0.25s) preserving reveal beats | `shortvideo_trim_voiceover_silences` | `shortvideo trim-silences --audio <in> --out <wav>` |
| Plan Director Beat Sheet + 360° camera shots | `shortvideo_plan_scene_storyboard` | `shortvideo plan-storyboard --audio <file> --world "..." --out plan.json` |
| Prepare ready AntiGem Google Flow payloads | `shortvideo_build_flow_image_prompts` | `shortvideo build-flow-prompts --plan plan.json --out flow_jobs.json` |
| Headless Gemini API backup scene generator | `shortvideo_generate_scenes_gemini_backup` | `shortvideo generate-scenes-gemini --plan plan.json --scenes-dir ./scenes` |
| Sync, Visual-QA check & `~/flow-media` -> `scenes/` | `shortvideo_import_flow_scene_images` | `shortvideo import-flow-scenes --scenes-dir ./scenes` |
| Audit dHash similarity, 32-bin palette & FFmpeg `eq` grade | `shortvideo_check_scene_color_consistency` | `shortvideo check-scene-colors --config project.json --harmonize` |
| Simulate 0.5s scroll-stop saliency & WCAG contrast | `shortvideo_check_first_frame_contrast` | `shortvideo check-first-frame --config project.json` |
| Remove corner AI sparkle watermark (NCC + reverse alpha) | `shortvideo_import_flow_scene_images` (`clean_corner_badge=true`) | `shortvideo clean-watermarks --dir ./scenes` |
| Create safe-zone `1.2s-2.5s` `project.json` config | `shortvideo_create_project_config` | `shortvideo create-project --audio <file> --scenes-dir <dir> --out project.json` |
| Validate assets, Visual QA, unique cuts & sync | `shortvideo_validate_project_config` | `shortvideo validate-project --config project.json` |
| Render `2K (1440x2560) 60fps` mobile-safe MP4 + `.srt` + `_cover.png` -> `Download/ShortVideos/` | `shortvideo_render_mp4_video` | `shortvideo render-video --config project.json` |
| Checkpoint & resume interrupted video folders | `shortvideo_manage_video_progress` | `shortvideo video-progress --dir <ep_dir>` |
| Analyze YouTube Studio `retention.csv` & update memory | `shortvideo_analyze_retention_csv` | `shortvideo analyze-retention --csv retention.csv` |
| Rank niche outliers & update swipe bank / `channel_memory.json` | `shortvideo_rank_outlier_videos` | `shortvideo rank-outliers --json collected.json` |
| Compute IG/YT/FB engagement, save/share rates & CTR metrics | `shortvideo_calculate_post_engagement` | `shortvideo social-metrics --json metrics.json` |
| Run 10-video YPP diversity & Reused-content audit | `shortvideo_audit_channel_compliance` | `shortvideo audit-channel --config project.json` |
| Generate Sonic-3 narration WAV (or Gemini TTS fallback) | `shortvideo_generate_voiceover_audio` | `shortvideo generate-voice --script s.txt --out vo.wav` |
| Check current vs latest release/commits on `github.com/sagarku03/ShortVideo` | `shortvideo_check_for_updates` | `shortvideo check-update` |
| Update from GitHub cleanly (`git pull` + `install.py` + skills/MCP refresh) | `shortvideo_update_repository` | `shortvideo update --yes` |
| Read or upsert source-verified official Platform Policy KB (`knowledge/policies/`) | `shortvideo_read_policy_kb` | *(MCP)* |
| Ping official primary policy URLs for freshness/moved/bot-gated checks | `shortvideo_verify_policy_sources` | *(MCP)* |
| Hermes-style GitHub persistent memory (`memory/`, `chore(memory): ... [skip ci]` zero version bump) | `shortvideo_sync_memory` | *(MCP)* |
| Encrypted Zernio vault (`~/.config/shortvideo/secrets.enc.json`, AES-256-GCM `0600`), multi-workspace `platform_api_keys` (IG+YT Key 1, FB Key 2), live `verify_auth` & guard config | `zernio_auth_security` | `shortvideo zernio-auth --action verify` |
| Manage Zernio v2 profiles, OAuth connections (IG Login / FB Login / YouTube / invites), YT playlists & captions, limits, queues (`6/day`, `60m` gap IST), IG sounds/hashtags/collabs | `zernio_accounts_and_queues` | `shortvideo zernio-accounts --action list-playlists` |
| 1-shot Zernio v2 publish/schedule (`publish_video`, `thumbnailUrl`, YouTube `youtube_options` incl. `madeForKids`, `containsSyntheticMedia`, `playlistId`, `localizations`), live `edit_youtube_video` / `edit_published_post`, hide/pin & job logs | `zernio_publish_or_schedule` | `shortvideo zernio-publish --dir <ep> --platforms instagram youtube` |
| Read native Zernio v2 `/metrics/posts`, `/metrics/accounts`, `/metrics/insights` (YT channel/daily views/retention, IG online followers/account breakdown/Story insights, best-time, demographics) & `/metrics/catalog` | `zernio_analytics` | `shortvideo zernio-analytics --action yt_channel_insights --platform youtube` |
| Manage Zernio v2 Unified Inbox comments (incl. YouTube `moderationStatus` & `ban_author`, delete, like/unlike), IG `@mentions`, 7-day private replies & DMs/search | `zernio_inbox_and_comments` | `shortvideo zernio-inbox --action list_comments --platform youtube` |
| Create/manage unified Zernio v2 `/automations` (Comment-to-DM, Story-Reply/Mention, Follow Gate, templates, runs) & Standard Webhooks v2 (CRUD, deliveries, redeliver) | `zernio_automations_and_webhooks` | *(MCP)* |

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

## 5. Exact 3-Zone Cross-Platform Safe Layout (`2K 1440x2560`, `60fps` -> `/sdcard/Download/ShortVideos`)

- **Background:** Pure `#000000` black letterbox on **every video** (strictly zero slate/navy/blue backgrounds).
- **Top Header (`Hinglish`, `Title Case`, `White + Subject Color`):** Clean 2-line **Hinglish** (Roman script) **Title Case** hook close above the comic panel (`<=96px` auto-fit, primary Line 1 **White `#FFFFFF`** + topic-subject primary color highlight guarded for `#000000` contrast, defaulting to **Yellow `#FFD400`**, plus genuine **Google Noto Color Emojis** for every Unicode emoji — never crude drawn polygons, zero kicker pill clutter).
- **Edge-to-Edge Borderless Comic Panel (`1440x1440` at 2K, `x = 0, y = 460..1900`, ZERO borders):** Left-to-right flush full-width panel (`border_px = 0`, zero blue/colored frame border, automatic outer white/black image margin trim), with `@SochWhatIf` watermark cleanly positioned at `panel_h - 108` (slightly higher above bottom edge).
- **Safe-Zone Borderless Captions (`y = 1558` @ 1080p / `2077` @ 2K, `<= 810px` @ 1080p width, zero rounded box):** Clean bold black-outlined captions clearing Shorts (`380-576px` bottom) and Reels (`400-422px` bottom + right icon rail), positioned right above `@SochWhatIf` watermark (`wm_y = 2207` @ 2K), with Devanagari HarfBuzz support.
- **Render, Audio Mix & Android Gallery/Player Visibility:** Stage final `+faststart` muxing cleanly in local `$TMPDIR` before sequential `fsync` write into `/sdcard/Download/ShortVideos/` + synchronize a playable `.mp4` copy to `/sdcard/Movies/ShortVideos/` on Android + broadcast MediaStore scan so **phone Albums & Video Player apps display every new render immediately**. Includes YouTube specs (`-colorspace bt709`, `-g 15`, `-tune stillimage`), `-14 LUFS / -1.0 dBTP @ 48 kHz`, De-Esser Voice EQ, SFX, Visual QA (`NON_2D_STYLE` + blank + 2x2 grid check), automatic `.srt` + `4:5`-safe `_cover.png` + `_publish_pack.json` + `_seo.txt` + full `multiplatform_seo` (`youtube_shorts`, `instagram_reels`, `facebook_reels`), checkpoint resume (`shortvideo_manage_video_progress`), and `channel_memory.json`.

---

## 6. End-to-End Autonomous Director Pipeline (`~10–15 Min`, Zero Manual Steps)

> **3-Way Autonomous Trigger in Any Chat:**
> - **Case A — User gives a specific topic** (e.g. *"What if oxygen vanished?"*): Keep user's topic, call `shortvideo_find_whatif_topics(topic="...")` once to score/package it, then execute Stages 1 → 5 directly.
> - **Case B — User gives NO topic** (*"ShortVideo MCP use karke video bana do"*): Execute **Stage 0 → Stage 5** autonomously from start to finish.
> - **Case C — User asks for topic ideas** (*"Suggest topics"*, *"10/20/50 topics batao"*): NEVER brainstorm from AI memory! First check `shortvideo_list_published_videos(status="all")`, then call **`shortvideo_find_whatif_topics(mode="categorized", per_category=10, geo="IN")`** and present **10 fresh unseen topics per category** across `india_trending`, `global_trending`, `evergreen_classics`, `science_space`, `earth_nature`, `economy`, `technology`, `human_body`, `history`, and `society_paradox` (auto-rotated across chats so new chats NEVER repeat old ideas).

0. **Autonomous Topic Discovery + Hardcore 50+ Source Today-Dated Deep Web Research (`shortvideo_find_whatif_topics` + `shortvideo_research_topic_web` + Native Web Search):**
   - **NEVER script from AI memory alone.** First run BOTH the agent's native web search tool (`search_web` / `WebSearch` / `google_web_search`) AND `shortvideo_research_topic_web` / `shortvideo_find_whatif_topics(mode="auto", geo="IN")` (passing `agent_sources` to merge native search hits if helpful).
   - It harvests **`>= 50` live, date-anchored sources** across **Google News RSS (`7d`/`30d` freshness + `IN`/`US`/`HI`)**, **Google Trends RSS**, **Hacker News**, **Wikipedia full extracts + external cited primary references**, **Wikidata**, **OpenAlex (full abstracts)**, **Crossref**, **arXiv**, **PubMed**, and **full HTML page reading**, cross-checks numbers across `>= 2` independent domains, prioritizes **TODAY / current-period** sources over outdated figures, and detects any conflicts or staleness.
1. **Iterative Self-Correcting 50+ Source Fact-Check + Retention Script Loop (`shortvideo_fact_check_narration_script`):**
   - Write an organic **~1-minute script (`45–66s` sweet spot / flexible `40–70s`, `115–205 words`, `<=14w/sentence`, 7-year-old simple everyday Hindi)** grounded strictly in the consensus-verified research dossier, with dual re-hooks (`~18s` and `~38s`) and Satisfied Peak-End loop; validate hooks (`shortvideo_score_opening_hooks`) + packaging (`shortvideo_check_title_and_hook_fit`).
   - **Mandatory Check → Fix → Re-Check Loop:** Call `shortvideo_fact_check_narration_script(script_text=..., topic=..., research_dossier_path=..., min_sources=50, iteration=1)`. It verifies EVERY real-world claim, year, percentage, and time-sensitive number against `50+` live web sources and blocks any `FACT_CONTRADICTION`, `UNVERIFIED_CLAIM`, `STALE_TOPIC_SOURCES`, or `<50` source gaps. While `loop_status != "APPROVED_FINAL"`, fix every flagged inaccuracy or retention issue and re-call with `iteration=2, 3...` until zero errors remain!
   - **Pro Retention & Wholesome DM-Share Script Arc (Strict "What If Scenarios" ONLY — ZERO moralizing/Subscribe CTAs & ZERO Toilet Humor):**
     - **Storytelling Immersion Sweet Spot (`40–60s` / `~125–175` words, `MAX 2 Stats`):** Follow **1 unbroken Hour-1 -> Day-1 -> Day-7 chain** centered directly on **`"Aap"`** (2nd-person viewer — strictly ZERO invented character names like Aarav/Rahul; keep consistent nameless yellow-ochre jacket + round glasses visual look). Keep every phrase **`<=14 words`** in simple Bolchal Hindi and give the story enough room (`40–60s`) for 1–2 vivid Indian scenes instead of rushing facts in 34s.
     - **Non-Repeating Header vs Spoken Hook (`0–3s`):** Top Header poses the mystery/stakes; Line 1 hits `"Aap"` immediately in Minute 1.
     - **Myth Flip + Desi Scale Math + Relatable Indian Mirror (`3–48s`):** Shatter the obvious assumption inside `3–9s`, translate large numbers into everyday visual objects (*Qutub Minar, chai cup, train coaches, 15 crore soan papdi dabbe* — never dry govt budget jargon), embed `>=1` vivid home/chai/padosi/office scene, and keep humor 100% clean (strictly NO potty/fart/pee jokes which crush IG DM Shares).
     - **Desi Tribal Debate Loop (`48–60s`):** End cleanly with a relatable 2-option debate choice (`"Adrak ya Elaichi?"` style) looping into Frame 1 (NO `"Subscribe/Like karo"` CTA) + matching poll-style Pinned Comment & conversational Hinglish IG caption.
2. **Expressive Cartesia Sonic-3.6 Hindi Rohan Voiceover (`shortvideo_generate_voiceover_audio`) + Groq 3-Digit ms Word Sync:**
   - Use **Hindi Rohan (`4877b818-c7fe-4c89-b1cf-eadf8e23da72`)** with **`model_id="sonic-3.6"`** in continuous whole-script prosody mode using clean natural punctuation (`.`, `?`, `!`, `—`, `...`) preserving up to **`0.28s`** dramatic pauses on twists & punchlines — **NO** comma hacks and **NO** English `<emotion>`/`<break>` SSML tags on Hindi transcripts (which distort Hindi pronunciation). Automatically runs **Groq Whisper (`whisper-large-v3`, `GROQ_API_KEY`)** + phonetic/numeric DP alignment onto `script.txt` to write exact **3-digit millisecond (`HH:MM:SS.mmm`)** word timings into `phrases.json` and 1-word-per-cue `word_timings.vtt`. If using external audio, run `shortvideo_trim_voiceover_silences` / `shortvideo_generate_word_timings_vtt`.
3. **Generate Phrase- & Word-Locked Director Shot List (`shortvideo_plan_scene_storyboard`):** Always pass **`script_text`**, **`phrases`**, or **`captions_path`** (`.srt`/`.vtt`/`.json`) + optional 3-bucket **`anchors`** (`subject` / `scene` / `style`) so every beat is subdivided strictly inside its spoken phrase window (`cross_phrase_bleed_cuts == 0`) with explicit `[SPOKEN NOW]`, **per-beat `word_timings` (`start`, `end`, `duration_ms`)**, and `subject_refs` / `forbidden_refs` locks. **Inspect `word_timings` / `word_timings.vtt` during visual planning** so every image cut depicts the exact spoken word at that millisecond.
4. **Fast AntiGem Google Flow Bridge (1 Cut = 1 Unique Scene, ZERO Hang / ZERO Reuse):**
   - Pick readable `1.2s–2.5s` medium pacing (default `target_frame_sec = 1.65` -> ~`32–46` beats for a 60s Short, `>=0.90s` human comprehension floor) and generate **100% unique 2D comic artwork for every single beat** (`len(generated_images) == len(scenes)`), passing ONLY per-beat `prompt_refs` from `shortvideo_build_flow_image_prompts` and depicting ONLY what is spoken in `[SPOKEN NOW]`. **Strictly NEVER repeat or Shot-Reverse-Shot recycle any already-shown image across cuts.**
   - **Repo-Bundled Google Flow WebView Extension ONLY (`Nano Banana 2.1`, Zero External Plugins):** Uses `ShortVideo`'s own `extensions/shortvideo-google-flow` v1.2.8 directly via `shortvideo` MCP's unified `flow_*` tools (no external `google-flow` plugin, no `browser_mcp` coordinate clicks, and no Gemini Image API quota). Run `shortvideo_prepare_video_pipeline` to get `flow_mcp_sequence` and pre-chunked `scene_job_parts` (`<=10` prompts/part).
   - **Fast Reliable Non-Stop Dispatch (100% True Autopilot):** NEVER use `ask_question` to ask `"Agent Mode or Standard mode?"` AND **NEVER pause/end your turn or use `schedule` mid-generation while Flow jobs are running** — stay in-turn and poll `flow_get_job_status(wait_seconds=50)` continuously until ALL parts complete (and if Standard Mode hits any block or `"Flow did not issue a generation request"`, `auto_fallback=True` auto-switches to Agent Mode which dispatches up to `24` prompts/part back-to-back). Always dispatch with `generation_mode="standard"` + `image_model="Nano Banana 2.1"` + `aspect_ratio="3:4"` (`auto_fallback=True`).
   - Clear `~/flow-media` via `shortvideo_import_flow_scene_images` before generating scenes, dispatch `scene_job_parts` (`<=10` prompts/part in Standard Mode, or full back-to-back batches in Agent Mode), monitor continuously via `flow_get_job_status(wait_seconds=50)` (zero `browser_computer` wait loops), and finish cleanly with `shortvideo_finish_and_render_video`.
   - Finish cleanly in **1 call** with `shortvideo_finish_and_render_video` (or `shortvideo_import_flow_scene_images(..., expected_count=N, clean_corner_badge=True, strict_2d=True)`), which parallel-cleans corner sparkles, rejects `NON_2D_STYLE` images, numbers `scenes/scene_001.png...`, and clears `~/flow-media/`.
   - **Backup ONLY if Google Flow browser is completely unreachable:** `shortvideo_generate_scenes_gemini_backup` (`GEMINI_API_KEY`).
   - Maintain strict **1-to-1 cut mapping** (`scene_001.png -> cut 1`, `scene_002.png -> cut 2`, ..., `scene_NNN.png -> cut N`) so zero scenes ever repeat later in the video.
5. **Fast Validate & Render:** Run `shortvideo_validate_project_config` (`valid == true`, `duplicate_scene_count == 0`, `cross_phrase_bleed_cuts == 0`, `flash_scenes_under_0_85s == 0`, `slow_scenes_over_3_5s == 0`), render via `shortvideo_render_mp4_video` / `shortvideo_finish_and_render_video`, and inspect frames before delivering. **ALWAYS deliver the final MP4 together with `multiplatform_seo["copy_paste_markdown"]` verbatim across ALL 3 platforms (9 blocks total): `1. YouTube Shorts` (`Title`, `Description` without chapters, `Tags`, `Pinned Comment`), `2. Instagram Reels` (`Caption` ONLY — crisp mobile-fold Line 1 hook `<= 95` chars before `...more`), and `3. Facebook Reels` (`Title`, `Description`, `Tags`, `Pinned Comment`), each inside its OWN separate 1-click ```` ```text ```` code block (NO label prefixes inside fences; NEVER glue multiple fields into one block in OpenCode or any agent!).**
6. **Automatic Build Memory + IST Analytics Snapshots + Before/After SEO Diffs (`[skip ci]`):** Every completed video build (`shortvideo_finish_and_render_video` / `shortvideo_render_mp4_video`) **automatically** saves complete video details (`topic`, `title`, `header_line1`, `header_line2`, **`script_text`**, `word_count`, `duration_sec`, `resolution`, `fps`, `output_path`, **`rendered_at_ist`**) into `registry/published_videos.json` + `memory/videos_journal.jsonl` + `/sdcard/Download/ShortVideos/.shortvideo_ledger.json` and pushes to GitHub with `[skip ci]`. Every `zernio_analytics` check records **IST (`+05:30`) snapshots + deltas** in `memory/analytics_snapshots.jsonl`, and every `edit_youtube_video` / `edit_published_post` logs **Before vs After metadata + baseline views + IST time** in `memory/seo_changes.jsonl`. Whenever `repo_fix_recommended=True` (`ask_owner_prompt`), report the repeated pattern and ask the owner before fixing the repo. Future chats & fresh installs hydrate all memory automatically (`shortvideo_sync_memory(action="history")`).
