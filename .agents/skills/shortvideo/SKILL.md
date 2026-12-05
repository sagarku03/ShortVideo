---
name: shortvideo
version: 1.0.5
description: Universal Faceless 2D Comic Storytelling Short & Reel Producer (MCP Server + Skill + CLI). Works across AntiGem/Antigravity, Claude Code, Codex, and Gemini CLI to produce clean, effect-free 1080x1920 9:16 sequential keyframe Reels & Shorts with strict frame-to-frame visual consistency.
---

# ShortVideo Studio — Continuous 2D Comic Reel Producer

Produce **scroll-stopping, high-retention, monetization-safe 9:16 vertical videos** designed for simultaneous cross-posting across **YouTube Shorts, Instagram Reels, and Facebook Reels** without watermarks or artificial camera effects.

---

## 1. Non-Negotiable Visual Philosophy

- **Zero Artificial Video Effects:** Never apply zoom-in, zoom-out, pan, shake, white flash, or synthetic video overlays. Every `1080x1080` square comic image must be shown **clean, crisp, full-frame, and still**.
- **Motion Comes From Sequential Keyframes (`0.4s – 0.85s` per cut):** A 55–65s video needs **65–100+ sequential frames** advancing action beat-by-beat so it flows like hand-drawn animation rather than a slow slideshow.
- **True Frame-to-Frame Consistency (Locked Worlds + Chained Keyframes):** Matching only character faces is NOT enough. Consecutive frames must stay inside the **same locked environment, lighting, ground texture, and ongoing action**.

---

## 2. Available Tools (7 MCP Tools & CLI Commands)

Prefer the MCP server (`python3 -m mcp_server` / `shortvideo-mcp`) or CLI (`python3 -m shortvideo` / `shortvideo`):

| Purpose | MCP Tool | CLI Command |
| :--- | :--- | :--- |
| Get visual specs, shot ladder & `style_lock` | `shortvideo_get_playbook` | `shortvideo playbook` |
| Extract audio duration & speech timestamps | `shortvideo_analyze_audio` | `shortvideo analyze --audio <file>` |
| Compress dead pauses (>0.20s) for tight pacing | `shortvideo_tighten_audio` | `shortvideo tighten --audio <in> --out <wav>` |
| Plan 2–3 locked worlds & chained keyframes | `shortvideo_plan_continuity` | `shortvideo plan --audio <file> --world "..." --out plan.json` |
| Scaffold clean `0.4s-0.85s` `project.json` | `shortvideo_scaffold_project` | `shortvideo scaffold --audio <file> --scenes-dir <dir> --out project.json` |
| Validate assets, pacing & clean schema | `shortvideo_validate_project` | `shortvideo validate --config project.json` |
| Render clean effect-free `1080x1920` `30fps` MP4 | `shortvideo_render_video` | `shortvideo render --config project.json --output out.mp4` |

---

## 3. Continuous Keyframe Consistency Workflow (5 Mandatory Pillars)

1. **Lock Max 2–3 Visual Worlds (Stop Random Scene Hopping):**
   - Divide the whole reel into **2 or at most 3 visual worlds** (e.g., `World 1`: Primary Story Arena for Act 1–2; `World 2`: Modern Lesson/Office/Room for Act 3–4).
   - Never jump to unrelated rooms, cities, outfits, or color palettes every 0.7s. Keep 20–50 consecutive keyframes locked inside the **exact same location and time of day**.

2. **Generate Character + World Anchor Sheets First:**
   - Generate fixed reference sheets for every recurring character/prop and environment first (exact hair, clothes, eyes, palette, ink weight). Pass those `@handles` into every scene generation call.

