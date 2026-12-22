"""Playbook constants, film-director visual planner, 360-degree camera grammar, and project scaffolding."""

import re
from pathlib import Path

MASTER_STYLE_LOCK = (
    "STRICTLY Clean 2D flat cartoon comic illustration style ONLY — NEVER photorealistic photography, "
    "NEVER DSLR photo, NEVER 3D CGI render, NEVER live-action human skin/textures. "
    "Bold uniform black ink outlines, cozy flat cel-shading, consistent topic color palette, "
    "minimalist 2D cartoon characters with clean inked features, NO embedded text, NO watermarks, "
    "NO real living celebrity likenesses, NO real bank or corporate trademarked brand names (use generic labels only), "
    "NO corner logos, 3:4 edge-to-edge full-bleed vertical comic artwork filling 100% of the canvas (strictly NO multi-panel grids, "
    "NO turnaround character sheets, NO white margins, NO black comic frames or borders)."
)

STRICT_2D_PREFIX = "Clean 2D flat cartoon comic illustration, bold black ink outlines, flat cel-shading, edge-to-edge full-bleed 3:4"
STRICT_2D_NEGATIVE = "STRICTLY 2D comic art ONLY — NO photorealistic photo, NO 3D CGI render, NO white borders, NO outer frames, NO real brand trademarks"

REPO_ROOT = Path(__file__).resolve().parent.parent
RULES_FILE = REPO_ROOT / "RULES.md"


def load_owner_rules() -> dict:
    """Read RULES.md dynamically from repo root so owner rule edits take immediate effect."""
    text = RULES_FILE.read_text(encoding="utf-8") if RULES_FILE.exists() else ""
    headings = [line.lstrip("# ").strip() for line in text.splitlines() if line.startswith("## ")]
    return {
        "rules_file": str(RULES_FILE),
        "exists": RULES_FILE.exists(),
        "no_ai_improvisation": True,
        "sections": headings,
        "markdown": text,
    }


def get_playbook() -> dict:
    """Return PLAYBOOK enriched with live RULES.md, verified Policy KB status, and Hermes-style repo memory summary."""
    rules_info = load_owner_rules()
    policy_summary = None
    memory_summary = None
    try:
        from .policy_kb import read_policy_kb

        pkb = read_policy_kb()
        policy_summary = {
            "last_updated_utc": pkb["last_updated_utc"],
            "verified_entries": pkb["count"],
            "stale_count": pkb["stale_count"],
            "doc_files": pkb["doc_files"],
            "tool": "shortvideo_read_policy_kb",
        }
    except Exception:
        pass
    try:
        from .repo_memory import load_repo_memory

        rm = load_repo_memory(recent_videos=5)
        memory_summary = {
            "videos_total": rm["videos_total"],
            "active_lessons_count": len(rm["active_lessons"]),
            "creator_profile_chars": rm["creator_profile"]["chars"],
            "channel_memory_chars": rm["channel_memory"]["chars"],
            "channel_memory_notes": rm["channel_memory"]["entries"],
            "active_lessons": [
                {
                    "rule_id": item.get("rule_id"),
                    "domain": item.get("domain"),
                    "rule": item.get("rule"),
                    "fix": item.get("fix", ""),
                }
                for item in rm["active_lessons"]
            ],
            "recent_videos": [
                {
                    "canonical_key": item.get("canonical_key"),
                    "title_yt": item.get("title_yt"),
                    "learnings": item.get("learnings", ""),
                }
                for item in rm["recent_videos"]
            ],
            "tool": "shortvideo_sync_memory",
        }
    except Exception:
        pass
    return {
        **PLAYBOOK,
        "owner_rules": rules_info,
        "policy_kb_summary": policy_summary,
        "repo_memory_summary": memory_summary,
    }

DEFAULT_MASCOT_LOOK = (
    "Nameless @SochWhatIf viewer protagonist ('Aap' — strictly NO personal character names in script/captions): "
    "relatable young Indian person in a warm yellow-ochre casual jacket/hoodie, dark tousled hair, and round black-rimmed glasses"
)

CONTINUITY_PROMPT_SUFFIX = (
    "Keep the EXACT same character designs, outfits, color palette, lighting, and 360-degree "
    "world geography while executing the specified Director Visual Mode and camera angle "
    "(NEVER show the central hero prop unless the beat explicitly calls for it, and NEVER "
    "lock the camera to a repetitive front-on tripod view)."
)

# 5 Film-Director Visual Modes (grounded in Kuleshov effect, contrast, cutaway rhythm, and show-don't-tell):
DIRECTOR_MODES = [
    {
        "mode": "LITERAL_ACTION",
        "purpose": "Show the exact physical event happening right now to advance the plot.",
        "subject_focus": "active_characters_and_stakes",
        "rule": "Show action cleanly without forcing unnecessary props into frame.",
    },
    {
        "mode": "REACTION_SHOT",
        "purpose": "Kuleshov emotional impact: show character's micro-expression, eyes, or clenched empty hands WITHOUT the trigger object.",
        "subject_focus": "character_emotion_no_prop",
        "rule": "Omit the hero prop completely so the viewer feels shock, fear, greed, or loneliness through the character.",
    },
    {
        "mode": "INSERT_CUTAWAY",
        "purpose": "Cinematographic punctuation: cut to an environmental detail, citizen reaction, clock, gavel, padlock, or weapon — zero protagonist/hero-prop repetition.",
        "subject_focus": "world_detail_cutaway",
        "rule": "Focus purely on the telling detail or secondary crowd/stakes spoken in the voiceover.",
    },
    {
        "mode": "METAPHORICAL_SYMBOL",
        "purpose": "Show scenario subtext or consequence visually (shadow bars across face, cracked map/globe, domino chain, tipped balance scale).",
        "subject_focus": "visual_metaphor_no_literal_prop",
        "rule": "Translate abstract lines (betrayal, greed, isolation) into fresh visual symbolism instead of literal prop repetition.",
    },
    {
        "mode": "CONTRAST_SCALE",
        "purpose": "Visual tension via scale, lighting, or composition contrast (tiny lonely figure in huge room, warm window vs cold dark interior).",
        "subject_focus": "environmental_contrast",
        "rule": "Contrast scale, warmth vs cold, or chaos vs stillness to match narrative turning points.",
    },
]

CHANNEL_NAME = "SochWhatIf"
DEFAULT_WATERMARK = "@SochWhatIf"
DEFAULT_HIGHLIGHT_HEX = "#FFD400"

# Subject primary color palette (every color checked against pure #000000 black background)
_TOPIC_COLOR_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("ped", "tree", "trees", "jungle", "forest", "plant", "plants", "leaf", "leaves", "amazon", "bamboo", "green", "hariyali", "paudhe", "prakriti", "nature", "grass", "crop", "kheti"), "#22C55E"),
    (("pani", "water", "ocean", "sea", "samundar", "samudra", "river", "nadi", "ganga", "rain", "barish", "flood", "baadh", "tsunami", "glacier", "ice", "barf", "aasmaan", "sky", "blue", "neela", "upi", "digital", "internet", "wifi", "tech", "ai", "robot", "computer", "chip", "mobile", "phone", "smartphone", "app", "data", "battery"), "#38BDF8"),
    (("oxygen", "o2", "hawa", "air", "breath", "saans", "atmosphere", "gas", "nitrogen", "co2", "himalaya"), "#22D3EE"),
    (("aag", "fire", "volcano", "jwalamukhi", "lava", "heat", "garmi", "mars", "mangal", "blood", "khoon", "dil", "heart", "danger", "khatra", "bomb", "war", "nuclear", "explosion", "tamatar"), "#FF5A5F"),
    (("space", "antariksh", "universe", "brahmand", "galaxy", "nebula", "cosmos", "alien", "gravity", "time", "samay"), "#C084FC"),
    (("sona", "gold", "suraj", "sun", "dhoop", "bijli", "electricity", "lightning", "power", "paisa", "money", "rupaye", "rupee", "cash", "crore", "arab", "rich", "ameer", "billion", "bank", "note", "coin", "sikka", "petrol", "fuel", "honey", "shahad", "cheese", "lemon"), "#FFD400"),
)


