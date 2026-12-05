"""Playbook constants, 360-degree multi-angle keyframe planner, and clean sequential project.json scaffolding."""

MASTER_STYLE_LOCK = (
    "Clean 2D flat cartoon comic illustration style, bold uniform black ink outlines, "
    "cozy flat cel-shading, consistent topic color palette, minimalist cartoon characters "
    "with simple dot eyes and expressive eyebrows, NO embedded text, NO watermarks, "
    "NO corner logos, 1:1 full-bleed square aspect ratio (strictly NO multi-panel grids, "
    "NO turnaround character sheets, NO white margins or borders)."
)

CONTINUITY_PROMPT_SUFFIX = (
    "Keep the EXACT same character designs, outfits, hero props, color palette, lighting, "
    "and 360-degree environment geography, while moving the virtual camera cleanly to the "
    "specified new angle and shot size (NEVER lock the camera to a repetitive front-on tripod view)."
)

# 12 distinct 360-degree camera positions modeled on high-retention animated comic Reels:
# Every consecutive cut changes BOTH camera angle/direction AND shot framing size.
SHOT_PROGRESSION_LADDER = [
    {
        "shot": "low_side_wide",
        "shot_size": "wide",
        "camera_position": "Low-angle wide 3/4 shot from the left side facing across the scene",
        "in_art_cue": "none",
        "camera": "Low side-angle wide shot establishing left-to-right spatial positions inside the locked world.",
    },
    {
        "shot": "ots_behind_hero",
        "shot_size": "medium",
        "camera_position": "Over-the-shoulder right behind hero's back/shoulder looking forward",
        "in_art_cue": "tension_lines",
        "camera": "Over-the-shoulder camera placed right behind hero's back framing the opposing subject dead ahead.",
    },
    {
        "shot": "top_down_90",
        "shot_size": "wide",
        "camera_position": "90-degree ceiling bird's-eye top-down looking straight down at the floor",
        "in_art_cue": "spatial_arrows_or_ring",
        "camera": "Direct 90-degree overhead bird's-eye shot looking straight down at exact ground layout.",
    },
    {
        "shot": "reverse_180_medium",
        "shot_size": "medium",
        "camera_position": "180-degree opposite reverse angle looking back from the far wall toward entrance",
        "in_art_cue": "none",
        "camera": "Reverse 180-degree camera from behind the opposition looking back toward hero and entry doorway.",
    },
    {
        "shot": "first_person_pov_hands",
        "shot_size": "pov",
        "camera_position": "First-person POV framed closely between character's own raised foreground hands",
        "in_art_cue": "question_mark_or_alert",
        "camera": "1st-person POV shot looking straight between character's foreground hands/sleeves toward target.",
    },
    {
        "shot": "macro_eye_reflection",
        "shot_size": "macro",
        "camera_position": "Extreme tight macro close-up filling the square with one eyeball & reflection",
        "in_art_cue": "reflection_in_eye",
        "camera": "Extreme macro crop on character's eye showing the rival/object clearly reflected inside the pupil.",
    },
    {
        "shot": "worms_eye_low_up",
        "shot_size": "medium",
        "camera_position": "Floor-level worm's-eye angle tilting steeply upward toward ceiling",
        "in_art_cue": "glow_outline_or_speed",
        "camera": "Ground-level worm's-eye camera looking steeply upward past foreground hands/props at towering figure.",
    },
    {
        "shot": "profile_90_closeup",
        "shot_size": "closeup",
        "camera_position": "Tight 90-degree side profile close-up capturing sharp facial emotion",
        "in_art_cue": "sweat_or_exclamation",
        "camera": "90-degree side profile close-up highlighting intense expression against blurred same-world backdrop.",
    },
    {
        "shot": "thought_bubble_cutaway",
        "shot_size": "medium",
        "camera_position": "3/4 low waist-up angle leaving upper canvas open for glowing thought cloud",
        "in_art_cue": "thought_bubble_white_arrow",
        "camera": "Character in lower 3/4 frame inside same world while a crisp thought bubble with white arrows floats above.",
    },
    {
        "shot": "dutch_tilt_action",
        "shot_size": "wide",
        "camera_position": "Dynamic 15-degree Dutch-tilt diagonal action angle from low right corner",
        "in_art_cue": "ink_slash_impact_lines",
        "camera": "Tilted dynamic action shot capturing mid-motion strike/climax with bold drawn white/yellow ink streaks.",
    },
    {
        "shot": "foreground_peek_depth",
        "shot_size": "medium",
        "camera_position": "Deep-focus peek past extreme foreground object/frame edge toward center",
        "in_art_cue": "subtle_rim_glow",
        "camera": "Foreground-occluded depth shot peeking past table corner, bars, or doorway edge into the room.",
    },
    {
        "shot": "reverse_wide_aftermath",
        "shot_size": "wide",
        "camera_position": "Low wide rear angle behind hero watching aftermath unfold in far distance",
        "in_art_cue": "dust_or_shadow_carryover",
        "camera": "Wide rear-facing shot from behind foreground character looking deep into the room as aftermath settles.",
    },
]

