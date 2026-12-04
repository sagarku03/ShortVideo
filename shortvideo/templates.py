"""Playbook constants and generic project.json scaffolding (no hardcoded story content)."""

MASTER_STYLE_LOCK = (
    "Clean 2D comic book / graphic novel illustration style, bold black ink outlines, "
    "flat cel-shading, warm dramatic high-contrast colors, expressive minimalist cartoon "
    "characters with dot/oval eyes and thick expressive eyebrows, NO embedded text, "
    "NO watermarks, NO speech text, 1:1 square aspect ratio."
)

PLAYBOOK = {
    "visual_spec": {
        "resolution": "1080x1920",
        "fps": 30,
        "background": "#000000",
        "top_header_box": {"y_range": [0, 410], "font_size": 74, "colors": ["WHITE", "YELLOW"]},
        "center_comic_box": {"size": "1080x1080", "y": 410, "cut_interval_sec": "1.5-3.5"},
        "bottom_caption_box": {
            "y_range": [1490, 1920],
            "font_size": 54,
            "chunk_words": "1-3",
            "active_color": "YELLOW",
            "inactive_color": "WHITE",
        },
        "motion_modes": ["zoom_in", "zoom_out", "pan_left", "pan_right", "shake_zoom"],
    },
    "script_formula_4_acts": [
        "Act 1 (0-3s): Instant hook inside the story or premise. Never start with 'Hello' or 'Welcome'.",
        "Act 2 (3-35s): Short punchy lines (1.5-3.5s each) driving a new camera angle or twist every cut.",
        "Act 3 (35-55s): Reframe into a psychology principle or universal life lesson to trigger Saves & Shares.",
        "Act 4 (End): Reflective open question or seamless loop back to the opening scene.",
    ],
    "monetization_safety_rules": [
        "Generate 20-25+ distinct scene illustrations per 50-70s video to avoid low-effort slideshow flags.",
        "Use human or expressive neural voiceover (never flat robotic TTS).",
        "Always layer dynamic motion (Ken Burns zoom/pan, shake, flash cuts) and sound design (BGM + SFX).",
        "Enable platform AI disclosure labels (YouTube Altered Content / Meta AI Info) for synthetic visuals.",
    ],
    "master_style_lock": MASTER_STYLE_LOCK,
    "supported_emojis": ["⚡", "💀", "🔥", "💡", "⚠️", "👊", "🧠", "✅", "❌"],
}


def build_project_scaffold(
    line1_text: str,
    line2_text: str,
    audio_path: str,
    scenes_dir: str,
    speech_segments: list[dict],
    watermark: str = "",
    motion_cycle: list[str] | None = None,
) -> dict:
    """Create a ready-to-fill generic project.json structure aligned to audio speech segments."""
    motions = motion_cycle or ["zoom_in", "pan_right", "shake_zoom", "zoom_out", "pan_left"]
    segments = speech_segments or [{"start": 0.0, "end": 3.0}]
    total_duration = max(float(seg["end"]) for seg in segments)

    scenes = []
    phrases = []
    for idx, seg in enumerate(segments):
        s_start = float(seg["start"])
        s_end = float(seg["end"])
        if idx < len(segments) - 1:
            # Extend scene cleanly across silence pause to the next phrase start
            s_end = float(segments[idx + 1]["start"])
        else:
            s_end = total_duration
        if idx == 0:
            s_start = 0.0

        motion = motions[idx % len(motions)]
        scenes.append({
            "file": f"scene_{idx + 1:02d}.png",
            "start": round(s_start, 3),
            "end": round(s_end, 3),
            "motion": motion,
            "flash": motion == "shake_zoom",
        })
        phrases.append({
            "start": round(float(seg["start"]), 3),
            "end": round(float(seg["end"]), 3),
            "text": f"Phrase {idx + 1} text here",
        })

    return {
        "title_lines": [
            [{"text": line1_text, "color": "WHITE"}],
            [{"text": line2_text, "color": "YELLOW"}],
        ],
        "watermark": watermark,
        "audio_path": audio_path,
        "scenes_dir": scenes_dir,
        "duration": round(total_duration, 3),
        "act_switches": [round(total_duration * 0.45, 2), round(total_duration * 0.73, 2)],
        "bgm_volume": 0.85,
        "scenes": scenes,
        "phrases": phrases,
    }
