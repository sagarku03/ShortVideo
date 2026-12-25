"""Self-contained smoke test for ShortVideo clean sequential CLI, renderer, and MCP server."""

import json
import math
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def make_test_assets(tmp: Path):
    """Create temporary synthetic 1:1 PNGs and a 1.5s WAV voiceover stub."""
    scenes_dir = tmp / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    for idx in range(1, 5):
        im = Image.new("RGB", (512, 512), (30 + idx * 25, 80, 160))
        d = ImageDraw.Draw(im)
        d.ellipse((120, 120, 392, 392), fill=(240, 200, 60), outline=(0, 0, 0), width=8)
        im.save(scenes_dir / f"scene_{idx:03d}.png")

    wav_path = tmp / "test_vo.wav"
    sr = 44100
    dur = 1.5
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        pcm = bytearray()
        for i in range(int(sr * dur)):
            t = i / sr
            amp = 0.25 if (0.05 < t < 0.70 or 0.85 < t < 1.45) else 0.0
            val = int(amp * math.sin(2.0 * math.pi * 220.0 * t) * 32767)
            pcm.extend(struct.pack("<h", val))
        wf.writeframes(bytes(pcm))

    return scenes_dir, wav_path


def test_mcp_stdio(
    cfg_path: Path,
    wav_path: Path,
    plan_path: Path,
    flow_dir: Path,
    synced_dir: Path,
    retention_csv: Path,
    outliers_json: Path,
    comments_json: Path,
    out_mp4: Path,
):
    """Verify MCP JSON-RPC initialize, 13 tools/list, playbook, growth tools, plan, flow bridge, validate, and render."""
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "shortvideo_read_production_rules", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "shortvideo_plan_scene_storyboard", "arguments": {"audio_path": str(wav_path), "worlds": ["World A", "World B"], "target_frame_sec": 0.5, "script_text": "First spoken clause happens now. Second visual beat follows right after."}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "shortvideo_build_flow_image_prompts", "arguments": {"plan_path": str(plan_path), "anchors": [{"handle": "hero", "description": "boy in jacket", "kind": "character"}, {"handle": "pilot", "description": "airline pilot", "kind": "character"}, {"handle": "comic_ink", "description": "bold black outline palette", "kind": "style"}]}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "shortvideo_import_flow_scene_images", "arguments": {"scenes_dir": str(synced_dir), "flow_dir": str(flow_dir), "start_index": 1, "expected_count": 2, "clean_corner_badge": True}}},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "shortvideo_score_opening_hooks", "arguments": {"hooks": ["1849 mein aapka sabse keemti heera kyun chheen liya gaya?", "Guys hello today basically video"], "closing_line": "Isliye ek chhoti si chook poore itihaas ko badal deti hai — par phir socho!"}}},
        {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "shortvideo_check_title_and_hook_fit", "arguments": {"title": "Why 1849 Changed India Forever?", "header_text": "1849 KOHINOOR"}}},
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "shortvideo_analyze_retention_csv", "arguments": {"csv_path": str(retention_csv), "duration": 60.0}}},
        {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "shortvideo_rank_outlier_videos", "arguments": {"json_path": str(outliers_json), "min_multiple": 1.5}}},
        {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "shortvideo_validate_project_config", "arguments": {"config_path": str(cfg_path)}}},
        {"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "shortvideo_render_mp4_video", "arguments": {"config_path": str(cfg_path), "output_path": str(out_mp4)}}},
        {"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "shortvideo_audit_channel_compliance", "arguments": {"config_path": str(cfg_path)}}},
        {"jsonrpc": "2.0", "id": 14, "method": "tools/call", "params": {"name": "shortvideo_score_narration_script", "arguments": {"script_text": "Agar aaj aapke shehar mein gravity 10 second band ho jaye, toh aap sabse pehle hawa mein udege! Pehle 3 second mein har gaadi 50 meter oopar chhoot jayegi. Lekin asli tabahi tab shuru hoti hai jab samundar ki har boond zameen chhod deti hai. Isliye bina hawa ke poora aasmaan baadalon se bhar jayega. Toh phir socho, uss 11th second mein aap kahan girenge!"}}},
        {"jsonrpc": "2.0", "id": 15, "method": "tools/call", "params": {"name": "shortvideo_find_whatif_topics", "arguments": {"mode": "auto", "include_live_trends": False, "outliers_path": str(outliers_json), "count": 15}}},
        {"jsonrpc": "2.0", "id": 16, "method": "tools/call", "params": {"name": "shortvideo_fact_check_narration_script", "arguments": {"script_text": "Agar aaj aapke shehar mein gravity 10 second band ho jaye, toh aap sabse pehle hawa mein udege! Pehle 3 second mein har gaadi 50 meter oopar chhoot jayegi. Lekin asli tabahi tab shuru hoti hai jab samundar ki har boond zameen chhod deti hai. Isliye bina hawa ke poora aasmaan baadalon se bhar jayega. Toh phir socho, uss 11th second mein aap kahan girenge!", "topic": "Gravity stops for 10 seconds", "include_web_research": False}}},
        {"jsonrpc": "2.0", "id": 17, "method": "tools/call", "params": {"name": "shortvideo_manage_video_progress", "arguments": {"video_dir": str(cfg_path.parent)}}},
        {"jsonrpc": "2.0", "id": 18, "method": "tools/call", "params": {"name": "shortvideo_check_youtube_ad_safety", "arguments": {"config_path": str(cfg_path)}}},
        {"jsonrpc": "2.0", "id": 19, "method": "tools/call", "params": {"name": "shortvideo_check_scene_color_consistency", "arguments": {"config_path": str(cfg_path), "harmonize": True, "out_dir": str(cfg_path.parent / "harmonized_scenes")}}},
        {"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": {"name": "shortvideo_check_first_frame_contrast", "arguments": {"config_path": str(cfg_path)}}},
        {"jsonrpc": "2.0", "id": 21, "method": "tools/call", "params": {"name": "shortvideo_mine_viewer_comments", "arguments": {"comments_path": str(comments_json), "top_n": 5}}},
        {"jsonrpc": "2.0", "id": 22, "method": "tools/call", "params": {"name": "shortvideo_list_published_videos", "arguments": {"status": "all"}}},
        {"jsonrpc": "2.0", "id": 23, "method": "tools/call", "params": {"name": "shortvideo_check_topic_already_published", "arguments": {"topic": "Agar insan 500 saal tak jinda rahe"}}},
        {"jsonrpc": "2.0", "id": 24, "method": "tools/call", "params": {"name": "shortvideo_generate_social_seo_pack", "arguments": {"config_path": str(cfg_path)}}},
        {"jsonrpc": "2.0", "id": 25, "method": "tools/call", "params": {"name": "shortvideo_calculate_post_engagement", "arguments": {"persist_memory": False, "posts": [{"platform": "instagram", "pillar": "technology", "views": 1000, "likes": 50, "comments": 10, "shares": 20, "saves": 20}]}}},
        {"jsonrpc": "2.0", "id": 26, "method": "tools/call", "params": {"name": "shortvideo_check_for_updates", "arguments": {"check_remote": False}}},
        {"jsonrpc": "2.0", "id": 27, "method": "tools/call", "params": {"name": "shortvideo_update_repository", "arguments": {"confirm": False}}},
    ]
    payload = "\n".join(json.dumps(r) for r in reqs) + "\n"
    import os as _mcp_os
    mcp_env = dict(_mcp_os.environ)
    mcp_env["SHORTVIDEO_CONFIG_DIR"] = str(retention_csv.parent / "sv_cfg_mcp")
    proc = subprocess.run(
        [sys.executable, "-m", "mcp_server"],
        cwd=str(ROOT),
        env=mcp_env,
        input=payload,
        capture_output=True,
        text=True,
        check=True,
    )
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
    assert len(lines) == 27, f"Expected 27 MCP responses, got {len(lines)}"
    tool_names = [t["name"] for t in lines[1]["result"]["tools"]]
    assert len(tool_names) == 110, f"Expected 110 unified tools (38 ShortVideo + 6 Zernio + 66 Google Flow), got {len(tool_names)}"
    assert all(len(f"mcp_shortvideo_{n}") <= 64 for n in tool_names), f"Tool name exceeds 64-char client limit: {tool_names}"
    for req_name in (
        "shortvideo_research_topic_web",
        "shortvideo_prepare_video_pipeline",
        "flow_generate_media_smart",
        "flow_get_job_status",
        "flow_get_agent_mode_status",
        "flow_rename_project_media",
        "flow_get_model_status",
        "flow_report_quota_and_fallback",
        "flow_get_ui_diagnostics",
        "flow_highlight_controls",
        "flow_open_character_studio",
        "shortvideo_finish_and_render_video",
        "shortvideo_find_whatif_topics",
        "shortvideo_mark_video_published",
        "shortvideo_list_published_videos",
        "shortvideo_check_topic_already_published",
        "shortvideo_fact_check_narration_script",
        "shortvideo_manage_video_progress",
        "shortvideo_generate_scenes_gemini_backup",
        "shortvideo_check_youtube_ad_safety",
        "shortvideo_check_scene_color_consistency",
        "shortvideo_check_first_frame_contrast",
        "shortvideo_mine_viewer_comments",
        "shortvideo_score_opening_hooks",
        "shortvideo_score_narration_script",
        "shortvideo_check_title_and_hook_fit",
        "shortvideo_analyze_retention_csv",
        "shortvideo_rank_outlier_videos",
        "shortvideo_plan_scene_storyboard",
        "shortvideo_build_flow_image_prompts",
        "shortvideo_import_flow_scene_images",
        "shortvideo_render_mp4_video",
        "shortvideo_audit_channel_compliance",
        "shortvideo_generate_voiceover_audio",
        "shortvideo_check_for_updates",
        "shortvideo_update_repository",
        "shortvideo_read_policy_kb",
        "shortvideo_verify_policy_sources",
        "shortvideo_sync_memory",
        "zernio_auth_security",
        "zernio_accounts_and_queues",
        "zernio_publish_or_schedule",
        "zernio_analytics",
        "zernio_inbox_and_comments",
        "zernio_automations_and_webhooks",
    ):
        assert req_name in tool_names, f"Missing tool: {req_name}"

    cu_data = json.loads(lines[25]["result"]["content"][0]["text"])
    assert cu_data["checked"] is True and "github.com/sagarku03/ShortVideo" in cu_data["github_repo_url"], cu_data
    up_gate = json.loads(lines[26]["result"]["content"][0]["text"])
    assert up_gate["updated"] is False and up_gate["confirmation_required"] is True, up_gate

    pb_data = json.loads(lines[2]["result"]["content"][0]["text"])
    assert pb_data["niche_lock"]["niche"] == "What If Scenarios"
    assert pb_data["niche_lock"]["channel_name"] == "SochWhatIf"
    assert pb_data["niche_lock"]["default_handle"] == "@SochWhatIf"
    assert pb_data["owner_rules"]["exists"] and pb_data["owner_rules"]["no_ai_improvisation"] is True
    assert "2d flat cartoon comic" in pb_data["master_style_lock"].lower() and "never photorealistic" in pb_data["master_style_lock"].lower()
    assert not lines[3]["result"]["isError"], lines[3]
    plan_data = json.loads(lines[3]["result"]["content"][0]["text"])
    assert plan_data["world_count"] == 2 and plan_data["frame_count"] >= 2
    assert plan_data["phrase_sync_mode"] == "script_aligned" and len(plan_data["aligned_phrases"]) == 2
    assert all(k.get("spoken_text") and "SPOKEN NOW" in k.get("prompt_guidance", "") for k in plan_data["keyframes"])
    assert "anti_tripod_rules" in plan_data and "director_summary" in plan_data
    assert plan_data["director_summary"]["hero_prop_ratio"] <= 0.45
    shots = [k["shot_type"] for k in plan_data["keyframes"]]
    assert all(shots[i] != shots[i - 1] for i in range(1, len(shots))), f"Repeated adjacent shot_type: {shots}"

    assert not lines[4]["result"]["isError"], lines[4]
    fjob = json.loads(lines[4]["result"]["content"][0]["text"])
    assert fjob["frame_count"] >= 2 and len(fjob["anchor_job"]["prompts"]) == 3
    assert fjob["anchors_by_kind"]["subject"] == ["hero", "pilot"]
    assert fjob["anchors_by_kind"]["style"] == ["comic_ink"]
    assert all("2d flat cartoon comic" in p.lower() and "no photorealistic" in p.lower() for p in fjob["scene_job"]["prompts"])
    assert fjob["safe_batch_size"] == 10 and fjob["scene_job_parts"], fjob
    assert all(len(p["prompts"]) <= 10 for p in fjob["scene_job_parts"])
    assert fjob["bundled_flow_extension"]["ready_for_nano_banana_3"] is True, fjob["bundled_flow_extension"]
    assert fjob["bundled_flow_extension"]["bundled_repo"]["has_ingredient_chip_fix"] is True, fjob["bundled_flow_extension"]
    assert fjob["bundled_flow_extension"]["bundled_repo"]["has_trusted_html_fix"] is True, fjob["bundled_flow_extension"]
    assert fjob["flow_mcp_sequence"] and any(s["tool"] == "flow_generate_media_smart" and s["args"]["image_model"] == "Nano Banana 2.1" for s in fjob["flow_mcp_sequence"]), fjob["flow_mcp_sequence"]
    # Verify bundled antigem-plugins.json + shortvideo-google-flow extension manifest/runtime files
    repo_root = cfg_path.resolve().parent.parent if (ROOT / "antigem-plugins.json").exists() else ROOT
    idx_json = json.loads((ROOT / "antigem-plugins.json").read_text(encoding="utf-8"))
    assert idx_json["plugins"][0]["id"] == "shortvideo-google-flow" and idx_json["plugins"][0]["version"] == "1.3.1", idx_json
    bund_manifest = json.loads((ROOT / "extensions" / "shortvideo-google-flow" / "manifest.json").read_text(encoding="utf-8"))
    assert bund_manifest["version"] == "1.3.1" and len(bund_manifest["mcp_tools"]) == 66 and "Nano Banana 3" in json.dumps(bund_manifest), (bund_manifest["version"], len(bund_manifest["mcp_tools"]))
    assert fjob["bundled_flow_extension"]["bundled_repo"]["has_submit_tap_fix"] is True, fjob["bundled_flow_extension"]
    # Verify unified MCP tool proxy forwarding via local stub HTTP server
    import http.server
    import os
    import threading
    from shortvideo.google_flow_bridge import call_bundled_flow_tool

    captured_req = {}

    class _MockFlowHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            ln = int(self.headers.get("Content-Length", "0"))
            captured_req["device"] = self.headers.get("X-Device-Id")
            captured_req["body"] = json.loads(self.rfile.read(ln).decode("utf-8"))
            resp_bytes = json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "result": {"isError": False, "content": [{"type": "text", "text": json.dumps({"ok": True, "default_model": "Nano Banana 2.1"})}]},
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp_bytes)))
            self.end_headers()
            self.wfile.write(resp_bytes)

        def log_message(self, *args):
            return

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockFlowHandler)
    thr = threading.Thread(target=srv.serve_forever, daemon=True)
    thr.start()
    prev_url, prev_dev = os.environ.get("SHORTVIDEO_FLOW_MCP_URL"), os.environ.get("ANTIGEM_DEVICE_ID")
    try:
        os.environ["SHORTVIDEO_FLOW_MCP_URL"] = f"http://127.0.0.1:{srv.server_port}/mcp?extension=shortvideo-google-flow"
        os.environ["ANTIGEM_DEVICE_ID"] = "test-device-123"
        proxy_res = call_bundled_flow_tool("flow_get_model_and_prompt_guide", {"media_type": "image"})
        assert proxy_res.get("isError") is False and "Nano Banana 2.1" in proxy_res["content"][0]["text"], proxy_res
        assert captured_req["device"] == "test-device-123" and captured_req["body"]["params"]["name"] == "flow_get_model_and_prompt_guide"
    finally:
        srv.shutdown()
        srv.server_close()
        if prev_url is None:
            os.environ.pop("SHORTVIDEO_FLOW_MCP_URL", None)
        else:
            os.environ["SHORTVIDEO_FLOW_MCP_URL"] = prev_url
        if prev_dev is None:
            os.environ.pop("ANTIGEM_DEVICE_ID", None)
        else:
            os.environ["ANTIGEM_DEVICE_ID"] = prev_dev
    # Verify per-beat reference isolation excludes unrelated anchors
    assert all("pilot" in fm["forbidden_refs"] for fm in fjob["frame_map"])

    assert not lines[5]["result"]["isError"], lines[5]
    fsync = json.loads(lines[5]["result"]["content"][0]["text"])
    assert fsync["synced_count"] == 2 and fsync["flow_dir_clean"]
    assert "cleaned_corner_badges" in fsync

    assert not lines[6]["result"]["isError"], lines[6]
    hooks_data = json.loads(lines[6]["result"]["content"][0]["text"])
    assert hooks_data["count"] == 2 and hooks_data["winner"]["verdict"] > hooks_data["ranked"][1]["verdict"]
    assert hooks_data["loop_bridge"]["seamless"] is True

    assert not lines[7]["result"]["isError"], lines[7]
    pkg_data = json.loads(lines[7]["result"]["content"][0]["text"])
    assert pkg_data["score"] > 0 and pkg_data["chars"] == len("Why 1849 Changed India Forever?")

    assert not lines[8]["result"]["isError"], lines[8]
    ret_data = json.loads(lines[8]["result"]["content"][0]["text"])
    assert ret_data["points"] == 10 and ret_data["cliffs"]

    assert not lines[9]["result"]["isError"], lines[9]
    out_data = json.loads(lines[9]["result"]["content"][0]["text"])
    assert out_data["outlier_count"] >= 1 and out_data["outliers"][0]["multiple"] >= 1.5

    assert not lines[10]["result"]["isError"], lines[10]
    val_data = json.loads(lines[10]["result"]["content"][0]["text"])
    assert val_data["valid"] and "stats" in val_data and "warnings" in val_data
    assert val_data["stats"]["duplicate_scene_count"] == 0
    assert val_data["stats"]["cross_phrase_bleed_cuts"] == 0

    assert not lines[11]["result"]["isError"], lines[11]
    ren_mcp = json.loads(lines[11]["result"]["content"][0]["text"])
    assert out_mp4.exists() and out_mp4.stat().st_size > 10000
    # Upgrade #3 & #6 checks: 48kHz/-14 LUFS audio target + .srt, _cover.png, and _publish_pack.json export bundle
    assert "-14 LUFS" in ren_mcp.get("audio_target", "")
    assert ren_mcp.get("bgm_loop_mode") == "parabolic_acrossfade", ren_mcp
    assert ren_mcp.get("visual_loop_seam_frames", 0) >= 2, ren_mcp
    assert Path(ren_mcp["srt_path"]).exists() and Path(ren_mcp["cover_path"]).exists() and Path(ren_mcp["publish_pack_path"]).exists()

    assert not lines[12]["result"]["isError"], lines[12]
    audit_mcp = json.loads(lines[12]["result"]["content"][0]["text"])
    assert "monetization_readiness_score" in audit_mcp and audit_mcp["risk_level"] in ("low", "medium", "high")

    assert not lines[13]["result"]["isError"], lines[13]
    sc_mcp = json.loads(lines[13]["result"]["content"][0]["text"])
    assert sc_mcp["has_mid_rehook"] and not sc_mcp["list_fatigue_detected"] and sc_mcp["verdict"] >= 60

    assert not lines[14]["result"]["isError"], lines[14]
    top_mcp = json.loads(lines[14]["result"]["content"][0]["text"])
    assert top_mcp["selected_topic"]["viral_score"] >= 70 and len(top_mcp["candidates"]) == 15
    assert any(c["lane"] == "OUTLIER" for c in top_mcp["candidates"])
    # Verify anti-inflation calibrated spread across 15 topics
    scores_15 = [c["viral_score"] for c in top_mcp["candidates"]]
    assert max(scores_15) < 97 and (max(scores_15) - min(scores_15)) >= 5, f"Scores look uncalibrated: {scores_15}"

    assert not lines[15]["result"]["isError"], lines[15]
    fc_mcp = json.loads(lines[15]["result"]["content"][0]["text"])
    assert fc_mcp["atomic_claims_count"] >= 2 and "loop_status" in fc_mcp

    assert not lines[16]["result"]["isError"], lines[16]
    ep_mcp = json.loads(lines[16]["result"]["content"][0]["text"])
    assert ep_mcp["progress_pct"] >= 10 and ep_mcp["next_stage"]

    assert not lines[17]["result"]["isError"], lines[17]
    ads_mcp = json.loads(lines[17]["result"]["content"][0]["text"])
    assert ads_mcp["icon_prediction"] == "GREEN_DOLLAR_LIKELY" and ads_mcp["ad_suitability_score"] >= 85

    assert not lines[18]["result"]["isError"], lines[18]
    vc_mcp = json.loads(lines[18]["result"]["content"][0]["text"])
    assert vc_mcp["scene_count"] >= 2 and "continuity_score" in vc_mcp and (cfg_path.parent / "harmonized_scenes").exists()

    assert not lines[19]["result"]["isError"], lines[19]
    ss_mcp = json.loads(lines[19]["result"]["content"][0]["text"])
    assert 0 <= ss_mcp["scroll_stop_score"] <= 100 and ss_mcp["contrast_checks"]["min_header_wcag"] >= 4.5

    assert not lines[20]["result"]["isError"], lines[20]
    mc_mcp = json.loads(lines[20]["result"]["content"][0]["text"])
    assert mc_mcp["actionable_comments"] >= 3 and mc_mcp["follow_up_topics"], mc_mcp
    assert any(t["lane"] == "AUDIENCE_DEMAND" for t in mc_mcp["follow_up_topics"])

    assert not lines[21]["result"]["isError"], lines[21]
    lp_mcp = json.loads(lines[21]["result"]["content"][0]["text"])
    assert lp_mcp["total_tracked"] >= 4 and lp_mcp["published_count"] >= 3, lp_mcp

    assert not lines[22]["result"]["isError"], lines[22]
    cd_mcp = json.loads(lines[22]["result"]["content"][0]["text"])
    assert cd_mcp["is_duplicate"] is True and cd_mcp["matched_video"]["canonical_key"] == "humans_500_year_lifespan", cd_mcp

    assert not lines[23]["result"]["isError"], lines[23]
    seo_mcp = json.loads(lines[23]["result"]["content"][0]["text"])
    assert "instagram_reels" in seo_mcp and "facebook_reels" in seo_mcp and len(seo_mcp["title_variants"]) == 5, seo_mcp

    assert not lines[24]["result"]["isError"], lines[24]
    sm_mcp = json.loads(lines[24]["result"]["content"][0]["text"])
    assert sm_mcp["by_platform"]["instagram"]["engagement_rate_pct"] == 10.0, sm_mcp

    # Verify Yellow-Icon warning branch + AUDIENCE_DEMAND comment integration into discover_topics
    from shortvideo.ad_suitability_check import check_ad_suitability
    from shortvideo.topic_discovery import discover_topics

    risky_ads = check_ad_suitability(
        script_text="In this gruesome bloodbath gore slaughter, how people died.",
        title="Bloodbath Slaughter Mystery",
        header_text="GRAPHIC HORROR",
    )
    assert risky_ads["icon_prediction"] != "GREEN_DOLLAR_LIKELY" and risky_ads["flag_count"] >= 1

    comm_topics = discover_topics(
        mode="comments",
        include_live_trends=False,
        comments_path=comments_json,
        count=10,
    )
    assert any(c["lane"] == "AUDIENCE_DEMAND" for c in comm_topics["candidates"]), comm_topics

    # Unit checks for 3-way topic routing, Visual QA grid detector, De-esser EQ, riser SFX, subtle_drift & channel memory
    from shortvideo.script_fact_check import audit_script_loop
    from shortvideo.hook_retention_scoring import check_loop_bridge, score_script
    from shortvideo.analytics_memory import load_channel_memory, record_outlier_learning, record_retention_learning
    from shortvideo.image_quality_check import inspect_scene_image
    from shortvideo.video_renderer import (
        _find_caption_state,
        _parse_ffmpeg_progress_line,
        build_video,
        build_word_chunks,
        detect_h264_encoder,
        validate_project,
    )
    from shortvideo.sound_effects import build_voice_fx_filter, synthesize_sfx_preset
    from shortvideo.topic_discovery import _trend_to_whatif_candidate, discover_topics, score_topic_candidate
    from shortvideo.voiceover_tts import format_storytelling_script

    # Test Visual QA (#7): blank image rejection & 2x2 grid detection
    blank_png = cfg_path.parent / "blank_bad.png"
    Image.new("RGB", (512, 512), (20, 20, 20)).save(blank_png)
    assert not inspect_scene_image(blank_png)["ok"]

    grid_img = Image.new("RGB", (512, 512), (210, 210, 210))
    from PIL import ImageDraw as _IDraw
    _gd = _IDraw.Draw(grid_img)
    _gd.rectangle((10, 10, 240, 240), fill=(180, 90, 60))
    _gd.rectangle((272, 10, 502, 240), fill=(60, 140, 190))
    _gd.line([(0, 256), (512, 256)], fill=(0, 0, 0), width=4)
    _gd.line([(256, 0), (256, 512)], fill=(0, 0, 0), width=4)
    grid_png = cfg_path.parent / "grid_2x2.png"
    grid_img.save(grid_png)
    assert inspect_scene_image(grid_png)["possible_grid"]
    assert inspect_scene_image(grid_png, require_2d=True)["ok"] is False

    # Test SFX riser/pop/tick, Peak-Alignment, Devanagari Akshara Weights, Devanagari VF Font & Reddit Seed Routing
    assert "equalizer=f=6500" in build_voice_fx_filter("clarity")
    from shortvideo.sound_effects import find_audio_peak_sec, resolve_sfx_clips
    from shortvideo.audio_analysis import _word_spoken_weight, count_word_syllables
    from shortvideo.video_renderer import DEVANAGARI_FONT_CANDIDATES, find_font

    riser_wav = cfg_path.parent / "riser.wav"
    pop_wav = cfg_path.parent / "pop.wav"
    tick_wav = cfg_path.parent / "tick.wav"
    assert synthesize_sfx_preset("riser", riser_wav).exists() and riser_wav.stat().st_size > 1000
    assert synthesize_sfx_preset("pop", pop_wav).exists() and pop_wav.stat().st_size > 500
    assert synthesize_sfx_preset("tick", tick_wav).exists() and tick_wav.stat().st_size > 500
    riser_peak = find_audio_peak_sec(riser_wav)
    assert riser_peak > 0.6, f"Expected late riser peak, got {riser_peak}"
    sfx_resolved = resolve_sfx_clips(
        {"sfx": [{"at": 2.0, "preset": "riser"}, {"at": 2.0, "preset": "tick"}]},
        cfg_path.parent,
        cfg_path.parent,
        duration=5.0,
    )
    assert sfx_resolved[0]["at"] < 1.3 and sfx_resolved[1]["at"] == 2.0, sfx_resolved
    assert count_word_syllables("अंतरिक्ष") > count_word_syllables("मैं")
    assert _word_spoken_weight("गायब.") > _word_spoken_weight("गायब")
    assert find_font(DEVANAGARI_FONT_CANDIDATES) is not None, "Devanagari fallback font missing"

    # Test Channel Memory (#10) + Cross-Platform Persistent Ledger & Bilingual Duplicate Guard
    mem_file = cfg_path.parent / "mem.json"
    record_outlier_learning(out_data, memory_path=mem_file)
    record_retention_learning(ret_data, memory_path=mem_file)
    mem_loaded = load_channel_memory(memory_path=mem_file)
    assert mem_loaded["outlier_runs"] == 1 and mem_loaded["retention_runs"] == 1

    from shortvideo.published_history import (
        check_topic_duplicate,
        list_published_videos,
        load_suggested_history,
        mark_video_published,
        record_rendered_video,
        record_suggested_topics,
    )

    iso_ledger = cfg_path.parent / "published_videos.json"
    sample_scr = "Agar aaj raat Chand 2x kareeb aa jaye toh Mumbai ka samundar kaise badlega? Chaliye dekhte hain."
    rec_res = record_rendered_video(
        topic="What if the Moon moved 2x closer to Earth?",
        title="Chand 2x Kareeb Aa Jaye Toh?",
        script_text=sample_scr,
        duration_sec=42.5,
        resolution="1440x2560",
        fps=60,
        sync_git=False,
        ledger_path=iso_ledger,
    )
    assert rec_res["recorded"] and rec_res["status"] == "rendered" and rec_res["script_saved"] and rec_res["word_count"] >= 10, rec_res
    pub_res = mark_video_published(
        canonical_key=rec_res["canonical_key"],
        sync_git=False,
        ledger_path=iso_ledger,
    )
    assert pub_res["status"] == "published" and pub_res["record"]["platforms"] == ["instagram", "youtube", "facebook"], pub_res
    assert pub_res["record"].get("script_text") == sample_scr, pub_res["record"]
    dup_hi = check_topic_duplicate("Agar chand do guna paas aa jaye toh kya hoga?", ledger_path=iso_ledger)
    assert dup_hi["is_duplicate"] and dup_hi["matched_video"]["canonical_key"] == rec_res["canonical_key"], dup_hi
    dup_fresh = check_topic_duplicate("Agar Antarctica ki saari barf pighal jaye?", ledger_path=iso_ledger)
    assert not dup_fresh["is_duplicate"], dup_fresh
    lst_res = list_published_videos(status="published", include_scripts=True, ledger_path=iso_ledger)
    assert lst_res["published_count"] == 1 and lst_res["scripts_saved_count"] == 1 and lst_res["platform_counts"]["facebook"] == 1, lst_res

    # Test cross-chat suggested-topics cooldown rotation (isolated temp ring-buffer)
    iso_sug = cfg_path.parent / "suggested_topics.json"
    record_suggested_topics([{"canonical_key": "fake_prev_topic", "topic": "Fake Prev", "category": "science_space"}], suggested_path=iso_sug)
    assert "fake_prev_topic" in load_suggested_history(suggested_path=iso_sug)

    # Confirm categorized multi-category topic engine returns 10 categories x 10 unique topics cleanly
    cat_topics = discover_topics(mode="categorized", per_category=10, include_live_trends=False, record_suggestions=False)
    assert len(cat_topics.get("categorized_topics") or {}) == 10, cat_topics.get("categories_order")
    assert cat_topics.get("total_categorized_suggestions") == 100, cat_topics.get("total_categorized_suggestions")
    seen_cat_keys = []
    for cid, cblk in cat_topics["categorized_topics"].items():
        assert cblk["count"] == 10, f"Category {cid} returned {cblk['count']}"
        seen_cat_keys.extend(t["canonical_key"] for t in cblk["topics"])
    assert len(seen_cat_keys) == len(set(seen_cat_keys)), "Duplicate topics appeared across categories!"

    # Confirm real discover_topics filters out already-published Kohinoor / Oxygen / 500 Years / Tesla topics
    ev_topics = discover_topics(mode="evergreen", count=25, include_live_trends=False)
    assert ev_topics["published_ledger_count"] >= 4 and ev_topics["filtered_duplicate_count"] >= 1, ev_topics
    assert "reddit_count" in ev_topics["live_signals_summary"], ev_topics
    red_topic = discover_topics(
        mode="trending",
        include_live_trends=False,
        seed_trends=[{"source": "reddit_science", "query": "Earth magnetic field weakens before pole flip", "traffic_num": 15000}],
        count=5,
    )
    assert red_topic["selected_topic"]["lane"] in ("TREND_HYBRID", "EVERGREEN"), red_topic
    assert not any("kohinoor" in c["title"].lower() or "500 saal" in c["title"].lower() for c in ev_topics["candidates"]), ev_topics
    dup_prompt = discover_topics(topic="What if humans lived 500 years?", include_live_trends=False)
    assert dup_prompt["already_published_warning"] and dup_prompt["selected_topic"]["is_duplicate_published"], dup_prompt

    # Test subtle_drift FFmpeg render (#4) + BT.709/48kHz probe via ffprobe (#3)
    drift_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    drift_cfg["motion_mode"] = "subtle_drift"
    drift_cfg_p = cfg_path.parent / "drift_project.json"
    drift_cfg_p.write_text(json.dumps(drift_cfg), encoding="utf-8")
    drift_mp4 = cfg_path.parent / "drift_out.mp4"
    drift_res = build_video(drift_cfg_p, drift_mp4, max_duration=1.2)
    assert drift_res["motion_mode"] == "subtle_drift" and drift_mp4.exists()
    probe_out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,sample_rate,color_space", "-of", "json", str(out_mp4)],
        text=True,
    )
    assert '"48000"' in probe_out and '"bt709"' in probe_out, f"Encoding mismatch: {probe_out}"

    ut_res = discover_topics(topic="Agar oxygen 5 second ke liye gayab ho jaye toh kya hoga")
    assert ut_res["mode"] == "user_provided" and ut_res["selected_topic"]["lane"] == "USER_TOPIC"
    assert ut_res.get("deep_research") and ut_res["deep_research"]["sources_checked_count"] >= 50, ut_res.get("deep_research")

    # Verify strict 50+ source enforcement + consensus contradiction/metric catching
    from shortvideo.script_fact_check import extract_atomic_claims
    from shortvideo.web_research import verify_claims_against_sources

    fc_low_src = audit_script_loop("Aap sochte ho Moon par 95% oxygen hai.", topic="Moon oxygen", min_sources=50, agent_sources=[{"title": "One doc", "url": "https://example.com", "snippet": "Moon has exosphere"}])
    # Real live research should gather >= 50 sources; verify deterministic consensus guard directly as well:
    assert fc_low_src["sources_checked_count"] >= 50, fc_low_src
    synth_dossier = {
        "research_date": "2026-12-10",
        "freshness_breakdown": {"recent_30d": 5},
        "_evidence_texts": [
            {"domain": "en.wikipedia.org", "authority_tier": "TIER_1_PRIMARY", "age_days": 10, "url": "https://en.wikipedia.org/wiki/Apollo_11", "title": "Apollo 11", "text": "Neil Armstrong landed on the Moon on July 20, 1969 during Apollo 11."},
            {"domain": "nasa.gov", "authority_tier": "TIER_1_PRIMARY", "age_days": 5, "url": "https://science.nasa.gov/moon/", "title": "Moon Atmosphere", "text": "The Moon has a very thin exosphere with no breathable oxygen atmosphere."},
        ],
    }
    bad_claims = extract_atomic_claims("Par Moon par 95% oxygen bhara hai. Neil Armstrong 1995 mein Mars par utre the.")
    cv = verify_claims_against_sources(bad_claims, synth_dossier, topic="Moon")
    assert cv["contradictions"] and cv["contradictions"][0]["evidence_consensus"] == "1969", cv
    assert cv["unverified_numeric_claims"] and "95%" in cv["unverified_numeric_claims"][0]["claimed_value"], cv

    fc_bad = audit_script_loop(
        "Subscribe karo! 100% insaan 0 seconds mein bilkul khatam aur positive mindset zaroori hai.",
        include_web_research=False,
    )
    assert fc_bad["loop_status"] == "RETRY_REQUIRED" and not fc_bad["approved_for_voice"] and fc_bad["blocking_issues"]

    from shortvideo.voiceover_tts import DEFAULT_ROHAN_VOICE_ID, format_storytelling_script

    assert DEFAULT_ROHAN_VOICE_ID == "4877b818-c7fe-4c89-b1cf-eadf8e23da72"
    hi_voice_res = format_storytelling_script("Kya hoga agar chand ruk jaye? Lekin asli tabahi tab hogi! Socho phir.", style="storyteller", model_id="sonic-3.6", language="hi")
    assert not hi_voice_res["uses_ssml"] and "<emotion" not in hi_voice_res["continuous_transcript"]
    en_voice_res = format_storytelling_script("What if the moon stopped? But things get worse! Think again.", style="storyteller", model_id="sonic-3.6", language="en")
    assert en_voice_res["uses_ssml"] and '<emotion value="curious"/>' in en_voice_res["continuous_transcript"]

    # 1-minute flexible (40-70s) & 7-year-old simple language checks
    one_min_simple = (
        "Agar aap 500 saal zinda rahein, toh 50 saal mein shahar ruk jayenge! "
        "Shuru mein lagega ki sab bahut khush aur ameer ban jayenge. "
        "Par sach iske bilkul ulta hai! "
        "Hamare sharir ke andar ek chhoti ghadi umr ke saath dheemi hoti hai. "
        "Agar science is ghadi ko rok de, toh 800 crore log aur badhenge! "
        "Par asli musibat tab aati hai jab boss 300 saal kaam na chhode! "
        "Naye yuvaon ke liye na nayi naukri bachegi, na naye idea chalenge. "
        "Isliye kuch ameer log sadiyon tak paisa jod kar poora bazar khareed lenge. "
        "Lekin sabse bada jhatka tab lagta hai jab paani aur ghar kam padte hain! "
        "Tab sarkar naye bachon ke janam par rok laga degi! "
        "Isliye 500 saal ki zindagi ek band pinjre jaisi ban jayegi. "
        "Ab socho, kya aap phir bhi 500 saal jeena chahenge?"
    )
    one_min_res = score_script(one_min_simple)
    assert one_min_res["dimensions"]["PACING_DURATION"] == 100 and one_min_res["has_mid_rehook"] and one_min_res["has_late_rehook"]
    assert one_min_res["verdict"] >= 82 and not one_min_res["jargon_words_found"], one_min_res

    jargon_res = score_script(
        "Telomeres aur cellular senescence ke baad compound interest aur macroeconomic bureaucracy poori janasankhya rokti hai."
    )
    assert len(jargon_res["jargon_words_found"]) >= 3 and any("7-year-old" in f for f in jargon_res["fixes"]), jargon_res
    tr_ok = _trend_to_whatif_candidate({"source": "google_trends_IN", "query": "Gold Rate India", "traffic_num": 50000})
    assert tr_ok and tr_ok["lane"] == "TREND_HYBRID" and tr_ok["category"] == "economy"
    tr_double = _trend_to_whatif_candidate({"source": "youtube_autocomplete", "query": "what if earth stops spinning"})
    assert tr_double and not tr_double["title"].lower().startswith("agar what if"), tr_double
    tr_person = _trend_to_whatif_candidate({"source": "wikimedia_en.wikipedia", "query": "Alexandria Ocasio-Cortez"})
    assert tr_person is None, tr_person
    tr_bad = _trend_to_whatif_candidate({"source": "google_trends_IN", "query": "Morning Dopamine Mindset Trick"})
    assert tr_bad is None
    td_res = discover_topics(
        mode="trending",
        include_live_trends=False,
        seed_trends=[{"source": "google_trends_IN", "query": "Asteroid Apophis Flyby", "traffic_num": 100000}],
    )
    assert td_res["selected_topic"]["lane"] == "TREND_HYBRID" and td_res["selected_topic"]["viral_score"] >= 75
    scored_bad_topic = score_topic_candidate({"topic": "Morning dopamine psychology lecture for mindset"})
    assert scored_bad_topic["viral_score"] <= 20
    abrupt = check_loop_bridge("Agar oxygen chali jaye toh kya hoga?", "Aur sabse bada sawal yeh hai ki")
    assert abrupt["loop_style"] == "abrupt_mid_sentence" and not abrupt["peak_end_satisfied"] and abrupt["issues"]
    long_list_script = (
        "Agar aaj sab kuch ek hi second mein ruk jaye toh yeh bahut bada badlav hoga duniya ke har insaan ke liye. "
        "Aur log ghar se bahar dekhne lagenge. "
        "Aur saari gadiyan ruk jayengi. "
        "Aur duniya shant ho jayegi."
    )
    weak_res = score_script(long_list_script)
    assert len(weak_res["long_sentences_gt_14w"]) == 1 and weak_res["list_fatigue_detected"] and weak_res["swipe_risk_zones"]

    # Regression check: repeated scene filenames, identical image bytes, sync bleed, MM-SS.mmm, Voice FX + SFX + diversity + voice stitcher
    from shortvideo.audio_analysis import align_words_in_phrases
    from shortvideo.channel_compliance_audit import audit_channel_compliance, choose_varied_presets
    from shortvideo.google_flow_bridge import clean_ai_corner_badge, discover_timestamped_scenes, parse_timestamp_filename, sync_flow_media
    from shortvideo.storyboard_planner import build_continuity_plan, build_project_scaffold
    from shortvideo.visual_triggers import extract_visual_triggers
    from shortvideo.voiceover_tts import parse_cartesia_sse_events, stitch_phrase_wavs
    from shortvideo.watermark_remover import batch_clean_watermarks, generate_sparkle_alpha, remove_corner_watermark

    assert parse_timestamp_filename("00-02.500.png") == 2.5
    assert parse_timestamp_filename("01-15.250.png") == 75.25
    assert parse_timestamp_filename("00-03.png") == 3.0
    assert build_voice_fx_filter("clarity").startswith("equalizer=f=3200")
    assert "acompressor=" in build_voice_fx_filter("broadcast")
    assert "bass=" in build_voice_fx_filter("warm_story")
    assert detect_h264_encoder("auto") in ("libx264", "h264_mediacodec", "h264_nvenc", "h264_qsv", "h264_amf")

    # Voice phrase stitcher check (exact millisecond timing + punctuation pause)
    v_res = stitch_phrase_wavs(
        [("Kya hoga?", b"\x00\x00" * 22050), ("Dekho abhi!", b"\x00\x00" * 22050)],
        cfg_path.parent / "stitched_voice.wav",
        sample_rate=44100,
    )
    assert v_res["phrase_count"] == 2 and v_res["phrases"][0]["start"] == 0.1
    assert v_res["phrases"][1]["start"] > v_res["phrases"][0]["end"]

    # Cartesia /tts/sse parser check (audio PCM + native word_timestamps)
    import base64 as _b64
    _fake_pcm = b"\x01\x00" * 882
    _sse_lines = [
        f'data: {json.dumps({"type": "chunk", "data": _b64.b64encode(_fake_pcm).decode("ascii")})}',
        'data: {"type": "timestamps", "word_timestamps": {"words": ["Delhi", "Hyderabad", "Chennai"], "start": [0.12, 0.78, 1.45], "end": [0.58, 1.28, 1.98]}}',
        "data: [DONE]",
    ]
    sse_pcm, sse_words = parse_cartesia_sse_events(_sse_lines)
    assert sse_pcm == _fake_pcm and [w["word"] for w in sse_words] == ["Delhi", "Hyderabad", "Chennai"]
    assert sse_words[1]["start"] == 0.78

    # Acoustic 10ms RMS word aligner test on 3 distinct speech bursts (Delhi, Hyderabad, Chennai)
    tri_wav = cfg_path.parent / "tri_burst.wav"
    sr_tri = 16000
    dur_tri = 2.6
    bursts = [(0.15, 0.65), (0.95, 1.65), (1.90, 2.45)]
    with wave.open(str(tri_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr_tri)
        pcm_tri = bytearray()
        for ii in range(int(sr_tri * dur_tri)):
            tt = ii / sr_tri
            amp = 0.40 if any(b0 <= tt <= b1 for b0, b1 in bursts) else 0.002
            pcm_tri.extend(struct.pack("<h", int(amp * math.sin(2.0 * math.pi * 240.0 * tt) * 32767)))
        wf.writeframes(bytes(pcm_tri))
    aligned_tri = align_words_in_phrases(
        tri_wav,
        [{"start": 0.0, "end": 2.6, "text": "Delhi Hyderabad Chennai"}],
    )
    w_tri = aligned_tri[0]["words"]
    assert len(w_tri) == 3
    assert abs(w_tri[0]["start"] - 0.15) <= 0.12, w_tri
    assert abs(w_tri[1]["start"] - 0.95) <= 0.25, w_tri
    assert abs(w_tri[2]["start"] - 1.90) <= 0.25, w_tri

    # Trigger-word detection + millisecond continuity locking (-33ms lead, >=0.30s fixation hold)
    trig_phrase = {
        "start": 0.0,
        "end": 3.8,
        "text": "Agar oxygen gayab ho jaye, toh Delhi, Hyderabad, Chennai sab doob jayenge",
        "words": [
            {"word": "Agar", "start": 0.05, "end": 0.25},
            {"word": "oxygen", "start": 0.28, "end": 0.72},
            {"word": "gayab", "start": 0.75, "end": 1.05},
            {"word": "ho", "start": 1.07, "end": 1.20},
            {"word": "jaye,", "start": 1.22, "end": 1.48},
            {"word": "toh", "start": 1.52, "end": 1.66},
            {"word": "Delhi,", "start": 1.70, "end": 2.15},
            {"word": "Hyderabad,", "start": 2.22, "end": 2.85},
            {"word": "Chennai", "start": 2.92, "end": 3.40},
            {"word": "sab", "start": 3.42, "end": 3.55},
            {"word": "doob", "start": 3.56, "end": 3.68},
            {"word": "jayenge", "start": 3.69, "end": 3.80},
        ],
    }
    trigs = extract_visual_triggers(trig_phrase["text"], word_timings=trig_phrase["words"])
    trig_words_found = [t["word"].lower().strip(",.") for t in trigs]
    assert all(city in trig_words_found for city in ("delhi", "hyderabad", "chennai")), trigs
    # Rapid explicit triggers (e.g. 'Delhi, Hyderabad, Chennai' passed as --trigger) + millisecond onset locking (-33ms lead)
    trig_plan = build_continuity_plan(
        [{"start": 0.0, "end": 3.8}],
        worlds=["World 1: India Urban Skyline"],
        target_frame_sec=1.65,
        phrases=[trig_phrase],
        total_duration=3.8,
        explicit_triggers=["Delhi", "Hyderabad", "Chennai"],
    )
    assert trig_plan["trigger_locked_cuts"] >= 3, trig_plan
    kfs = trig_plan["keyframes"]
    delhi_kf = next(k for k in kfs if (k.get("trigger_word") or "").lower().startswith("delhi"))
    hyd_kf = next(k for k in kfs if (k.get("trigger_word") or "").lower().startswith("hyderabad"))
    che_kf = next(k for k in kfs if (k.get("trigger_word") or "").lower().startswith("chennai"))
    assert abs(delhi_kf["start"] - (1.70 - 0.033)) <= 0.04, delhi_kf
    assert abs(hyd_kf["start"] - (2.22 - 0.033)) <= 0.04, hyd_kf
    assert abs(che_kf["start"] - (2.92 - 0.033)) <= 0.04, che_kf
    assert all((k["end"] - k["start"]) >= 0.44 for k in kfs), kfs
    assert "delhi" in delhi_kf["primary_visual_subject"].lower(), delhi_kf
    assert "delhi" in delhi_kf["prompt_guidance"].lower(), delhi_kf
    assert "STRICT ANTI-DRIFT" in delhi_kf["prompt_guidance"], delhi_kf

    # Default automatic medium-pacing verification (>= 0.90s comprehension floor, zero < 0.85s flash cuts)
    med_phrase = {
        "start": 0.0,
        "end": 5.4,
        "text": "Agar duniya se Oxygen gayab ho jaye, toh samundar space mein udne lagenge.",
        "words": [
            {"word": "Agar", "start": 0.05, "end": 0.35},
            {"word": "duniya", "start": 0.38, "end": 0.80},
            {"word": "se", "start": 0.82, "end": 1.00},
            {"word": "Oxygen", "start": 1.05, "end": 1.55},
            {"word": "gayab", "start": 1.58, "end": 2.00},
            {"word": "ho", "start": 2.02, "end": 2.20},
            {"word": "jaye,", "start": 2.22, "end": 2.60},
            {"word": "toh", "start": 2.65, "end": 2.85},
            {"word": "samundar", "start": 2.90, "end": 3.55},
            {"word": "space", "start": 3.60, "end": 4.15},
            {"word": "mein", "start": 4.18, "end": 4.45},
            {"word": "udne", "start": 4.48, "end": 4.90},
            {"word": "lagenge.", "start": 4.92, "end": 5.40},
        ],
    }
    med_plan = build_continuity_plan(
        [{"start": 0.0, "end": 5.4}],
        worlds=["World 1: Earth Horizon", "World 2: Boiling Oceans"],
        phrases=[med_phrase],
        total_duration=5.4,
    )
    med_durs = [k["end"] - k["start"] for k in med_plan["keyframes"]]
    assert all(d >= 0.89 for d in med_durs), f"Sub-900ms flash cut leaked in medium mode: {med_durs}"
    assert all(d <= 3.5 for d in med_durs), f"Overly long >3.5s cut leaked in medium mode: {med_durs}"

    # Explicit word timestamps respected directly by caption chunker & validate_project reports medium stats
    wchunks = build_word_chunks([trig_phrase])
    assert any(tok == "Hyderabad," and abs(ws - 2.22) < 0.01 for _, _, grp in wchunks for tok, ws, _ in grp), wchunks
    trig_scaf = build_project_scaffold(
        "Delhi Hyderabad Chennai",
        "Trigger Sync Test",
        str(tri_wav),
        str(cfg_path.parent / "scenes"),
        [{"start": 0.0, "end": 3.8}],
        phrases=[trig_phrase],
        total_duration=3.8,
    )
    assert any(s.get("trigger_word") for s in trig_scaf["scenes"]), trig_scaf["scenes"]
    trig_val_path = cfg_path.parent / "trig_project.json"
    trig_val_path.write_text(json.dumps(trig_scaf), encoding="utf-8")
    trig_val = validate_project(trig_val_path)
    assert trig_val["stats"]["trigger_locked_cuts"] >= 1, trig_val
    assert trig_val["stats"]["flash_scenes_under_0_85s"] == 0, trig_val
    assert trig_val["stats"]["slow_scenes_over_3_5s"] == 0, trig_val

    # Anti-template preset rotation & YPP compliance audit check
    hist_dir = cfg_path.parent / "history_projects"
    ep1_dir = hist_dir / "ep1_project"
    ep1_dir.mkdir(parents=True, exist_ok=True)
    ep1_cfg = json.loads(cfg_path.read_text())
    ep1_cfg["layout_theme"] = "cinema_dark"
    ep1_cfg["bgm_mood"] = "suspense_piano"
    ep1_cfg["caption_style"] = "yellow_white"
    ep1_cfg["narrative_mode"] = "domino_cascade"
    ep1_cfg["phrases"][0]["text"] = "First spoken clause happens now and second visual beat follows right after."
    (ep1_dir / "project.json").write_text(json.dumps(ep1_cfg), encoding="utf-8")

    varied = choose_varied_presets("What if Earth lost gravity for 5 seconds?", projects_dir=hist_dir)
    assert varied["layout_theme"] != "cinema_dark" and varied["bgm_mood"] != "suspense_piano"

    reused_audit = audit_channel_compliance(
        ep1_dir / "project.json",
        projects_dir=hist_dir,
        reference_transcripts=[
            "First spoken clause happens now and second visual beat follows right after in this exact sequence.",
        ],
    )
    assert reused_audit["monetization_readiness_score"] < 100
    assert any("Reused Content Risk" in e for e in reused_audit["errors"]), reused_audit

    # Multi-layout paper_comic + cosmic_ambient + full_bleed_panel (4:5) render tests (no boxed captions, no header kicker pill)
    from shortvideo.channel_compliance_audit import CAPTION_STYLES
    assert "boxed_comic" not in CAPTION_STYLES and all(v.get("box_bg") is None for v in CAPTION_STYLES.values())
    paper_cfg = json.loads(cfg_path.read_text())
    paper_cfg["layout_theme"] = "paper_comic"
    paper_cfg["caption_style"] = "amber_white"
    paper_cfg["bgm_mood"] = "cosmic_ambient"
    paper_cfg_path = cfg_path.parent / "paper_project.json"
    paper_cfg_path.write_text(json.dumps(paper_cfg, indent=2), encoding="utf-8")
    paper_res = build_video(paper_cfg_path, cfg_path.parent / "paper_out.mp4")
    assert paper_res["layout_theme"] == "paper_comic" and paper_res["bgm_mood"] == "cosmic_ambient"
    assert (cfg_path.parent / "paper_out.mp4").stat().st_size > 10000

    # Verify build_static_header omits kicker pill even if caller passes header_kicker
    from shortvideo.video_renderer import build_static_header, _smart_title_case
    assert _smart_title_case("500 SAAL JIYENGE") == "500 Saal Jiyenge"
    assert _smart_title_case("IF INDIA'S UPI") == "If India's UPI"
    assert _smart_title_case("Toh Kya Hoga?! ⚡") == "Toh Kya Hoga?! ⚡"
    hdr_a = build_static_header([[{"text": "500 SAAL JIYENGE", "color": "WHITE"}], [{"text": "TOH KYA HOGA?! ⚡", "color": "YELLOW"}]], None, header_kicker=None)
    hdr_b = build_static_header([[{"text": "500 Saal Jiyenge", "color": "WHITE"}], [{"text": "Toh Kya Hoga?! ⚡", "color": "YELLOW"}]], None, header_kicker="WHAT IF KICKER")
    assert hdr_a.size == hdr_b.size and hdr_a.tobytes() == hdr_b.tobytes()

    from shortvideo.google_flow_bridge import prepare_flow_job
    flow_def = prepare_flow_job({"keyframes": []})
    assert flow_def["scene_job"]["image_model"] == "Nano Banana 2.1", flow_def["scene_job"]

    from shortvideo.topic_discovery import discover_topics
    top_chk = discover_topics(topic="What if humans lived 500 years?", include_live_trends=False)
    sel_t = top_chk["selected_topic"]
    assert any(c.islower() for c in sel_t["line1"]) and any(c.islower() for c in sel_t["line2"]), sel_t
    assert hdr_a.tobytes() == hdr_b.tobytes(), "Top kicker pill must be completely omitted"

    # Verify load_caption_phrases reads raw list JSON files cleanly
    from shortvideo.audio_analysis import load_caption_phrases
    list_caps = cfg_path.parent / "phrases_list.json"
    list_caps.write_text(json.dumps([{"start": 0.0, "end": 1.2, "text": "Test phrase"}]), encoding="utf-8")
    assert load_caption_phrases(list_caps)[0]["text"] == "Test phrase"

    bleed_panel_cfg = json.loads(cfg_path.read_text())
    bleed_panel_cfg["layout_theme"] = "full_bleed_panel"
    bleed_panel_cfg["caption_style"] = "mint_white"
    bleed_panel_cfg["bgm_mood"] = "urgent_pulse"
    bp_path = cfg_path.parent / "bleed_panel_project.json"
    bp_path.write_text(json.dumps(bleed_panel_cfg, indent=2), encoding="utf-8")
    bp_res = build_video(bp_path, cfg_path.parent / "bleed_panel_out.mp4")
    assert bp_res["layout_theme"] == "full_bleed_panel" and (cfg_path.parent / "bleed_panel_out.mp4").stat().st_size > 10000

    ts_dir = cfg_path.parent / "ts_scenes"
    ts_dir.mkdir(parents=True, exist_ok=True)
    for ts_name in ("00-00.000.png", "00-00.550.png", "00-01.100.png"):
        Image.new("RGB", (512, 512), (90, 140, 190)).save(ts_dir / ts_name)
    ts_scenes = discover_timestamped_scenes(ts_dir, 1.5)
    assert len(ts_scenes) == 3 and ts_scenes[1]["start"] == 0.55 and ts_scenes[2]["end"] == 1.5

    # build_project_scaffold preserves MM-SS.mmm timestamped scenes even when script/phrases are supplied
    ts_scaf = build_project_scaffold(
        "Hook One",
        "Hook Two",
        str(cfg_path.parent / "voice.wav"),
        str(ts_dir),
        [{"start": 0.0, "end": 1.5}],
        phrases=[{"start": 0.0, "end": 1.5, "text": "Spoken line"}],
        clean_ai_corner_badge=True,
    )
    assert [s["file"] for s in ts_scaf["scenes"]] == ["00-00.000.png", "00-00.550.png", "00-01.100.png"]
    assert ts_scaf["clean_ai_corner_badge"] is True

    # Corner watermark remover test: translucent bottom-right astroid sparkle unblend + clean gradient false-positive rejection
    badge_im = Image.new("RGB", (256, 256), (35, 50, 70))
    wm_sz = 32
    wm_alpha = generate_sparkle_alpha(wm_sz)
    wm_px = badge_im.load()
    for dy in range(wm_sz):
        for dx in range(wm_sz):
            al = wm_alpha[dy * wm_sz + dx] * 0.35
            if al > 0.0:
                r0, g0, b0 = wm_px[210 + dx, 210 + dy]
                wm_px[210 + dx, 210 + dy] = (
                    int(round((1.0 - al) * r0 + al * 255)),
                    int(round((1.0 - al) * g0 + al * 255)),
                    int(round((1.0 - al) * b0 + al * 255)),
                )
    cleaned_im, did_clean = clean_ai_corner_badge(badge_im)
    assert did_clean and cleaned_im.getpixel((226, 226))[0] < 55
    _, wm_info = remove_corner_watermark(badge_im)
    assert wm_info is not None and wm_info["ncc"] >= 0.85

    clean_grad = Image.new("RGB", (256, 256), (40, 80, 120))
    gpx = clean_grad.load()
    for yy in range(256):
        for xx in range(256):
            gpx[xx, yy] = (40 + xx // 3, 80 + yy // 4, 120)
    _, grad_hit = remove_corner_watermark(clean_grad)
    assert grad_hit is None, f"False positive on clean gradient: {grad_hit}"

    wm_dir = cfg_path.parent / "wm_batch"
    wm_dir.mkdir(parents=True, exist_ok=True)
    badge_im.save(wm_dir / "badged.png")
    clean_grad.save(wm_dir / "clean.png")
    dry_res = batch_clean_watermarks(wm_dir, dry_run=True)
    assert dry_res["scanned"] == 2 and dry_res["cleaned_count"] == 1 and dry_res["dry_run"] is True
    real_res = batch_clean_watermarks(wm_dir, dry_run=False)
    assert real_res["cleaned_count"] == 1 and Image.open(wm_dir / "badged.png").getpixel((226, 226))[0] < 55

    # Split light/dark corner + inset Flow-style badge (exp_p=0.72 @ ~83% position) cleanup check
    split_im = Image.new("RGB", (512, 512), (40, 60, 80))
    spx = split_im.load()
    for yy in range(512):
        for xx in range(512):
            if xx < 430:
                spx[xx, yy] = (150, 210, 220)
    from shortvideo.watermark_remover import _subpixel_alpha_np
    s_alpha = _subpixel_alpha_np(36, 0.0, 0.0, exp_p=0.72, slope=16.0)
    for dy in range(36):
        for dx in range(36):
            al = float(s_alpha[dy, dx]) * 0.28
            if al > 0.0:
                r0, g0, b0 = spx[412 + dx, 412 + dy]
                spx[412 + dx, 412 + dy] = (
                    int(round((1.0 - al) * r0 + al * 255)),
                    int(round((1.0 - al) * g0 + al * 255)),
                    int(round((1.0 - al) * b0 + al * 255)),
                )
    split_clean, split_info = remove_corner_watermark(split_im)
    assert split_info is not None and split_clean.getpixel((435, 430))[0] < 65, split_info

    # Distractor resistance: bright yellow highlight elsewhere in bottom-right must NOT block cleaning the true neutral star
    dist_im = split_im.copy()
    dpx = dist_im.load()
    for dy in range(44):
        for dx in range(44):
            dpx[336 + dx, 336 + dy] = (255, 225, 40)
    dist_clean, dist_info = remove_corner_watermark(dist_im)
    assert dist_info is not None and abs(dist_info["x"] - 412) <= 6 and dist_clean.getpixel((435, 430))[0] < 65, dist_info

    # In-place check_visual_continuity FFmpeg harmonize test
    from shortvideo.scene_continuity import check_visual_continuity
    vc_in = check_visual_continuity(config_path=cfg_path, harmonize=True, in_place=True)
    assert vc_in["scene_count"] >= 2

    # Download gap + expected_count rejection test
    gap_dir = cfg_path.parent / "gap_flow"
    gap_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (512, 512), (20, 40, 80)).save(gap_dir / "01_scene.png")
    Image.new("RGB", (512, 512), (30, 50, 90)).save(gap_dir / "03_scene.png")
    try:
        sync_flow_media(cfg_path.parent / "gap_dst", flow_dir=gap_dir, expected_count=3)
        raise AssertionError("sync_flow_media must fail when expected_count differs")
    except ValueError:
        pass
    gap_res = sync_flow_media(cfg_path.parent / "gap_dst", flow_dir=gap_dir)
    assert any("numbering gap" in w for w in gap_res["warnings"]), gap_res

    # Duplicate suffix (1) + duplicate index + manifest mismatch conflict checks
    conf_dir = cfg_path.parent / "conflict_flow"
    conf_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (512, 512), (20, 40, 80)).save(conf_dir / "001_rocket_launch.png")
    Image.new("RGB", (512, 512), (30, 50, 90)).save(conf_dir / "001_rocket_launch (1).png")
    try:
        sync_flow_media(
            cfg_path.parent / "conf_dst",
            flow_dir=conf_dir,
            expected_names=["001_rocket_launch.png", "002_lunar_landing.png"],
            strict_conflicts=True,
        )
        raise AssertionError("sync_flow_media must abort on strict_conflicts=True")
    except ValueError:
        pass
    conf_res = sync_flow_media(
        cfg_path.parent / "conf_dst",
        flow_dir=conf_dir,
        expected_names=["001_rocket_launch.png", "002_lunar_landing.png"],
        strict_conflicts=False,
    )
    ctypes = {c["type"] for c in conf_res["conflicts"]}
    assert {"DUPLICATE_SUFFIX", "DUPLICATE_INDEX", "MANIFEST_INDEX_MISMATCH"} <= ctypes, conf_res

    # FFmpeg progress parser check + fast concat render + movflags faststart
    assert _parse_ffmpeg_progress_line("out_time_us=1250000", 5.0) == 1.25
    assert _parse_ffmpeg_progress_line("out_time=00:00:02.50", 5.0) == 2.5

    # Test auto_sfx + voice_fx + duck_bgm + concat fast-I/O full render path
    fx_cfg = json.loads(cfg_path.read_text())
    fx_cfg["voice_fx"] = "clarity"
    fx_cfg["auto_sfx"] = True
    fx_cfg["duck_bgm"] = True
    fx_cfg["clean_ai_corner_badge"] = True
    fx_cfg["phrases"][0]["text"] = "Really now?"
    fx_cfg["phrases"][1]["text"] = "Shocking twist!"
    fx_cfg_path = cfg_path.parent / "fx_project.json"
    fx_cfg_path.write_text(json.dumps(fx_cfg, indent=2), encoding="utf-8")
    fx_res = build_video(fx_cfg_path, cfg_path.parent / "fx_out.mp4")
    assert fx_res["voice_fx"] == "clarity" and fx_res["duck_bgm"] is True and fx_res["sfx_count"] >= 1
    assert fx_res["render_mode"] == "concat_ppm" and fx_res["unique_segments"] >= 2 and fx_res["faststart"] is True
    assert fx_res["quality"] == "2k" and fx_res["resolution"] == "1440x2560" and fx_res["fps"] == 60, fx_res
    assert fx_res["frame_mode"] == "panel_3x4" and fx_res["panel_size"] == "1440x1920", fx_res
    assert fx_res["caption_y"] == 2077 and fx_res["motion_mode"] == "subtle_drift", fx_res
    assert Image.open(fx_res["cover_path"]).size == (1440, 2560)
    assert (cfg_path.parent / "fx_out.mp4").stat().st_size > 10000

    from shortvideo.sound_effects import build_bgm_silence_vacuum_filter
    vac = build_bgm_silence_vacuum_filter([{"cue_at": 6.5, "vacuum_drop": True}], 0.65)
    assert "between(t,6.320,6.480)" in vac, vac

    from shortvideo.hook_retention_scoring import score_script
    tight_34s = " ".join(["Agar kal subah duniya ki saari bijli band ho jaye toh kya hoga?"] * 9)
    sc_34 = score_script(tight_34s)
    assert sc_34["dimensions"]["PACING_DURATION"] == 100, sc_34

    from shortvideo.google_flow_bridge import is_quota_limit_error, next_fallback_image_model
    assert next_fallback_image_model("Nano Banana 3") == "Nano Banana 2.1"
    assert next_fallback_image_model("Nano Banana 2.1") == "Nano Banana 2 Lite"
    assert next_fallback_image_model("Nano Banana 2 Lite") is None
    assert is_quota_limit_error("RESOURCE_EXHAUSTED: daily quota limit reached (429)")
    assert not is_quota_limit_error("Safety policy violation detected")

    from shortvideo.video_renderer import get_default_output_dir, resolve_render_output_path
    auto_out = resolve_render_output_path(fx_cfg_path, None)
    assert auto_out.parent == get_default_output_dir() and auto_out.parent.name == "ShortVideos", auto_out
    probe_out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_name,width,height,pix_fmt,r_frame_rate,channels,sample_rate",
            "-of", "default=nw=1", str(cfg_path.parent / "fx_out.mp4"),
        ],
        text=True,
    )
    assert "width=1440" in probe_out and "height=2560" in probe_out and "pix_fmt=yuv420p" in probe_out and "r_frame_rate=60/1" in probe_out and "codec_name=aac" in probe_out, probe_out

    # Verify Devanagari caption + width clamp safe-zone render (#1, #2)
    from shortvideo.video_renderer import _render_caption_group
    test_cap_im = Image.new("RGB", (1080, 1920), (0, 0, 0))
    _render_caption_group(
        test_cap_im,
        [("ऑक्सीजन", 0.0, 0.4), ("गायब", 0.4, 0.8), ("SuperLongHypotheticalWordTest", 0.8, 1.2)],
        1,
        ImageFont.load_default(),
        caption_style="yellow_white",
        caption_y=1450,
    )
    assert test_cap_im.getbbox() is not None

    tight_chunks = [
        (0.00, 0.50, [("First", 0.00, 0.25), ("line", 0.25, 0.50)]),
        (0.51, 1.00, [("Second", 0.51, 0.75), ("line", 0.75, 1.00)]),
    ]
    _, ci, _ = _find_caption_state(0.515, tight_chunks, 0)
    assert ci == 1, f"Expected immediate transition to chunk 1 at 0.515s, got {ci}"

    dup_cfg = json.loads(cfg_path.read_text())
    dup_cfg["scenes"].append({"file": dup_cfg["scenes"][0]["file"], "start": 1.45, "end": 1.85})
    dup_cfg_path = cfg_path.parent / "dup_project.json"
    dup_cfg_path.write_text(json.dumps(dup_cfg, indent=2), encoding="utf-8")
    dup_val = validate_project(dup_cfg_path)
    assert not dup_val["valid"] and dup_val["stats"]["duplicate_scene_count"] == 1
    assert any("Duplicate scene image" in e for e in dup_val["errors"]), dup_val

    clone_path = cfg_path.parent / "scenes" / "scene_clone.png"
    clone_path.write_bytes((cfg_path.parent / "scenes" / dup_cfg["scenes"][0]["file"]).read_bytes())
    clone_cfg = json.loads(cfg_path.read_text())
    clone_cfg["scenes"].append({"file": "scene_clone.png", "start": 1.45, "end": 1.85})
    clone_cfg_path = cfg_path.parent / "clone_project.json"
    clone_cfg_path.write_text(json.dumps(clone_cfg, indent=2), encoding="utf-8")
    clone_val = validate_project(clone_cfg_path)
    assert not clone_val["valid"] and any("Identical image content" in e for e in clone_val["errors"]), clone_val

    bleed_cfg = json.loads(cfg_path.read_text())
    bleed_cfg["phrases"][1]["start"] = round((bleed_cfg["scenes"][0]["start"] + bleed_cfg["scenes"][0]["end"]) / 2.0, 3)
    bleed_cfg_path = cfg_path.parent / "bleed_project.json"
    bleed_cfg_path.write_text(json.dumps(bleed_cfg, indent=2), encoding="utf-8")
    bleed_val = validate_project(bleed_cfg_path)
    assert bleed_val["stats"]["cross_phrase_bleed_cuts"] >= 1
    assert any("bleed across a spoken phrase boundary" in w for w in bleed_val["warnings"]), bleed_val

    try:
        build_video(dup_cfg_path, cfg_path.parent / "dup_out.mp4")
        raise AssertionError("build_video must reject duplicate scene references")
    except ValueError:
        pass

    print(f"[PASS] MCP stdio server & zero-repeat validator verified ({len(tool_names)} tools, rendered {out_mp4.stat().st_size} bytes)")