3. **Chain `Frame N` Directly From `Frame N-1`:**
   - Pass **both** Character/World anchor refs **and** `Frame N-1` (when image-to-image / `@prev_frame` referencing is supported), or explicitly carry forward the exact background floor, wall, lighting, and pose from `Frame N-1`.
   - Advance **only** the camera angle and the next split-second of physical action inside the same spot:
     `Wide Establishing` → `Over-The-Shoulder` → `Top-Down Overhead` → `Side Action Beat` → `Character POV` → `Reaction Close-Up` → `Macro Eye Reflection` → `Thought-Bubble Diagram Over Unchanged Base Scene` → `In-Art Action Strike` → `Aftermath Retreat From Behind`.

4. **Draw Comic Cues Inside the Artwork (Zero Post-Processing FX):**
   - Put storytelling motion **into the illustration itself**: crisp white directional arrows, `?` / `!!` callouts, soft character/object outline glow, drawn ink slash/impact streaks, and thought-bubble strategy diagrams floating above the unchanged base scene.

5. **Carry World Motifs Across Act Transitions + Prompt Hygiene:**
   - When the narrator enters or Act 3 shifts to the real-life takeaway, keep World 1 visible behind the narrator or carry a connecting motif (a shadow on the office wall, a window view back to World 1, or the hero prop).
   - Strictly forbid: **multi-panel comic grids**, **character turnaround sheets** in story frames, **white borders/margins**, and **human faces/eyes on inanimate objects**.

---

## 4. Exact 3-Zone Layout Spec (`1080x1920`, `30fps`)

- **Background:** `#000000` pure black letterbox.
- **Top Header (`y = 212..390`):** 2-line bold condensed sans-serif hook title (`74px`) positioned right above the artwork. Mix **White `#FFFFFF`** with highlight words in **Yellow `#FFD400`** and supersampled emojis (`⚡`, `💀`, `🔥`, `💡`, `⚠️`, `👊`, `🧠`, `✅`, `❌`).
- **Center `1:1` Comic Frame (`1080x1080` at `y = 430..1510`):**
  - Shared `master_style_lock`:
    > `Clean 2D flat cartoon comic illustration style, bold uniform black ink outlines, cozy flat cel-shading, warm consistent color palette, minimalist cartoon characters with simple dot eyes and expressive eyebrows, NO embedded text, NO watermarks, NO corner logos, 1:1 full-bleed square aspect ratio (strictly NO multi-panel grids, NO turnaround character sheets, NO white margins or borders).`
- **Bottom Caption Zone (`y = 1554`):**
  - Clean 1–3 word chunks (`56px` Bold, `4px` black stroke, zero bounce): active spoken word in **Yellow `#FFD400`**, other words in **White `#FFFFFF`**.
  - Numeric tokens (`1849`, `2026`) are automatically weighted for spoken syllable duration.
- **Audio Mix:** Expressive voiceover + subtle synthesized 3-act BGM bed normalized cleanly to `-16 LUFS` (`aac 192k`).

---

## 5. End-to-End Execution Pipeline

1. **Script & Expressive Voiceover (4-Act Structure):** Hook directly inside World 1 (0–3s), escalate beat-by-beat in World 1 (3–35s), transition to World 2 real-life lesson with World 1 motif carryover (35–55s), end with a sharp reflective question.
2. **Tighten & Analyze Audio:** Run `shortvideo_tighten_audio` (if pauses >0.20s) to get clean voiceover + `speech_segments`.
3. **Plan Continuity (`shortvideo_plan_continuity`):** Generate the `0.4s–0.85s` locked-world keyframe sequence blueprint (`65–100+` frames) with shot progression and previous-frame anchors.
4. **Generate & Visually Verify Scenes:** Create Character/World anchors first, then generate every `1:1` sequential frame chained inside its locked world. Inspect contact sheets to fix any borders, grids, turnaround sheets, or consistency breaks before rendering.
5. **Scaffold, Validate & Render:** Run `shortvideo_scaffold_project` (or map `project.json`), verify `warnings == []` and `max_scene_sec <= 0.9` with `shortvideo_validate_project`, render via `shortvideo_render_video`, and visually watch the final MP4 before delivering.
