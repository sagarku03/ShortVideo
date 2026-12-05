"""Playbook constants, continuous keyframe planner, and clean sequential project.json scaffolding."""

MASTER_STYLE_LOCK = (
    "Clean 2D flat cartoon comic illustration style, bold uniform black ink outlines, "
    "cozy flat cel-shading, warm consistent color palette, minimalist cartoon characters "
    "with simple dot eyes and expressive eyebrows, NO embedded text, NO watermarks, "
    "NO corner logos, 1:1 full-bleed square aspect ratio (strictly NO multi-panel grids, "
    "NO turnaround character sheets, NO white margins or borders)."
)

CONTINUITY_PROMPT_SUFFIX = (
    "Continue directly from the exact previous keyframe's environment, lighting, ground/wall "
    "textures, color palette, and character designs — advance ONLY the camera angle and the "
    "next moment of physical action inside the same world."
)

SHOT_PROGRESSION_LADDER = [
    {"shot": "wide_establishing", "in_art_cue": "none", "camera": "Wide locked-world establishing shot showing full setting and characters."},
    {"shot": "over_the_shoulder", "in_art_cue": "none", "camera": "Over-the-shoulder angle from behind one character looking at the target."},
    {"shot": "top_down_overhead", "in_art_cue": "none", "camera": "High top-down bird's-eye angle showing spatial geometry in the exact same spot."},
    {"shot": "side_action_beat", "in_art_cue": "none", "camera": "Eye-level side view advancing the character's physical pose by one beat."},
    {"shot": "character_pov", "in_art_cue": "question_mark_or_tension", "camera": "First-person POV facing the threat or goal from the character's viewpoint."},
    {"shot": "reaction_closeup", "in_art_cue": "none", "camera": "Tight medium close-up capturing the character's immediate emotional reaction."},
    {"shot": "macro_eye_reflection", "in_art_cue": "reflection_in_eye", "camera": "Extreme macro close-up of an eye reflecting the opposing subject."},
    {"shot": "thought_bubble_diagram", "in_art_cue": "thought_bubble_white_arrow", "camera": "Keep exact same base scene below while showing strategy inside a top thought bubble with crisp arrows."},
    {"shot": "in_art_action_strike", "in_art_cue": "slash_lines_or_glow_highlight", "camera": "Decisive action frame using drawn ink motion lines or soft highlight glow inside the artwork."},
    {"shot": "aftermath_wide_retreat", "in_art_cue": "dust_or_motion_trails", "camera": "Wide shot from behind the hero watching the aftermath unfold in the same environment."},
]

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
            "effects": "none (zero video zoom, zero pan, zero shake, zero white flash, zero overlays)",
            "target_frame_duration_sec": "0.4-0.85",
        },
        "bottom_caption_box": {
            "y": 1554,
            "font_size": 56,
            "chunk_words": "1-3",
            "active_color": "YELLOW",
            "inactive_color": "WHITE",
        },
    },
    "continuity_architecture": [
        "1. Lock at most 2-3 visual worlds across the whole video (never jump to unrelated rooms, cities, or color palettes every second).",
        "2. Create Character + World Anchor Sheets first with fixed hair, clothing, lighting, and line weight.",
        "3. Chain Frame N directly from Frame N-1: pass Character/World refs AND the previous frame (or describe exact pose/angle continuation from Frame N-1) so consecutive frames play like an animated storyboard.",
        "4. Vary camera grammar within the same spot (Wide -> OTS -> Top-Down -> Side Pose -> POV -> Close-up -> Eye Reflection -> Thought Bubble over base frame -> In-Art Action -> Retreat).",
        "5. Draw motion and comprehension cues INSIDE the artwork (white arrows, ?, !!, glow outlines, slash streaks, thought bubbles) instead of artificial video zoom/pan effects.",
        "6. Carry World 1 motifs (shadows on walls, background window views, or narrator standing in front of the live story scene) when transitioning to Act 3 real-life lessons.",
    ],
    "shot_progression_ladder": SHOT_PROGRESSION_LADDER,
    "script_formula_4_acts": [
        "Act 1 (0-3s): Instant hook inside the locked opening world. Never start with 'Hello' or 'Welcome'.",
        "Act 2 (3-35s): Continuous action-by-action micro beats advancing every 0.4s-0.85s inside World 1.",
        "Act 3 (35-55s): Narrator + World 2 parallel lesson carrying World 1 shadow/window motifs to drive Saves & Shares.",
        "Act 4 (End): Sharp reflective closing line or loop back to Scene 1.",
    ],
    "monetization_safety_rules": [
        "Use 60-100+ chained sequential story keyframes (0.4s-0.85s per beat) with frame-to-frame visual continuity.",
        "Use expressive human or neural voiceover (never flat robotic TTS).",
        "Keep subtle clean background music under clear voiceover (normalized to -16 LUFS).",
        "Enable platform AI disclosure labels (YouTube Altered Content / Meta AI Info) when publishing.",
    ],
    "master_style_lock": MASTER_STYLE_LOCK,
    "continuity_prompt_suffix": CONTINUITY_PROMPT_SUFFIX,
    "supported_emojis": ["⚡", "💀", "🔥", "💡", "⚠️", "👊", "🧠", "✅", "❌"],
}


