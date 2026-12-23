# ShortVideo Google Flow Studio (AntiGem plugin) — v1.3.1

## What's new in v1.3.1 (Dec 2026 UI Sync, Verified Mobile Taps, Character Studio & UI Diagnostics)
- **Phone Standard Mode submit hardening (`flow_composer_dom_helper.js` v37 + `FlowClient`)**: Excludes `flow-agent-mode-switch` / `.switch` / `Flow agent` from Submit button selection, verifies trusted native taps actually hit `Start generation` (`__agFlowTapHitCheck` + `submitSeq`), supports `14` image aspect ratios, `thinking_level` (`Low`/`Medium`/`High`), `image_resolution` (`1k`/`2k`), dynamic rotated `batchexecute` RPC capture, and `tileStats` generation fallback.
- **Agent Mode `v23` (`flow_agent_controller.js` + `flow_agent_dom_helper.js` v23)**: Adds `setAgentVerified` trusted-tap escalation, Dec 2026 `Memory -> Add new` + `Use memory` sync, `Image defaults` (`1k/2k` & `Thinking level`), and `Characters` / `Avatars` icon scrubbing while keeping `TrustedHTML` (`replaceChildren`) CSP safety.
- **5 New `flow_*` Tools (`66` total bundled `flow_*` tools, `110` unified MCP tools)**: `flow_get_model_status`, `flow_report_quota_and_fallback`, `flow_get_ui_diagnostics`, `flow_highlight_controls`, and `flow_open_character_studio`.

## What's new in v1.2.6 (Standard Mode Overhaul & Nov 2026 Model Alignment)
- **Standard Mode speed & reliability**: `flow_composer_dom_helper.js` v25 + `flow_agent_dom_helper.js` v12 + `FlowClient` add modern toggle/icon-ratio selectors, 3–15s duration slider control, 3-tier paste fallback, chip clearing fallback, 1.8s missed-tap recovery (`dom_click` → `Enter`), `@mention` auto-reference attachment, orderly `download_folder` file output, and `remodifyPromptForSafety` safety retry.
- **Nov 2026 Flow alignment**: `Omni Flash 1.2` default, `Omni Extend` rule in `flow_extend_omni_video` (`Veo Extend` retired Nov 5, 2026), reference preservation in Agent Mode & `flow_chain_next_video_scene`, `asset_name`/`auto_attach` on uploads, and `hindi_2d_documentary` `style_preset`.

## What's new in v1.2.6 (Bidirectional Agent ↔ Standard Mode Switching)
- **Reliable Agent ↔ Standard switching**: `flow_agent_dom_helper.js` + `flow_composer_dom_helper.js` + `FlowClient.ensureStandardMode` detect spark switches, legacy Agent pills, and expanded Agent side panels accurately; close side panels before turning Agent off; invalidate stale settings caches; exclude Standard `Settings trigger` from Agent settings; and serialize interactive `flow_*agent*` / `flow_set_agent_*` calls.
- **v1.2.4 engine**: Instant verified paste, ~1.5s send confirmation, and parallel order-preserving downloads (`8` concurrent).

## What's new in v1.2.0 (Google Flow Nov 2026 update)
- **Agent spark switch**: Agent Mode now flips Flow's new spark switch inside the prompt box (next to the generate button). The old Agent pill still works.
- **Quick answers**: Agent replies now show above the prompt box. Flow Studio opens **Use side panel** automatically when an approval or question is waiting; new `flow_open_agent_chat_panel` tool.
- **Semantic asset search**: new `flow_search_project_assets` returns exact matches (name/prompt) first, then Flow's similar results (color, subject, mood).
- Knowledge updated for Flow's faster Agent model and improved Tool Builder.

The ShortVideo Google Flow Studio engine, built as an AntiGem MCP plugin. There is no side panel, popup, WebSocket bridge or setup script. Every feature is an MCP tool plus a skill, so any AntiGem user can install it and generate straight from chat.

## What's new compared to the Chrome extension

