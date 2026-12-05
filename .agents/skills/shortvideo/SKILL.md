---
name: shortvideo
version: 1.0.5
description: Universal Faceless 2D Comic Storytelling Short & Reel Producer (MCP Server + Skill + CLI). Works across AntiGem/Antigravity, Claude Code, Codex, and Gemini CLI to produce clean, effect-free 1080x1920 9:16 sequential keyframe Reels & Shorts with 360-degree dynamic camera continuity.
---

# ShortVideo Studio — 360° Dynamic 2D Comic Reel Producer

Produce **scroll-stopping, high-retention, monetization-safe 9:16 vertical videos** designed for simultaneous cross-posting across **YouTube Shorts, Instagram Reels, and Facebook Reels** without watermarks or artificial post-processing camera effects.

---

## 1. Non-Negotiable Visual Philosophy

- **Zero Artificial Video Effects:** Never apply zoom-in, zoom-out, pan, shake, white flash, or synthetic video overlays. Every `1080x1080` square comic image must be shown **clean, crisp, full-frame, and still**.
- **Motion & Depth Come From 360° Camera Cuts Every `0.4s – 0.85s`:** A 55–65s video needs **65–100+ sequential frames**. Every cut changes **camera angle, direction, height, AND shot size** around the ongoing scene so it feels like a hand-drawn animated movie, NEVER a locked tripod camera.
- **Zero Static-Tripod Framing:** Consistent world + consistent characters does **NOT** mean keeping the camera parked in one corner of a room. Stay in the **same world**, but move the camera **360° around the action** (`Side Wide` → `OTS` → `90° Top-Down` → `180° Reverse` → `1st-Person POV` → `Extreme Eye Macro` → `Floor Worm's-Eye` → `90° Profile`).

---

## 2. Available Tools (7 MCP Tools & CLI Commands)

Prefer the MCP server (`python3 -m mcp_server` / `shortvideo-mcp`) or CLI (`python3 -m shortvideo` / `shortvideo`):

| Purpose | MCP Tool | CLI Command |
| :--- | :--- | :--- |
| Get visual specs, anti-tripod rules & `style_lock` | `shortvideo_get_playbook` | `shortvideo playbook` |
| Extract audio duration & speech timestamps | `shortvideo_analyze_audio` | `shortvideo analyze --audio <file>` |
| Compress dead pauses (>0.20s) for tight pacing | `shortvideo_tighten_audio` | `shortvideo tighten --audio <in> --out <wav>` |
| Plan locked worlds & 360° rotating camera shots | `shortvideo_plan_continuity` | `shortvideo plan --audio <file> --world "..." --out plan.json` |
| Scaffold clean `0.4s-0.85s` `project.json` | `shortvideo_scaffold_project` | `shortvideo scaffold --audio <file> --scenes-dir <dir> --out project.json` |
| Validate assets, pacing & clean schema | `shortvideo_validate_project` | `shortvideo validate --config project.json` |
| Render clean effect-free `1080x1920` `30fps` MP4 | `shortvideo_render_video` | `shortvideo render --config project.json --output out.mp4` |

---

## 3. 360° Multi-Angle Consistency Pipeline (5 Mandatory Rules)

1. **Avoid the Static-Room Image Reference Trap (Anti-Tripod Rule):**
   - Generate **Character & Hero Prop Anchor Sheets ONLY** on clean neutral cream/plain backgrounds (`@hero`, `@rival`, `@narrator`, `@prop`).
   - **NEVER attach a single straight-on front room photo (`@world_room`) as an image reference across 10–30 shots!** Doing so forces AI generators to clone the exact same wall/furniture geometry on every frame (static tripod bug).
   - Instead, write a tight **360° World Bible** (fixed floor material, compass walls North/East/South/West, prop placement, palette, light source) and pass `@character` + `@prop` refs ONLY.

2. **Rotate 360° Around the Action on Every Single Cut:**
   - Lock **max 2–3 World Bibles** across the entire reel. Within each world, force consecutive frames (`Frame N` vs `Frame N-1`) to change BOTH **camera position** and **shot size**:
     - **Low Side Wide (3/4)** → **Over-The-Shoulder Behind Hero** → **90° Overhead Top-Down** → **180° Opposite Reverse** → **1st-Person POV Between Foreground Hands** → **Extreme Macro Eye Reflection** → **Floor Worm's-Eye Looking Steeply Upward** → **90° Side Profile Close-Up** → **Thought-Bubble Strategy Over 3/4 Base** → **15° Dutch-Tilt Action** → **Foreground Peek Past Bars/Doorframe** → **Rear Wide Aftermath**.
   - Never repeat the same camera angle or distance consecutively!

