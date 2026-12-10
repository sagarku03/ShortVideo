# Owner Rules (`RULES.md`) — Non-Negotiable Production Constitution

> **STRICT AI COMPLIANCE RULE:** Follow every rule in this file literally. **NEVER improvise, invent, or add unrequested visual styles, camera effects, voices, captions, topics, or creative twists** outside these rules (unless the owner explicitly overrides something in the active chat). Whenever the owner updates this file, the MCP server (`shortvideo_get_playbook`) and CLI (`shortvideo playbook`) load those edits automatically.

---

## 1. Strictly 2D Flat Comic Artwork ONLY via Google Flow (Zero Realistic / 3D Images & Zero Gemini Image API Quota)
- **Visual Medium Lock:** Every single scene (`scene_001.png ... scene_NNN.png`) MUST be a clean **2D flat cartoon comic illustration** with uniform bold black ink outlines and flat cel-shading.
- **Zero Photorealism or 3D CGI:** Strictly **NEVER** generate or accept DSLR/live-action photography, photorealistic textures, hyperrealistic humans, bokeh photography, or 3D Pixar/Unreal CGI renders.
- **Google Flow Lock (`Nano Banana 3` ONLY via Bundled `deepx-google-flow` Plugin):** Generate all scene and anchor images exclusively via the repo-bundled **Google Flow (`extensions/deepx-google-flow` v1.2.8 / `BELUGA_THINKING_MED`, `Nano Banana 3`, `aspect_ratio: 3:4`, `media_type: image`)** — never downgrade to legacy `Nano Banana 2.1` / `2 Lite`, never require external plugin installs, and do NOT spend Gemini API quota for scene generation.
- **Fast Clean Flow Dispatch:** Always verify `deepx_flow_agent_status` first (`full_chat_open == false` before configuring), dispatch `scene_job_parts` (`<= 10–12` prompts per batch, never blasting >15 in one chat paste), monitor ONLY via `deepx_job_status(wait_seconds=30)` (zero `browser_computer` wait loops), and include an abstract `@comic_style` 2D swatch anchor (plus `@loc_*` empty location plates for multi-beat continuity) so shots never drift into realism.
- **Edge-to-Edge Zero Margins Inside Images:** Generate full-bleed 3:4 edge-to-edge artwork filling 100% of the canvas — strictly **ZERO** white outer margins, **ZERO** black comic frames, and **ZERO** inset picture borders (also auto-trimmed at render/sync if Flow adds any).
- **Every-Prompt Lock + Automated Guard:** Prepend explicit 2D comic style + zero-border + negative anti-photorealism constraints to EVERY image prompt, and run `shortvideo_sync_flow_media` / `shortvideo_validate_project` (`strict_2d=True`) to reject non-2D scenes before rendering.

## 2. Strictly What-If Niche & Channel Brand (`@SochWhatIf`)
- **Niche Lock (`"What If Scenarios"` ONLY):** 100% speculative counterfactual cause-and-effect stories (history, science/space, earth, technology, economy, geopolitics).
- **Forbidden Content:** Strictly **ZERO** psychology theories, mindset gyan, self-help lessons, preachy moral endings (`"Asli zindagi mein bhi..."`), or Subscribe/Like/Share CTAs.
- **Channel Watermark:** Default `@SochWhatIf` watermark cleanly centered as a subtle translucent (~57% opacity) stamp inside the lower safe zone (`wm_y = 1338` on 1080p / `1784` on 2K, safely below captions and above platform bottom UI).