def _wcag_on_black(rgb: tuple[int, int, int]) -> float:
    def _lin(c: int) -> float:
        x = max(0.0, min(1.0, c / 255.0))
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    lum = 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)
    return (lum + 0.05) / 0.05


def resolve_topic_highlight_color(topic_or_headline: str, min_contrast: float = 6.0) -> str:
    """Pick vivid subject-appropriate highlight hex color safe on #000000 black, defaulting to Yellow (#FFD400)."""
    text = str(topic_or_headline or "").lower()
    if not text:
        return DEFAULT_HIGHLIGHT_HEX
    toks = set(re.findall(r"[a-z0-9]+", text))
    # Never return dark/black for dark subjects (coal, shadow, night, black hole, oil, darkness) -> crisp Gold/Yellow instead
    dark_subjects = {"black", "kala", "kaala", "andhera", "dark", "darkness", "night", "raat", "coal", "koyla", "shadow", "parchai", "hole"}
    if toks & dark_subjects and not (toks & {"ped", "tree", "trees", "forest", "water", "pani", "ocean", "fire", "aag"}):
        return DEFAULT_HIGHLIGHT_HEX

    chosen = DEFAULT_HIGHLIGHT_HEX
    for keywords, hex_col in _TOPIC_COLOR_RULES:
        if any(k in toks or (len(k) >= 4 and k in text) for k in keywords):
            chosen = hex_col
            break

    rgb = tuple(int(chosen[i : i + 2], 16) for i in (1, 3, 5))
    return chosen if _wcag_on_black(rgb) >= min_contrast else DEFAULT_HIGHLIGHT_HEX

NICHE_LOCK = {
    "channel_name": CHANNEL_NAME,
    "default_handle": DEFAULT_WATERMARK,
    "niche": "What If Scenarios",
    "scope": "Strictly speculative & counterfactual 'What If' scenarios (history, science/space, earth/nature, technology, geopolitics, economy).",
    "forbidden": [
        "ZERO psychology lectures, mindset gyan, or emotional self-help advice.",
        "ZERO preachy Act-3 moral twists ('Asli zindagi mein bhi...' / lifestyle or happiness preaching).",
        "ZERO unrelated creator tutorials, vlogs, or promotional filler.",
        "Stay 100% inside the 'What If' cause-and-effect timeline from Frame 1 to the final frame.",
    ],
}

HERO_PROP_DISCIPLINE_RULES = [
    "1 CUT = 1 UNIQUE IMAGE (ZERO REPEATED SCENES): Generate fresh distinct artwork for every single cut (scene_001.png .. scene_NNN.png). Strictly NEVER reuse, loop, or ping-pong any scene image twice in a video.",
    "STRICT 'WHAT IF SCENARIOS' NICHE LOCK: Every beat must explore speculative cause-and-effect inside the 'What If' scenario ONLY — ZERO psychology, ZERO life-advice, ZERO moralizing.",
    "35% HERO-PROP CAP: Never place the central story trigger object in more than ~35% of scenes. Omitting it on Reaction, Cutaway, Metaphor, and Contrast shots creates real cinema instead of repetitive prop slides.",
    "ILLUSTRATE WHAT IS ACTUALLY SPOKEN: If voiceover mentions 'army security', 'ocean draining', 'power grid collapse', or 'court battle', show soldiers/coastlines/dark cities/judges — do NOT force the hero object into every corner.",
    "STAGE-3 SCENARIO ESCALATION: In Act 3, widen to 2nd/3rd-order fallout within the SAME 'What If' premise (macro maps, systems, crowds, alternate future) — never break character into preachy self-help.",
    "MUTE-TEST CLARITY: Every sequential cut must communicate a new domino step, reaction, or scale shift even when watched with sound muted.",
]

# 12 distinct 360-degree camera positions: consecutive cuts change BOTH camera angle AND shot framing size.
SHOT_PROGRESSION_LADDER = [
    {
        "shot": "low_side_wide",
        "shot_size": "wide",
        "camera_position": "Low-angle wide 3/4 shot from the left side facing across the scene",
        "in_art_cue": "none",
        "camera": "Low side-angle wide shot establishing left-to-right spatial positions and power scale.",
    },
    {
        "shot": "ots_behind_hero",
        "shot_size": "medium",
        "camera_position": "Over-the-shoulder right behind character's back/shoulder looking forward",
        "in_art_cue": "tension_lines",
        "camera": "Over-the-shoulder framing behind protagonist facing opposing tension dead ahead.",
    },
    {
        "shot": "top_down_90",
        "shot_size": "wide",
        "camera_position": "90-degree ceiling bird's-eye top-down looking straight down at the floor",
        "in_art_cue": "spatial_arrows_or_ring",
        "camera": "Direct 90-degree overhead shot revealing full spatial layout and isolation/entrapment.",
    },
    {
        "shot": "reverse_180_medium",
        "shot_size": "medium",
        "camera_position": "180-degree opposite reverse angle looking back toward entrance",
        "in_art_cue": "none",
        "camera": "Reverse 180-degree reaction/counter-angle from opposite side of the room.",
    },
    {
        "shot": "first_person_pov_hands",
        "shot_size": "pov",
        "camera_position": "First-person POV framed closely between character's raised foreground hands",
        "in_art_cue": "question_mark_or_alert",
        "camera": "1st-person POV shot looking straight between character's foreground hands.",
    },
    {
        "shot": "macro_eye_reflection",
        "shot_size": "macro",
        "camera_position": "Extreme tight macro close-up filling square with eyes or telling detail",
        "in_art_cue": "reflection_in_eye",
        "camera": "Extreme macro crop capturing pupil reflection, trembling fingers, or critical detail.",
    },
    {
        "shot": "worms_eye_low_up",
        "shot_size": "medium",
        "camera_position": "Floor-level worm's-eye angle tilting steeply upward toward ceiling",
        "in_art_cue": "glow_outline_or_speed",
        "camera": "Ground-level worm's-eye angle empowering towering threats or looming architecture.",
    },
    {
        "shot": "profile_90_closeup",
        "shot_size": "closeup",
        "camera_position": "Tight 90-degree side profile close-up capturing sharp inner emotion",
        "in_art_cue": "sweat_or_exclamation",
        "camera": "90-degree side profile close-up emphasizing quiet dread, grief, or realization.",
    },
    {
        "shot": "thought_bubble_cutaway",
        "shot_size": "medium",
        "camera_position": "3/4 low waist-up angle leaving upper canvas open for glowing thought cloud",
        "in_art_cue": "thought_bubble_white_arrow",
        "camera": "Subject in lower 3/4 frame while a clear visual thought cutaway floats above.",
    },
    {
        "shot": "dutch_tilt_action",
        "shot_size": "wide",
        "camera_position": "Dynamic 15-degree Dutch-tilt diagonal action angle from low right corner",
        "in_art_cue": "ink_slash_impact_lines",
        "camera": "Tilted diagonal action shot capturing decisive collision, fracture, or turning point.",
    },
    {
        "shot": "foreground_peek_depth",
        "shot_size": "medium",
        "camera_position": "Deep-focus peek past extreme foreground object/bars/doorframe",
        "in_art_cue": "subtle_rim_glow",
        "camera": "Foreground-framed depth shot peeking past vertical blinds, iron bars, or crowd shoulder.",
    },
    {
        "shot": "reverse_wide_aftermath",
        "shot_size": "wide",
        "camera_position": "Low wide rear angle watching aftermath unfold into far background",
        "in_art_cue": "dust_or_shadow_carryover",
        "camera": "Wide rear-facing pullback emphasizing quiet emotional aftermath and empty space.",
    },
]