| Feature | How it works |
| --- | --- |
| **100% Autopilot Standard Mode** | `flow_generate_media_smart` defaults automatically to **Standard (without Agent)** (`Nano Banana 2.1`, `auto_fallback: true`) with ZERO blocking popup questions, unless the user explicitly chooses `generation_mode: "agent"`. |
| **Agent Mode 24-per-part queue** | Any number of prompts (or "100 images of X", "1 to 1000 …") is split into parts of **≤24** and pasted into Google Flow Agent **back-to-back**. Each part is sent with a trusted touch, credit cards are auto-approved and Agent questions are auto-answered. |
| **Automatic block fallback** | If standard generation hits Google's **"unusual activity" / extension / captcha** block, unsent prompts are cancelled and every blocked prompt is re-sent through Agent Mode. For the next 15 minutes, standard requests route straight to Agent Mode. This also covers the standard `flow_*` tools. |
| **Google login check** | Before any generation the engine checks that a Google account is signed in to Flow in the AntiGem browser. If not, it returns `LOGIN_REQUIRED` with one message for the user and generates nothing. |
| **Shared engine** | The same engine (`flow_mcp_router.js`) is built into the 2D Video Editing Studio and Facebook Automation plugins (Facebook uses the classic `flow-bundle.js` from `tools/build_classic_bundle.py`). |
| **Background jobs** | Each AntiGem MCP call has a 180-second limit, so long work runs as jobs. Poll them with `flow_get_job_status` and cancel with `flow_cancel_generation_job`. |

## Everything from Flow Studio, kept
- Models: Nano Banana 2.1 / Pro / 2 Lite / Imagen 3, Omni Flash 1.2 / Omni 1.1 Flash / Veo 3.1 Quality / Fast / Lite.
- Agent Mode tools: status, toggle, 100% autopilot settings ("Confirm before generating: Never"), persistent custom instructions (ShortVideo Flow Autopilot Director), approve-all, dispatch, 1–5000-item batch queue.
- Storyboard analyzer: newest Flow Studio version, with Hindi 2D documentary preset and Devanagari scene markers. Also entity/@handle detection and master reference prompts.
- Characters (generate / upload / rename / list / pipeline), references (upload / attach / batch attach), scene chaining via last frame, combine videos, GIF, upscale, edit / extend, downloads, project management.
- All `66` deduplicated `flow_*` tools unified cleanly into ShortVideo's `110`-tool MCP server (`38` `shortvideo_*` + `6` `zernio_*` + `66` `flow_*`).
- Skills: `shortvideo-google-flow` (main playbook with detail files), `hindi-2d-spy-documentary`, `retro-8bit-arcade-style`, `gemini-storyboard-director`, `matanyone-video-matting`.

## Architecture

```
background_worker.js              thin MCP listener
flow_mcp_router.js          Flow Studio layer: login check, mode question, standard runner, block watchdog, fallback, tools
tools/build_classic_bundle.py  builds flow-bundle.js for classic workers
flow_agent_controller.js         Agent Mode engine (prepare, ≤24 part builder, paste+tap, idle wait, approvals, jobs)
flow_agent_dom_helper.js    MAIN-world Flow page helper (Agent spark switch / legacy pill, quick answers + side panel, settings, instructions, approvals, asset search, block detector)
flow_browser_client.js         AntiGem native Flow engine (tab, project, RPC, submit with request guard, collect)
flow_batch_workflows.js      Batch / storyboard / characters / references / chaining workflows
flow_composer_dom_helper.js        Native Flow page helper (composer, settings, picker, capture guard)
flow_script_storyboard_parser.js Flow Studio storyboard architect (browser port)
flow_models_guide.js     Flow Studio options knowledge base
```

Standard mode runs on AntiGem's native Flow engine, the same one used by the bundled `google_flow_mcp` and the 2D Video Editing Studio. Agent Mode is the Flow Studio engine, ported to AntiGem APIs: `chrome.scripting` MAIN world plus `chrome.antigem.automation` trusted touch.

## Install
1. Run `./install.sh --register-mcp` inside `ShortVideo` to build `~/.config/shortvideo/shortvideo-google-flow.zip`, then install it once in AntiGem (one-time Install confirmation or Settings -> Custom AntiGem Plugins -> Repositories -> `sagarku03/ShortVideo`).
2. Sign in to Google once in the Flow tab in the AntiGem browser.

## Example
> **User:** Generate these 25 comic prompts in 3:4 …
> **Assistant:** *(zero questions — instant autopilot)* → `flow_generate_media_smart {prompts:[…25], generation_mode:"standard", media_type:"image", image_model:"Nano Banana 2.1", aspect_ratio:"3:4", auto_fallback:true}` → poll → done.