## 3. Clean Frame Discipline & Smooth Panel-Only Motion
- **Smooth Panel-Only Micro-Motion (`subtle_drift` Default):** Every Short uses smooth, wobble-free panel-only Ken-Burns drift (`1.05x` overscaled crop inside the `3:4` panel frame) paired with a crisp `0–2s` opening hook pulse and `0.16s` pre-twist BGM acoustic vacuum dips — while Top Header, Captions, and Watermark remain **100% rock-steady stationary**. Strictly NO cheesy shakes, white flashes, or distortion overlays.
- **1 Cut = 1 Unique Scene:** Strictly ZERO reused, looped, or ping-ponged scene images anywhere in a video.
- **Readable Film-Director Pacing:** `1.2s–2.5s` per scene (`1.65s` target, `>=0.90s` comprehension floor, `-33ms` trigger-word onset sync, `<=35%` hero-prop cap, 360° camera rotation across 2–3 World Bibles).
- **Watermark Cleanup:** Automatically erase ALL corner AI sparkle marks (`Google Flow` + `Nano Banana 3` dual corner badges via `shortvideo_sync_flow_media(clean_corner_badge=True)` / `shortvideo clean-wm`).

## 4. Layout, Typography, Colors & Google Emojis
- **Background:** Strictly pure `#000000` black letterbox canvas on **every video** (never navy/slate/blue/grey backgrounds).
- **Full-Width Borderless `3:4` Comic Panel:** Left-to-right flush edge-to-edge `3:4` portrait panel (`panel_x = 0`, `panel_w = width`, `panel_h = 1920` at 2K occupying **75% screen height** with ZERO left/right gap) and **strictly ZERO borders** (`border_px = 0`, NO blue/colored outline around the image panel).
- **Hinglish Top Header + Topic-Subject Colors:** Clean 2-line **Hinglish (Roman script, mixed natural Hindi/English words — NOT pure English)** in **Title Case** (`2–4` words/line), positioned closely above the `3:4` panel (`panel_y = 310` @ 1080p / `414` @ 2K) with NO kicker pills (`"WHAT IF • SCIENCE"`). Line 1/primary text stays **White (`#FFFFFF`)**; highlight / Line 2 uses the **real-world primary color of the video's main subject** (e.g., Green `#22C55E` for trees/nature/ped, Sky Blue `#38BDF8` for water/ocean/tech, Coral Red `#FF5A5F` for fire/mars/volcano) clamped with a strict WCAG contrast check against `#000000` (so dark/black subjects never disappear on black), defaulting to **Yellow (`#FFD400`)** whenever no distinct subject color applies.
- **Google Noto Color Emojis ONLY:** Render any headline/packaging emojis exclusively using **Google Noto Color Emoji** (`NotoColorEmoji` 512px color PNGs covering all Unicode emojis — never crude polygon/monochrome shapes), selecting contextually matching Google emojis per topic.
- **IG / FB / YT Safe-Zone Captions (Bottom >= 35% Clear):** Borderless bold `WHITE` / `YELLOW` active word highlights with thick dark black outline (`SAFE_TEXT_MAX_W`), centered cleanly at `caption_y = 1248` (`1664` at 2K = **35.0% clear from bottom edge** so Instagram Reels, Facebook Reels, and YouTube Shorts bottom UI never overlap captions) — strictly **ZERO** rounded rectangle / grey pill background boxes.

## 5. Quality, Storage & Android Gallery/Video App Visibility
- **Export Standard:** **`2K (1440x2560)` 9:16 vertical @ `60 FPS`**, H.264 High@L5.1 `yuv420p` + BT.709 + AAC `48kHz` Stereo (`-14 LUFS` loudness, `-1.0 dBTP`).
- **Primary Output Folder:** Always save renders (`MP4`, `.srt`, `_cover.png`, `_publish_pack.json`) into `/sdcard/Download/ShortVideos/`.
- **Mobile Albums & Video App Visibility:** Stage FFmpeg muxing cleanly before atomic sequential FUSE write, trigger Android media scan, and synchronize a clean playable `.mp4` copy into `/sdcard/Movies/ShortVideos/` when running on Android so OEM Albums & Video Player apps display every new Short immediately.