ANTI_TRIPOD_RULES = [
    "STRICTLY ZERO IMAGE REUSE (1 CUT = 1 UNIQUE SCENE): Never repeat any scene_NNN.png across different cuts — no boomerang loops or Shot-Reverse-Shot recycling of already-shown images.",
    "NEVER pass a single-angle empty room photo as a persistent image reference across shots — it locks the virtual camera onto one static tripod!",
    "Anchor ONLY Character Sheets on plain neutral backdrops (and Hero Prop sheet used ONLY on the <=35% explicit prop-focus frames).",
    "EVERY consecutive cut MUST change camera direction/height AND rotate visual intent (Action -> Reaction -> Cutaway -> Metaphor -> Scale Contrast).",
    "Never keep the same shot size (Wide / Medium / Close-up / Macro) for more than 2 frames in a row.",
]

PLAYBOOK = {
    "visual_spec": {
        "quality_default": "2k",
        "resolution": "1440x2560",
        "fps": 60,
        "default_output_dir": "/sdcard/Download/ShortVideos",
        "encoding_profile": "H.264 High@L5.1 yuv420p + BT.709 + AAC 48kHz Stereo (mobile player safe)",
        "background": "#000000",
        "top_header_box": {
            "y_range": [296, 515],
            "font_size": 96,
            "colors": ["WHITE", "YELLOW"],
            "casing": "Title Case (mixed capital + small letters; never ALL CAPS)",
        },
        "flow_image_model": "Nano Banana 2.1",
        "center_comic_box": {
            "aspect_ratio": "3:4",
            "panel_size_2k": "1440x1920",
            "y_2k": 414,
            "border_px": 0,
            "display_mode": "subtle_drift",
            "effects": "panel-only smooth 1.05x micro-drift (zero zoom/pan distortion, zero white flash, zero overlays)",
            "target_frame_duration_sec": "1.2-2.5 (1.65 target, >=0.90 floor)",
        },
        "bottom_caption_box": {
            "y_2k": 2077,
            "wm_y_2k": 2207,
            "font_size": 72,
            "chunk_words": "1-3",
            "active_color": "YELLOW",
            "inactive_color": "WHITE",
            "pill_box": False,
        },
    },
    "niche_lock": NICHE_LOCK,
    "director_planning_framework": {
        "modes": DIRECTOR_MODES,
        "hero_prop_discipline": HERO_PROP_DISCIPLINE_RULES,
    },
    "continuity_architecture": [
        "1. Lock strictly to 'What If Scenarios' (NO psychology, NO self-help moralizing, NO unrelated side topics).",
        "2. Write a Film Director Beat Sheet FIRST: map every phrase into Literal Action, Kuleshov Reaction, Insert Cutaway, Metaphorical Symbol, or Scale Contrast — NEVER spam one trigger prop in every frame.",
        "3. Strictly generate 100% unique renders per cut (1 cut = 1 unique scene_NNN.png) — NEVER repeat or ping-pong any frame twice anywhere in the timeline.",
        "4. Enforce the <=35% Hero-Prop Cap and escalate Act 3 strictly within the scenario's 2nd/3rd-order chain reaction.",
        "5. Lock at most 2-3 World Bibles (compass walls North/East/South/West, floor, lighting, palette) without passing a static single-angle room photo.",
        "6. Rotate a 360-degree virtual camera on every 1.2s-2.5s cut (Low Side Wide -> OTS -> 90° Top-Down -> 180° Reverse -> POV -> Macro -> Worm's-Eye -> Side Profile -> Dutch Action -> Rear Aftermath).",
        "7. Draw storytelling cues INSIDE the artwork (white arrows, ?, !!, shadow bars, cracked glass, ink streaks) — zero post-processing video FX.",
    ],
    "anti_tripod_rules": ANTI_TRIPOD_RULES,
    "shot_progression_ladder": SHOT_PROGRESSION_LADDER,
    "script_formula_4_acts": [
        "High-Retention Sweet Spot (38-46s / ~115-145w peak; flexible 28-55s): Single-protagonist domino timeline centered directly on 'Aap' (2nd-person viewer — zero arbitrary character names) — NEVER a confusing 5-stat list of facts.",
        "Cognitive Load Cap (MAX 2 Stats): Use at most 1-2 jaw-dropping real numbers to anchor stakes; tell the rest through 1 unbroken Hour-1 -> Day-1 -> Day-7 visual chain.",
        "Simple Everyday Bolchal Hindi (7-Year-Old Test): Zero school textbook jargon or heavy bookish words. Talk like a friend explaining at a chai stall — swap complex terms ('telomeres', 'compound interest', 'macroeconomics', 'kanooni') with crystal-clear daily words ('body ki ghadi', 'paise par paisa', 'paisa aur kaam', 'sarkari rok').",
        "Working Memory Syntax (<=14 words/sentence, ideal 6-12 words): Keep spoken clauses crisp; avoid stacked commas and 'And... And...' factual lists.",
        "Stage 1 (0-3s — Trigger + Expressive Face + Instant Personal Hit): Frame 1 MUST show a medium-close expressive human face reacting to Minute-1 stakes (<=17% IG skipRate) with non-repeating Top Header vs Spoken Hook (0 greetings, 0 invented character names).",
        "Stage 2 (3-9s — Obvious Myth Flip): Acknowledge what viewers expect first, then shatter it with the immediate daily-life domino inside 9 seconds.",
        "Stage 3 (9-36s — Unbroken Domino + Relatable Indian Mirror): Link every consequence directly ('Isliye -> Tabhi -> Par') + include >=1 hyper-relatable home/chai/padosi/phone scene for organic Likes & DM Shares.",
        "Stage 4 (36-46s — No-CTA Split-Path Debate Loop): Close with a 2-option ego choice ('A chahiye ya B?') looping cleanly back to Frame 1 — drives Comments & Follows without saying 'Like/Subscribe karo'.",
    ],
    "seamless_loop_rules": [
        "Peak-End First: Satisfy the central question before looping — avoid frustrating incomplete mid-sentence cuts ('...yeh hai ki') with no payoff.",
        "Infinite Loop Callback: Follow the final punchline with a brief conceptual callback ('...par phir socho', '...aur isi ek sawal se...') that echoes Frame 1 smoothly for instant replays.",
        "Prosody & Audio: Preserve 0.25s-0.32s dramatic beat pauses on reveals/twists, tighten dead silences >0.25s, apply brief 0.16s BGM vacuum dips before major twists, and keep Visual Loop Continuity between last keyframe and Scene 1.",
    ],
    "retention_targets": {
        "ideal_shorts_duration_sec": "28-55s sweet spot (flexible 25-66s / 75-190 spoken words — crisp completion focus)",
        "max_sentence_words": 14,
        "language_clarity_rule": "Simple everyday Bolchal Hindi/Hinglish (7-year-old clarity, zero textbook jargon)",
        "viewed_vs_swiped_away": ">= 70% viewed (viral territory via 0-2s motion + 3:4 screen dominance + hook SFX)",
        "average_percentage_viewed": ">= 80-100%+ on tight 28-55s conceptual-loop Shorts",
        "visual_cut_cadence_sec": "1.2s-2.5s medium comprehension pacing (1.65s target, ~1.3s in first 3s hook, >=0.90s floor)",
        "reveal_beat_pause_sec": "0.25s-0.32s dramatic pause + 0.16s BGM vacuum dip on major twists",
        "max_dead_air_sec": 0.25,
    },
    "monetization_safety_rules": [
        "Use 18-38 director-planned 360-degree 3:4 keyframes (1.2s-2.5s readable pacing) WITH subtle panel-only micro-motion (subtle_drift) so visuals never trigger YouTube's dead-still slideshow / Inauthentic Content rejection.",
        "Pass the 10-Video Diversity Test: rotate layout_theme, caption_style, bgm_mood, narrative_mode, and title structure automatically across consecutive videos.",
        "Never paraphrase competitor transcripts (Reused Content risk); write from fresh independent facts/angles and check with shortvideo_audit_channel_compliance.",
        "Use expressive varied neural or human voiceover + Voice EQ/SFX/BGM ducking; maintain paid Cartesia Pro ($5/mo+) commercial license when monetizing.",
        "Stylized 2D cartoon comics typically do not require YouTube's realistic AI disclosure box, but always disclose realistic synthetic people/events.",
    ],
    "packaging_and_seo_rules": [
        "Start every video with shortvideo_find_whatif_topics (mode='auto') to pick the #1 Trending-Hybrid, Evergreen, or Outlier topic and avoid repeating past projects.",
        "Test 5 opening hook options against the 21 bilingual EN/Hinglish Hook Formulas via shortvideo_score_opening_hooks before recording.",
        "Lint Video Title + Top Header together via shortvideo_check_title_and_hook_fit so the title fits mobile feeds (<=40 chars) and does NOT copy-paste the Top Header words verbatim.",
        "Audit full script before TTS via shortvideo_score_narration_script (28-55s tight high-retention sweet spot / flex 25-66s, simple 7-year-old Hindi, <=14w/sentence, re-hooks & infinite loop).",
        "Put the primary search keyword phrase cleanly inside the first 2 lines of the YouTube/Reel description; keep tags focused and <=15 disambiguation terms.",
        "Post-publish: when user confirms uploading across Instagram, YouTube, and Facebook, IMMEDIATELY call shortvideo_mark_video_published to commit registry/published_videos.json with [skip ci] (never bumping version) so future sessions & fresh installs never repeat published topics; also analyze retention.csv via shortvideo_analyze_retention_csv.",
    ],
    "autonomous_autopilot_pipeline": [
        "HARDCORE WEB RESEARCH RULE: NEVER write any script from AI model memory alone. Before scripting, run BOTH the agent's native web search tool (search_web/WebSearch) AND shortvideo_research_topic_web (min_sources>=50), anchoring to TODAY's date, reading full web pages, prioritizing recent 7d/30d sources for changeable facts, and verifying consensus across >=2 independent authoritative domains.",
        "Case A (User gives exact topic): Pass topic=... into shortvideo_find_whatif_topics to run 50+ source TODAY-dated research & duplicate warning; never silently swap user's topic.",
        "Case B (User gives NO topic): Run shortvideo_find_whatif_topics(mode='auto') — picks #1 fresh Trending-Hybrid/Evergreen/Outlier topic skipping history + runs 50+ source deep research on the winner.",
        "Case C (User asks for 10-20 suggestions): Run shortvideo_find_whatif_topics(count=15 or 20) returning MMR-diversified calibrated scores (S/A/B tiers, zero published duplicates).",
        "Stage 1 — Iterative 50+ Source Fact-Check + Script Loop: Write crisp 28-55s (flexible 25-66s, <=14w/sentence, simple everyday Hindi) ABT script with 0-2s pattern-interrupt hook & infinite conceptual loop using ONLY verified consensus facts, then loop shortvideo_fact_check_narration_script (min_sources=50 multi-domain consensus + freshness + retention gate) Check->Fix->Re-Check until loop_status == 'APPROVED_FINAL'.",
        "Stage 2 — Rohan Hindi Sonic-3.6 Voiceover: Run shortvideo_generate_voiceover_audio (voice_id=DEFAULT_ROHAN_VOICE_ID, model_id='sonic-3.6', continuous natural punctuation, NO English emotion tags on Hindi) for crisp aligned phrases JSON.",
        "Stage 3 — Director Beat Sheet: Plan 1.2s-2.5s unique 360-degree keyframes via shortvideo_plan_scene_storyboard.",
        "Stage 4 — Visual Generation & Clean Sync: Run shortvideo_build_flow_image_prompts(image_model='Nano Banana 2.1') -> Google Flow ('Nano Banana 2.1', aspect_ratio='3:4' ONLY) -> shortvideo_import_flow_scene_images(clean_corner_badge=True).",
        "Stage 5 — Auto-Preset Project Config, Audit & Render: shortvideo_create_project_config(auto) -> shortvideo_validate_project_config -> shortvideo_audit_channel_compliance -> shortvideo_render_mp4_video (auto-locks topic locally as 'rendered').",
        "Stage 6 — Post-Upload Publish Memory Sync: As soon as user confirms uploading the video (across Instagram, YouTube & Facebook), call shortvideo_mark_video_published to lock status='published' into registry/published_videos.json + /sdcard mirror and git push with [skip ci] (zero VERSION bump).",
    ],
    "cartesia_sonic3_voice_rules": [
        "Always use Hindi Rohan ('4877b818-c7fe-4c89-b1cf-eadf8e23da72') with model_id='sonic-3.6' in continuous full-script mode so vocal prosody and Hindi diction stay sharp across all ~40-70s sentences.",
        "Write clean natural punctuation (., ?, !, —, ...) and simple spoken Hindi/Hinglish words — NEVER stuff commas or textbook tongue-twister terms.",
        "NEVER inject English-only <emotion> or generation-splitting <break> SSML tags onto Hindi (language='hi') transcripts — Cartesia officially documents emotion tags for English only, and mid-stream tags cause slurred Hindi pronunciation.",
    ],
    "hook_formulas_count": 21,
    "strict_2d_prefix": STRICT_2D_PREFIX,
    "strict_2d_negative": STRICT_2D_NEGATIVE,
    "master_style_lock": MASTER_STYLE_LOCK,
    "continuity_prompt_suffix": CONTINUITY_PROMPT_SUFFIX,
    "owner_rules_file": str(RULES_FILE),
    "supported_emojis": "All Google Noto Color Emojis (512px official Noto PNGs + NotoColorEmoji fallback, bundled + auto-cached)",
    "recurring_mascot": DEFAULT_MASCOT_LOOK,
}