def _subdivide_speech_spans(
    speech_segments: list[dict],
    target_frame_sec: float = 0.65,
) -> tuple[float, list[dict], list[dict]]:
    """Subdivide speech segments into contiguous 0.35s-0.85s scene slots and phrase windows."""
    segments = speech_segments or [{"start": 0.0, "end": 1.8}]
    total_duration = max(float(seg["end"]) for seg in segments)
    frame_step = max(0.35, min(0.85, float(target_frame_sec)))

    slots = []
    phrases = []
    scene_num = 1

    for idx, seg in enumerate(segments):
        p_start = float(seg["start"])
        p_end = float(seg["end"])
        span_start = 0.0 if idx == 0 else p_start
        span_end = float(segments[idx + 1]["start"]) if idx < len(segments) - 1 else total_duration
        span_dur = max(0.35, span_end - span_start)

        n_frames = max(1, int(round(span_dur / frame_step)))
        step = span_dur / n_frames
        for k in range(n_frames):
            f_start = span_start + k * step
            f_end = span_end if k == n_frames - 1 else span_start + (k + 1) * step
            slots.append({
                "index": scene_num,
                "file": f"scene_{scene_num:03d}.png",
                "start": round(f_start, 3),
                "end": round(f_end, 3),
                "phrase_index": idx + 1,
            })
            scene_num += 1

        phrases.append({
            "start": round(p_start, 3),
            "end": round(p_end, 3),
            "text": f"Phrase {idx + 1} text here",
        })

    return round(total_duration, 3), slots, phrases


def build_continuity_plan(
    speech_segments: list[dict],
    worlds: list[str] | None = None,
    target_frame_sec: float = 0.65,
) -> dict:
    """Create a locked-world, frame-to-frame chained storyboard plan for 0.4s-0.85s beats."""
    total_duration, slots, phrases = _subdivide_speech_spans(speech_segments, target_frame_sec)
    world_names = [w.strip() for w in (worlds or []) if w and w.strip()]
    if not world_names:
        world_names = [
            "World 1: Primary Story Arena (locked setting, palette & lighting)",
            "World 2: Real-Life Lesson Parallel (carries World 1 shadow/window motif)",
        ]
    world_names = world_names[:3]

    keyframes = []
    n_worlds = len(world_names)
    prev_world = None

    for pos, slot in enumerate(slots):
        frac = slot["start"] / max(0.001, total_duration)
        if n_worlds == 1:
            w_idx = 0
        elif n_worlds == 2:
            w_idx = 0 if frac < 0.70 else 1
        else:
            w_idx = 0 if frac < 0.68 else (1 if frac < 0.86 else 2)

        world_label = world_names[w_idx]
        ladder = SHOT_PROGRESSION_LADDER[pos % len(SHOT_PROGRESSION_LADDER)]
        same_world_prev = pos > 0 and prev_world == world_label
        prev_file = slots[pos - 1]["file"] if same_world_prev else None
        carryover = (
            f"Keep World 1 motif visible in background shadow/window from {slots[pos - 1]['file']}"
            if pos > 0 and not same_world_prev
            else None
        )

        keyframes.append({
            "file": slot["file"],
            "start": slot["start"],
            "end": slot["end"],
            "phrase_index": slot["phrase_index"],
            "world": world_label,
            "shot_type": "wide_establishing" if not same_world_prev else ladder["shot"],
            "in_art_cue": "none" if not same_world_prev else ladder["in_art_cue"],
            "camera_direction": (
                "Establish this locked world cleanly edge-to-edge."
                if not same_world_prev
                else ladder["camera"]
            ),
            "anchor_to_prev_frame": prev_file,
            "carryover_motif": carryover,
            "prompt_guidance": (
                f"{ladder['camera']} {CONTINUITY_PROMPT_SUFFIX}"
                if same_world_prev
                else f"Establish {world_label}. {MASTER_STYLE_LOCK}"
            ),
        })
        prev_world = world_label

    return {
        "duration": total_duration,
        "world_count": len(world_names),
        "worlds": world_names,
        "frame_count": len(keyframes),
        "phrase_count": len(phrases),
        "style_lock": MASTER_STYLE_LOCK,
        "continuity_suffix": CONTINUITY_PROMPT_SUFFIX,
        "keyframes": keyframes,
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
    total_duration, slots, phrases = _subdivide_speech_spans(speech_segments, target_frame_sec)
    scenes = [{"file": s["file"], "start": s["start"], "end": s["end"]} for s in slots]

    return {
        "title_lines": [
            [{"text": line1_text, "color": "WHITE"}],
            [{"text": line2_text, "color": "YELLOW"}],
        ],
        "watermark": watermark,
        "audio_path": audio_path,
        "scenes_dir": scenes_dir,
        "duration": total_duration,
        "act_switches": [round(total_duration * 0.45, 2), round(total_duration * 0.73, 2)],
        "bgm_volume": 0.65,
        "scenes": scenes,
        "phrases": phrases,
    }