## 6. Script, Simple Hindi, Fact-Check Loop & Voiceover
- **Tight High-Retention Runtime + Infinite Loop:** Target **`28s–55s` sweet spot** (flexible `25s–66s` range depending on topic depth — zero bloated filler) with a `0–2s` Pattern Interrupt opening hook and an Infinite Conceptual Loop closing back smoothly into Frame 1.
- **7-Year-Old Simple Everyday Hindi (Bolchal):** Conversational daily spoken Hindi/Hinglish that even a 7-year-old understands instantly. Strictly ZERO textbook or academic jargon.
- **Mandatory Fact-Check Loop (`APPROVED_FINAL`):** Always verify claims in a Check -> Fix -> Re-Check loop via `shortvideo_fact_check_script` until `loop_status == "APPROVED_FINAL"` before voice synthesis.
- **Voiceover Lock (Rohan ONLY):** Cartesia **`sonic-3.6`** Hindi **Rohan** (`4877b818-c7fe-4c89-b1cf-eadf8e23da72`) ONLY, using clean natural punctuation (`.`, `?`, `!`, `—`, `...`) in continuous full-script mode — strictly ZERO comma hacks and ZERO `<emotion>`/`<break>` SSML tags on Hindi.

## 7. Topic Selection, Hardcore 50+ Source Deep Web Research & Uninstall-Proof Memory
- **STRICT ZERO MEMORY-ONLY SCRIPTING (Non-Negotiable):** AI agents (Antigravity, Claude Code, Codex, Gemini CLI, etc.) MUST **NEVER** write a script from internal model memory or assumptions alone — even when the user supplies an exact topic. Every topic, statistic, year, rate, price, ranking, law, or scientific claim MUST be verified live first.
- **Mandatory Pre-Script 50+ Source Live Web Research (`TODAY` Date Anchor):** Before writing line 1 of any script, the agent MUST run **BOTH** its own native web search tool (`search_web` / `WebSearch` / `google_web_search` if available) **AND** `shortvideo_research_topic` / `shortvideo_discover_topics` checking **`>= 50` live, readable sources** across news, official/primary domains (`.gov`/`.edu`/NASA/ISRO/RBI/WHO), Wikipedia full extracts + primary citations, OpenAlex, Crossref, arXiv & PubMed, saving `<episode_dir>/research_dossier.json`.
- **Strict Real-Time Freshness Lock (Today's Date First):** Always anchor web searches to the **exact runtime date (`TODAY`)**. For any time-sensitive or changeable numbers (market prices, rates, policies, rankings, usage stats, active events, current science/tech status), prioritize sources from the **last 2–30 days / current year** and reject outdated months/years-old figures.
- **Multi-Source Cross-Check Consensus (NEVER Trust 1 Unverified Source):** Do NOT include any factual claim, number, or date taken from a single unverified webpage. Require agreement across **`>= 2` independent reputable/primary domains** (or resolve conflicting numbers in favor of the latest Tier-1/2 consensus).
- **Mandatory Post-Script Fact-Check Check -> Fix -> Re-Check Loop (`APPROVED_FINAL`):** After writing the script from verified facts, loop `shortvideo_fact_check_script` (with `min_sources >= 50`) checking every atomic claim until `loop_status == "APPROVED_FINAL"` with zero `FACT_CONTRADICTION`, `UNVERIFIED_CLAIM`, `STALE_TOPIC_SOURCES`, or `<50` source blockers before generating Rohan `sonic-3.6` voiceover.
- **3-Way Topic Trigger:**
  1. User specifies topic -> honor it, check overlap (`shortvideo_discover_topics(topic=...)`), and run full `>= 50`-source live deep web research anchored to today's date.
  2. No topic specified -> auto-select #1 fresh Trending-Hybrid/Evergreen/Outlier topic skipping history (`mode="auto"`) + deep-research `>= 50` sources on the winner.
  3. User asks for suggestions -> output 10–20 MMR-diversified ranked ideas (`count=15..20`) with calibrated scores.
- **3-Platform Publish Memory Sync:** Whenever the owner confirms in chat that a video is uploaded (across **Instagram, YouTube, and Facebook**), immediately run `shortvideo_mark_published` to lock `registry/published_videos.json` + `/sdcard/Download/ShortVideos/.shortvideo_ledger.json` and git-push with `[skip ci]` (never bumping repo `VERSION` for publish ledger updates).