_SYNC_LEAD_SEC = 0.033  # 1 frame @ 30fps perceptual lead (avoids audio-before-visual lag per PMC3314884)
_MIN_FIXATION_SEC = 0.900  # 900ms comprehension floor: clears 200-500ms Attentional Blink + P300 + 3-4 eye fixations
_EXPLICIT_TRIGGER_FLOOR_SEC = 0.450  # Allowed only when user explicitly passes rapid-list --trigger words or fast --frame-sec
_HOOK_PACING_END_SEC = 3.0  # Opening 0-3s hook slightly brisker (~1.3s) while main story holds 1.5s-2.5s medium pacing


def _snap_30fps(t: float) -> float:
    return round(round(float(t) * 30.0) / 30.0, 3)


def _is_speakable_token(tok: str) -> bool:
    return bool(re.search(r"[A-Za-z0-9\u0900-\u097F]", str(tok or "")))


def _estimate_words_for_phrase(text: str, start: float, end: float) -> list[dict]:
    """Build proportional fallback word timings when native Cartesia/Whisper/RMS words are absent."""
    from .audio_analysis import _word_spoken_weight

    tokens = [w for w in text.split() if _is_speakable_token(w)]
    if not tokens:
        return []
    weights = [_word_spoken_weight(w) for w in tokens]
    tot = max(0.001, sum(weights))
    dur = max(0.08, end - start)
    cur = start
    out = []
    for tok, wt in zip(tokens, weights):
        wd = dur * (wt / tot)
        out.append({"word": tok, "start": round(cur, 3), "end": round(cur + wd, 3)})
        cur += wd
    return out


def _word_objects_in_window(word_timings: list[dict], f_start: float, f_end: float) -> list[dict]:
    """Return 3-digit ms {word, start, end, duration_ms} entries spoken inside [f_start, f_end]."""
    if not word_timings:
        return []
    picked = []
    for wt in word_timings:
        st = round(float(wt["start"]), 3)
        en = round(max(st + 0.02, float(wt["end"])), 3)
        w_mid = (st + en) * 0.5
        if f_start - 0.04 <= w_mid <= f_end + 0.02:
            picked.append({
                "word": str(wt["word"]),
                "start": st,
                "end": en,
                "duration_ms": max(1, int(round((en - st) * 1000))),
            })
    if picked:
        return picked
    best = min(word_timings, key=lambda wt: abs(((float(wt["start"]) + float(wt["end"])) * 0.5) - (f_start + f_end) * 0.5))
    st = round(float(best["start"]), 3)
    en = round(max(st + 0.02, float(best["end"])), 3)
    return [{"word": str(best["word"]), "start": st, "end": en, "duration_ms": max(1, int(round((en - st) * 1000)))}]


