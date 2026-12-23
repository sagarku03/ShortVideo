# ShortVideo Google Flow Studio — Operating Rules

1. **100% Autopilot Standard Mode (Zero questions).** NEVER pause or ask *"Agent Mode or Standard mode?"*. Immediately call `flow_generate_media_smart` with `generation_mode="standard"` (`Nano Banana 2.1`, `auto_fallback=True`), unless the user explicitly requested Agent Mode.
2. **No probing.** Never read `background_worker.js`, `flow_agent_*.js`, `flow_composer_dom_helper.js` or logs. Never call `flow_get_connection_status` before generating. Never poll more often than every 30 s (`flow_get_job_status` `wait_seconds:30`).
3. **One call per request.** All prompts go in one `prompts` array. Agent Mode splits them into parts of ≤24 and sends them back-to-back. Standard mode accepts up to 500 per call.
4. **Faithful prompts.** Keep the user's script, names, dialogue and data. Use @handles for recurring characters.
5. **Block fallback is automatic.** If standard mode hits Google "unusual activity / extension / captcha", the plugin re-sends in Agent Mode. Report it in one line; do not retry standard yourself.
6. **Sign-in.** If not signed in, tell the user once to sign in in the AntiGem browser Flow tab, then stop.
7. **Short replies.** Report job id, parts, and the final result in one or two lines. No raw JSON dumps.
8. **Flow Dec 2026 controls.** Agent = spark switch (`flow-agent-mode-switch`) in the prompt box (`flow_set_agent_mode_enabled`, handled automatically by `flow_generate_media_smart`). Quick Agent answers sit above the prompt box; `flow_open_agent_chat_panel` opens the full chat. Use `flow_open_character_studio`, `flow_get_ui_diagnostics`, `flow_highlight_controls`, `flow_get_model_status`, and `flow_report_quota_and_fallback` for diagnostics/Character Studio/quota visibility, and `flow_search_project_assets {query}` to find project assets.
