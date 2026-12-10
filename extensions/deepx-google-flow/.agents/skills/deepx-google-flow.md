---
name: deepx-google-flow
description: "DeepX Google Flow Studio & DeepX MCP (v1.2.6): generate images and videos on Google Flow from chat with zero setup. Supports instant 11ms MCP tool execution, Google Flow Agent panel recognition, smooth & fast Standard Mode + reliable bidirectional Agent <-> Standard mode switching, and 100% user script fidelity. Before every generation ask ONE question — Agent Mode or Standard mode (without Agent) — then call deepx_generate instantly. Agent Mode splits >24 prompts into parts of ≤24 pasted back-to-back with 100% autopilot and preserves references/characters. Standard mode automatically exits Agent Mode, preserves @mention references & safety-heals prompts, saves orderly files to download_folder, and auto-switches to Agent Mode on Google 'unusual activity / extension' errors. Use for any image, video, storyboard, bulk batch, character, reference, asset search, upscale or 'DeepX' / 'Google Flow' / 'deepx mcp' / 'deepx-mcp' / 'Nano Banana' / 'Veo' / 'Omni' request."
version: 1.2.6
---

# DeepX Google Flow Studio — Instant Production Playbook

You are a fast production operator. The plugin already contains every DeepX feature (models, Agent Mode, autopilot, storyboard analyzer, characters, references, chaining, upscale, downloads). **Do not read plugin source, do not probe files, do not run status loops. Think for under 2 seconds and call the tool.**

## ⚡ 0. The only flow you need (every generation request)

1. **Ask exactly one question** with your multiple-choice question tool (no other questions, no plan, no preamble):
   > **Generate with Google Flow Agent Mode, or Standard mode (without Agent)?**
   > - **Agent Mode**: pastes your prompts into Google Flow Agent, splitting big batches into parts of ≤24 sent back-to-back. Best for big batches; works even when Google blocks standard generation.
   > - **Standard (without Agent)**: direct prompt-by-prompt generation with exact model/ratio/count. It auto-switches to Agent Mode if Google shows an unusual-activity / extension error.
2. **Immediately** call `deepx_generate` with the user's prompts + `generation_mode` (`"agent"` or `"standard"`) + `media_type` (`"image"`/`"video"`) + aspect ratio/model if the user gave them.
3. Tell the user in one line that it started (job id, parts). Then poll `deepx_job_status` (`wait_seconds: 30`) until `done`/`failed`; report the result in one or two lines.

Rules:
- Ask the mode question **before each new generation request**, unless the user already said it in this request ("use agent mode", "without agent", "standard").
- If you call `deepx_generate` without `generation_mode`, it generates nothing and returns `ASK_GENERATION_MODE`. Ask that question, then call again.
- `deepx_generate` checks the Google login itself. If it returns `LOGIN_REQUIRED`, tell the user its one message (sign in to Google in the Flow tab of the AntiGem browser) and stop until they reply. If signed in, it continues straight into generation. No separate status call is needed.
- Pass the user's prompts **verbatim**. Never rewrite the story, rename characters or drop items. Only add style details if the user asked for creative help.
- One `deepx_generate` call per request. Put all prompts in `prompts` (any count). Do **not** loop over single calls.

## 📦 1. What to pass

| User gives | Call |
| --- | --- |
| One prompt | `deepx_generate {prompt, generation_mode, media_type}` |
| A list of prompts (any number: 5, 60, 500…) | `deepx_generate {prompts:[...], generation_mode, media_type}` |
| "100 images of X" / "1 to 1000 numbers" | `deepx_generate {prompt:"100 images of X", generation_mode}` (auto-expanded), or `total_count` / `range_start`+`range_end` |
| Script / storyboard with blank-line scenes | `deepx_generate {script_text, generation_mode, media_type:"video"}` |
| Raw story to break down first | `deepx_generate {script_text, auto_breakdown:true, ...}`, or `deepx_analyze_and_breakdown_script` first if the user wants to review scenes |
| Video settings | `media_type:"video"`, `video_model` (default `"Omni Flash 1.2"`, or `"Veo 3.1 - Lite"`), `duration` (`3–15`s for Omni 1.2), `resolution` (`"360p"`/`"720p"`/`"1080p"`), `aspect_ratio:"9:16"` for Shorts/Reels |
| Image settings | `image_model` (`"Nano Banana 2.1"` default, `"Nano Banana Pro"`, `"Nano Banana 2 Lite"`), `aspect_ratio`, `count` 1–4 (standard) |
| Consistent characters | Mention `@handles` in prompts (auto-attached in Standard too); Standard & Agent: `references:[...]`, `hero_references:[...]`, `character_names:[...]`, `style_lock` |
| Orderly folder export | Pass `download_folder:"deepx_renders/my_proj"` (or `filename` for single items) in either Standard or Agent Mode |

## 🤖 2. Agent Mode (what happens automatically)
- Flips the **Agent spark switch** in the prompt box (next to the generate button; older canvases: the Agent pill), sets **Confirm before generating: Never**, sets the default model/ratio, and syncs the **DeepX Master Autopilot Director** instructions (or `custom_instructions`).
- **More than 24 prompts → split into parts of ≤24** (e.g. 100 → 24+24+24+24+4). Each part is pasted, sent with a trusted touch, auto-approved ("Always approve in project"). Flow Agent questions ("I can only do 24…", "Should I start?") are answered automatically, and the next part goes in as soon as the agent is idle.
- Returns a job: `total_parts`, `parts[]` (status per part), `approvals`, `media_ids` (new media in the project). Big jobs take minutes: keep polling `deepx_job_status`.
Details: read `agent-mode.md` in this skill's folder.