def _slice_phrase_for_frame(text: str, frame_idx: int, total_frames: int) -> str:
    """Return the approximate spoken sub-clause slice for a frame inside a multi-cut phrase."""
    words = text.split()
    if total_frames <= 1 or len(words) <= 2:
        return text
    start_w = int((frame_idx * len(words)) / total_frames)
    end_w = int(((frame_idx + 1) * len(words)) / total_frames)
    if end_w <= start_w:
        end_w = min(len(words), start_w + 1)
    ctx_start = max(0, start_w - (1 if start_w > 0 else 0))
    ctx_end = min(len(words), end_w + (1 if end_w < len(words) else 0))
    return " ".join(words[ctx_start:ctx_end])


def _split_span_on_triggers(
    span_start: float,
    span_end: float,
    ph: dict,
    frame_step: float,
    explicit_triggers: list[str] | None = None,
) -> list[dict]:
    """Partition [span_start, span_end] on trigger-word onsets using research-backed medium comprehension pacing."""
    from .visual_triggers import extract_visual_triggers

    p_start = float(ph["start"])
    p_end = max(p_start + 0.05, float(ph["end"]))
    raw_words = ph.get("words")
    tokens = [w for w in str(ph["text"]).split() if _is_speakable_token(w)]
    if isinstance(raw_words, list) and len(raw_words) == len(tokens) and len(tokens) > 0:
        word_timings = [
            {"word": str(w.get("word", tok)), "start": float(w["start"]), "end": float(w["end"])}
            for w, tok in zip(raw_words, tokens)
        ]
    else:
        word_timings = _estimate_words_for_phrase(ph["text"], p_start, p_end)

    triggers = extract_visual_triggers(ph["text"], word_timings, explicit_triggers=explicit_triggers)

    # Opening 0-3s hook is ~20% brisker (~1.3s) than main story (~1.65s-2.2s); honor explicit rapid triggers or custom fast frame_step
    local_step = max(1.0, frame_step * 0.80) if (span_start < _HOOK_PACING_END_SEC and frame_step >= 1.1) else frame_step
    min_hold = _MIN_FIXATION_SEC if local_step >= 0.90 else max(0.300, local_step * 0.60)
    explicit_floor = _EXPLICIT_TRIGGER_FLOOR_SEC if local_step >= 0.90 else min_hold

    # First slot starts cleanly at span_start; inherit any immediate opening trigger within min_hold
    opening_trig = (
        triggers[0]
        if triggers and triggers[0].get("start") is not None and (float(triggers[0]["start"]) - span_start) < min_hold
        else None
    )
    anchors: list[tuple[float, dict | None]] = [(span_start, opening_trig)]

    for trig in triggers:
        if opening_trig is not None and trig is opening_trig:
            continue
        if trig.get("start") is None:
            continue
        t_onset = float(trig["start"])
        cut_t = _snap_30fps(max(span_start, t_onset - _SYNC_LEAD_SEC))
        prev_cut = anchors[-1][0]
        req_floor = explicit_floor if trig.get("category") == "explicit_trigger" else min_hold
        if (cut_t - prev_cut) >= req_floor and (span_end - cut_t) >= req_floor:
            anchors.append((cut_t, trig))

    # Build segments from trigger anchors, subdividing any overly long hold (<=2.40s cap in medium mode) cleanly on word edges
    max_single_hold = min(2.40, max(2.10, local_step * 1.45)) if local_step >= 0.90 else max(0.88, local_step * 1.45)
    raw_segments: list[dict] = []
    for ai, (seg_start, trig_meta) in enumerate(anchors):
        seg_end = anchors[ai + 1][0] if ai < len(anchors) - 1 else span_end
        sub_dur = seg_end - seg_start
        if sub_dur <= max_single_hold or sub_dur < min_hold * 2:
            raw_segments.append({"start": seg_start, "end": seg_end, "trigger": trig_meta})
            continue

        n_sub = max(2, int(round(sub_dur / local_step)))
        while (sub_dur / n_sub) > max_single_hold and n_sub < 20:
            n_sub += 1
        while n_sub > 1 and (sub_dur / n_sub) < min_hold:
            n_sub -= 1

        step = sub_dur / n_sub
        prev_t = seg_start
        for k in range(n_sub):
            if k == n_sub - 1:
                cur_end = seg_end
            else:
                ideal = seg_start + (k + 1) * step
                # Snap intermediate cut to closest word boundary if valid inside comprehension floor
                best_wb = min(
                    (float(wt["start"]) for wt in word_timings),
                    key=lambda wt_s: abs(wt_s - ideal),
                    default=ideal,
                )
                cand = _snap_30fps(best_wb - _SYNC_LEAD_SEC) if abs(best_wb - ideal) <= 0.25 else _snap_30fps(ideal)
                if (cand - prev_t) >= min_hold and (seg_end - cand) >= min_hold:
                    cur_end = cand
                else:
                    cur_end = _snap_30fps(ideal)
            if cur_end <= prev_t + 0.05:
                continue
            raw_segments.append({
                "start": prev_t,
                "end": cur_end,
                "trigger": trig_meta if k == 0 else None,
            })
            prev_t = cur_end

    # Populate spoken_text strictly matching words inside each segment window
    out_slots: list[dict] = []
    for k, seg in enumerate(raw_segments):
        fs = round(float(seg["start"]), 3)
        fe = round(float(seg["end"]), 3)
        trig = seg["trigger"]
        spoken_words = _word_objects_in_window(word_timings, fs, fe)
        spoken_slice = " ".join(w["word"] for w in spoken_words) if spoken_words else _slice_phrase_for_frame(ph["text"], k, max(1, len(raw_segments)))
        out_slots.append({
            "start": fs,
            "end": fe,
            "spoken_text": spoken_slice,
            "word_timings": spoken_words,
            "trigger_word": trig["display"] if trig else None,
            "trigger_category": trig["category"] if trig else None,
            "trigger_time": trig["start"] if trig else None,
        })
    return out_slots


