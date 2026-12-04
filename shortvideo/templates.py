"""Playbook constants and clean sequential project.json scaffolding (0.4s-0.8s frame cuts, zero effects)."""

MASTER_STYLE_LOCK = (
    "Clean 2D flat cartoon comic illustration style, bold uniform black ink outlines, "
    "cozy flat cel-shading, warm consistent color palette, minimalist cartoon characters "
    "with simple dot eyes and expressive eyebrows, NO embedded text, NO watermarks, "
    "NO corner logos, 1:1 square aspect ratio."
)

PLAYBOOK = {
    "visual_spec": {
        "resolution": "1080x1920",
        "fps": 30,
        "background": "#000000",
        "top_header_box": {"y_range": [212, 390], "font_size": 74, "colors": ["WHITE", "YELLOW"]},
        "center_comic_box": {
            "size": "1080x1080",
            "y": 430,
            "display_mode": "still_full_frame",
            "effects": "none (no zoom, no pan, no shake, no overlays)",
            "target_frame_duration_sec": "0.4-0.8",
        },
        "bottom_caption_box": {
            "y": 1554,
            "font_size": 56,
            "chunk_words": "1-3",
            "active_color": "YELLOW",
            "inactive_color": "WHITE",
        },
    },
    "consistency_pipeline": [
        "1. Lock topic palette and create Character Reference Sheet(s) (fixed hair, face, clothes, ink weight) first.",
        "2. Pass Character Reference Sheet (@handles / references) into EVERY scene generation call.",
        "3. Break each spoken sentence into 0.4s-0.8s micro-action beats (~60-100+ frames per 60s video) so motion comes from sequential illustrations, NOT artificial zoom/pan effects.",
        "4. Display every 1:1 frame cleanly edge-to-edge without zooms, shakes, flashes, or overlays.",
    ],
    "script_formula_4_acts": [
        "Act 1 (0-3s): Instant hook inside the story. Never start with 'Hello' or 'Welcome'.",
        "Act 2 (3-35s): Action-by-action micro beats advancing continuously every 0.4s-0.8s.",
        "Act 3 (35-55s): Psychology principle or deep life takeaway to drive Saves & Shares.",
        "Act 4 (End): Reflective open closing line.",
    ],
    "monetization_safety_rules": [
        "Use 60-100+ sequential story illustrations (0.4s-0.8s per beat) with strict character consistency.",
        "Use human or expressive neural voiceover (never flat robotic TTS).",
        "Keep subtle clean background music under clear voiceover (normalized to -16 LUFS).",
        "Enable platform AI disclosure labels (YouTube Altered Content / Meta AI Info) when publishing.",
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
    target_frame_sec: float = 0.6,
) -> dict:
    """Create a generic project.json subdividing speech into 0.4s-0.8s clean sequential frames."""
    segments = speech_segments or [{"start": 0.0, "end": 1.8}]
    total_duration = max(float(seg["end"]) for seg in segments)
    frame_step = max(0.35, min(0.85, float(target_frame_sec)))

    scenes = []
    phrases = []
    scene_num = 1

    for idx, seg in enumerate(segments):
        p_start = float(seg["start"])
        p_end = float(seg["end"])
        span_start = 0.0 if idx == 0 else p_start
        span_end = float(segments[idx + 1]["start"]) if idx < len(segments) - 1 else total_duration
        span_dur = max(0.35, span_end - span_start)

        # Subdivide each spoken segment into crisp 0.4s-0.8s sequential story frames
        n_frames = max(1, int(round(span_dur / frame_step)))
        step = span_dur / n_frames
        for k in range(n_frames):
            f_start = span_start + k * step
            f_end = span_end if k == n_frames - 1 else span_start + (k + 1) * step
            scenes.append({
                "file": f"scene_{scene_num:03d}.png",
                "start": round(f_start, 3),
                "end": round(f_end, 3),
            })
            scene_num += 1

        phrases.append({
            "start": round(p_start, 3),
            "end": round(p_end, 3),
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
        "bgm_volume": 0.65,
        "scenes": scenes,
        "phrases": phrases,
    }