3. **Keep Spatial Geography Honest Across 180°/360° Cuts:**
   - If the door/window is behind Character A in Shot 1 (`0°`), then Shot 4 (`180° Reverse` behind Character B) MUST show that same door/window behind Character A facing us! Same floor, same lighting, same outfit details from every angle.

4. **Draw Motion & Story Cues Inside the Artwork (Zero Video FX):**
   - Put crisp white directional arrows, `?` / `!!` callouts, soft rim-glow outlines, bold ink slash/burst streaks, eye reflections, and thought-bubble diagrams **inside the comic art itself**.

5. **Carry World Motifs Across Act Transitions + Prompt Hygiene:**
   - When Act 3 transitions to the Narrator or modern lesson, carry World 1 forward via background wall shadows, reflections, window views, or the narrator standing in front of live ongoing action.
   - Strictly forbid: **multi-panel comic grids**, **character turnaround sheets** in story frames, **white borders/margins**, and **human faces/eyes on inanimate objects**.

---

## 4. Exact 3-Zone Layout Spec (`1080x1920`, `30fps`)

- **Background:** `#000000` pure black letterbox.
- **Top Header (`y = 212..390`):** 2-line bold condensed sans-serif hook title (`74px`) positioned right above the artwork. Mix **White `#FFFFFF`** with highlight words in **Yellow `#FFD400`** and supersampled emojis (`⚡`, `💀`, `🔥`, `💡`, `⚠️`, `👊`, `🧠`, `✅`, `❌`).
- **Center `1:1` Comic Frame (`1080x1080` at `y = 430..1510`):**
  - Shared `master_style_lock`:
    > `Clean 2D flat cartoon comic illustration style, bold uniform black ink outlines, cozy flat cel-shading, consistent topic color palette, minimalist cartoon characters with simple dot eyes and expressive eyebrows, NO embedded text, NO watermarks, NO corner logos, 1:1 full-bleed square aspect ratio (strictly NO multi-panel grids, NO turnaround character sheets, NO white margins or borders).`
- **Bottom Caption Zone (`y = 1554`):**
  - Clean 1–3 word chunks (`56px` Bold, `4px` black stroke, zero bounce): active spoken word in **Yellow `#FFD400`**, other words in **White `#FFFFFF`**.
  - Numeric tokens (`1849`, `2026`) are automatically weighted for spoken syllable duration.
- **Audio Mix:** Expressive voiceover + subtle synthesized 3-act BGM bed normalized cleanly to `-16 LUFS` (`aac 192k`).

---

## 5. End-to-End Execution Pipeline

1. **Script & Expressive Voiceover (4-Act Structure):** Hook inside World 1 (`0–3s`), escalate with 360° camera cuts (`3–35s`), transition to World 2 lesson carrying World 1 motifs (`35–55s`), end with a sharp reflective loop.
2. **Tighten & Analyze Audio:** Run `shortvideo_tighten_audio` (if pauses >0.20s) to get clean voiceover + `speech_segments`.
3. **Plan 360° Keyframes (`shortvideo_plan_continuity`):** Generate the `0.4s–0.85s` multi-angle storyboard blueprint (`65–100+` frames) assigning explicit non-repeating `camera_position`, `shot_type`, and `shot_size` to every frame.
4. **Generate & Visually Verify Scenes:** Create `@character` + `@prop` sheets on neutral backdrops first. Generate every `1:1` scene passing ONLY `@character`/`@prop` refs + explicit 360° compass camera direction from the World Bible (never clone a static front room photo!). Inspect contact sheets for both visual flaws AND consecutive repeated camera angles before rendering.
5. **Scaffold, Validate & Render:** Map `project.json`, confirm `warnings == []` and `max_scene_sec <= 0.9` with `shortvideo_validate_project`, render via `shortvideo_render_video`, and visually watch the final MP4 before delivering.