def _subdivide_speech_spans(
    speech_segments: list[dict],
    target_frame_sec: float = 1.65,
    phrases: list[dict] | None = None,
    total_duration: float | None = None,
    explicit_triggers: list[str] | None = None,
) -> tuple[float, list[dict], list[dict]]:
    """Subdivide strictly within each phrase/speech span, locking cuts to trigger onsets at medium pacing."""
    frame_step = max(0.45, min(3.0, float(target_frame_sec)))

    if phrases:
        sorted_phrases = []
        for p in sorted(phrases, key=lambda it: float(it["start"])):
            entry = {
                "start": round(float(p["start"]), 3),
                "end": round(max(float(p["start"]) + 0.05, float(p["end"])), 3),
                "text": str(p.get("text", "")).strip() or "Spoken line",
            }
            if isinstance(p.get("words"), list) and p["words"]:
                entry["words"] = p["words"]
            sorted_phrases.append(entry)

        # Ensure consecutive phrases never overlap so scenes stay cleanly inside their own phrase
        for i in range(1, len(sorted_phrases)):
            prev_end = sorted_phrases[i - 1]["end"]
            if sorted_phrases[i]["start"] < prev_end:
                sorted_phrases[i]["start"] = round(prev_end, 3)
            if sorted_phrases[i]["end"] <= sorted_phrases[i]["start"]:
                sorted_phrases[i]["end"] = round(sorted_phrases[i]["start"] + 0.12, 3)

        max_phrase_end = max(float(p["end"]) for p in sorted_phrases)
        resolved_dur = max(float(total_duration or 0.0), max_phrase_end)

        slots = []
        scene_num = 1
        for idx, ph in enumerate(sorted_phrases):
            p_start = float(ph["start"])
            span_start = 0.0 if idx == 0 else p_start
            span_end = (
                float(sorted_phrases[idx + 1]["start"])
                if idx < len(sorted_phrases) - 1
                else resolved_dur
            )
            seg_slots = _split_span_on_triggers(span_start, span_end, ph, frame_step, explicit_triggers=explicit_triggers)
            for s in seg_slots:
                slots.append({
                    "index": scene_num,
                    "file": f"scene_{scene_num:03d}.png",
                    "start": s["start"],
                    "end": s["end"],
                    "phrase_index": idx + 1,
                    "spoken_phrase": ph["text"],
                    "spoken_text": s["spoken_text"],
                    "word_timings": s.get("word_timings", []),
                    "trigger_word": s["trigger_word"],
                    "trigger_category": s["trigger_category"],
                    "trigger_time": s["trigger_time"],
                })
                scene_num += 1

        # Guard against short sub-800ms inter-phrase flash cuts in automatic Shorts pacing (>=10s videos, unless explicit rapid triggers given)
        if not explicit_triggers and frame_step >= 1.1 and resolved_dur >= 10.0 and len(slots) >= 2:
            merged_slots: list[dict] = []
            for sl in slots:
                cur_dur = round(float(sl["end"]) - float(sl["start"]), 3)
                if merged_slots and cur_dur < 0.80:
                    prev_sl = merged_slots[-1]
                    prev_sl["end"] = sl["end"]
                    prev_sl["spoken_text"] = f"{prev_sl['spoken_text']} {sl['spoken_text']}".strip()
                    prev_sl["word_timings"] = list(prev_sl.get("word_timings") or []) + list(sl.get("word_timings") or [])
                    if not prev_sl.get("trigger_word") and sl.get("trigger_word"):
                        prev_sl["trigger_word"] = sl["trigger_word"]
                        prev_sl["trigger_category"] = sl["trigger_category"]
                        prev_sl["trigger_time"] = sl["trigger_time"]
                else:
                    merged_slots.append(dict(sl))
            if len(merged_slots) >= 2 and (float(merged_slots[0]["end"]) - float(merged_slots[0]["start"])) < 0.80:
                merged_slots[1]["start"] = merged_slots[0]["start"]
                merged_slots[1]["spoken_text"] = f"{merged_slots[0]['spoken_text']} {merged_slots[1]['spoken_text']}".strip()
                merged_slots[1]["word_timings"] = list(merged_slots[0].get("word_timings") or []) + list(merged_slots[1].get("word_timings") or [])
                merged_slots.pop(0)
            for new_idx, ms in enumerate(merged_slots, start=1):
                ms["index"] = new_idx
                ms["file"] = f"scene_{new_idx:03d}.png"
            slots = merged_slots

        return round(resolved_dur, 3), slots, sorted_phrases

    segments = speech_segments or [{"start": 0.0, "end": 1.8}]
    resolved_dur = max(float(total_duration or 0.0), max(float(seg["end"]) for seg in segments))

    slots = []
    out_phrases = []
    scene_num = 1

    for idx, seg in enumerate(segments):
        p_start = float(seg["start"])
        p_end = float(seg["end"])
        span_start = 0.0 if idx == 0 else p_start
        span_end = float(segments[idx + 1]["start"]) if idx < len(segments) - 1 else resolved_dur
        span_dur = max(0.90, span_end - span_start)

        n_frames = max(1, int(round(span_dur / frame_step)))
        while n_frames < 20 and (span_dur / n_frames) > 2.40 and frame_step >= 1.1:
            n_frames += 1
        while n_frames > 1 and (span_dur / n_frames) < 0.90:
            n_frames -= 1
        # Avoid monotonous identical cuts (e.g., 1.695s on every frame) when phrase timings are absent
        rhythm_pattern = (0.88, 1.12, 0.94, 1.06) if (frame_step >= 1.1 and n_frames >= 2) else (1.0,)
        weights = [rhythm_pattern[(idx + k) % len(rhythm_pattern)] for k in range(n_frames)]
        wt_sum = max(0.001, sum(weights))
        cur_t = span_start
        for k, wt in enumerate(weights):
            f_start = cur_t
            f_end = span_end if k == n_frames - 1 else min(span_end, f_start + span_dur * (wt / wt_sum))
            cur_t = f_end
            slots.append({
                "index": scene_num,
                "file": f"scene_{scene_num:03d}.png",
                "start": round(f_start, 3),
                "end": round(f_end, 3),
                "phrase_index": idx + 1,
                "spoken_phrase": f"Phrase {idx + 1} text here",
                "spoken_text": f"Phrase {idx + 1} text here",
            })
            scene_num += 1

        out_phrases.append({
            "start": round(p_start, 3),
            "end": round(p_end, 3),
            "text": f"Phrase {idx + 1} text here",
        })

    return round(resolved_dur, 3), slots, out_phrases


# Director intent rhythm per world stage: avoids consecutive hero-prop spam
_STORY_INTENT_CYCLE = [
    ("LITERAL_ACTION", True),
    ("REACTION_SHOT", False),
    ("INSERT_CUTAWAY", False),
    ("LITERAL_ACTION", False),
    ("METAPHORICAL_SYMBOL", False),
    ("CONTRAST_SCALE", False),
    ("REACTION_SHOT", False),
    ("LITERAL_ACTION", True),
    ("INSERT_CUTAWAY", False),
    ("METAPHORICAL_SYMBOL", False),
]

_FALLOUT_ACT3_CYCLE = [
    ("CONTRAST_SCALE", False),       # Macro What-If chain reaction (zero preachy moralizing!)
    ("INSERT_CUTAWAY", False),
    ("REACTION_SHOT", False),
    ("LITERAL_ACTION", False),
    ("METAPHORICAL_SYMBOL", False),
]