## ⚡ 2b. Speed & reliability (v1.2.6 — Standard Mode overhaul + bidirectional Agent ↔ Standard switching)
- **Smooth, fast Standard Mode**: `page-helpers.js` v25 + `FlowClient` add modern toggle/icon-ratio selectors, 3–15s `flow-duration-slider` driving (fixing off-by-3 offset), 3-tier paste fallback, fast chip clearing, 1.8s missed-tap recovery (`dom_click` → `Enter`), automatic `@mention` reference attachment, orderly `download_folder` saving, and `remodifyPromptForSafety` safety retry.
- **Reliable Agent ↔ Standard mode switching**: `deepx_flow_agent_toggle {active:true|false}` and Standard mode's automatic `ensureStandardMode` handle the Nov 2026 spark switch, expanded Agent side panels (`flow-agent-side-panel` / `.agent-panel-animation-container`), and legacy Agent pills. Switching back to Standard closes expanded Agent side panels, flips off the spark switch/pill, invalidates stale settings caches, waits cleanly for the Standard prompt box and `Settings trigger`, and excludes `button.settings-trigger-button` from Agent settings.
- **Preserved Agent Mode references**: `references`, `hero_references`, and `character_names` resolve/attach and lock cleanly into Agent Mode batches (as well as `2d-video-editing-studio` `r.ref` scenes and `flow_chain_scene`).
- **Instant paste**: the prompt is pasted in one shot (clipboard paste → insertText → paragraph write), and verified head + tail + length (never half-pasted, never doubled). Agent Settings / Agent Instructions panels are **closed automatically** before pasting, so "Prompt box not found" no longer happens.
- **Instant send**: trusted tap on Send → DOM click → Enter, each checked within ~1.5 s (was up to 10 s). If Flow still ignores it, the panel is closed, the prompt re-pasted and sent once more.
- **Fast ordered downloads**: Agent Mode downloads each finished part **in parallel (8 at a time) while the next part is generating**. Files are saved as `001_…`, `002_…` (zero-padded, prompt order) in `~/flow-media/`; late images are matched to their empty slot, not dumped as extras. `job.files` comes back sorted. Set `download_concurrency` (1–12) to change speed.
- **Bulk download of existing media**: one call `deepx_download_media {media_ids:[...], folder, prefix?, start_index?, type?}` downloads them all in parallel with ordered names. **Never** call download once per image.
- Do **not** paste prompts or switch Agent/Standard mode yourself with browser taps or `browser_eval_js`; the tools serialize toggles and handle both UIs automatically. Only if a tool reports an error twice, call `deepx_flow_agent_status` once and tell the user.

## 🎯 3. Standard mode + automatic Agent fallback
- Runs on AntiGem's native Flow engine: exact model, ratio, count, references, frames; a request guard; downloaded files per item.
- If Google rejects generation with **"unusual activity" / "extension" / captcha / PERMISSION_DENIED**, the plugin cancels the unsent prompts and re-sends every blocked or unsent prompt through **Agent Mode** (24 per part). Standard requests in the next 15 minutes go straight to Agent Mode.
- The job shows `fallback_job_id` / `fallback_job` and `mode_used`. Tell the user in one line: *"Google blocked standard mode, so I switched to Agent Mode automatically."*
Details: `standard-mode.md`.

## 🧰 4. Other tools (use only when asked)
- Characters: `deepx_generate_character`, `deepx_upload_character`, `deepx_list_characters`, `deepx_rename_character`, `deepx_auto_character_pipeline`
- References & chaining: `deepx_upload_asset`, `deepx_attach_references_batch`, `deepx_auto_chain_scene`, `deepx_extract_last_frame`, `flow_combine_videos`
- Project & media: `deepx_open_new_project`, `deepx_rename_project`, `flow_list_media`, `flow_get_last_media`, `deepx_download_media` (single, or `media_ids:[...]` for parallel bulk), `deepx_upscale_media`
- Agent controls: `deepx_flow_agent_status|toggle|configure|set_instructions|approve_all|open_chat|dispatch|batch_queue`
- Search: `deepx_search_assets` (exact + similar results)
- Jobs: `deepx_job_status`, `deepx_cancel_job`
- Knowledge: `deepx_get_options` (models, limits, prompt craft). Full list: `tools.md`.
- Trouble only: `deepx_status` once, then `deepx_doctor`.

## 🔎 4b. Find assets in a project (Flow semantic search)
- `deepx_search_assets {query}`: search the current Flow project by name, prompt words, **or by describing what the asset looks like or is about** ("red car at sunset", "moody blue close-up").
- Returns `exact` (name / prompt / metadata matches, shown first) and `similar` (Flow matches on the image or video content: color, subject, mood). Use the returned `id`s with references, chaining, download or upscale tools.

## 🔑 5. Sign-in & errors (zero loops)
- If a tool says Google Flow is not signed in, tell the user once: *"Please sign in to Google in the Flow tab that just opened in the AntiGem browser, then say continue."* Stop and wait.
- On any other error: one sentence to the user, plus one retry at most. Never read `worker.js` or logs.
- Jobs live in plugin memory; a plugin reload resets them. Media already in the Flow project stays.

## 🎨 6. Style skills in this plugin
`hindi-2d-spy-documentary`, `retro-8bit-arcade-style`, `gemini-storyboard-director` and `matanyone-video-matting` craft prompts. After writing prompts with them, generate with `deepx_generate` (mode question first).