def main():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        scenes_dir, wav_path = make_test_assets(tmp)
        cfg_path = tmp / "project.json"
        out_mp4 = tmp / "out.mp4"

        subprocess.run(
            [
                sys.executable,
                "-m",
                "shortvideo",
                "create-project",
                "--audio",
                str(wav_path),
                "--scenes-dir",
                str(scenes_dir),
                "--line1",
                "Test Hook",
                "--line2",
                "Clean Sequential",
                "--frame-sec",
                "0.5",
                "--out",
                str(cfg_path),
            ],
            cwd=str(ROOT),
            check=True,
        )
        cfg = json.loads(cfg_path.read_text())
        assert cfg["watermark"] == "@SochWhatIf"
        assert all("motion" not in s and "overlay" not in s for s in cfg["scenes"])
        assert len(cfg["scenes"]) >= 2
        print(f"[PASS] CLI create-project verified ({len(cfg['scenes'])} clean 0.4-0.8s frames)")

        plan_path = tmp / "plan.json"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "shortvideo",
                "plan-storyboard",
                "--audio",
                str(wav_path),
                "--world",
                "World 1: Trigger Baseline",
                "--world",
                "World 2: Macro Fallout World",
                "--frame-sec",
                "0.5",
                "--out",
                str(plan_path),
            ],
            cwd=str(ROOT),
            check=True,
            capture_output=True,
            text=True,
        )
        plan = json.loads(plan_path.read_text())
        assert plan["world_count"] == 2 and plan["frame_count"] >= 2
        assert "director_summary" in plan and "hero_prop_discipline_rules" in plan
        k_shots = [k["shot_type"] for k in plan["keyframes"]]
        assert all(k_shots[i] != k_shots[i - 1] for i in range(1, len(k_shots)))
        assert all("director_intent" in k and "include_hero_prop" in k for k in plan["keyframes"])
        print(f"[PASS] CLI director & 360-angle planner verified ({plan['frame_count']} frames, prop_ratio={plan['director_summary']['hero_prop_ratio']})")

        flow_dir = tmp / "flow_dl"
        flow_dir.mkdir(parents=True, exist_ok=True)
        for n in (1, 2):
            Image.new("RGB", (512, 512), (40 * n, 120, 200)).save(flow_dir / f"{n:02d}_scene_{n:02d}.png")
        synced_dir = tmp / "synced_scenes"

        retention_csv = tmp / "retention.csv"
        retention_csv.write_text(
            "Position,Retention\n0,100\n10,88\n20,84\n30,79\n40,68\n50,65\n60,62\n70,58\n80,55\n100,52\n",
            encoding="utf-8",
        )
        outliers_json = tmp / "collected.json"
        outliers_json.write_text(
            json.dumps([
                {"channel": "HistoryLab", "title": "Normal video A", "views": 10000},
                {"channel": "HistoryLab", "title": "Normal video B", "views": 11000},
                {"channel": "HistoryLab", "title": "Normal video C", "views": 12000},
                {"channel": "HistoryLab", "title": "Why 97% Lose Their Freedom in 1849?", "views": 58000},
            ]),
            encoding="utf-8",
        )
        comments_json = tmp / "comments.json"
        comments_json.write_text(
            json.dumps([
                {"text": "Part 2 banao please! What if gravity returned suddenly after 10 seconds?", "likes": 120, "replies": 9},
                {"text": "Kya ho agar suraj 1 minute ke liye gayab ho jaye?", "likes": 85, "replies": 4},
                {"text": "Bro this is actually wrong, air pressure wouldn't vanish instantaneously!", "likes": 42, "replies": 7},
                {"text": "Nice video", "likes": 2, "replies": 0},
            ]),
            encoding="utf-8",
        )
        import os as _os_env
        _prev_legacy_env = _os_env.environ.get("SHORTVIDEO_ALLOW_LEGACY_NON_FLOW")
        _os_env.environ["SHORTVIDEO_ALLOW_LEGACY_NON_FLOW"] = "1"
        try:
            test_mcp_stdio(cfg_path, wav_path, plan_path, flow_dir, synced_dir, retention_csv, outliers_json, comments_json, out_mp4)
        finally:
            if _prev_legacy_env is None:
                _os_env.environ.pop("SHORTVIDEO_ALLOW_LEGACY_NON_FLOW", None)
            else:
                _os_env.environ["SHORTVIDEO_ALLOW_LEGACY_NON_FLOW"] = _prev_legacy_env

        # Verify strict 2D guard rejects noisy photorealistic textures and banned style prompts, and Android canonical URI helper
        import numpy as np
        from shortvideo.image_quality_check import inspect_scene_image
        from shortvideo.google_flow_bridge import _enforce_2d_prompt
        from shortvideo.video_renderer import _to_android_canonical_path

        rng = np.random.default_rng(7)
        photo_like = np.clip(
            128.0 + rng.normal(0.0, 26.0, size=(256, 256, 3)),
            0,
            255,
        ).astype(np.uint8)
        bad_img = tmp / "fake_photo.png"
        Image.fromarray(photo_like).save(bad_img)
        rep_bad = inspect_scene_image(bad_img, min_dim=128, require_2d=True)
        assert not rep_bad["style_2d_ok"] and any("NON_2D_STYLE" in e for e in rep_bad["issues"]), rep_bad

        try:
            _enforce_2d_prompt("DSLR photorealistic portrait of a runner", strict_2d=True)
            raise AssertionError("Expected ValueError on banned photorealistic keyword")
        except ValueError:
            pass

        assert _to_android_canonical_path(Path("/sdcard/Download/ShortVideos/test.mp4")) == "/storage/emulated/0/Download/ShortVideos/test.mp4"

        # Verify 1-call prep_video -> .wm_cleaned cache -> finish_video fast autopilot preserves full output quality
        from shortvideo.video_pipeline import finish_video, prep_video

        auto_ep = tmp / "auto_fast_ep"
        auto_flow = tmp / "auto_flow_dl"
        auto_flow.mkdir(parents=True, exist_ok=True)
        auto_script = (
            "Agar aaj duniya ka har smartphone ek week band ho jaye, toh aap sabse pehle ghabra jaoge! "
            "Pehle 10 minute mein hi har road par digital maps aur payments ruk jayenge. "
            "Lekin asli jhatka tab lagega jab subah aapki chai ki dukaan par bhi sirf cash chalega. "
            "Isliye log purane kagazi note aur radio dhoondhne lagenge, aur chhoti galiyan phir se shaam ko baaton se bhar jayengi. "
            "Ek hafta bina screen rehne ke baad, kya aap phir wahi notification wali duniya chahoge?"
        )
        prep_res = prep_video(
            auto_ep,
            topic="Agar Duniya Ka Har Smartphone 7 Din Band Ho Jaye",
            script_text=auto_script,
            line1_text="If Every Smartphone",
            line2_text="Stopped For 7 Days?",
            audio_path=wav_path,
            target_frame_sec=0.5,
            include_web_research=False,
            allow_unapproved=True,
            force_duplicate=True,
        )
        assert prep_res["status"] == "READY_FOR_FLOW" and Path(prep_res["flow_jobs_path"]).exists(), prep_res
        n_auto = prep_res["frame_count"]
        auto_prov_entries = []
        for k_i in range(1, n_auto + 1):
            im = Image.new("RGB", (512, 512), (40 + k_i * 15, 110, 170))
            d = ImageDraw.Draw(im)
            d.ellipse((110, 110, 402, 402), fill=(245, 205, 70), outline=(0, 0, 0), width=7)
            fp_auto = auto_flow / f"{k_i:03d}_scene_{k_i:03d}.png"
            im.save(fp_auto)
            auto_prov_entries.append({"filename": fp_auto.name, "path": str(fp_auto), "media_id": f"auto_mid_{k_i}", "job_id": "auto_job_1"})
        from shortvideo.enforcement_gates import load_video_state, record_flow_provenance
        record_flow_provenance(auto_flow, auto_prov_entries, job_id="auto_job_1", mode="standard")
        fin_res = finish_video(
            auto_ep,
            flow_dir=auto_flow,
            expected_count=n_auto,
            quality="720p",
            fps=30,
            output_path=tmp / "auto_out.mp4",
        )
        assert fin_res["status"] == "RENDERED_READY", fin_res
        ep_st = load_video_state(auto_ep).get("stages") or {}
        for req_st in ("VOICE_SYNCED", "PLAN_READY", "FLOW_IMAGES_PROVENANCE_OK", "QA_2D_OK", "RENDER_2K_OK"):
            assert (ep_st.get(req_st) or {}).get("passed") is True, f"Missing stage {req_st} in {ep_st}"
        assert (auto_ep / "scenes" / ".wm_cleaned.json").exists()
        assert Path(fin_res["render"]["output_path"]).exists()
        assert fin_res["render"]["render_verification"]["verified"], fin_res["render"]["render_verification"]
        assert "stage_progress" in fin_res["state"]
        print(f"[PASS] Strict RULES.md 2D guard & fast prep/finish autopilot verified ({n_auto} scenes, {fin_res['render']['render_sec']}s)")

        # Verify SSRF protection, syndication dedupe, BM25, 5-tier verdicts, trend parsing, pHash/wHash, clause split & FFmpeg preflight
        from shortvideo.audio_analysis import build_speech_gap_duck_filter, split_script_into_phrases
        from shortvideo.web_research import _bm25_score_docs, _wire_story_signature, validate_public_url, verify_claims_against_sources
        from shortvideo.video_renderer import ffmpeg_preflight_info, resolve_render_output_path
        from shortvideo.topic_discovery import _parse_traffic_min
        from shortvideo.scene_continuity import compute_phash, compute_whash

        for bad_url in (
            "file:///etc/passwd",
            "http://127.0.0.1:8080/admin",
            "http://0177.0.0.1/",
            "http://192.168.1.10/secret",
            "https://10.0.0.1.nip.io/x",
            "https://user:pass@example.com/",
        ):
            try:
                validate_public_url(bad_url)
                raise AssertionError(f"Expected SSRF rejection for {bad_url}")
            except ValueError:
                pass
        assert validate_public_url("https://en.wikipedia.org/wiki/Moon").startswith("https://")

        sig1 = _wire_story_signature("RBI keeps repo rate steady at 6.5% - Reuters")
        sig2 = _wire_story_signature("RBI keeps repo rate steady at 6.5% | PTI")
        assert sig1 and sig1 == sig2, (sig1, sig2)

        ranked_bm25 = _bm25_score_docs(
            {"upi", "india"},
            [
                {"title": "Cooking pasta", "text": "boil water for pasta", "authority_tier": "TIER_3_GENERAL"},
                {"title": "NPCI UPI India", "text": "UPI digital payments in India grew rapidly", "authority_tier": "TIER_1_PRIMARY"},
            ],
        )
        assert "UPI" in ranked_bm25[0][1]["title"], ranked_bm25

        verdict_res = verify_claims_against_sources(
            [{"sentence_index": 1, "claim": "2024 mein UPI launch hua aur 99% log sirf cash use karte hai.", "years": ["2024"], "entities": ["UPI"]}],
            {"sources": [], "_evidence_texts": [{"domain": "npci.org.in", "origin_cluster_id": "dom:npci", "authority_tier": "TIER_1_PRIMARY", "title": "UPI history", "text": "NPCI launched UPI in 2016 in India."}]},
            topic="UPI",
        )
        assert verdict_res["claim_verdicts"][0]["verdict"] == "false", verdict_res

        assert _parse_traffic_min("50K+") == 50000 and _parse_traffic_min("5M+") == 5000000
        from PIL import ImageFilter as _IFilt
        qa_sharp = inspect_scene_image(auto_ep / "scenes" / "scene_001.png", min_dim=128, require_2d=False)
        assert "quality_metrics" in qa_sharp and qa_sharp["quality_metrics"]["blurriness"] > 5.0, qa_sharp
        blur_png = tmp / "blurry_test.png"
        Image.open(auto_ep / "scenes" / "scene_001.png").filter(_IFilt.GaussianBlur(radius=14)).save(blur_png)
        qa_blur = inspect_scene_image(blur_png, min_dim=128, require_2d=False)
        assert qa_blur["quality_metrics"]["blurriness"] < qa_sharp["quality_metrics"]["blurriness"], (qa_blur, qa_sharp)

        im_a = Image.new("RGB", (128, 128), (50, 90, 140))
        assert compute_phash(im_a) == compute_phash(im_a) and compute_whash(im_a) == compute_whash(im_a)

        clauses = split_script_into_phrases(
            "Aaj duniya mein sab kuch tez chal raha hai kyunki internet har ghar pahunch chuka hai aur log roz online payments karte hain.",
            max_clause_words=10,
        )
        assert len(clauses) >= 2 and all(len(c.split()) <= 14 for c in clauses), clauses
        assert "between(t," in build_speech_gap_duck_filter([{"start": 0.5, "end": 2.0}])
        preflight = ffmpeg_preflight_info()
        assert preflight["ffmpeg_path"] and preflight["ffprobe_path"] and preflight["filters"]["sidechaincompress"], preflight

        ex_mp4 = Path(fin_res["render"]["output_path"])
        auto_inc = resolve_render_output_path(auto_ep / "project.json", output_path=ex_mp4, overwrite_policy="auto_increment")
        assert auto_inc != ex_mp4 and "_v2" in auto_inc.name, auto_inc
        try:
            resolve_render_output_path(auto_ep / "project.json", output_path=ex_mp4, overwrite_policy="fail_if_exists")
            raise AssertionError("Expected FileExistsError for fail_if_exists")
        except FileExistsError:
            pass

        # Verify viral Shorts voiceover optimizations: hi-IN Hindi number normalization, phonetic cleanup, no period-slapping, speed & compressor
        from shortvideo.sound_effects import build_voice_fx_filter
        from shortvideo.voiceover_tts import VOICE_STYLE_PRESETS, _build_cartesia_payload, format_storytelling_script, normalize_hinglish_for_tts
        norm_tts = normalize_hinglish_for_tts("Aaj ₹115 petrol aur UPI 2x KHATAM ho gaya ⚡")
        assert "ek sau pandrah rupaye" in norm_tts and "U-P-I" in norm_tts and "do guna" in norm_tts and "khatam" in norm_tts and "⚡" not in norm_tts, norm_tts
        hi_fmt = format_storytelling_script(
            "Agar duniya mein ₹115 petrol ho jaye, toh UPI aur saare shops 24 ghante mein ruk jayenge kyunki log cash dhoondhenge.",
            style="storyteller",
            model_id="sonic-3.6",
            language="hi",
        )
        assert not hi_fmt["uses_ssml"] and "<emotion" not in hi_fmt["continuous_transcript"] and "<break" not in hi_fmt["continuous_transcript"], hi_fmt
        assert len(hi_fmt["phrases"]) >= 2 and "jaye, toh" in hi_fmt["continuous_transcript"], hi_fmt
        cart_payload = _build_cartesia_payload(
            hi_fmt["continuous_transcript"],
            "vid-test",
            "hi",
            VOICE_STYLE_PRESETS["storyteller"],
            "sonic-3.6",
            44100,
            "raw",
            True,
        )
        assert cart_payload.get("normalization") == "hi-IN", cart_payload
        assert 0.94 <= cart_payload["generation_config"]["speed"] <= 1.05, cart_payload
        assert "acompressor=" in build_voice_fx_filter("clarity") and "acompressor=" in build_voice_fx_filter("warm_story")

        # Verify Multi-Platform SEO (YT Shorts GEO + IG 125-char + FB punch + 5 Title Variants + Humanizer + 3-Component Hook + Social Metrics + YT OSS)
        from shortvideo.hook_retention_scoring import calculate_social_metrics, check_three_component_hook
        from shortvideo.analytics_memory import load_outlier_swipe_bank, save_outlier_swipe_bank
        from shortvideo.social_seo import (
            build_multiplatform_seo_pack,
            expand_seo_seed_keywords,
            generate_title_variants,
            lint_facebook_post,
            lint_human_copy,
            lint_instagram_caption,
        )
        from shortvideo.youtube_ytdlp import extract_youtube_video_id, vtt_to_clean_text, ytdlp_base_args

        seeds = expand_seo_seed_keywords("Agar Duniya Mein 7 Din Bijli Band Ho Jaye?", "7 Din Bina Bijli?")
        assert len(seeds) >= 5 and any("bijli" in s for s in seeds) and any("7 din" in s for s in seeds), seeds

        from shortvideo.google_flow_bridge import _translate_for_builtin_google_flow
        tr_name, tr_args = _translate_for_builtin_google_flow(
            "flow_generate_media_smart",
            {"prompts": ["Scene A"], "prompt_ref_map": [["hero"]], "image_model": "Nano Banana 2.1", "aspect_ratio": "3:4"},
        )
        assert tr_name == "flow_batch_generate" and tr_args["model"] == "Nano Banana 2.1" and tr_args["items"][0]["references"] == ["hero"], tr_args
        assert _translate_for_builtin_google_flow("flow_get_job_status", {"job_id": "j1", "wait_seconds": 30})[0] == "flow_get_job"
        assert _translate_for_builtin_google_flow("flow_get_agent_mode_status", {})[0] == "flow_status"

        hum = lint_human_copy("Let's delve into\u200b this! #viral #fyp #WhatIfHindi")
        assert not hum["passed"] and hum["invisible_chars"] == 1 and "delve into" in hum["slop_hits"] and "#viral" in hum["filler_hashtags"], hum
        assert "\u200b" not in hum["humanized_text"], hum

        ig_bad = lint_instagram_caption("Hello guys #viral #fyp #reels #a #b #c", target_keywords=["bina bijli"])
        assert len(ig_bad["issues"]) >= 3 and ig_bad["score"] < 70, ig_bad
        ig_good = lint_instagram_caption(
            "7 din bijli band ho toh pehle kya rukega? Dekho is video mein bina bijli duniya ka haal.\n\n#WhatIfHindi #SochWhatIf #ScienceHindi",
            target_keywords=["bina bijli"],
        )
        assert ig_good["score"] >= 90 and not ig_good["issues"], ig_good

        fb_good = lint_facebook_post("Agar 7 din bijli band ho jaye toh? Aapka pehla step? #WhatIfHindi #SochWhatIf")
        assert fb_good["score"] >= 95 and not fb_good["issues"], fb_good

        variants = generate_title_variants("Agar Duniya Mein 7 Din Bijli Band Ho Jaye?", "7 Din Bina Bijli?", header_text="Agar Duniya 7 Din Bina Bijli?")
        assert len(variants) == 5 and len({v["angle"] for v in variants}) == 5, variants

        petrol_variants = generate_title_variants(
            "Agar Bharat Mein Petrol Aur Diesel Kal Se Rs 10 Litre Milne Lage Toh Kya Hoga?",
            "Rs 10 Petrol Mile Toh?",
            header_text="Rs 10 Litre Petrol Aaj",
        )
        assert all("petrol" in v["title"].lower() for v in petrol_variants), petrol_variants

        seo_pack = build_multiplatform_seo_pack(
            json.loads((auto_ep / "project.json").read_text(encoding="utf-8")),
            ex_mp4,
        )
        assert "youtube_shorts" in seo_pack and "instagram_reels" in seo_pack and "facebook_reels" in seo_pack, seo_pack
        assert len(seo_pack["title_variants"]) == 5 and seo_pack["youtube_shorts"]["ai_citation_score"] >= 70, seo_pack

        hc_dup = check_three_component_hook("Agar 7 din bijli band ho jaye", header_text="Agar 7 din bijli band ho jaye")
        assert not hc_dup["complementary"] and hc_dup["header_vs_spoken_overlap"] >= 0.72, hc_dup

        sm = calculate_social_metrics(
            [
                {"platform": "instagram", "pillar": "technology", "title": "7 Din Bijli", "views": 10000, "likes": 700, "comments": 80, "shares": 120, "saves": 100},
                {"platform": "youtube", "pillar": "technology", "title": "7 Din Bijli", "views": 20000, "impressions": 40000, "clicks": 3200, "likes": 900, "comments": 60, "shares": 40},
            ],
            persist_memory=False,
        )
        assert sm["by_platform"]["instagram"]["engagement_rate_pct"] == 10.0 and sm["by_platform"]["youtube"]["ctr_pct"] == 8.0, sm

        sw_tmp = tmp / "swipe_bank.json"
        save_outlier_swipe_bank({"outliers": [{"channel": "Test", "title": "What if Gravity Stopped 5s?", "views": 500000, "channel_median": 50000, "multiple": 10.0, "formula": "The Countdown Scenario"}]}, swipe_path=sw_tmp)
        assert load_outlier_swipe_bank(sw_tmp)["count"] == 1

        assert extract_youtube_video_id("https://youtube.com/shorts/dQw4w9WgXcQ?feature=share") == "dQw4w9WgXcQ"
        assert "--no-warnings" in ytdlp_base_args()
        vtt_txt = vtt_to_clean_text("WEBVTT\n\n00:00:00.000 --> 00:00:01.500\n<c>Hello</c> world\n\n00:00:01.500 --> 00:00:03.000\nHello world\n")
        assert vtt_txt == "Hello world", vtt_txt

        from shortvideo.storyboard_planner import build_continuity_plan
        from shortvideo.word_timing_sync import align_groq_words_to_phrases, format_vtt_ts, phrases_to_word_vtt

        assert format_vtt_ts(49.18) == "00:00:49.180" and format_vtt_ts(0.06) == "00:00:00.060"
        sample_phrases = [
            {"index": 1, "start": 0.0, "end": 3.0, "text": "Agar aapko 1 lakh 30 hazaar mile!"},
            {"index": 2, "start": 3.0, "end": 4.5, "text": "Sona pure gold hai."},
        ]
        mock_groq = [
            {"word": "अगर", "start": 0.00, "end": 0.28},
            {"word": "आपको", "start": 0.28, "end": 0.56},
            {"word": "1,30,000", "start": 0.56, "end": 1.90},
            {"word": "मिले", "start": 1.90, "end": 2.30},
            {"word": "सोना", "start": 2.40, "end": 2.75},
            {"word": "पूरे", "start": 2.75, "end": 3.10},
            {"word": "गोल्ड", "start": 3.10, "end": 3.45},
            {"word": "है", "start": 3.45, "end": 3.80},
        ]
        synced = align_groq_words_to_phrases(mock_groq, sample_phrases)
        assert len(synced) == 2 and len(synced[0]["words"]) == 7 and len(synced[1]["words"]) == 4, synced
        assert synced[1]["words"][1]["word"] == "pure" and synced[1]["words"][1]["duration_ms"] >= 20, synced[1]["words"]
        vtt_out = phrases_to_word_vtt(synced, out_vtt_path=tmp / "word_timings.vtt")
        assert vtt_out["word_count"] == 11 and "00:00:00.000 --> 00:00:00.280\nAgar" in vtt_out["vtt_text"], vtt_out
        plan_ws = build_continuity_plan(
            [{"start": 0.0, "end": 3.8}],
            phrases=synced,
            total_duration=3.8,
            word_vtt_path=vtt_out["vtt_path"],
            word_timestamp_source="groq_whisper_large_v3_script_aligned",
        )
        assert plan_ws["word_timestamp_precision"] == "3-digit-ms" and plan_ws["keyframes"][0]["word_timings"], plan_ws["keyframes"][0]

        from mcp_server.server import CORE_TOOLS
        core_names = {t["name"] for t in CORE_TOOLS}
        assert {"shortvideo_generate_social_seo_pack", "shortvideo_calculate_post_engagement", "shortvideo_generate_word_timings_vtt"} <= core_names, core_names

        # Audit regression guards (Devanagari triggers, decimal sentence split, retention->memory keys, string title_lines SEO, ledger/IP safety)
        from shortvideo.visual_triggers import clean_token as _trig_clean
        from shortvideo.hook_retention_scoring import _split_sentences_decimal_safe as _split_dec
        from shortvideo.analytics_memory import record_retention_learning
        from shortvideo.web_research import validate_public_url as _val_url

        assert _trig_clean("दिल्ली!") == "दिल्ली" and _trig_clean("पानी?") == "पानी"
        assert len(_split_dec("Agar 2.5 crore log 6.6% kam ho jayein? Toh asar padega.")) == 2

        mem_ret_tmp = tmp / "mem_ret_test.json"
        rec_ret_mem = record_retention_learning(
            {"hook_leak_pct": 33.5, "hook_verdict": "leaking", "slide_per_point": 0.9, "cliffs": [{"from": 10}], "end_pct": 66.0},
            memory_path=mem_ret_tmp,
        )
        assert rec_ret_mem["recurring_dropoffs"]["hook_leak"] == 1 and rec_ret_mem["recurring_dropoffs"]["late_slide"] == 1, rec_ret_mem
        assert mem_ret_tmp.exists(), mem_ret_tmp
        from shortvideo.analytics_memory import REPO_ANALYTICS_PATH as _REPO_AN_PATH, REPO_SWIPE_PATH as _REPO_SW_PATH
        assert _REPO_AN_PATH.name == "analytics_learning.json" and _REPO_SW_PATH.name == "swipe_bank.json"
        from shortvideo.storyboard_planner import get_playbook as _gp_mem
        pb_mem = _gp_mem()
        assert pb_mem["repo_memory_summary"]["active_lessons"] and pb_mem["repo_memory_summary"]["channel_memory_notes"], pb_mem["repo_memory_summary"]

        str_seo = build_multiplatform_seo_pack(
            {"title_lines": ["Agar Duniya Mein", [{"text": "Bijli Band Ho Jaye?"}]], "phrases": [{"start": 0.0, "end": 2.0, "text": "Agar bijli band ho jaye?"}]},
            ex_mp4,
        )
        assert "Bijli Band" in str_seo["recommended_title"] or str_seo["youtube_shorts"]["title"], str_seo
        assert "Search Topics:" not in str_seo["youtube_shorts"]["description"], str_seo["youtube_shorts"]["description"]

        slug_seo = build_multiplatform_seo_pack(
            {"topic": "bharat_loan_emi_maaf", "title_lines": ["Agar Sabka Loan", "Aur EMI Maaf Ho?"], "phrases": [{"start": 0.0, "end": 2.0, "text": "Agar sabka loan maaf ho?"}]},
            ex_mp4,
        )
        assert "bharat_loan_emi_maaf" not in slug_seo["youtube_shorts"]["title"] and "bharat_loan_emi_maaf" not in slug_seo["facebook_reels"]["title"], slug_seo

        from shortvideo.ad_suitability_check import check_ad_suitability as _chk_ads_ypp
        ai_disc = _chk_ads_ypp(script_text="Agar Elon Musk kal HDFC bank khareed le?")
        assert ai_disc["ai_disclosure_check"]["altered_or_synthetic_label_recommended"] is True, ai_disc
        assert any(b.lower() == "hdfc" for b in ai_disc["ai_disclosure_check"]["trademark_brands_detected"]), ai_disc

        from shortvideo.hook_retention_scoring import score_script as _score_scr
        from shortvideo.storyboard_planner import DEFAULT_MASCOT_LOOK as _MASCOT
        assert "Aarav" not in _MASCOT and "Aap" in _MASCOT, _MASCOT
        overloaded = _score_scr(
            "Agar kal 10 lakh mile? Pehle 50 percent, phir 40 percent, 231 lakh crore, 82 percent, 7170 aur 458 sab badlega.",
        )
        assert overloaded["cognitive_load_audit"]["stats_overload"] is True, overloaded["cognitive_load_audit"]
        story_ok = _score_scr(
            "Agar aapke ghar ki bijli 7 din band ho toh? Pehle lagega sirf pankha rukega. Par subah chai aur tanki ka paani band hoga. Isliye teen din mein sabse mehenga paani bikega. Toh aap gaon bhagoge ya shehar mein tik paoge?",
        )
        assert story_ok["engagement_triggers"]["has_relatable_mirror"] is True, story_ok["engagement_triggers"]
        assert story_ok["engagement_triggers"]["has_debate_choice"] is True, story_ok["engagement_triggers"]
        debate_seo = build_multiplatform_seo_pack(
            {"title_lines": ["Agar Bijli Band Ho?"], "phrases": [{"start": 0.0, "end": 4.0, "text": "Agar bijli band ho? Pehle pankha rukega. Par tanki sookhegi. Aap gaon bhagoge ya shehar mein tik paoge?"}]},
            ex_mp4,
        )
        assert "Option 1 ya Option 2" not in debate_seo["youtube_shorts"]["pinned_comment"] and len(debate_seo["youtube_shorts"]["pinned_comment"]) >= 18, debate_seo["youtube_shorts"]["pinned_comment"]
        assert "sochne par majboor kar dega" not in debate_seo["instagram_reels"]["caption"], debate_seo["instagram_reels"]["caption"]
        gross_res = _score_scr(
            "Agar kal gravity band ho? Log hawa mein udenge, susu udne lagegi aur poora shehar ek saath fart karega, toh ghar ke andar rahoge ya bahar?"
        )
        assert gross_res["engagement_triggers"]["gross_humor_flags"] and gross_res["dimensions"]["NO_CTA_ENGAGEMENT"] < 70, gross_res
        scale_res = _score_scr(
            "Agar poora Bharat ek hi badi balti mein chai banaye? Pehle cup Qutub Minar se uncha banega. Cheeni se pandrah crore soan papdi ke dabbe ban jayenge. Aap isme adrak daaloge ya elaichi?"
        )
        assert scale_res["engagement_triggers"]["scale_analogies"] and scale_res["dimensions"]["NO_CTA_ENGAGEMENT"] >= 85, scale_res
        from shortvideo.topic_discovery import score_topic_candidate as _score_topic_cand
        scifi_cliche = _score_topic_cand({"topic": "What if gravity switches off for 20 seconds"})
        chai_indian = _score_topic_cand({"topic": "Agar poora Bharat ek cup mein chai banaye toh kya hoga?"})
        assert chai_indian["viral_score"] >= scifi_cliche["viral_score"], (chai_indian, scifi_cliche)
        assert any("Overdone" in iss for iss in scifi_cliche["issues"]), scifi_cliche
        md_seo = debate_seo.get("copy_paste_markdown", "")
        assert md_seo.count("```text") == 9, md_seo
        assert "Chapters:" not in debate_seo["youtube_shorts"]["description"], debate_seo["youtube_shorts"]["description"]
        assert "Hashtags:" not in md_seo and "Cover / Alt Title" not in md_seo and "Topics:" not in md_seo, md_seo
        assert len(debate_seo["instagram_reels"]["first_line_hook"]) <= 95, debate_seo["instagram_reels"]
        assert "Title:" not in md_seo.split("```text")[1], md_seo
        assert fin_res["render"]["multiplatform_seo"]["copy_paste_markdown"].count("```text") == 9, fin_res["render"]["multiplatform_seo"]

        # Verify v1.1.72 Branching Timeline Storytelling + Plausible Premise + Natural Ending upgrades
        branch_ok = _score_scr(
            "Abhi hamari roz ki zindagi GPS par chalti hai. Par agar ek solar storm duniya ke GPS satellites fail kar de, toh aage kya hoga? Pehle din subah office jaate waqt hi road traffic aur delivery apps ruk jayenge. Isliye shahron mein kagaz ke nakshe wapas nikalne padenge. Bina phone map ke aapka pehla safar kaisa hoga?",
        )
        assert branch_ok["engagement_triggers"]["has_plausible_trigger"] is True and branch_ok["engagement_triggers"]["has_natural_ending"] is True, branch_ok["engagement_triggers"]
        assert branch_ok["dimensions"]["HOOK_AND_PAYOFF"] >= 55 and branch_ok["dimensions"]["NO_CTA_ENGAGEMENT"] >= 80, branch_ok["dimensions"]
        magic_vanish = _score_topic_cand({"topic": "Agar Chand achanak ek raat mein gayab ho jaye toh kya hoga?"})
        grounded_pod = _score_topic_cand({"topic": "Agar ek bada asteroid Chand se takra kar uske tukde bikher de toh Prithvi par aage kya hoga?"})
        assert grounded_pod["viral_score"] >= magic_vanish["viral_score"] and any("Ungrounded" in iss for iss in magic_vanish["issues"]), (magic_vanish, grounded_pod)

        try:
            _val_url("http://[::1]/")
            raise AssertionError("Expected validate_public_url to block IPv6 loopback literal")
        except ValueError:
            pass

        from shortvideo.published_history import _merge_video_records as _merge_vid
        m_res = _merge_vid(
            {"canonical_key": "k1", "status": "rendered", "topic": "Orig Topic", "rendered_at": "2026-12-01T00:00:00Z", "output_path": "/sdcard/a.mp4"},
            {"canonical_key": "k1", "status": "published", "platforms": ["youtube"]},
        )
        assert m_res["status"] == "published" and m_res["topic"] == "Orig Topic" and m_res["output_path"] == "/sdcard/a.mp4", m_res
        assert _translate_for_builtin_google_flow("flow_upscale_latest_media", {"media_id": "m1"})[0] == "flow_upscale_image"

        # Audio / Voiceover Permanent Fixes: spoken years, tight <=0.16s pause budget, peak headroom, Groq year contraction
        from shortvideo.voiceover_tts import _ensure_wav_headroom, format_storytelling_script, normalize_hinglish_for_tts
        tts_norm = normalize_hinglish_for_tts("Agar 1947 mein 24% kamai thi aur 2026 mein 1500 saal ya ₹5,700 mile toh?")
        assert "unnees sau saintaalis" in tts_norm and "do hazaar chhabbees" in tts_norm and "chaubees percent" in tts_norm, tts_norm
        assert "ek hazaar paanch sau saal" in tts_norm and "paanch hazaar saat sau rupaye" in tts_norm, tts_norm
        tts_norm_en = normalize_hinglish_for_tts("In 1947 and 2026 with 24%.", language="en")
        assert "nineteen forty-seven" in tts_norm_en and "twenty twenty-six" in tts_norm_en and "24 percent" in tts_norm_en, tts_norm_en
        fmt_hi = format_storytelling_script("Agar 1947 mein Bharat badla toh?", language="hi", model_id="sonic-3.6")
        assert "1947" in fmt_hi["phrases"][0] and "unnees sau saintaalis" in fmt_hi["continuous_transcript"], fmt_hi

        import wave as _w_hdr, struct as _st_hdr
        hdr_wav = tmp / "hot_clip.wav"
        with _w_hdr.open(str(hdr_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            wf.writeframes(_st_hdr.pack("<4h", 32767, -32767, 15000, -15000))
        assert _ensure_wav_headroom(hdr_wav) is True
        with _w_hdr.open(str(hdr_wav), "rb") as wf:
            chk_s = _st_hdr.unpack("<4h", wf.readframes(4))
        assert max(abs(x) for x in chk_s) <= 29250, chk_s

        yr_aligned = align_groq_words_to_phrases(
            [{"word": "nineteen", "start": 0.1, "end": 0.3}, {"word": "forty-seven", "start": 0.32, "end": 0.65}],
            [{"index": 1, "start": 0.0, "end": 0.7, "text": "1947"}],
        )
        assert yr_aligned[0]["words"][0]["word"] == "1947" and yr_aligned[0]["words"][0]["end"] >= 0.6, yr_aligned

        # Verify tighten_pauses subtracts interior cushions so total inter-phrase gap stays <= max_pause (never 0.30s overshoot)
        from shortvideo.audio_analysis import detect_speech_segments, tighten_pauses
        gap_wav = tmp / "two_phrases_gap.wav"
        tight_out_wav = tmp / "two_phrases_tight.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.4", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=0.6", "-f", "lavfi", "-i", "sine=frequency=520:duration=0.4", "-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1", "-ar", "44100", "-ac", "1", str(gap_wav)],
            capture_output=True,
            check=True,
        )
        tp_res = tighten_pauses(gap_wav, tight_out_wav, max_pause=0.16, min_silence=0.18)
        assert tp_res["new_duration"] <= 1.05, tp_res
        seg_chk = detect_speech_segments(tight_out_wav, min_silence=0.10)["speech_segments"]
        if len(seg_chk) >= 2:
            actual_gap = seg_chk[1]["start"] - seg_chk[0]["end"]
            assert actual_gap <= 0.18, f"Expected tight pause <= 0.16s, got {actual_gap:.3f}s"

        # Self-Updater: semver math, official GitHub URL recognition & isolated git pull simulation
        from shortvideo.updater import (
            GITHUB_REPO_URL,
            _is_official_github_remote,
            _parse_semver,
            _sanitize_git_url,
            check_for_updates,
            update_repository,
        )
        assert _parse_semver("v1.10.0") > _parse_semver("1.2.41") > _parse_semver("1.1.41")
        assert _is_official_github_remote("https://github.com/sagarku03/ShortVideo.git")
        assert _is_official_github_remote("git@github.com:sagarku03/ShortVideo.git")
        assert not _is_official_github_remote("https://github.com/someone/OtherRepo.git")
        assert _sanitize_git_url("https://user:ghp_secret@github.com/sagarku03/ShortVideo.git") == "https://github.com/sagarku03/ShortVideo.git"

        bare_origin = tmp / "bare_ShortVideo.git"
        work_a = tmp / "work_a"
        work_b = tmp / "work_b"
        subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(bare_origin)], check=True, capture_output=True)
        subprocess.run(["git", "clone", str(bare_origin), str(work_a)], check=True, capture_output=True)
        for cmd in (["config", "user.email", "t@example.com"], ["config", "user.name", "Tester"]):
            subprocess.run(["git", "-C", str(work_a), *cmd], check=True, capture_output=True)
        (work_a / "VERSION").write_text("1.0.0\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(work_a), "add", "VERSION"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(work_a), "commit", "-m", "init"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(work_a), "branch", "-M", "main"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(work_a), "push", "-u", "origin", "main"], check=True, capture_output=True)
        subprocess.run(["git", "clone", str(bare_origin), str(work_b)], check=True, capture_output=True)
        (work_a / "VERSION").write_text("1.2.0\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(work_a), "commit", "-am", "feat: new version 1.2.0"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(work_a), "push", "origin", "main"], check=True, capture_output=True)
        # Force updater helper to use work_b's 'origin' remote via monkeypatch of _resolve_fetch_target & _fetch_github_api_metadata
        import shortvideo.updater as _upd
        orig_res = _upd._resolve_fetch_target
        orig_api = _upd._fetch_github_api_metadata
        try:
            _upd._resolve_fetch_target = lambda _lg: "origin"
            _upd._fetch_github_api_metadata = lambda branch="main", timeout=8.0: {"api_reachable": False, "errors": []}
            chk_sim = check_for_updates(branch="main", check_remote=True, repo_root=work_b)
            assert chk_sim["installed_version"] == "1.0.0" and chk_sim["latest_version"] == "1.2.0", chk_sim
            assert chk_sim["update_available"] is True and chk_sim["commits_behind"] == 1, chk_sim
            assert "Kya aapko update karna hai?" in (chk_sim["confirmation_question"] or ""), chk_sim
            upd_gate = update_repository(branch="main", confirm=False, reinstall=False, repo_root=work_b)
            assert upd_gate["updated"] is False and upd_gate["confirmation_required"] is True, upd_gate
            upd_ok = update_repository(branch="main", confirm=True, reinstall=False, repo_root=work_b)
            assert upd_ok["updated"] is True and upd_ok["old_version"] == "1.0.0" and upd_ok["new_version"] == "1.2.0", upd_ok
            assert upd_ok["github_repo_url"] == GITHUB_REPO_URL
        finally:
            _upd._resolve_fetch_target = orig_res
            _upd._fetch_github_api_metadata = orig_api

        # Zero-Question Autopilot Standard Mode Guard & Flow/MCP Speedup Checks
        drv_txt = (ROOT / "shortvideo" / "flow_browser_driver.py").read_text(encoding="utf-8")
        assert '"ASK_GENERATION_MODE"' not in drv_txt, "flow_browser_driver must not return ASK_GENERATION_MODE"
        rtr_txt = (ROOT / "extensions" / "shortvideo-google-flow" / "flow_mcp_router.js").read_text(encoding="utf-8")
        assert "normMode(args.generation_mode) || 'standard'" in rtr_txt, "flow_mcp_router.js must default generation_mode to standard"
        assert "function askMode(" not in rtr_txt and "'3:4'" in rtr_txt, "flow_mcp_router.js must remove askMode and default images to 3:4"
        ctrl_txt = (ROOT / "extensions" / "shortvideo-google-flow" / "flow_agent_controller.js").read_text(encoding="utf-8")
        assert "flow did not issue a generation request" in ctrl_txt, "flow_agent_controller.js BLOCK_RE must trigger Agent Mode fallback on silent Flow submit block"
        assert "AGENT_PAGE_VERSION = 23" in ctrl_txt and "setAgentVerified" in ctrl_txt, "flow_agent_controller.js must use v23 with setAgentVerified"
        comp_txt = (ROOT / "extensions" / "shortvideo-google-flow" / "flow_composer_dom_helper.js").read_text(encoding="utf-8")
        assert "window.__agFlow.v !== 37" in comp_txt and "__agFlowTapHitCheck" in comp_txt and "flow-agent-mode-switch" in comp_txt, "flow_composer_dom_helper.js must be v37 with verified tap & mode switch isolation"
        ext_skill_txt = (ROOT / "extensions" / "shortvideo-google-flow" / "SKILL.md").read_text(encoding="utf-8")
        assert "ASK_GENERATION_MODE" not in ext_skill_txt and "NEVER pause" in ext_skill_txt, "extension SKILL.md must forbid mode popup"
        from shortvideo.social_seo import _clean_debate_question as _clean_dq
        assert _clean_dq("Toh kya chunoge — skill ya race?") == "Skill ya race?", _clean_dq("Toh kya chunoge — skill ya race?")
        from mcp_server.server import _read_disk_repo_marker as _disk_mk
        mk_res = _disk_mk()
        assert len(mk_res) == 3 and isinstance(mk_res[1], int) and isinstance(mk_res[2], int), mk_res

        # Permanent Reel-Quality Regression Guards (em-dash filtering, >=0.80s floor, tail pad, SEO stopwords/scale/title-dedup)
        from shortvideo.publish_bundle import generate_srt_from_phrases as _gen_srt
        from shortvideo.video_renderer import build_word_chunks as _bwc
        from shortvideo.voiceover_tts import append_wav_tail_silence as _pad_tail

        dash_phrases = [{"index": 1, "start": 0.0, "end": 3.0, "text": "Toh kya chunoge — skill wali padhai"}]
        dash_groq = [
            {"word": "तो", "start": 0.0, "end": 0.2},
            {"word": "क्या", "start": 0.2, "end": 0.5},
            {"word": "चुनोगे", "start": 0.5, "end": 1.0},
            {"word": "स्किल", "start": 1.1, "end": 1.5},
            {"word": "वाली", "start": 1.5, "end": 1.8},
            {"word": "पढ़ाई", "start": 1.8, "end": 2.3},
        ]
        dash_synced = align_groq_words_to_phrases(dash_groq, dash_phrases)
        assert all(w["word"] not in {"—", "–", "-"} for w in dash_synced[0]["words"]), dash_synced
        dash_vtt = phrases_to_word_vtt(dash_synced, out_vtt_path=tmp / "dash_test.vtt")
        assert "\n—\n" not in dash_vtt["vtt_text"] and "\n–\n" not in dash_vtt["vtt_text"], dash_vtt["vtt_text"]
        dash_chunks = _bwc([{"start": 0.0, "end": 3.0, "text": "Toh kya chunoge — skill", "words": [{"word": "Toh", "start": 0.0, "end": 0.2}, {"word": "—", "start": 0.2, "end": 0.25}, {"word": "skill", "start": 0.25, "end": 0.6}]}])
        assert all("—" not in " ".join(w[0] for w in ch[2]) for ch in dash_chunks), dash_chunks
        dash_srt_p = _gen_srt([{"start": 0.0, "end": 2.0, "text": "Toh kya chunoge —"}], tmp / "dash_test.srt")
        assert "—" not in dash_srt_p.read_text(encoding="utf-8"), dash_srt_p.read_text(encoding="utf-8")

        long_phrases = [
            {"index": 1, "start": 0.0, "end": 3.0, "text": "Bharat mein coaching aur eye macro shot.", "words": [{"word": "Bharat", "start": 0.0, "end": 0.5}, {"word": "mein", "start": 0.5, "end": 0.9}, {"word": "coaching", "start": 0.9, "end": 1.6}, {"word": "aur", "start": 1.6, "end": 1.9}, {"word": "eye", "start": 1.9, "end": 2.3}, {"word": "macro", "start": 2.3, "end": 2.7}, {"word": "shot", "start": 2.7, "end": 3.0}]},
            {"index": 2, "start": 3.0, "end": 6.0, "text": "Aapke ghar par bada badlav shuru hoga!", "words": [{"word": "Aapke", "start": 3.0, "end": 3.5}, {"word": "ghar", "start": 3.5, "end": 4.0}, {"word": "par", "start": 4.0, "end": 4.4}, {"word": "bada", "start": 4.4, "end": 4.9}, {"word": "badlav", "start": 4.9, "end": 5.5}, {"word": "shuru", "start": 5.5, "end": 6.0}]},
            {"index": 3, "start": 6.0, "end": 6.46, "text": "Finland school.", "words": [{"word": "Finland", "start": 6.0, "end": 6.26}, {"word": "school.", "start": 6.26, "end": 6.46}]},
            {"index": 4, "start": 6.46, "end": 12.0, "text": "Aur Bharat mein kya faisla hoga doston?", "words": [{"word": "Aur", "start": 6.46, "end": 7.1}, {"word": "Bharat", "start": 7.1, "end": 8.2}, {"word": "mein", "start": 8.2, "end": 9.0}, {"word": "kya", "start": 9.0, "end": 10.0}, {"word": "faisla", "start": 10.0, "end": 11.1}, {"word": "hoga", "start": 11.1, "end": 12.0}]},
        ]
        plan_pace = build_continuity_plan(
            [{"start": 0.0, "end": 12.0}],
            phrases=long_phrases,
            total_duration=12.0,
            target_frame_sec=1.65,
            narrative_mode="myth_vs_reality",
        )
        assert all((kf["end"] - kf["start"]) >= 0.80 for kf in plan_pace["keyframes"]), [
            (kf.get("file"), round(kf["end"] - kf["start"], 3)) for kf in plan_pace["keyframes"]
        ]
        assert any("smooth youthful skin" in kf["prompt_guidance"] for kf in plan_pace["keyframes"]), plan_pace["keyframes"][0]["prompt_guidance"]
        assert any("recognizable landmark" in kf["prompt_guidance"] for kf in plan_pace["keyframes"]), plan_pace["keyframes"][0]["prompt_guidance"]
        assert plan_pace["keyframes"][0]["shot_type"] == "hook_closeup_reaction" and "SCENE-1 SCROLL-STOP HOOK" in plan_pace["keyframes"][0]["prompt_guidance"], plan_pace["keyframes"][0]

        abrupt_wav = tmp / "abrupt_end.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.4", "-ar", "44100", "-ac", "1", str(abrupt_wav)],
            capture_output=True,
            check=True,
        )
        padded_len = _pad_tail(abrupt_wav, tail_sec=0.25)
        assert padded_len >= 0.62, padded_len

        coach_seo = build_multiplatform_seo_pack(
            {
                "topic": "Agar Kal Se Bharat Mein Koi Bhi Coaching Aur Board Exam Hamesha Ke Liye Band Ho Jaye?",
                "title_lines": [[{"text": "Board Exam Aur Coaching", "color": "WHITE"}], [{"text": "Band Ho?", "color": "YELLOW"}]],
                "phrases": [
                    {"start": 0.0, "end": 3.0, "text": "Agar kal aapki ratta race khatam ho jaye?"},
                    {"start": 3.0, "end": 7.0, "text": "Pehle ghante hi Bharat ka 50 hazaar crore ka coaching bazaar sunsan ho jayega!"},
                    {"start": 7.0, "end": 11.0, "text": "Toh kya chunoge — skill wali practical padhai ya numberon wali purani race?"},
                ],
            },
            ex_mp4,
        )
        assert "koi" not in coach_seo["tags"], coach_seo["tags"]
        assert "#BharatKoiWhatIf" not in coach_seo["hashtags"] and "#BharatKoiWhatIf" not in coach_seo["youtube_shorts"]["hashtags"], coach_seo
        scale_v = next(v for v in coach_seo["title_variants"] if v["angle"] == "Countdown / Scale")
        assert "50 Hazaar Cr" in scale_v["title"], scale_v
        assert coach_seo["recommended_title"] != "Board Exam Aur Coaching Band Ho?", coach_seo
        assert coach_seo["facebook_reels"]["title"] != coach_seo["recommended_title"], coach_seo

        chai_seo = build_multiplatform_seo_pack(
            {
                "topic": "Agar Bharat Mein Kal Subah Se Sabhi Dukaanon Par Chai Aur Coffee Band Ho Jaye Toh?",
                "title_lines": [[{"text": "Chai & Coffee", "color": "WHITE"}], [{"text": "Kal Se Band?", "color": "YELLOW"}]],
                "phrases": [
                    {"start": 0.0, "end": 2.4, "text": "Agar kal aapki Rs 10 chai aur coffee band ho?"},
                    {"start": 2.4, "end": 4.6, "text": "Aapko lagega bas ek subah ki aadat hi chhooti hai."},
                    {"start": 4.6, "end": 7.6, "text": "Par pehle hi ghante office aur station par sannata hoga!"},
                    {"start": 10.8, "end": 14.0, "text": "Asli jhatka 12 se 24 ghante baad dimaag mein lagega!"},
                    {"start": 24.1, "end": 27.8, "text": "Bharat har saal 122 crore kilo chai khud pi jaata hai!"},
                    {"start": 27.8, "end": 30.9, "text": "Isse 10 lakh se zyada workers ki kamai ruk jayegi."},
                    {"start": 30.9, "end": 33.7, "text": "Toh kya chunoge — kadak chai ya bina headache subah?"},
                ],
            },
            ex_mp4,
        )
        assert "122 crore" in chai_seo["youtube_shorts"]["description"], chai_seo["youtube_shorts"]["description"]
        assert "Search Topics:" not in chai_seo["youtube_shorts"]["description"], chai_seo["youtube_shorts"]["description"]
        assert "Yeh poora" not in chai_seo["instagram_reels"]["caption"], chai_seo["instagram_reels"]["caption"]
        assert "#Subah" not in chai_seo["hashtags"] and "subah" not in chai_seo["tags"] and "saath" not in chai_seo["tags"], chai_seo

        # Zernio v2/v1 Publishing System Suite (AES-256-GCM separate vault, redaction, SSRF, webhooks, safety guard, presign upload & 1-shot multi-platform video publish)
        import base64 as _b64
        import hashlib as _hl
        import hmac as _hmac
        import http.server as _hs
        import os as _os
        import threading as _thr
        from shortvideo.zernio_safety_guard import evaluate_publish_safety, get_guard_config, update_guard_config
        from shortvideo.zernio_security import (
            assert_safe_external_https_url,
            assert_safe_zernio_auth_url,
            clear_secure_credentials,
            get_credential_security_status,
            redact_secrets,
            save_secure_credentials,
            verify_zernio_webhook_signature,
        )
        from shortvideo.zernio_service import (
            create_connection,
            create_youtube_playlist,
            discover_and_bind_accounts,
            edit_published_post,
            edit_youtube_video,
            get_account_relationship,
            get_job_status,
            get_post_logs,
            get_sound_details,
            get_youtube_captions,
            get_zernio_analytics,
            handle_zernio_automations_and_webhooks,
            handle_zernio_inbox,
            hide_post,
            list_account_destinations,
            list_accounts,
            list_post_collaborators,
            pin_post,
            publish_video_via_zernio,
            publish_or_schedule_post,
            search_instagram_audio,
            set_default_destination,
            setup_daily_queue,
            verify_auth_and_usage,
        )

        z_vault = tmp / "zernio_vault_test"
        prev_vdir = _os.environ.get("SHORTVIDEO_VAULT_DIR")
        prev_zkey = _os.environ.get("ZERNIO_API_KEY")
        prev_zorig = _os.environ.get("ZERNIO_TEST_ORIGIN")
        try:
            _os.environ["SHORTVIDEO_VAULT_DIR"] = str(z_vault)
            _os.environ.pop("ZERNIO_API_KEY", None)

            # 1) AES-256-GCM vault isolation, permissions & secret redaction
            mock_z_tok = "zn_" + "mock_test_998877"
            saved_v = save_secure_credentials(
                zernio_api_key=mock_z_tok,
                zernio_default_account_id="acc_ig_01",
                zernio_default_profile_id="prof_01",
                zernio_default_accounts={"instagram": "acc_ig_01", "youtube": "acc_yt_01", "facebook": "acc_fb_01"},
            )
            assert saved_v["saved"] is True and saved_v["permissions"] == "0600" and saved_v["zernioConfigured"] is True
            assert "998877" not in json.dumps(saved_v)
            assert mock_z_tok not in (z_vault / "secrets.enc.json").read_text(encoding="utf-8")
            st_v = get_credential_security_status(repo_dir=ROOT)
            assert st_v["zernio"]["source"] == "encrypted_vault" and st_v["vaultSecurity"]["gitignoreSecretRules"] is True, st_v
            red_str = redact_secrets(f"Bearer {mock_z_tok} https://r2.example.com/a?X-Amz-Signature=deadbeef1234")
            assert mock_z_tok not in red_str and "deadbeef1234" not in red_str, red_str

            # Refuses storing vault inside git repo
            try:
                save_secure_credentials(zernio_api_key="zn_bad", vault_dir=ROOT / "tmp_bad_vault")
                raise AssertionError("Expected security refusal inside git repo")
            except RuntimeError:
                pass

            # 2) Host allowlist & SSRF checks
            _os.environ.pop("ZERNIO_TEST_ORIGIN", None)
            try:
                assert_safe_zernio_auth_url("https://evil.example.com/v2/posts")
                raise AssertionError("Expected untrusted Zernio host block")
            except ValueError:
                pass
            try:
                assert_safe_external_https_url("https://169.254.169.254/latest/meta-data")
                raise AssertionError("Expected SSRF link-local block")
            except ValueError:
                pass

            # 3) Webhook Standard Webhooks v2 & v1 signature checks
            wh_sec = "whsec_" + _b64.b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
            wh_body = '{"event":"post.published","id":"p1"}'
            wh_id, wh_ts = "msg_123", "1766000000"
            sig_b64 = _b64.b64encode(
                _hmac.new(_b64.b64decode(wh_sec[6:]), f"{wh_id}.{wh_ts}.{wh_body}".encode("utf-8"), _hl.sha256).digest()
            ).decode("ascii")
            assert verify_zernio_webhook_signature(
                headers={"webhook-id": wh_id, "webhook-timestamp": wh_ts, "webhook-signature": f"v1,{sig_b64}"},
                raw_body=wh_body,
                secret=wh_sec,
                now_unix_sec=1766000050,
            )["valid"] is True
            assert verify_zernio_webhook_signature(
                headers={"webhook-id": wh_id, "webhook-timestamp": wh_ts, "webhook-signature": f"v1,{sig_b64}"},
                raw_body=wh_body,
                secret=wh_sec,
                now_unix_sec=1766005000,
            )["reason"] == "timestamp_out_of_window"

            # 4) ShortVideo Safety Guard defaults (3/day across Morning/Afternoon/Evening, 240m/4h gap, duplicate guard)
            g_cfg = get_guard_config()
            assert g_cfg["dailyTarget"] == 3 and g_cfg["minGapMinutes"] == 240 and g_cfg["handle"] == "@SochWhatIf", g_cfg
            assert len(g_cfg["dailySlotsIst"]) == 3, g_cfg["dailySlotsIst"]
            g_upd = update_guard_config({"dailyTarget": 8})
            assert g_upd["dailyTarget"] == 8
            update_guard_config({"dailyTarget": 3, "minGapMinutes": 240})
            sens = evaluate_publish_safety(content="suicide guide")
            assert sens["allowed"] is False and sens["code"] == "sensitive_content_blocked"

            # 5) End-to-End Local HTTP Mock Server for Zernio v2/v1 + 1-shot publish_video
            z_captured: list[dict] = []
            put_auth_seen: list[str] = []

            class _MockZernioHandler(_hs.BaseHTTPRequestHandler):
                def _read_body(self) -> bytes:
                    ln = int(self.headers.get("Content-Length", "0"))
                    return self.rfile.read(ln) if ln > 0 else b""

                def _send_json(self, code: int, obj: dict):
                    raw = json.dumps(obj).encode("utf-8")
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)

                def do_GET(self):
                    z_captured.append({"method": "GET", "path": self.path, "auth": self.headers.get("Authorization")})
                    if self.path.startswith("/v2/auth/verify"):
                        return self._send_json(200, {"valid": True, "plan": "pro"})
                    if self.path.startswith("/v2/usage"):
                        return self._send_json(200, {"usage": {"postsThisMonth": 4}})
                    if "/destinations" in self.path:
                        return self._send_json(200, {"destinations": [{"id": "PL_01", "name": "SochWhatIf Shorts"}]})
                    if "/captions" in self.path:
                        return self._send_json(200, {"videoId": "yt_vid_1", "language": "hi", "tracks": [{"language": "hi", "text": "Kya hota?"}]})
                    if "/sounds/" in self.path:
                        return self._send_json(200, {"id": "snd_1", "title": "Pulse Theme"})
                    if "/sounds" in self.path:
                        return self._send_json(200, {"sounds": [{"id": "snd_1", "type": "music"}]})
                    if "/relationship" in self.path:
                        return self._send_json(200, {"following": True, "followedBy": True})
                    if "/collaborators" in self.path:
                        return self._send_json(200, {"collaborators": [{"username": "soch_partner", "accepted": True}]})
                    if "/metrics/posts" in self.path or "/metrics/accounts" in self.path or "/metrics/insights" in self.path or "/metrics/catalog" in self.path or "/analytics/" in self.path:
                        return self._send_json(200, {"ok": True, "path": self.path, "metrics": {"views": 12000}})
                    if self.path.startswith("/v2/profiles") and "/queues" not in self.path:
                        return self._send_json(200, {"profiles": [{"id": "prof_ig_01", "name": "Instagram Profile"}, {"id": "prof_yt_01", "name": "YouTube Profile"}]})
                    if "/accounts" in self.path:
                        return self._send_json(200, {"accounts": [
                            {"id": "acc_ig_01", "platform": "instagram", "profileId": "prof_ig_01", "username": "sochwhatif.ig"},
                            {"id": "acc_yt_01", "platform": "youtube", "profileId": "prof_yt_01", "username": "SochWhatIf"},
                            {"id": "acc_fb_01", "platform": "facebook", "profileId": "prof_ig_01", "username": "SochWhatIfFB"},
                        ]})
                    if "/mentions" in self.path:
                        return self._send_json(200, {"mentions": [{"id": "men_1", "username": "viewer1"}]})
                    if "/comments" in self.path:
                        return self._send_json(200, {"comments": []})
                    if "/messages/search" in self.path:
                        return self._send_json(200, {"messages": [{"id": "m_1", "text": "hello"}]})
                    if "/automations/templates" in self.path:
                        return self._send_json(200, {"templates": [{"id": "tpl_comment_dm", "name": "Comment to DM"}]})
                    if "/automations" in self.path and "/runs" in self.path:
                        return self._send_json(200, {"runs": [{"id": "run_1", "status": "completed"}]})
                    if "/automations" in self.path:
                        return self._send_json(200, {"automations": [{"id": "auto_1", "kind": "comment", "isActive": True}]})
                    if "/webhooks" in self.path and "/deliveries" in self.path:
                        return self._send_json(200, {"deliveries": [{"id": "del_1", "status": 200}]})
                    if "/posts" in self.path and "/logs" in self.path:
                        return self._send_json(200, {"logs": [{"status": "published"}]})
                    if "/jobs/" in self.path:
                        return self._send_json(200, {"id": "job_1", "status": "completed", "result": {"ok": True}})
                    if "/posts" in self.path:
                        return self._send_json(200, {"posts": []})
                    return self._send_json(200, {"ok": True})

                def do_POST(self):
                    raw = self._read_body()
                    parsed = json.loads(raw.decode("utf-8")) if raw else {}
                    z_captured.append({"method": "POST", "path": self.path, "auth": self.headers.get("Authorization"), "body": parsed})
                    if self.path == "/v2/media/uploads":
                        return self._send_json(200, {"id": "up_1", "uploadUrl": f"http://127.0.0.1:{self.server.server_port}/storage/put/up_1"})
                    if self.path == "/v2/media/uploads/up_1/complete":
                        return self._send_json(200, {"url": "https://cdn.zernio.com/media/up_1.mp4"})
                    if self.path == "/v2/connections":
                        return self._send_json(201, {"connection": {"id": "conn_1", "authUrl": "https://app.zernio.com/oauth/conn_1"}})
                    if "/destinations" in self.path:
                        return self._send_json(201, {"destination": {"id": "PL_new", "name": parsed.get("name"), "privacy": parsed.get("privacy")}})
                    if "/youtube-videos/" in self.path and self.path.endswith("/edits"):
                        return self._send_json(202, {"jobId": "job_1", "videoId": "yt_vid_1"})
                    if self.path.startswith("/v2/posts/") and self.path.endswith("/edits"):
                        return self._send_json(202, {"jobId": "job_1", "postId": "post_999"})
                    if self.path == "/v2/posts":
                        return self._send_json(201, {"id": "post_999", "status": "scheduled", "scheduledFor": parsed.get("scheduledFor"), "platforms": parsed.get("platforms", [])})
                    if self.path == "/v2/automations":
                        return self._send_json(201, {"automation": {"id": "auto_1", "name": parsed.get("name"), "trigger": parsed.get("trigger")}})
                    if self.path == "/v2/webhooks":
                        return self._send_json(201, {"webhook": {"id": "wh_1", "secret": "whsec_" + "returned_mock_123456"}})
                    return self._send_json(200, {"ok": True, "id": "res_1"})

                def do_PATCH(self):
                    raw = self._read_body()
                    parsed = json.loads(raw.decode("utf-8")) if raw else {}
                    z_captured.append({"method": "PATCH", "path": self.path, "auth": self.headers.get("Authorization"), "body": parsed})
                    return self._send_json(200, {"ok": True, "patched": parsed})

                def do_DELETE(self):
                    z_captured.append({"method": "DELETE", "path": self.path, "auth": self.headers.get("Authorization")})
                    return self._send_json(200, {"ok": True, "deleted": True})

                def do_PUT(self):
                    _ = self._read_body()
                    if self.headers.get("Authorization"):
                        put_auth_seen.append(str(self.headers.get("Authorization")))
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.end_headers()

                def log_message(self, *args):
                    return

            zsrv = _hs.ThreadingHTTPServer(("127.0.0.1", 0), _MockZernioHandler)
            zthr = _thr.Thread(target=zsrv.serve_forever, daemon=True)
            zthr.start()
            try:
                _os.environ["ZERNIO_TEST_ORIGIN"] = f"http://127.0.0.1:{zsrv.server_port}"
                assert len(list_accounts()["accounts"]) == 3
                disc_res = discover_and_bind_accounts()
                assert disc_res["profilesCount"] == 2 and disc_res["accountsCount"] == 3, disc_res
                assert disc_res["defaultProfiles"]["instagram"] == "prof_ig_01" and disc_res["defaultProfiles"]["youtube"] == "prof_yt_01", disc_res
                assert disc_res["defaultAccounts"]["instagram"] == "acc_ig_01" and disc_res["defaultAccounts"]["youtube"] == "acc_yt_01", disc_res

                # Verify per-platform profile routing across 2 separate Zernio profiles (IG vs YouTube)
                create_connection(platform="youtube")
                assert any(c["path"] == "/v2/connections" and c["body"].get("profileId") == "prof_yt_01" for c in z_captured)
                q_res = setup_daily_queue(platform="youtube", name="sochwhatif-yt")
                assert q_res["success"] is True and q_res["slotsPerDay"] == 3 and q_res["weeklySlotsCount"] == 21, q_res
                assert any(c["path"] == "/v2/profiles/prof_yt_01/queues" for c in z_captured)

                # Verify 'reel' contentType stripped, v2 thumbnailUrl used (never instagramThumbnail), profileId omitted when platforms set, ZERO auth leaked on PUT
                pub_single = publish_or_schedule_post(
                    media_path=ex_mp4,
                    cover_url="https://cdn.zernio.com/cover.png",
                    content="Unique test caption 1",
                    publish_now=True,
                    instagram_options={"contentType": "reel", "shareToFeed": True},
                )
                assert pub_single["success"] is True and pub_single["postId"] == "post_999", pub_single
                assert len(put_auth_seen) == 0, f"Authorization leaked on presign PUT: {put_auth_seen}"
                post_call = next(c for c in z_captured if c["method"] == "POST" and c["path"] == "/v2/posts")
                assert "profileId" not in post_call["body"], post_call["body"]
                ig_po = post_call["body"]["platforms"][0].get("platformOptions", {})
                assert "contentType" not in ig_po and "instagramThumbnail" not in ig_po, ig_po
                assert ig_po.get("thumbnailUrl") == "https://cdn.zernio.com/cover.png" and ig_po.get("shareToFeed") is True, ig_po

                # Verify Auth, OAuth connections, YT playlists & captions, IG sound/relationship/collaborators
                assert verify_auth_and_usage()["auth"]["valid"] is True
                conn_ig = create_connection(platform="instagram", profile_id="prof_01", login_method="instagram_login", phone_handoff=True)
                assert conn_ig["connection"]["id"] == "conn_1"
                assert any(c["path"] == "/v2/connections" and c["body"].get("loginMethod") == "instagram_login" for c in z_captured)
                assert list_account_destinations(account_id="acc_yt_01")["destinations"][0]["id"] == "PL_01"
                pl_new = create_youtube_playlist(account_id="acc_yt_01", name="WhatIf Science", privacy="unlisted")
                assert pl_new["destination"]["id"] == "PL_new"
                assert set_default_destination(account_id="acc_yt_01", destination_id="PL_01")["ok"] is True
                assert get_youtube_captions(account_id="acc_yt_01", video_id="yt_vid_1", language="hi")["language"] == "hi"
                search_instagram_audio(account_id="acc_ig_01", query="pulse", audio_type="original")
                assert any("/accounts/acc_ig_01/sounds" in c["path"] and "type=original_sound" in c["path"] for c in z_captured)
                assert get_sound_details(account_id="acc_ig_01", sound_id="snd_1")["id"] == "snd_1"
                assert get_account_relationship(account_id="acc_ig_01", user_id="u_9")["following"] is True
                assert list_post_collaborators(account_id="acc_ig_01", post_id="p_1")["collaborators"][0]["accepted"] is True

                # Verify story contentType IS kept and 2nd upload hits cache / burst guard shifts when auto_space_schedule=True
                z_ep = tmp / "z_ep_dir"
                z_ep.mkdir()
                z_mp4 = z_ep / "test_what_if.mp4"
                z_mp4.write_bytes(b"FAKE_MP4_VIDEO_BYTES_1234567890")
                z_cov = z_ep / "test_what_if_cover.png"
                z_cov.write_bytes(b"FAKE_PNG_COVER_1234567890")
                z_srt = z_ep / "test_what_if.srt"
                z_srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nTest line\n", encoding="utf-8")
                z_pack = z_ep / "test_what_if_publish_pack.json"
                z_pack.write_text(json.dumps({
                    "video_path": str(z_mp4),
                    "cover_path": str(z_cov),
                    "srt_path": str(z_srt),
                    "recommended_title": "Test YT Short Title?",
                    "youtube_shorts": {"title": "Test YT Short Title?", "description": "YT Desc", "tags": ["what if"], "pinned_comment": "Opt 1 vs Opt 2?"},
                    "instagram_reels": {"caption": "Unique IG Video Hook! #WhatIfHindi"},
                    "facebook_reels": {"title": "Test FB Title?", "description": "FB Desc"},
                }), encoding="utf-8")

                ep_pub = publish_video_via_zernio(
                    video_dir=z_ep,
                    platforms=["instagram", "youtube", "facebook"],
                    publish_now=True,
                    auto_space_schedule=True,
                    mark_published_in_ledger=False,
                    youtube_options={
                        "categoryId": "27",
                        "madeForKids": False,
                        "containsSyntheticMedia": True,
                        "playlistId": "PL_01",
                        "localizations": {"en": {"title": "English Title", "description": "EN Desc"}},
                        "firstComment": "Should be stripped by default",
                    },
                )
                assert ep_pub["success"] is True and ep_pub["postId"] == "post_999", ep_pub
                assert ep_pub["scheduledFor"] is not None, "Expected burst spacing to auto-shift 2nd same-day post to nextSafeSlotIso"
                ep_post = [c for c in z_captured if c["method"] == "POST" and c["path"] == "/v2/posts"][-1]
                assert [p["platform"] for p in ep_post["body"]["platforms"]] == ["instagram", "youtube", "facebook"], ep_post["body"]
                ig_po = next(p["platformOptions"] for p in ep_post["body"]["platforms"] if p["platform"] == "instagram")
                yt_po = next(p["platformOptions"] for p in ep_post["body"]["platforms"] if p["platform"] == "youtube")
                assert ig_po["isAiGenerated"] is True and "firstComment" not in ig_po, ig_po
                assert yt_po["categoryId"] == "27" and yt_po["playlistId"] == "PL_01" and yt_po["containsSyntheticMedia"] is True and "localizations" in yt_po and "firstComment" not in yt_po, yt_po
                assert "subtitles" not in (ep_post["body"]["mediaItems"][0] or {}), ep_post["body"]["mediaItems"]

                z_ep2 = tmp / "z_ep_dir_default"
                z_ep2.mkdir()
                z_mp4_2 = z_ep2 / "test_what_if_default.mp4"
                z_mp4_2.write_bytes(b"FAKE_MP4_VIDEO_DEFAULT_BYTES_0987654321")
                z_cov_2 = z_ep2 / "test_what_if_default_cover.png"
                z_cov_2.write_bytes(b"FAKE_PNG_COVER_DEFAULT_0987654321")
                (z_ep2 / "test_what_if_default_publish_pack.json").write_text(json.dumps({
                    "video_path": str(z_mp4_2),
                    "cover_path": str(z_cov_2),
                    "recommended_title": "Unique Default YT Title?",
                    "youtube_shorts": {"title": "Unique Default YT Title?", "description": "Unique YT Default Desc", "tags": ["what if"]},
                }), encoding="utf-8")
                ep_pub_def = publish_video_via_zernio(
                    video_dir=z_ep2,
                    platforms=["youtube"],
                    publish_now=True,
                    auto_space_schedule=True,
                    mark_published_in_ledger=False,
                )
                assert ep_pub_def["success"] is True, ep_pub_def
                ep_def_post = [c for c in z_captured if c["method"] == "POST" and c["path"] == "/v2/posts"][-1]
                yt_def_po = next(p["platformOptions"] for p in ep_def_post["body"]["platforms"] if p["platform"] == "youtube")
                assert yt_def_po["categoryId"] == "24" and yt_def_po["defaultLanguage"] == "hi" and yt_def_po["containsSyntheticMedia"] is True and yt_def_po["notifySubscribers"] is False and "firstComment" not in yt_def_po, yt_def_po
                assert "subtitles" not in (ep_def_post["body"]["mediaItems"][0] or {}), ep_def_post["body"]["mediaItems"]

                # Verify Live YouTube video edit (both top-level title/tags & youtube_options), published post edit, hide, pin, logs, async job
                assert edit_youtube_video(
                    account_id="acc_yt_01",
                    video_id="yt_vid_1",
                    content="Updated YT Description",
                    title="Top Level YT Title",
                    tags=["what if hindi", "soch what if"],
                    youtube_options={"visibility": "public"},
                    srt_path=z_srt,
                    srt_language="hi",
                    wait=True,
                )["status"] == "completed"
                top_edit_req = [c for c in z_captured if c["method"] == "POST" and "/youtube-videos/yt_vid_1/edits" in c["path"]][-1]
                assert top_edit_req["body"]["platformOptions"]["title"] == "Top Level YT Title" and top_edit_req["body"]["platformOptions"]["tags"] == ["what if hindi", "soch what if"], top_edit_req
                assert edit_published_post(post_id="post_999", platform="youtube", youtube_options={"visibility": "unlisted"}, wait=True)["status"] == "completed"
                assert hide_post(post_id="post_999")["ok"] is True
                assert pin_post(post_id="post_999", platform="facebook", account_id="acc_fb_01", pin=True)["ok"] is True
                assert pin_post(post_id="post_999", platform="facebook", account_id="acc_fb_01", pin=False)["deleted"] is True
                assert len(get_post_logs(post_id="post_999")["logs"]) == 1
                assert get_job_status(job_id="job_1")["status"] == "completed"

                # Verify native Zernio v2 Analytics endpoints (/metrics/posts, /metrics/accounts, /metrics/insights, /metrics/catalog)
                for an_act, an_kw, exp_path in [
                    ("post_metrics", {}, "/v2/metrics/posts"),
                    ("best_time", {}, "groupBy=dayOfWeek%2Chour"),
                    ("format_breakdown", {}, "groupBy=format"),
                    ("content_decay", {}, "groupBy=postAge"),
                    ("follower_history", {"account_id": "acc_ig_01"}, "/v2/metrics/accounts"),
                    ("yt_channel_insights", {"account_id": "acc_yt_01"}, "/v2/metrics/insights"),
                    ("yt_daily_views", {"account_id": "acc_yt_01", "platform_post_id": "yt_vid_1"}, "platformPostId=yt_vid_1"),
                    ("yt_video_retention", {"account_id": "acc_yt_01", "platform_post_id": "yt_vid_1"}, "groupBy=retention"),
                    ("ig_online_followers", {"account_id": "acc_ig_01"}, "groupBy=hour"),
                    ("ig_account_breakdown", {"account_id": "acc_ig_01"}, "/v2/metrics/insights"),
                    ("story_insights", {"account_id": "acc_ig_01", "story_id": "st_1"}, "platformPostId=st_1"),
                    ("metrics_catalog", {}, "/v2/metrics/catalog"),
                ]:
                    an_res = get_zernio_analytics(action=an_act, **an_kw)
                    assert an_res["ok"] is True and exp_path in an_res["path"], (an_act, an_res)

                # Verify v2 Inbox comments, YouTube moderation + banAuthor, delete_comment, like_post, IG mentions & DM search
                assert "comments" in handle_zernio_inbox(action="list_comments")
                z_cmt_before = len(z_captured)
                assert "comments" in handle_zernio_inbox(action="list_comments", post_id="18093396197704491", account_id="acc_ig_01", platform="instagram")
                assert "platform=" not in z_captured[z_cmt_before]["path"], z_captured[z_cmt_before]
                assert handle_zernio_inbox(action="moderate_comment", comment_id="cmt_1", account_id="acc_yt_01", moderation_status="heldForReview", ban_author=True)["patched"]["moderationStatus"] == "heldForReview"
                assert handle_zernio_inbox(action="delete_comment", comment_id="cmt_1", account_id="acc_yt_01")["deleted"] is True
                assert handle_zernio_inbox(action="like_post", account_id="acc_ig_01", post_id="p_1")["ok"] is True
                assert handle_zernio_inbox(action="list_mentions", account_id="acc_ig_01")["mentions"][0]["id"] == "men_1"
                assert handle_zernio_inbox(action="reply_mention", account_id="acc_ig_01", mention_id="men_1", message="Thanks!")["ok"] is True
                assert handle_zernio_inbox(action="search_messages", query_text="hello")["messages"][0]["id"] == "m_1"
                assert handle_zernio_inbox(action="typing_indicator", conversation_id="conv_1")["ok"] is True

                # Verify unified v2 /automations + Webhooks v2 CRUD & redeliver
                auto_res = handle_zernio_automations_and_webhooks(
                    action="create_comment_automation",
                    account_id="acc_ig_01",
                    name="Send Part 2",
                    keywords=["part2"],
                    dm_message="Here is Part 2!",
                    follow_gate={"prompt": "Follow first!"},
                )
                assert auto_res["automation"]["id"] == "auto_1"
                assert handle_zernio_automations_and_webhooks(action="list_automations")["automations"][0]["id"] == "auto_1"
                assert handle_zernio_automations_and_webhooks(action="list_templates")["templates"][0]["id"] == "tpl_comment_dm"
                assert handle_zernio_automations_and_webhooks(action="list_automation_runs", automation_id="auto_1")["runs"][0]["status"] == "completed"
                wh_res = handle_zernio_automations_and_webhooks(action="create_webhook", webhook_url="https://hooks.example.com/z")
                assert wh_res["webhookSecretStoredInEncryptedVault"] is True and "123456" not in json.dumps(wh_res), wh_res
                assert handle_zernio_automations_and_webhooks(action="update_webhook", webhook_id="wh_1", is_active=False)["patched"]["isActive"] is False
                assert handle_zernio_automations_and_webhooks(action="list_webhook_deliveries", webhook_id="wh_1")["deliveries"][0]["status"] == 200
                assert handle_zernio_automations_and_webhooks(action="redeliver_webhook", webhook_id="wh_1", delivery_id="del_1")["ok"] is True
                assert handle_zernio_automations_and_webhooks(action="delete_webhook", webhook_id="wh_1")["deleted"] is True

                from mcp_server.server import TOOLS as _ALL_TOOLS, handle_tool_call as _htc
                assert len(_ALL_TOOLS) == 110, f"Expected 110 MCP tools, got {len(_ALL_TOOLS)}"
                assert all(len("mcp_shortvideo_" + t["name"]) <= 64 for t in _ALL_TOOLS), "MCP tool name > 64 chars"
                assert _htc("zernio_auth_security", {"action": "status"})["zernio"]["configured"] is True
                assert _htc("zernio_auth_security", {"action": "verify_auth"})["auth"]["valid"] is True
                assert _htc("shortvideo_read_policy_kb", {"platform": "youtube"})["count"] >= 5
                assert _htc("shortvideo_sync_memory", {"action": "load"})["lessons_total"] >= 3

                # Multi-workspace Zernio routing: IG+YT via primary key, Facebook via encrypted secondary key
                mock_fb_tok = "zn_" + "fb_key_second_9876543210"
                save_secure_credentials(zernio_platform_api_keys={"facebook": mock_fb_tok})
                st_multi = get_credential_security_status(repo_dir=ROOT)
                assert st_multi["zernio"]["multiWorkspaceEnabled"] is True, st_multi
                assert mock_fb_tok not in json.dumps(st_multi), "Secondary FB key leaked in status output!"

                z_ep3 = tmp / "z_ep_dir_multi"
                z_ep3.mkdir()
                z_mp4_3 = z_ep3 / "test_multi_ws.mp4"
                z_mp4_3.write_bytes(b"FAKE_MP4_MULTI_WORKSPACE_1122334455")
                z_cov_3 = z_ep3 / "test_multi_ws_cover.png"
                z_cov_3.write_bytes(b"FAKE_PNG_MULTI_WORKSPACE_1122334455")
                (z_ep3 / "test_multi_ws_publish_pack.json").write_text(json.dumps({
                    "video_path": str(z_mp4_3),
                    "cover_path": str(z_cov_3),
                    "recommended_title": "Unique Multi-WS Title?",
                    "youtube_shorts": {"title": "Unique Multi-WS Title?", "description": "Multi WS YT Desc", "tags": ["what if"]},
                    "instagram_reels": {"caption": "Unique Multi-WS IG Caption! #WhatIfHindi"},
                    "facebook_reels": {"title": "Unique Multi-WS FB Title?", "description": "Multi WS FB Desc"},
                }), encoding="utf-8")
                z_posts_before = len([c for c in z_captured if c["method"] == "POST" and c["path"] == "/v2/posts"])
                multi_pub = publish_video_via_zernio(
                    video_dir=z_ep3,
                    platforms=["instagram", "youtube", "facebook"],
                    publish_now=True,
                    auto_space_schedule=False,
                    bypass_safety_guard=True,
                    mark_published_in_ledger=False,
                )
                assert multi_pub["success"] is True and multi_pub.get("multiWorkspace") is True, multi_pub
                new_posts = [c for c in z_captured if c["method"] == "POST" and c["path"] == "/v2/posts"][z_posts_before:]
                assert len(new_posts) == 2, f"Expected 2 workspace POST batches (IG+YT and FB), got {len(new_posts)}"
                assert [p["platform"] for p in new_posts[0]["body"]["platforms"]] == ["instagram", "youtube"]
                assert new_posts[0]["auth"] == f"Bearer {mock_z_tok}", new_posts[0]
                assert [p["platform"] for p in new_posts[1]["body"]["platforms"]] == ["facebook"]
                assert new_posts[1]["auth"] == f"Bearer {mock_fb_tok}", new_posts[1]

                # Verify non-publish endpoints also route Facebook calls to Key 2
                z_before_fb_ops = len(z_captured)
                _htc("zernio_publish_or_schedule", {"action": "list_posts", "platform": "facebook"})
                _htc("zernio_analytics", {"action": "best_time", "platform": "facebook"})
                _htc("zernio_inbox_and_comments", {"action": "list_comments", "platform": "facebook", "account_id": "acc_fb_01"})
                _htc("zernio_publish_or_schedule", {"action": "pin_post", "post_id": "post_fb_1", "platform": "facebook", "account_id": "acc_fb_01", "pin": True})
                fb_calls = z_captured[z_before_fb_ops:]
                assert len(fb_calls) == 4 and all(c["auth"] == f"Bearer {mock_fb_tok}" for c in fb_calls), fb_calls

                assert len(_htc("zernio_accounts_and_queues", {"action": "list_accounts"})["accounts"]) == 3
                assert _htc("zernio_accounts_and_queues", {"action": "list_destinations", "account_id": "acc_yt_01"})["destinations"][0]["id"] == "PL_01"
                assert _htc("zernio_publish_or_schedule", {"action": "list_posts"}) == {"posts": []}
                assert _htc("zernio_analytics", {"action": "yt_video_retention", "account_id": "acc_yt_01", "platform_post_id": "yt_vid_1"})["ok"] is True
                assert _htc("zernio_inbox_and_comments", {"action": "list_mentions", "account_id": "acc_ig_01"})["mentions"][0]["id"] == "men_1"
                assert _htc("zernio_automations_and_webhooks", {"action": "list_templates"})["templates"][0]["id"] == "tpl_comment_dm"

                cli_z = subprocess.run(
                    [sys.executable, "-m", "shortvideo", "zernio-auth", "--action", "status"],
                    cwd=str(ROOT),
                    capture_output=True,
                    text=True,
                    check=True,
                )
                assert json.loads(cli_z.stdout)["zernio"]["configured"] is True
            finally:
                zsrv.shutdown()
                zsrv.server_close()
                clear_secure_credentials()
        finally:
            for k, old in (("SHORTVIDEO_VAULT_DIR", prev_vdir), ("ZERNIO_API_KEY", prev_zkey), ("ZERNIO_TEST_ORIGIN", prev_zorig)):
                if old is None:
                    _os.environ.pop(k, None)
                else:
                    _os.environ[k] = old

        # Phase 1, 2 & 4 checks: Policy KB gate, Hermes Repo Memory + Git [skip ci], smart synthetic disclosure & auto-version ignore
        from shortvideo.policy_kb import read_policy_kb, upsert_policy_entry, verify_policy_sources
        from shortvideo.repo_memory import (
            append_or_update_lesson,
            load_repo_memory,
            record_video_journal,
            reflect_and_persist_memory,
            search_memory_history,
            sync_memory_with_git,
            upsert_memory_note,
        )
        from shortvideo.ad_suitability_check import check_ad_suitability

        pkb_live = read_policy_kb()
        assert pkb_live["count"] >= 14 and pkb_live["stale_count"] == 0, pkb_live
        kb_tmp = tmp / "kb_test"
        kb_tmp.mkdir()
        try:
            upsert_policy_entry({
                "id": "bad_blog", "platform": "youtube", "topic": "test", "title": "Bad",
                "summary": "Unverified blog", "primary_official_url": "https://random-blog.example.com/post",
                "last_verified_utc": "2026-12-20T00:00:00Z",
            }, kb_dir=kb_tmp)
            raise AssertionError("Expected Policy KB gate to reject non-primary blog URL")
        except ValueError as exc:
            assert "POLICY_KB_GATE" in str(exc), exc
        up_ok = upsert_policy_entry({
            "id": "yt_test_official", "platform": "youtube", "topic": "test", "title": "Official Rule",
            "summary": "Verified", "primary_official_url": "https://support.google.com/youtube/answer/1311392",
            "last_verified_utc": "2026-12-20T00:00:00Z",
        }, kb_dir=kb_tmp)
        assert up_ok["saved"] is True
        v_chk = verify_policy_sources(kb_dir=kb_tmp, url_checker=lambda u, t: {"ok": True, "status": 200, "final_url": u})
        assert v_chk["ok_count"] == 1 and v_chk["failed_count"] == 0, v_chk

        mem_tmp = tmp / "mem_test"
        assert load_repo_memory()["lessons_total"] >= 3
        fake_sk = "sk_" + "AbCdEf1234567890"
        n1 = upsert_memory_note(target="channel", action="add", content="Use key " + fake_sk, memory_dir=mem_tmp)
        assert n1["saved"] is True
        raw_mem = (mem_tmp / "CHANNEL_MEMORY.md").read_text(encoding="utf-8")
        assert fake_sk not in raw_mem and "[REDACTED_" in raw_mem, raw_mem
        try:
            upsert_memory_note(target="channel", action="add", content="browser tool is broken forever", memory_dir=mem_tmp)
            raise AssertionError("Expected non-poisoning guard to block negative tool constraint")
        except ValueError:
            pass
        l1 = append_or_update_lesson(rule_id="test-rule", domain="seo", rule="Keep noun", why="Clarity", fix="Trim filler", memory_dir=mem_tmp)
        l2 = append_or_update_lesson(rule_id="test-rule", domain="seo", rule="Keep noun always", why="Clarity", fix="Trim filler", memory_dir=mem_tmp)
        assert l1["updated_existing"] is False and l2["updated_existing"] is True and l2["lesson"]["hits"] == 2
        record_video_journal({"canonical_key": "ep_test_1", "topic": "Gravity Band", "title_yt": "Gravity Band?"}, memory_dir=mem_tmp)
        assert search_memory_history("Gravity", memory_dir=mem_tmp)["count"] >= 1
        assert reflect_and_persist_memory(strategy_text="# Test Strategy", memory_dir=mem_tmp)["ok"] is True

        # Local bare git repo check for chore(memory): ... [skip ci]
        bare_repo = tmp / "mem_bare.git"
        work_repo = tmp / "mem_work"
        subprocess.run(["git", "init", "--bare", str(bare_repo)], check=True, capture_output=True)
        subprocess.run(["git", "clone", str(bare_repo), str(work_repo)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(work_repo), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(work_repo), "config", "user.name", "Test"], check=True)
        (work_repo / "memory").mkdir(parents=True, exist_ok=True)
        (work_repo / "memory" / "CHANNEL_MEMORY.md").write_text("Rule 1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(work_repo), "branch", "-M", "main"], check=True)
        push_mem = sync_memory_with_git(action="push", message="unit test memory", repo_dir=work_repo)
        assert push_mem["pushed"] is True and push_mem["commit_message"].startswith("chore(memory):") and "[skip ci]" in push_mem["commit_message"], push_mem

        # Smart containsSyntheticMedia & auto-version.yml memory/** ignore
        ad_2d = check_ad_suitability(script_text="Agar gravity 10 second band ho jaye toh aap hawa mein udege.", title="Gravity 10 Sec Band?")
        ad_real = check_ad_suitability(script_text="Agar Modi aur Trump ki deepfake video viral ho jaye toh?", title="Modi Deepfake?")
        assert ad_2d["ai_disclosure_check"]["recommended_youtube_contains_synthetic_media"] is False, ad_2d
        assert ad_real["ai_disclosure_check"]["recommended_youtube_contains_synthetic_media"] is True, ad_real
        av_yml = (ROOT / ".github" / "workflows" / "auto-version.yml").read_text(encoding="utf-8")
        assert "'memory/**'" in av_yml and "[skip ci]" in av_yml, av_yml

        # Phase 5 Hard-Enforcement Gates (strictly with legacy bypass UNSET!)
        import unittest.mock as _mock
        from shortvideo.enforcement_gates import (
            VIDEO_STATE_FILENAME,
            PROVENANCE_FILENAME,
            find_forbidden_character_names,
            load_flow_provenance,
            record_flow_provenance,
            require_video_stage,
            update_video_stage,
        )
        from shortvideo import flow_browser_driver as _fbd
        from shortvideo.google_flow_bridge import sync_flow_media as _sync_fm
        from shortvideo.video_renderer import build_video as _build_vid, validate_project as _val_proj

        _saved_byp = {k: _os.environ.pop(k, None) for k in ("ALLOW_LEGACY_NON_FLOW", "SHORTVIDEO_ALLOW_LEGACY_NON_FLOW")}
        try:
            # (a) Fake non-Flow image blocked across sync_flow_media, validate_project, build_video(skip_validation=True)
            unproven_flow = tmp / "unproven_flow"
            unproven_flow.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (512, 512), (20, 110, 200)).save(unproven_flow / "01_fake.png")
            try:
                _sync_fm(tmp / "unproven_dst", flow_dir=unproven_flow, clean_corner_badge=False)
                raise AssertionError("Expected [NON_FLOW_IMAGE_BLOCKED] from sync_flow_media")
            except RuntimeError as exc:
                assert "[NON_FLOW_IMAGE_BLOCKED]" in str(exc), exc

            bad_val = _val_proj(cfg_path)
            assert bad_val["valid"] is False and any("[NON_FLOW_IMAGE_BLOCKED]" in e for e in bad_val["errors"]), bad_val

            try:
                _build_vid(cfg_path, tmp / "blocked_out.mp4", skip_validation=True)
                raise AssertionError("Expected [NON_FLOW_IMAGE_BLOCKED] from build_video(skip_validation=True)")
            except RuntimeError as exc:
                assert "[NON_FLOW_IMAGE_BLOCKED]" in str(exc), exc

            # (b) Valid provenance (SHA-256 + JS-extension media_id/size_bytes) survives clean_corner_badge hash chain
            prov_flow = tmp / "prov_flow"
            prov_flow.mkdir(parents=True, exist_ok=True)
            im1 = Image.new("RGB", (512, 512), (30, 120, 210))
            ImageDraw.Draw(im1).rectangle((80, 80, 420, 420), fill=(250, 210, 60), outline=(0, 0, 0), width=8)
            p1 = prov_flow / "01_sha.png"
            im1.save(p1)
            im2 = Image.new("RGB", (512, 512), (40, 150, 120))
            ImageDraw.Draw(im2).ellipse((90, 90, 420, 420), fill=(255, 100, 90), outline=(0, 0, 0), width=8)
            p2 = prov_flow / "02_jsext.png"
            im2.save(p2)
            # Entry 1 via SHA-256 (Python driver); Entry 2 via JS-ext filename+media_id+job_id+size_bytes (no sha256 yet)
            record_flow_provenance(
                prov_flow,
                [
                    {"filename": p1.name, "path": str(p1), "job_id": "job_py_1", "media_id": "mid_1"},
                ],
                job_id="job_py_1",
                mode="standard",
                source_driver="flow_browser_driver",
            )
            mf_raw = json.loads((prov_flow / PROVENANCE_FILENAME).read_text(encoding="utf-8"))
            mf_raw["by_filename"][p2.name] = {
                "source": "google_flow",
                "source_driver": "shortvideo-google-flow-ext",
                "filename": p2.name,
                "media_id": "mid_2",
                "job_id": "job_js_1",
                "mode": "standard",
                "model": "Nano Banana 2.1",
                "size_bytes": p2.stat().st_size,
            }
            (prov_flow / PROVENANCE_FILENAME).write_text(json.dumps(mf_raw, indent=2), encoding="utf-8")
            prov_dst = tmp / "prov_dst"
            sr_ok = _sync_fm(prov_dst, flow_dir=prov_flow, clean_corner_badge=True, strict_2d=True)
            assert sr_ok["provenance_verified"] is True and sr_ok["provenance_bypassed_legacy_env"] is False, sr_ok
            assert sr_ok["synced_count"] == 2, sr_ok
            dst_manifest = load_flow_provenance(prov_dst)
            assert len(dst_manifest["by_filename"]) == 2 and all(v.get("sha256") for v in dst_manifest["by_filename"].values()), dst_manifest

            # (c) 3-phase parallel _run_standard_batch_job submits ALL 3 prompts BEFORE first collect & stamps provenance
            call_order = []
            dl_target = tmp / "flow_par_dl"
            dl_target.mkdir(parents=True, exist_ok=True)
            def _fake_submit(tab_id, project_id, prompt, **kw):
                idx_s = len([c for c in call_order if c[0] == "submit"]) + 1
                call_order.append(("submit", idx_s, prompt))
                return {"seq": idx_s}
            def _fake_collect(tab_id, seq, video=False, timeout=0.05):
                call_order.append(("collect", seq))
                return {"images": [{"mediaId": f"mid_{seq}", "url": f"https://example.invalid/{seq}.jpg"}]}
            def _fake_dl(tab_id, items, download_folder="flow-media", concurrency=4):
                out_files = []
                for k, it in enumerate(items, 1):
                    fp = dl_target / it["name"]
                    Image.new("RGB", (256, 256), (k * 40, 90, 180)).save(fp)
                    out_files.append({"filename": it["name"], "path": str(fp), "media_id": it["id"]})
                return out_files
            par_job = _fbd._make_job("standard", "Nano Banana 2.1", 3, {"prompts": ["p1", "p2", "p3"], "download": True, "download_folder": str(dl_target)})
            with _mock.patch.object(_fbd, "_submit_single_standard_item", side_effect=_fake_submit), \
                 _mock.patch.object(_fbd, "_collect_standard_result", side_effect=_fake_collect), \
                 _mock.patch.object(_fbd, "_parallel_download_items", side_effect=_fake_dl), \
                 _mock.patch.object(_fbd, "_STANDARD_BLOCKED_UNTIL", 0.0):
                _fbd._run_standard_batch_job(par_job, "tab_1", "proj_1", [{"prompt": "p1"}, {"prompt": "p2"}, {"prompt": "p3"}], {"download": True, "download_folder": str(dl_target)})
            assert par_job["status"] == "done" and par_job["completed"] == 3, par_job
            first_collect_pos = next(i for i, c in enumerate(call_order) if c[0] == "collect")
            submits_before_collect = [c for c in call_order[:first_collect_pos] if c[0] == "submit"]
            assert len(submits_before_collect) == 3, f"Expected all 3 submits before first collect, got {call_order}"
            assert (dl_target / PROVENANCE_FILENAME).exists(), "Expected flow_provenance.json from parallel batch"

            # (d) Transient 'Flow did not issue a generation request' -> 1x reload -> ONE bulk Agent batch -> clean stop msg
            reload_calls = []
            agent_batches = []
            def _fail_req(tab_id, project_id, prompt, **kw):
                raise RuntimeError("Flow did not issue a generation request")
            def _fake_reload(tab_id):
                reload_calls.append(tab_id)
                return True
            def _fake_agent_fail(fb_job, tab_id, project_id, rem_items, args):
                agent_batches.append(len(rem_items))
                fb_job["status"] = "failed"
                fb_job["error"] = "Agent blocked"
            fb_test_job = _fbd._make_job("standard", "Nano Banana 2.1", 4, {"prompts": ["a", "b", "c", "d"], "auto_fallback": True})
            with _mock.patch.object(_fbd, "_submit_single_standard_item", side_effect=_fail_req), \
                 _mock.patch.object(_fbd, "_reload_flow_tab_once", side_effect=_fake_reload), \
                 _mock.patch.object(_fbd, "_run_agent_batch_job", side_effect=_fake_agent_fail), \
                 _mock.patch.object(_fbd, "_STANDARD_BLOCKED_UNTIL", 0.0):
                _fbd._run_standard_batch_job(fb_test_job, "tab_1", "proj_1", [{"prompt": x} for x in ("a", "b", "c", "d")], {"auto_fallback": True, "download": False})
            assert len(reload_calls) == 1, f"Expected exactly 1 reload, got {reload_calls}"
            assert agent_batches == [4], f"Expected ONE bulk Agent fallback of 4 items (no 1-1 fragments), got {agent_batches}"
            assert fb_test_job["status"] == "failed" and "NEVER invoke AntiGem image-generator subagent" in fb_test_job["error"], fb_test_job

            # (e) Video stage lock [STAGE_LOCK:<stage>]
            st_dir = tmp / "stage_ep"
            st_dir.mkdir(parents=True, exist_ok=True)
            try:
                require_video_stage(st_dir, "SCRIPT_APPROVED_FINAL")
                raise AssertionError("Expected [STAGE_LOCK:SCRIPT_APPROVED_FINAL]")
            except RuntimeError as exc:
                assert "[STAGE_LOCK:SCRIPT_APPROVED_FINAL]" in str(exc), exc
            update_video_stage(st_dir, "SCRIPT_APPROVED_FINAL", evidence={"fact_audit_score": 95})
            assert require_video_stage(st_dir, "SCRIPT_APPROVED_FINAL")["passed"] is True
            assert (st_dir / VIDEO_STATE_FILENAME).exists()

            # (f) Forbidden invented character-name guard
            assert "Aarav" in find_forbidden_character_names("Ek din Aarav subah utha aur petrol dekha.")
            assert "Rahul" in find_forbidden_character_names("Sab normal tha", header_text="Rahul Ka Petrol")
            assert find_forbidden_character_names("Agar petrol 10 rupaye ho jaye toh aap sabse pehle gaadi nikaaloge!") == []

            # (g) Hindi TTS spoken-number & currency normalization + hi-IN payload + basename provenance + dossier/unit/SEO/state fixes
            from shortvideo.voiceover_tts import _build_cartesia_payload, normalize_hinglish_for_tts
            from shortvideo.script_fact_check import audit_script_loop
            from shortvideo.social_seo import build_multiplatform_seo_pack, generate_title_variants
            from shortvideo.video_pipeline import inspect_video_state

            assert normalize_hinglish_for_tts("Agar kal aapki Rs 10 chai band ho?") == "Agar kal aapki das rupaye chai band ho?"
            assert normalize_hinglish_for_tts("Rs. 10 lakh ka loss") == "das lakh rupaye ka loss"
            assert normalize_hinglish_for_tts("12 se 24 ghante") == "baarah se chaubees ghante"
            assert normalize_hinglish_for_tts("122 crore kilo aur 10 lakh workers") == "ek sau baaees crore kilo aur das lakh workers"
            assert "do hazaar chhabbees" in normalize_hinglish_for_tts("Saal 2026 mein")
            hi_pl = _build_cartesia_payload("das rupaye chai", "vid", "hi", {"speed_ratio": 1.1}, "sonic-3.6", 44100, "raw", True)
            assert hi_pl["normalization"] == "hi-IN", hi_pl

            bn_dir = tmp / "bn_prov"
            bn_dir.mkdir(parents=True, exist_ok=True)
            bp_img = bn_dir / "01_scene_01.png"
            Image.new("RGB", (64, 64), (10, 20, 30)).save(bp_img)
            (bn_dir / PROVENANCE_FILENAME).write_text(
                json.dumps({
                    "schema_version": 1,
                    "source": "google_flow",
                    "by_sha256": {},
                    "by_filename": {
                        "~/flow-media/01_scene_01.png": {
                            "source": "google_flow",
                            "filename": "~/flow-media/01_scene_01.png",
                            "media_id": "mid_bn",
                            "job_id": "job_bn",
                            "size_bytes": bp_img.stat().st_size,
                        }
                    },
                }),
                encoding="utf-8",
            )
            assert "01_scene_01.png" in load_flow_provenance(bn_dir)["by_filename"]

            # Unit normalization (122 crore <-> 1.22 billion) + snippet fallback + agent_sources merge into cached dossier
            from shortvideo.web_research import verify_claims_against_sources as _vcs
            unit_dos_p = tmp / "unit_dos.json"
            unit_dos_obj = {
                "topic": "India tea consumption",
                "sources_checked_count": 55,
                "sources": [
                    {"url": "https://example.org/a", "title": "Tea Board report", "snippet": "India consumes 1.22 billion kg tea annually and employs 1 million workers."}
                ],
                "freshness_breakdown": {"recent_30d": 5},
            }
            unit_dos_p.write_text(json.dumps(unit_dos_obj), encoding="utf-8")
            fc_u = audit_script_loop(
                "Agar kal aapki Rs 10 chai band ho? Bharat har saal 122 crore kilo chai pita hai! Isse 10 lakh workers par asar padega. Toh kya chunoge — chai ya neend?",
                topic="India tea consumption",
                include_web_research=False,
                research_dossier_path=unit_dos_p,
                agent_sources=[{"url": "https://example.org/b", "title": "Extra verified", "snippet": "Extra evidence."}],
                min_sources=50,
            )
            assert fc_u["web_research_used"] is True and fc_u["sources_checked_count"] == 2 and not any("UNVERIFIED_CLAIM" in b for b in fc_u["blocking_issues"]), fc_u
            vcs_u = _vcs(
                [{"sentence_index": 2, "claim": "India consumes 122 crore kg tea annually.", "metrics": ["122 crore"], "entities": ["India", "tea"]}],
                unit_dos_obj,
            )
            assert vcs_u["verified_claims_count"] >= 1 and not vcs_u["unverified_numeric_claims"], vcs_u

            # Title keeps outcome verb 'Band' & Pinned Comment has no double 'Toh kya chunoge'
            tvs = generate_title_variants("Chai & Coffee Kal Se Band", "Chai & Coffee Kal Se Band", header_text="Chai & Coffee Kal Se Band?")
            assert all("kal se?" not in v["title"].lower() for v in tvs), tvs
            assert any("band" in v["title"].lower() for v in tvs), tvs
            sp = build_multiplatform_seo_pack(
                {
                    "topic": "Chai & Coffee Kal Se Band",
                    "title_lines": [[{"text": "Chai & Coffee"}], [{"text": "Kal Se Band?"}]],
                    "phrases": [
                        {"start": 0.0, "end": 2.0, "text": "Agar kal aapki Rs 10 chai band ho?"},
                        {"start": 2.0, "end": 4.5, "text": "Toh kya chunoge — kadak chai ya bina headache subah?"},
                    ],
                },
                tmp / "seo_chk.mp4",
            )
            pc = sp["youtube_shorts"]["pinned_comment"]
            assert "chuno: toh kya chunoge" not in pc.lower(), pc

            # inspect_video_state detects voiceover.wav & uppercase VIDEO_STAGES
            vs_dir = tmp / "vs_check"
            vs_dir.mkdir(parents=True, exist_ok=True)
            (vs_dir / "voiceover.wav").write_bytes(b"RIFF")
            (vs_dir / "phrases.json").write_text("[]", encoding="utf-8")
            update_video_stage(vs_dir, "RESEARCH_50_PLUS")
            update_video_stage(vs_dir, "SCRIPT_APPROVED_FINAL")
            iv = inspect_video_state(vs_dir)
            assert iv["discovered_files"]["voice_wav"] is not None and "script_fact_checked" in iv["completed_stages"] and "voice_generated" in iv["completed_stages"], iv

            # v1.1.63 Audit Fixes: Audio headroom, phonetic NavIC->Naavik, mid-act dry cliff, <=2.4s max hold, Indian lock, <08:30 IST warning
            from shortvideo.sound_effects import build_voice_fx_filter as _bvfx_chk
            from shortvideo.voiceover_tts import normalize_hinglish_for_tts as _norm_tts_chk
            from shortvideo.hook_retention_scoring import score_script as _score_chk
            from shortvideo.storyboard_planner import build_continuity_plan as _bcp_chk
            from shortvideo.zernio_safety_guard import evaluate_publish_safety as _eps_chk

            vfx_clar = _bvfx_chk("clarity")
            assert "threshold=0.28:ratio=1.65" in vfx_clar, vfx_clar
            assert "Naavik" in _norm_tts_chk("Kal NavIC satellite band ho jaye toh"), _norm_tts_chk("Kal NavIC satellite band ho jaye toh")
            dry_mid_res = _score_chk(
                "Agar kal duniya ke saare banks band ho jaye? Pehle ghante road par bheed lag jayegi. "
                "Doosre ghante GDP aur fiscal deficit ka budget gaddha 50 percent badhega. "
                "Teesre din central bank treasury aur subsidy par asar padega. "
                "Par aakhir mein aap cash loge ya gold?"
            )
            assert dry_mid_res["engagement_triggers"]["middle_act_dry_cliff"] is True, dry_mid_res["engagement_triggers"]
            long_span_plan = _bcp_chk(
                [{"start": 0.0, "end": 8.0}],
                worlds=["World 1: Indian Morning Bazaar"],
                phrases=[{"start": 0.0, "end": 8.0, "text": "Subah doston ke saath dukaan par bina phone sab soch rahe hain."}],
                total_duration=8.0,
            )
            assert all((kf["end"] - kf["start"]) <= 2.45 for kf in long_span_plan["keyframes"]), [
                round(kf["end"] - kf["start"], 3) for kf in long_span_plan["keyframes"]
            ]
            assert "INDIAN SETTING & ETHNICITY LOCK" in long_span_plan["keyframes"][-1]["prompt_guidance"], long_span_plan["keyframes"][-1]
            fb_non_phrase = _bcp_chk([{"start": 0.0, "end": 6.8}], target_frame_sec=1.65)
            fb_durs = [round(kf["end"] - kf["start"], 3) for kf in fb_non_phrase["keyframes"]]
            assert len(set(fb_durs)) >= 2 and all(0.89 <= d <= 2.45 for d in fb_durs), fb_durs
            early_ist_chk = _eps_chk(content="Morning unique caption", scheduled_for="2026-12-23T07:30:00+05:30", vault_dir=tmp / "v1163_guard_vault")
            assert any(w["code"] == "yt_dead_window_before_0830_ist" for w in early_ist_chk.get("warnings", [])), early_ist_chk

            # v1.1.64 Closed-Loop IST Memory Tests: videos_journal IST, analytics_snapshots deltas, seo_changes Before/After & ask_owner_prompt
            from shortvideo.repo_memory import (
                append_or_update_lesson as _aul_64,
                evaluate_repo_fix_need as _erfn_64,
                get_video_memory_timeline as _gvmt_64,
                load_repo_memory as _lrm_64,
                record_analytics_snapshot as _ras_64,
                record_seo_change as _rsc_64,
                record_video_journal as _rvj_64,
            )

            mem64 = tmp / "mem_v1164"
            j_res = _rvj_64(
                {
                    "canonical_key": "vid_64_test",
                    "topic": "Agar Kal Se Traffic Lights Band Ho?",
                    "title_yt": "Old Weak Title",
                    "published_at": "2026-12-22T03:00:00Z",
                    "platform_ids": {"youtube": "yt_64_1"},
                },
                memory_dir=mem64,
            )
            assert str(j_res["video"]["recorded_at_ist"]).endswith("+05:30"), j_res
            assert str(j_res["video"]["published_at_ist"]).endswith("+05:30"), j_res

            # Analytics T1 snapshot (+4h after publish)
            sn1 = _ras_64(
                canonical_key="vid_64_test",
                platform="youtube",
                platform_post_id="yt_64_1",
                metrics={"views": 500, "likes": 12, "retention_end_pct": 42.0},
                checked_at_utc="2026-12-22T07:00:00Z",
                memory_dir=mem64,
            )
            assert str(sn1["snapshot"]["checked_at_ist"]).endswith("+05:30") and sn1["snapshot"]["hours_since_publish"] == 4.0, sn1

            # SEO edit at +5h with Before vs After & baseline views
            seo_res = _rsc_64(
                canonical_key="vid_64_test",
                platform="youtube",
                video_id="yt_64_1",
                before={"title": "Old Weak Title", "tags": ["traffic"]},
                after={"title": "Traffic Lights Band Toh Kya Hoga? 🚦", "tags": ["traffic lights band", "what if india"]},
                baseline_metrics={"views": 500, "likes": 12},
                changed_at_utc="2026-12-22T08:00:00Z",
                memory_dir=mem64,
            )
            assert str(seo_res["seo_change"]["changed_at_ist"]).endswith("+05:30") and "title" in seo_res["seo_change"]["changed_fields"], seo_res

            # Analytics T2 snapshot (+8h after SEO edit = 13h post-publish): huge lift -> IMPROVED verdict & delta
            sn2 = _ras_64(
                canonical_key="vid_64_test",
                platform="youtube",
                platform_post_id="yt_64_1",
                metrics={"views": 1800, "likes": 55, "retention_end_pct": 66.0},
                checked_at_utc="2026-12-22T16:00:00Z",
                memory_dir=mem64,
            )
            assert sn2["snapshot"]["elapsed_hours"] == 9.0, sn2["snapshot"]
            assert sn2["snapshot"]["delta_vs_previous"]["views"] == 1300 and sn2["snapshot"]["views_growth_pct"] == 260.0, sn2["snapshot"]
            assert sn2["snapshot"]["seo_impact"]["verdict"] == "IMPROVED" and sn2["snapshot"]["seo_impact"]["hours_since_seo_edit"] == 8.0, sn2["snapshot"]

            # Flat post-SEO edit + repeated lesson hits trigger repo_fix_recommended & ask_owner_prompt
            _rvj_64({"canonical_key": "vid_64_flat", "topic": "Flat Topic", "title_yt": "T1", "published_at": "2026-12-22T01:00:00Z"}, memory_dir=mem64)
            _rsc_64(
                canonical_key="vid_64_flat", platform="youtube", before={"title": "T1"}, after={"title": "T2"},
                baseline_metrics={"views": 150}, changed_at_utc="2026-12-22T03:00:00Z", memory_dir=mem64,
            )
            sn_flat = _ras_64(
                canonical_key="vid_64_flat", platform="youtube",
                metrics={"views": 152}, checked_at_utc="2026-12-22T11:00:00Z", memory_dir=mem64,
            )
            assert sn_flat["snapshot"]["seo_impact"]["verdict"] == "FLAT", sn_flat["snapshot"]
            assert sn_flat["repo_fix_recommended"] is True and sn_flat["ask_owner_prompt"], sn_flat
            _aul_64(rule_id="repeat-err", domain="seo", rule="Rule A", why="Reason A", fix="Fix A", memory_dir=mem64)
            rep2 = _aul_64(rule_id="repeat-err", domain="seo", rule="Rule A", why="Reason A", fix="Fix A", memory_dir=mem64)
            assert rep2["repo_fix_recommended"] is True and rep2["ask_owner_prompt"], rep2

            tl64 = _gvmt_64(canonical_key="vid_64_test", memory_dir=mem64)
            assert tl64["seo_changes_count"] == 1 and tl64["analytics_snapshots_count"] == 2, tl64
            assert len(tl64["video"]["title_history"]) == 1 and tl64["video"]["title_history"][0]["title"] == "Old Weak Title", tl64["video"]
            assert _lrm_64(memory_dir=mem64)["analytics_snapshots_total"] >= 3
            assert _erfn_64(memory_dir=mem64)["repo_fix_recommended"] is True

            # v1.1.65 Number-Unit Title Noun Retention & Typo Cleanup ('3 Sec Mein Awaz Copy Ho' -> keeps 'Awaz' + 'Copy', zero '3 Copy' or ' , ')
            df_tvs = generate_title_variants(
                "Agar Kal Se Deepfake Voice Aur Video 100% Asli Jaisa Ban Jaye Toh Trust Kaise Bachega?",
                "Agar 3 Sec Mein Awaz Copy Ho? 📞",
                header_text="Agar 3 Sec Mein Awaz Copy Ho? 📞",
            )
            assert all("3 copy" not in v["title"].lower() and ("awaz" in v["title"].lower() or "deepfake" in v["title"].lower() or "copy" in v["title"].lower()) for v in df_tvs), df_tvs
            df_hl = lint_human_copy("Aap kya chunoge? Group mein puchho — sabki apni side hogi.")
            assert " , " not in df_hl["humanized_text"] and "puchho, sabki" in df_hl["humanized_text"], df_hl

            # v1.1.67 IG non-spoiler caption + post_metrics duplicate-date snapshot dedupe
            ig_ns_pack = build_multiplatform_seo_pack(
                {
                    "topic": "Agar 3 Sec Mein Awaz Copy Ho?",
                    "title_lines": [[{"text": "3 Sec Awaz"}], [{"text": "Copy Ho Toh?"}]],
                    "phrases": [
                        {"start": 0.0, "end": 3.0, "text": "Agar 3 second mein awaz copy ho toh?"},
                        {"start": 3.0, "end": 6.0, "text": "Pehle minute bank ke 200 crore udd sakte hain."},
                        {"start": 6.0, "end": 9.0, "text": "Mohalle mein phone call par shak badh jayega."},
                        {"start": 9.0, "end": 12.0, "text": "Aakhir mein secret family password se bachaav hoga."},
                        {"start": 12.0, "end": 15.0, "text": "Aap password rakhoge ya callback karoge?"},
                    ],
                },
                ex_mp4,
            )
            ig_cap_chk = ig_ns_pack["instagram_reels"]["caption"]
            assert "poori kahani ekdum palat jaati hai" not in ig_cap_chk and "secret family password se bachaav" not in ig_cap_chk, ig_cap_chk

            from shortvideo.zernio_service import _persist_zernio_analytics_snapshots as _pzas_chk
            mem67 = tmp / "mem_v1167"
            snap_dedupe = _pzas_chk(
                action="post_metrics",
                data={
                    "data": [
                        {"date": "2026-12-21", "platform": "youtube", "platformPostId": "vid_67", "metrics": {"views": 3039}},
                        {"date": "2026-12-22", "platform": "youtube", "platformPostId": "vid_67", "metrics": {"views": 3260}},
                    ]
                },
                memory_dir=mem67,
            )
            assert snap_dedupe["snapshots_saved"] == 1 and (mem67 / "analytics_snapshots.jsonl").read_text(encoding="utf-8").count('"views": 3260') == 1, snap_dedupe

            # v1.1.70 Compound time-unit & negation preservation ('Pangea Kabhi Na Toota' + '20 Crore Saal', zero 'Pangea Kabhi: 20 Crore Ka Asar?' / 'kya hoga scenario' / '#Kaisi')
            pg_tvs = generate_title_variants(
                "Agar 20 crore saal pehle Pangea kabhi na toota hota, toh aaj duniya kaisi hoti?",
                "Agar Pangea Kabhi Na Toota? 🌍",
                header_text="Agar Pangea Kabhi Na Toota? 🌍",
            )
            assert not any("pangea kabhi:" in v["title"].lower() or "20 crore ka asar" in v["title"].lower() for v in pg_tvs), pg_tvs
            assert any("20 crore saal" in v["title"].lower() and "pangea kabhi na toota" in v["title"].lower() for v in pg_tvs), pg_tvs
            pg_pack = build_multiplatform_seo_pack(
                {
                    "topic": "Agar 20 crore saal pehle Pangea kabhi na toota hota?",
                    "title_lines": [[{"text": "Agar Pangea"}], [{"text": "Kabhi Na Toota? 🌍"}]],
                    "phrases": [
                        {"start": 0.0, "end": 3.0, "text": "Agar 20 crore saal pehle Pangea kabhi na toota hota?"},
                        {"start": 3.0, "end": 6.0, "text": "Sabhi desh ek hi zameen par hote aur bina flight travel hota."},
                        {"start": 6.0, "end": 9.0, "text": "Bharat Asia se na takrata toh Himalaya kabhi banta hi nahi."},
                        {"start": 9.0, "end": 12.0, "text": "Dharti par aaj bhi dinosaurs ka raaj hota."},
                        {"start": 12.0, "end": 15.0, "text": "Aap gaadi se duniya ghoomte ya Himalaya chunte?"},
                    ],
                },
                ex_mp4,
            )
            assert "kya hoga scenario" not in pg_pack["instagram_reels"]["caption"].lower(), pg_pack["instagram_reels"]["caption"]
            assert "Hour 1 se Day 7" not in pg_pack["youtube_shorts"]["description"], pg_pack["youtube_shorts"]["description"]
            assert "#Kaisi" not in pg_pack["tags"] and "toota" not in pg_pack["tags"], pg_pack["tags"]

            # v1.3.2 SEO Tag Sanitization, Grammar Fix & <=5s Twist Latency Gate
            santa_pack = build_multiplatform_seo_pack(
                {
                    "topic": "Agar Santa India Ke Har Ghar Aaye Toh ?",
                    "seo_title": "30 Crore Ghar, Ek Raat Mein Gift!",
                    "title_lines": [[{"text": "30 Crore Ghar,"}], [{"text": "Ek Raat Mein Gift! 🎅"}]],
                    "phrases": [
                        {"start": 0.0, "end": 4.2, "text": "Christmas par Santa har ghar jaate hain."},
                        {"start": 4.2, "end": 8.0, "text": "Par tees crore gharon mein AC pipe mein phas jayenge!"},
                        {"start": 8.0, "end": 12.0, "text": "Subah mummy garam chai samosa khila kar bhejengi."},
                        {"start": 12.0, "end": 16.0, "text": "Aap Santa ke liye chimney banwaoge ya chai pilao ge?"},
                    ],
                },
                ex_mp4,
            )
            assert all("," not in t for t in santa_pack["tags"]), santa_pack["tags"]
            assert "ghar gift kya hoga" not in santa_pack["tags"] and "ghar" not in santa_pack["tags"], santa_pack["tags"]

            dhoop_pack = build_multiplatform_seo_pack(
                {
                    "topic": "Kya ho Agar Insaan Ki Skin Paudhon Ki Tarah Dhoop Se Pet Bharne Lage?",
                    "title_lines": [[{"text": "Agar Insaan Dhoop"}], [{"text": "Se Pet Bhare? 🌿"}]],
                    "phrases": [
                        {"start": 0.0, "end": 4.5, "text": "Agar insaan paudhon ki tarah dhoop se pet bhare?"},
                        {"start": 4.5, "end": 9.0, "text": "Subah dhoop lene par bhi sirf 2 biscuit jitni calories banegi!"},
                        {"start": 9.0, "end": 13.0, "text": "Par stomata wale chhed poora paani sukha denge."},
                        {"start": 13.0, "end": 16.5, "text": "Kya aap hari skin chunte ya garma-garam samosa?"},
                    ],
                },
                ex_mp4,
            )
            assert "insaan dhoop se pet bhare ke" not in dhoop_pack["youtube_shorts"]["description"].lower(), dhoop_pack["youtube_shorts"]["description"]
            assert "skin dhoop kya hoga" not in dhoop_pack["tags"], dhoop_pack["tags"]

            from shortvideo.hook_retention_scoring import score_script as _score_twist
            slow_twist_res = _score_twist(
                "Kya ho agar insaan paudhon ki tarah dhoop se pet bharne lage? "
                "Subah nashta chhodo bas chhat par dhoop sekte raho. "
                "Yeh sunne mein bahut hi mazedaar aur aasaan lagta hai. "
                "Par pehle hi din hisaab bilkul ulta palat jayega! "
                "Kyunki poore din dhoop mein sirf 2 biscuit jitni takat milegi."
            )
            assert slow_twist_res["twist_within_5s"] is False and slow_twist_res["first_twist_est_sec"] > 5.5, slow_twist_res
            assert any("5.5s gate" in rz for rz in slow_twist_res["swipe_risk_zones"]), slow_twist_res

            # v1.3.3 Cross-midnight burst guard, rolling-24h cannibalization warning, DM-share IG caption & script audit
            from shortvideo.zernio_safety_guard import evaluate_publish_safety as _eps_v133
            xm_vault = tmp / "xm_guard_vault"
            xm_guard = _eps_v133(
                content="Unique cross-midnight test",
                scheduled_for="2026-12-24T00:30:00+05:30",
                external_scheduled_isos=["2026-12-23T22:34:00+05:30"],
                vault_dir=xm_vault,
            )
            assert xm_guard["allowed"] is False and xm_guard["code"] == "burst_spacing_guard" and xm_guard["tooClose"] is True, xm_guard
            r24_guard = _eps_v133(
                content="Unique overnight rolling-24h test",
                scheduled_for="2026-12-24T21:30:00+05:30",
                external_scheduled_isos=[
                    "2026-12-24T09:10:00+05:30",
                    "2026-12-24T14:55:00+05:30",
                ],
                vault_dir=xm_vault,
            )
            w_codes = {w["code"] for w in r24_guard["warnings"]}
            assert "yt_overnight_low_velocity" in w_codes and "rolling24h_cannibalization_risk" in w_codes, r24_guard
            assert any(k in dhoop_pack["instagram_reels"]["caption"].lower() for k in ("dm", "bhejo", "send")), dhoop_pack["instagram_reels"]["caption"]
            assert "mummy" in _score_twist(
                "Agar samundar meetha ho toh kya badlega? Par agle pal saans atakti hai! Mummy ke rasoi mein namak sone ke bhav bikega aur dost beach par peete milenge?"
            )["engagement_triggers"]["dm_share_cues"]

            # Dec 25 YouTube SEO + Shorts seeding fixes (#Shorts top-3 UI, Hindi search seeds, concise Hinglish Q without forced number penalty)
            from shortvideo.hook_retention_scoring import lint_packaging as _lp_25
            from shortvideo.social_seo import build_youtube_ai_citation_pack as _byacp_25
            yt_25 = _byacp_25(
                topic="Agar Time Freeze Ho Jaye Toh Kya Hoga?",
                title="1 Ghanta Time Freeze Ho Jaye Toh Kya Hoga?",
                script_text="Agar time freeze ho toh ghup andhera hoga! Par aakhir mein saans rukegi.",
                phrases=[],
                seed_keywords=expand_seo_seed_keywords("Agar Time Freeze Ho Jaye Toh Kya Hoga?", "Time Freeze"),
            )
            assert yt_25["top3_title_bar_hashtags"][0] == "#Shorts" and "#SochWhatIf" not in yt_25["top3_title_bar_hashtags"], yt_25
            assert any("facts in hindi" in t for t in yt_25["tags"]), yt_25["tags"]
            lp_q = _lp_25("Agar Pangea Kabhi Na Toota Toh Kya Hoga? 🌍")
            assert not any(i["code"] == "no-number" for i in lp_q["issues"]), lp_q
        finally:
            for k, old in _saved_byp.items():
                if old is None:
                    _os.environ.pop(k, None)
                else:
                    _os.environ[k] = old

        print("[PASS] All repo security, research, QA, hashing, multi-platform SEO, YT OSS, Groq 3-digit ms word sync, FFmpeg, Policy KB, Hermes Memory, Multi-WS Zernio & Hard-Enforcement Gates checks passed")


if __name__ == "__main__":
    main()