def build_continuity_plan(
    speech_segments: list[dict],
    worlds: list[str] | None = None,
    target_frame_sec: float = 1.65,
    phrases: list[dict] | None = None,
    total_duration: float | None = None,
    anchors: list[dict] | None = None,
    narrative_mode: str = "auto",
    seed_text: str | None = None,
    explicit_triggers: list[str] | None = None,
    word_vtt_path: str | None = None,
    word_timestamp_source: str | None = None,
) -> dict:
    """Create a phrase- and trigger-locked film-director shot list with 5 modes, 3-bucket refs, and 360° angles."""
    from .channel_compliance_audit import NARRATIVE_MODES, choose_varied_presets

    resolved_duration, slots, aligned_phrases = _subdivide_speech_spans(
        speech_segments,
        target_frame_sec=target_frame_sec,
        phrases=phrases,
        total_duration=total_duration,
        explicit_triggers=explicit_triggers,
    )
    resolved_seed = seed_text or " ".join(str(p.get("text", "")) for p in aligned_phrases[:3]) or "SochWhatIf"
    chosen_narr = (
        narrative_mode
        if narrative_mode in NARRATIVE_MODES
        else choose_varied_presets(resolved_seed, narrative_mode="auto")["narrative_mode"]
    )
    narr_cfg = NARRATIVE_MODES[chosen_narr]
    act2_frac, act3_frac = narr_cfg["act_splits"]
    ladder_base = int(narr_cfg["ladder_offset"])
    intent_base = int(narr_cfg["intent_offset"])

    subject_handles = []
    prop_handles = []
    style_handles = []
    for item in anchors or []:
        h = str(item.get("handle", "")).strip().lstrip("@")
        k = str(item.get("kind", "character")).strip().lower()
        if not h:
            continue
        if k == "prop":
            prop_handles.append(h)
        elif k == "style":
            style_handles.append(h)
        elif k in ("character", "subject"):
            subject_handles.append(h)
    world_names = [w.strip() for w in (worlds or []) if w and w.strip()]
    if not world_names:
        world_names = [
            "World 1 Bible: Baseline Reality & What-If Trigger Point (locked palette, fixed 360-degree geography)",
            "World 2 Bible: Immediate 1st-Order Domino Fallout (first shockwaves, reactions & direct consequences)",
            "World 3 Bible: Macro 2nd/3rd-Order Alternate Timeline (wider systemic consequences & timeline contrast)",
        ]
    world_names = world_names[:3]

    keyframes = []
    n_worlds = len(world_names)
    prev_world = None
    ladder_idx = ladder_base
    mode_lookup = {m["mode"]: m for m in DIRECTOR_MODES}

    for pos, slot in enumerate(slots):
        frac = slot["start"] / max(0.001, resolved_duration)
        if n_worlds == 1:
            w_idx = 0
        elif n_worlds == 2:
            w_idx = 0 if frac < act3_frac else 1
        else:
            w_idx = 0 if frac < act2_frac else (1 if frac < act3_frac else 2)

        world_label = world_names[w_idx]
        is_world_entry = pos == 0 or prev_world != world_label
        is_final_act = (n_worlds == 1 and frac >= act3_frac) or (n_worlds >= 2 and w_idx == n_worlds - 1)

        if pos == 0:
            # 0-1.3s scroll-stop guard: always anchor Scene 1 on an expressive human reaction face + immediate trigger
            ladder = {
                "shot": "hook_closeup_reaction",
                "shot_size": "medium",
                "camera_position": "Eye-level medium-close facing the protagonist's expressive face & foreground trigger",
                "in_art_cue": "none",
                "camera": (
                    "SCENE-1 SCROLL-STOP HOOK (0-1.3s): Frame human protagonist in medium-close eye-level with vivid "
                    "high-arousal expression (shock, disbelief, urgency, or excitement) directly confronting the scenario trigger "
                    "— NEVER start with tiny distant crowds or lifeless object-only frames."
                ),
            }
            ladder_idx = ladder_base + 1
        elif is_world_entry:
            ladder = SHOT_PROGRESSION_LADDER[(ladder_base + pos) % len(SHOT_PROGRESSION_LADDER)]
            if keyframes and ladder["shot"] == keyframes[-1]["shot_type"]:
                ladder = SHOT_PROGRESSION_LADDER[(ladder_base + pos + 1) % len(SHOT_PROGRESSION_LADDER)]
            ladder_idx = ladder_base + pos + 1
        else:
            ladder = SHOT_PROGRESSION_LADDER[ladder_idx % len(SHOT_PROGRESSION_LADDER)]
            if ladder["shot"] == keyframes[-1]["shot_type"]:
                ladder_idx += 1
                ladder = SHOT_PROGRESSION_LADDER[ladder_idx % len(SHOT_PROGRESSION_LADDER)]
            ladder_idx += 1

        if is_final_act:
            intent_name, include_prop = _FALLOUT_ACT3_CYCLE[(pos + intent_base) % len(_FALLOUT_ACT3_CYCLE)]
            if pos == len(slots) - 1:
                intent_name, include_prop = "CONTRAST_SCALE", False
        else:
            intent_name, include_prop = _STORY_INTENT_CYCLE[(pos + intent_base) % len(_STORY_INTENT_CYCLE)]
            if keyframes and keyframes[-1]["include_hero_prop"]:
                include_prop = False
            if is_world_entry:
                intent_name = "CONTRAST_SCALE" if pos > 0 else "LITERAL_ACTION"

        mode_meta = mode_lookup[intent_name]
        prop_directive = (
            "Hero scenario object is active focal point here."
            if include_prop
            else (
                "STRICTLY OMIT the initial trigger prop as scale widens — show 2nd/3rd-order What-If fallout (crowds, maps, systems, alternate-timeline consequence; ZERO psychology or moralizing)."
                if is_final_act
                else "STRICTLY OMIT the main hero prop — depict character reaction, spoken cutaway detail, or domino consequence instead."
            )
        )

        carryover = (
            f"Carry motif from {slots[pos - 1]['file']} via lighting contrast or wall shadow (no literal prop clone)."
            if pos > 0 and is_world_entry
            else None
        )

        spoken_lower = f"{slot['spoken_phrase']} {slot['spoken_text']}".lower()
        active_subs = [h for h in subject_handles if re.search(rf"\b{re.escape(h.lower())}\b", spoken_lower)]
        if include_prop and prop_handles:
            active_subs.extend(h for h in prop_handles if h not in active_subs)
        all_sub_pool = subject_handles + prop_handles
        forb_subs = [h for h in all_sub_pool if h not in active_subs]
        ref_lock_note = ""
        if active_subs or forb_subs:
            allowed_str = ", ".join(f"@{h}" for h in (active_subs + style_handles)) or "none"
            forb_str = ", ".join(f"@{h}" for h in forb_subs) or "none"
            ref_lock_note = f" ALLOWED REFS: [{allowed_str}] | FORBIDDEN IN THIS BEAT: [{forb_str}]."

        trig_w = slot.get("trigger_word")
        trig_t = slot.get("trigger_time")
        trig_cat = slot.get("trigger_category")
        visual_subject = (
            f"TRIGGER WORD '{trig_w}' ({trig_cat} @ {trig_t:.3f}s): Depict '{trig_w}' unmistakably while illustrating '{slot['spoken_text']}'"
            if trig_w and trig_t is not None
            else f"Illustrate ONLY the exact action/object spoken right now: '{slot['spoken_text']}'"
        )
        sync_lead_ms = int(round((float(slot["start"]) - float(trig_t)) * 1000)) if trig_t is not None else None
        strict_excl_parts = [
            "STRICT ANTI-DRIFT: Never add random animals or birds or unrequested camera props or toy figurines or unrelated clutter not explicitly named in SPOKEN NOW."
        ]
        if ladder["shot_size"] in ("macro", "closeup") or "eye" in ladder["shot"] or "profile" in ladder["shot"]:
            strict_excl_parts.append(
                "YOUTH CONSISTENCY ON CLOSE-UPS: match the young adult protagonist's smooth youthful skin — NEVER draw elderly wrinkles, crow's feet, or aged eye creases unless an older person is explicitly spoken."
            )
        if re.search(r"\b(?:bharat|india|finland|america|usa|japan|china|russia|delhi|mumbai|kolkata|london|paris|dubai)\b", spoken_lower):
            strict_excl_parts.append(
                "GEOGRAPHIC VISUAL ANCHOR: depict unmistakable regional map outline, recognizable landmark, or distinct local setting cues rather than a generic street/grid."
            )
        has_foreign_cue = bool(re.search(r"\b(?:finland|america|usa|japan|china|russia|london|paris|dubai|europe|european|tokyo|egypt)\b", spoken_lower))
        if not has_foreign_cue and (is_final_act or pos >= max(1, len(slots) - 4) or re.search(r"\b(?:bharat|india|delhi|mumbai|kolkata|ghar|chai|dukaan|bakery|family|padosi|office|school)\b", spoken_lower)):
            strict_excl_parts.append(
                "INDIAN SETTING & ETHNICITY LOCK: keep all characters authentically South Asian / Indian in everyday Indian homes, markets, bakeries, or offices — NEVER drift into Western/European faces, Caucasian crowds, or foreign street storefronts unless explicitly spoken."
            )
        strict_excl = " ".join(strict_excl_parts)

        keyframes.append({
            "file": slot["file"],
            "start": slot["start"],
            "end": slot["end"],
            "duration_sec": round(max(0.0, float(slot["end"]) - float(slot["start"])), 3),
            "phrase_index": slot["phrase_index"],
            "spoken_phrase": slot["spoken_phrase"],
            "spoken_text": slot["spoken_text"],
            "word_timings": slot.get("word_timings", []),
            "trigger_word": trig_w,
            "trigger_category": trig_cat,
            "trigger_time": trig_t,
            "sync_lead_ms": sync_lead_ms,
            "primary_visual_subject": visual_subject,
            "strict_exclusions": strict_excl,
            "world": world_label,
            "director_intent": intent_name,
            "subject_focus": mode_meta["subject_focus"],
            "include_hero_prop": include_prop,
            "subject_refs": active_subs,
            "style_refs": list(style_handles),
            "forbidden_refs": forb_subs,
            "prop_rule": prop_directive,
            "shot_type": ladder["shot"],
            "shot_size": ladder["shot_size"],
            "camera_position": ladder["camera_position"],
            "in_art_cue": "none" if is_world_entry else ladder["in_art_cue"],
            "camera_direction": ladder["camera"],
            "visual_refs_rule": (
                "Attach ONLY active subject_refs + style_refs; strictly exclude forbidden_refs and static room photos."
            ),
            "carryover_motif": carryover,
            "prompt_guidance": (
                f"{STRICT_2D_PREFIX}, edge-to-edge borderless portrait composition filling the entire 3:4 frame with zero outer frame. "
                + (
                    "SCENE-1 SCROLL-STOP HOOK (0-1.3s): Frame human protagonist in medium-close eye-level with vivid high-arousal emotion "
                    "(shock, disbelief, urgency, or excitement) directly confronting the scenario trigger — NEVER start with tiny distant crowds "
                    "or lifeless object-only frames. "
                    if pos == 0
                    else ""
                )
                + f"CAMERA & DIRECTOR DIRECTION: {ladder['shot']} ({ladder['camera_position']}), {intent_name} storytelling beat. "
                f"SCENE ACTION & LAYERING: {visual_subject} inside {world_label}; keep clean open upper-lower breathing space for safe readability. "
                f"{prop_directive} {ref_lock_note} {strict_excl} "
                f"{CONTINUITY_PROMPT_SUFFIX} Clean uncluttered comic art with zero speech bubbles, zero floating text, and zero borders ({STRICT_2D_NEGATIVE})."
            ),
        })
        prev_world = world_label

    prop_count = sum(1 for k in keyframes if k["include_hero_prop"])
    trig_count = sum(1 for k in keyframes if k.get("trigger_word"))
    intent_counts = {}
    for k in keyframes:
        intent_counts[k["director_intent"]] = intent_counts.get(k["director_intent"], 0) + 1

    return {
        "duration": resolved_duration,
        "narrative_mode": chosen_narr,
        "world_count": len(world_names),
        "worlds": world_names,
        "frame_count": len(keyframes),
        "trigger_locked_cuts": trig_count,
        "phrase_count": len(aligned_phrases),
        "phrase_sync_mode": "script_aligned" if phrases else "silence_detected",
        "word_timestamp_precision": "3-digit-ms",
        "word_timestamp_source": word_timestamp_source or ("phrase_words" if phrases else "silence_estimated"),
        "word_vtt_path": word_vtt_path,
        "director_summary": {
            "hero_prop_frames": prop_count,
            "hero_prop_ratio": round(prop_count / max(1, len(keyframes)), 3),
            "intent_breakdown": intent_counts,
        },
        "hero_prop_discipline_rules": HERO_PROP_DISCIPLINE_RULES,
        "anti_tripod_rules": ANTI_TRIPOD_RULES,
        "style_lock": MASTER_STYLE_LOCK,
        "continuity_suffix": CONTINUITY_PROMPT_SUFFIX,
        "aligned_phrases": aligned_phrases,
        "keyframes": keyframes,
    }