ANTI_TRIPOD_RULES = [
    "NEVER pass a single-angle empty room image as a persistent image reference across 10-30 shots — doing so locks the virtual camera onto one static tripod!",
    "Instead, lock ONLY Character + Prop Anchor Sheets (on neutral cream backdrops) and describe a consistent 360-degree World Bible (fixed floor, 4 walls/compass features, lighting & palette) in text.",
    "EVERY consecutive cut (Frame N vs Frame N-1) MUST rotate camera direction/height (e.g., Side Wide -> OTS Behind Hero -> 90° Top-Down -> 180° Reverse -> 1st-Person POV -> Extreme Eye Macro -> Floor Worm's-Eye -> Side Profile).",
    "Never keep the same shot size (Wide / Medium / Close-up / Macro) for more than 2 frames in a row.",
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
        "1. Lock at most 2-3 World Bibles (fixed room props, architecture compass North/East/South/West, palette, lighting) across the whole video.",
        "2. Generate Character & Hero Prop Anchor Sheets ONLY on plain neutral backgrounds (NEVER pass a static single-angle room photo as an image reference across shots, or AI will lock one tripod angle!).",
        "3. Rotate a 360-degree virtual camera around the SAME ongoing action on every 0.4s-0.85s cut (Low Side -> OTS Behind Subject -> 90° Top-Down -> 180° Reverse -> 1st-Person POV -> Eye Macro -> Worm's-Eye -> Side Profile -> Dutch Action -> Rear Aftermath).",
        "4. Maintain strict spatial consistency from all angles: same floor texture, same outfit details, same prop positions relative to compass directions.",
        "5. Draw motion and comprehension cues INSIDE the artwork (white arrows, ?, !!, glow outlines, ink slash streaks, thought bubbles) — zero post-processing video FX.",
        "6. Carry World 1 motifs (wall shadows, reflections, window views, or narrator standing in front of live action) when bridging to Act 3 real-life lessons.",
    ],
    "anti_tripod_rules": ANTI_TRIPOD_RULES,
    "shot_progression_ladder": SHOT_PROGRESSION_LADDER,
    "script_formula_4_acts": [
        "Act 1 (0-3s): Instant hook inside World 1 with rapid wide -> OTS -> close-up angle shifts. Never start with 'Hello'.",
        "Act 2 (3-35s): Continuous action-by-action micro beats advancing every 0.4s-0.85s around 360 degrees inside World 1.",
        "Act 3 (35-55s): Multi-angle Narrator + World 2 parallel lesson carrying World 1 shadow/window motifs to drive Saves & Shares.",
        "Act 4 (End): Sharp reflective closing beat looping cleanly back to Scene 1.",
    ],
    "monetization_safety_rules": [
        "Use 65-100+ chained 360-degree sequential keyframes (0.4s-0.85s per beat) with rotating camera angles.",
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
    """Create a 360-degree multi-angle, anti-tripod keyframe storyboard plan for 0.4s-0.85s beats."""
    total_duration, slots, phrases = _subdivide_speech_spans(speech_segments, target_frame_sec)
    world_names = [w.strip() for w in (worlds or []) if w and w.strip()]
    if not world_names:
        world_names = [
            "World 1 Bible: Primary Story Arena (locked palette, fixed floor/walls/props described from 360 angles)",
            "World 2 Bible: Real-Life Lesson Parallel (carries World 1 wall shadow/window motif from rotating angles)",
        ]
    world_names = world_names[:3]

    keyframes = []
    n_worlds = len(world_names)
    prev_world = None
    ladder_idx = 0

    for pos, slot in enumerate(slots):
        frac = slot["start"] / max(0.001, total_duration)
        if n_worlds == 1:
            w_idx = 0
        elif n_worlds == 2:
            w_idx = 0 if frac < 0.70 else 1
        else:
            w_idx = 0 if frac < 0.68 else (1 if frac < 0.86 else 2)

        world_label = world_names[w_idx]
        is_world_entry = pos == 0 or prev_world != world_label
        if is_world_entry:
            ladder = SHOT_PROGRESSION_LADDER[0]
            ladder_idx = 1
        else:
            # Ensure next shot never matches previous shot_type or camera_position
            ladder = SHOT_PROGRESSION_LADDER[ladder_idx % len(SHOT_PROGRESSION_LADDER)]
            if ladder["shot"] == keyframes[-1]["shot_type"]:
                ladder_idx += 1
                ladder = SHOT_PROGRESSION_LADDER[ladder_idx % len(SHOT_PROGRESSION_LADDER)]
            ladder_idx += 1

        carryover = (
            f"Carry motif from {slots[pos - 1]['file']} into background wall shadow or window view."
            if pos > 0 and is_world_entry
            else None
        )

        keyframes.append({
            "file": slot["file"],
            "start": slot["start"],
            "end": slot["end"],
            "phrase_index": slot["phrase_index"],
            "world": world_label,
            "shot_type": ladder["shot"],
            "shot_size": ladder["shot_size"],
            "camera_position": ladder["camera_position"],
            "in_art_cue": "none" if is_world_entry else ladder["in_art_cue"],
            "camera_direction": ladder["camera"],
            "visual_refs_rule": "Attach @character and @prop anchor sheets ONLY (never a static room photo that locks camera angle).",
            "carryover_motif": carryover,
            "prompt_guidance": (
                f"[{ladder['shot'].upper()} | {ladder['camera_position']}] "
                f"Inside {world_label}: {ladder['camera']} {CONTINUITY_PROMPT_SUFFIX}"
            ),
        })
        prev_world = world_label

    return {
        "duration": total_duration,
        "world_count": len(world_names),
        "worlds": world_names,
        "frame_count": len(keyframes),
        "phrase_count": len(phrases),
        "anti_tripod_rules": ANTI_TRIPOD_RULES,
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