def build_project_scaffold(
    line1_text: str,
    line2_text: str,
    audio_path: str,
    scenes_dir: str,
    speech_segments: list[dict],
    watermark: str = DEFAULT_WATERMARK,
    target_frame_sec: float = 1.65,
    phrases: list[dict] | None = None,
    total_duration: float | None = None,
    voice_fx: str | dict | None = "auto",
    auto_sfx: bool = True,
    duck_bgm: bool = True,
    encoder: str = "auto",
    clean_ai_corner_badge: bool = True,
    bgm_path: str | None = None,
    layout_theme: str = "auto",
    caption_style: str = "auto",
    bgm_mood: str = "auto",
    narrative_mode: str = "auto",
    header_kicker: str | None = None,
    projects_dir: Path | None = None,
    motion_mode: str = "subtle_drift",
    quality: str = "2k",
    fps: int = 60,
    topic: str | None = None,
    canonical_key: str | None = None,
) -> dict:
    """Create a phrase-locked, anti-template project.json with auto-varied layouts, BGM moods, Voice EQ, and SFX."""
    from .channel_compliance_audit import NARRATIVE_MODES, choose_varied_presets
    from .google_flow_bridge import discover_timestamped_scenes
    from .video_renderer import _smart_title_case

    resolved_duration, slots, out_phrases = _subdivide_speech_spans(
        speech_segments,
        target_frame_sec=target_frame_sec,
        phrases=phrases,
        total_duration=total_duration,
    )

    scan_dir = projects_dir or Path(scenes_dir).resolve().parent.parent
    varied = choose_varied_presets(
        seed_text=f"{line1_text} {line2_text}",
        projects_dir=scan_dir,
        layout_theme=layout_theme,
        caption_style=caption_style,
        bgm_mood=bgm_mood,
        narrative_mode=narrative_mode,
        voice_fx=voice_fx if isinstance(voice_fx, str) else "clarity",
    )
    act_splits = NARRATIVE_MODES[varied["narrative_mode"]]["act_splits"]
    resolved_vfx = varied["voice_fx"] if isinstance(voice_fx, str) or voice_fx is None else voice_fx
    if voice_fx in ("none", ""):
        resolved_vfx = "none"

    stamped_scenes = discover_timestamped_scenes(Path(scenes_dir), resolved_duration)
    if stamped_scenes:
        scenes = stamped_scenes
    else:
        scenes = []
        for s in slots:
            sc_obj = {"file": s["file"], "start": s["start"], "end": s["end"]}
            if s.get("trigger_word"):
                sc_obj["trigger_word"] = s["trigger_word"]
                sc_obj["trigger_time"] = s["trigger_time"]
            scenes.append(sc_obj)

    hl_hex = resolve_topic_highlight_color(topic or f"{line1_text} {line2_text}")
    cfg = {
        "title_lines": [
            [{"text": _smart_title_case(line1_text), "color": "WHITE"}],
            [{"text": _smart_title_case(line2_text), "color": hl_hex}],
        ],
        "watermark": watermark,
        "layout_theme": varied["layout_theme"],
        "caption_style": varied["caption_style"],
        "bgm_mood": varied["bgm_mood"],
        "narrative_mode": varied["narrative_mode"],
        "audio_path": audio_path,
        "scenes_dir": scenes_dir,
        "duration": resolved_duration,
        "act_switches": [
            round(resolved_duration * act_splits[0], 2),
            round(resolved_duration * act_splits[1], 2),
        ],
        "bgm_volume": 0.68,
        "duck_bgm": bool(duck_bgm),
        "voice_fx": resolved_vfx or "none",
        "auto_sfx": bool(auto_sfx),
        "quality": str(quality or "2k").strip().lower(),
        "fps": max(24, min(60, int(fps or 60))),
        "crf": 18 if str(quality or "2k").strip().lower() in ("2k", "4k", "1080p_hq") else 22,
        "encoder": str(encoder or "auto"),
        "motion_mode": motion_mode if motion_mode in ("still", "subtle_drift") else "subtle_drift",
        "export_publish_bundle": True,
        "clean_ai_corner_badge": bool(clean_ai_corner_badge),
        "seamless_loop": True,
        "scenes": scenes,
        "phrases": out_phrases,
    }
    # Header kicker badges are intentionally omitted for a clean uncluttered top bar
    if topic:
        cfg["topic"] = topic.strip()
    if canonical_key:
        cfg["canonical_key"] = canonical_key.strip()
    if bgm_path:
        cfg["bgm_path"] = bgm_path
    return cfg
