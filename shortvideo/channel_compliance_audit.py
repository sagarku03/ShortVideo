"""Channel-level anti-template variation presets and YPP Reused/Inauthentic compliance audit."""

import hashlib
import json
import re
from pathlib import Path

LAYOUT_THEMES = {
    "cinema_dark": {
        "desc": "Pure black canvas (#000000), edge-to-edge full-width 3:4 artwork (75% height) with zero border, white & yellow headline.",
        "bg_rgb": (0, 0, 0),
        "text_rgb": (255, 255, 255),
        "accent_rgb": (255, 212, 0),
        "frame_mode": "panel_3x4",
        "border_rgb": None,
        "border_px": 0,
        "kicker_bg": None,
        "kicker_fg": (255, 212, 0),
    },
    "slate_editorial": {
        "desc": "Pure black canvas (#000000), borderless edge-to-edge 3:4 comic panel, topic-matched highlight.",
        "bg_rgb": (0, 0, 0),
        "text_rgb": (255, 255, 255),
        "accent_rgb": (255, 212, 0),
        "frame_mode": "panel_3x4",
        "border_rgb": None,
        "border_px": 0,
        "kicker_bg": None,
        "kicker_fg": (255, 212, 0),
    },
    "paper_comic": {
        "desc": "Pure black canvas (#000000), borderless edge-to-edge 3:4 comic layout with crisp high-contrast ink captions.",
        "bg_rgb": (0, 0, 0),
        "text_rgb": (255, 255, 255),
        "accent_rgb": (255, 212, 0),
        "frame_mode": "panel_3x4",
        "border_rgb": None,
        "border_px": 0,
        "kicker_bg": None,
        "kicker_fg": (255, 212, 0),
    },
    "noir_gold": {
        "desc": "Pure black canvas (#000000), borderless edge-to-edge 3:4 layout with dramatic amber/yellow accents.",
        "bg_rgb": (0, 0, 0),
        "text_rgb": (255, 255, 255),
        "accent_rgb": (255, 212, 0),
        "frame_mode": "panel_3x4",
        "border_rgb": None,
        "border_px": 0,
        "kicker_bg": None,
        "kicker_fg": (255, 212, 0),
    },
    "full_bleed_panel": {
        "desc": "Pure black canvas (#000000), tall borderless edge-to-edge 3:4 panel maximizing mobile screen immersion.",
        "bg_rgb": (0, 0, 0),
        "text_rgb": (255, 255, 255),
        "accent_rgb": (255, 212, 0),
        "frame_mode": "panel_3x4",
        "border_rgb": None,
        "border_px": 0,
        "kicker_bg": None,
        "kicker_fg": (255, 212, 0),
    },
}

CAPTION_STYLES = {
    "yellow_white": {
        "desc": "Borderless white speech tokens with active spoken word highlighted in crisp yellow (#FFD400).",
        "base_rgb": (255, 255, 255),
        "active_rgb": (255, 212, 0),
        "box_bg": None,
    },
    "cyan_white": {
        "desc": "Borderless white tokens with electric cyan (#38BDF8) active highlight.",
        "base_rgb": (255, 255, 255),
        "active_rgb": (56, 189, 248),
        "box_bg": None,
    },
    "mint_white": {
        "desc": "Borderless clean white tokens with neon mint (#4ADE80) active highlight.",
        "base_rgb": (255, 255, 255),
        "active_rgb": (74, 222, 128),
        "box_bg": None,
    },
    "amber_white": {
        "desc": "Borderless crisp white tokens with warm golden-amber (#FBBF24) active highlight.",
        "base_rgb": (255, 255, 255),
        "active_rgb": (251, 191, 36),
        "box_bg": None,
    },
}

BGM_MOODS = {
    "suspense_piano": {"bpm": 92.0, "desc": "D-minor tension electric piano arpeggios with deep bass pulse."},
    "urgent_pulse": {"bpm": 118.0, "desc": "E-minor fast ticking pulse and urgent low synth progression."},
    "cosmic_ambient": {"bpm": 76.0, "desc": "F#-minor spacious harmonic pad with sparse celesta overtones."},
    "clockwork_mystery": {"bpm": 104.0, "desc": "C-minor crisp marimba-tick pattern with investigative bassline."},
    "dramatic_orchestral": {"bpm": 86.0, "desc": "A-minor wide warm synth-strings swell with act-switch lifts."},
}

NARRATIVE_MODES = {
    "domino_cascade": {
        "desc": "Cause -> 1st-order shock -> macro systemic cascade.",
        "act_splits": (0.35, 0.68),
        "ladder_offset": 0,
        "intent_offset": 0,
        "default_kicker": "WHAT IF",
    },
    "countdown_clock": {
        "desc": "Tight second-by-second / hour-by-hour escalating clock progression.",
        "act_splits": (0.25, 0.62),
        "ladder_offset": 3,
        "intent_offset": 2,
        "default_kicker": "MINUTE BY MINUTE",
    },
    "myth_vs_reality": {
        "desc": "Shatter the popular misconception in beat 1, then prove true chain reaction.",
        "act_splits": (0.30, 0.66),
        "ladder_offset": 5,
        "intent_offset": 1,
        "default_kicker": "MYTH VS REALITY",
    },
    "parallel_worlds": {
        "desc": "Rapid contrast between normal baseline reality and altered What-If Earth.",
        "act_splits": (0.40, 0.72),
        "ladder_offset": 7,
        "intent_offset": 4,
        "default_kicker": "ALTERNATE TIMELINE",
    },
    "case_investigation": {
        "desc": "Forensic clue -> scientific breakdown -> hidden systemic twist.",
        "act_splits": (0.28, 0.60),
        "ladder_offset": 9,
        "intent_offset": 3,
        "default_kicker": "DEEP BREAKDOWN",
    },
}

_SENSITIVE_AI_PERSONA_PATTERNS = [
    ("medical_health_advice", r"\b(doctor|cure|remedy|medicine|diagnos|tablet|treatment|ilaj|dawa|bimari)\b"),
    ("financial_investment_advice", r"\b(stock tip|buy shares|crypto|rich quick|guaranteed return|wealth advice|portfolio|nivesh)\b"),
    ("legal_counsel_advice", r"\b(legal advice|court case tip|lawyer advises|sue them|section \d+ advice)\b"),
]


def _scan_recent_project_configs(projects_dir: Path | None, exclude_path: Path | None = None, limit: int = 10) -> list[dict]:
    """Discover up to `limit` sibling project.json configs ordered newest-first."""
    if not projects_dir or not projects_dir.exists():
        return []
    candidates: list[Path] = []
    if (projects_dir / "project.json").exists():
        candidates.append(projects_dir / "project.json")
    for sub in projects_dir.iterdir():
        if sub.is_dir():
            pj = sub / "project.json"
            if pj.exists():
                candidates.append(pj)
    candidates = [p for p in candidates if exclude_path is None or p.resolve() != exclude_path.resolve()]
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)

    loaded = []
    for p in candidates[:limit]:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "scenes" in data:
                data["_config_path"] = str(p)
                loaded.append(data)
        except Exception:
            continue
    return loaded


def _pick_non_repeating(options: list[str], seed_int: int, recent_vals: list[str]) -> str:
    """Pick an option deterministically from seed_int while avoiding the most recent uploads' choices."""
    if not options:
        return ""
    fresh = [opt for opt in options if opt not in recent_vals[:2]]
    if not fresh:
        fresh = [opt for opt in options if opt != recent_vals[0]] if recent_vals else options
    pool = fresh or options
    return pool[seed_int % len(pool)]


def choose_varied_presets(
    seed_text: str,
    projects_dir: Path | None = None,
    layout_theme: str = "auto",
    caption_style: str = "auto",
    bgm_mood: str = "auto",
    narrative_mode: str = "auto",
    voice_fx: str = "auto",
) -> dict:
    """Auto-rotate visual layout, caption design, music mood, and narrative pacing to avoid templated monotony."""
    digest = int.from_bytes(hashlib.sha256((seed_text or "SochWhatIf").encode("utf-8")).digest()[:8], "big")
    recent = _scan_recent_project_configs(projects_dir, limit=4)

    recent_layouts = [str(c.get("layout_theme", "")) for c in recent if c.get("layout_theme")]
    recent_captions = [str(c.get("caption_style", "")) for c in recent if c.get("caption_style")]
    recent_bgms = [str(c.get("bgm_mood", "")) for c in recent if c.get("bgm_mood")]
    recent_narrs = [str(c.get("narrative_mode", "")) for c in recent if c.get("narrative_mode")]
    recent_vfx = [str(c.get("voice_fx", "")) for c in recent if isinstance(c.get("voice_fx"), str)]

    chosen_layout = (
        layout_theme
        if layout_theme in LAYOUT_THEMES
        else _pick_non_repeating(list(LAYOUT_THEMES.keys()), digest, recent_layouts)
    )
    chosen_caption = (
        caption_style
        if caption_style in CAPTION_STYLES
        else _pick_non_repeating(list(CAPTION_STYLES.keys()), digest >> 4, recent_captions)
    )

    chosen_bgm = (
        bgm_mood
        if bgm_mood in BGM_MOODS
        else _pick_non_repeating(list(BGM_MOODS.keys()), digest >> 8, recent_bgms)
    )
    chosen_narr = (
        narrative_mode
        if narrative_mode in NARRATIVE_MODES
        else _pick_non_repeating(list(NARRATIVE_MODES.keys()), digest >> 12, recent_narrs)
    )
    vfx_pool = ["clarity", "broadcast", "warm_story", "compress"]
    chosen_vfx = (
        voice_fx
        if voice_fx and voice_fx != "auto"
        else _pick_non_repeating(vfx_pool, digest >> 16, recent_vfx)
    )

    return {
        "layout_theme": chosen_layout,
        "caption_style": chosen_caption,
        "bgm_mood": chosen_bgm,
        "narrative_mode": chosen_narr,
        "voice_fx": chosen_vfx,
    }


def _title_from_cfg(cfg: dict) -> str:
    from .social_seo import _extract_title_lines_text

    return _extract_title_lines_text(cfg)


def _ngrams(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    if len(words) < n:
        return {tuple(words)} if words else set()
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def _word_jaccard(a: str, b: str) -> float:
    sa = set(re.findall(r"[a-z0-9]{3,}", a.lower()))
    sb = set(re.findall(r"[a-z0-9]{3,}", b.lower()))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def audit_channel_compliance(
    config_path: Path,
    projects_dir: Path | None = None,
    reference_transcripts: list[str] | None = None,
) -> dict:
    """Run TubeBuddy 10-Video Test, YouTube Inauthentic/Reused/AI-Persona checks, and 5-Track Ownership Audit."""
    cfg_path = config_path.resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    scan_dir = projects_dir.resolve() if projects_dir else cfg_path.parent.parent
    siblings = _scan_recent_project_configs(scan_dir, exclude_path=cfg_path, limit=10)

    errors: list[str] = []
    warnings: list[str] = []
    recommendations: list[str] = []
    score = 100

    title = _title_from_cfg(cfg)
    script_text = " ".join(str(p.get("text", "")) for p in (cfg.get("phrases") or [])).strip()
    layout = str(cfg.get("layout_theme", "cinema_dark"))
    caption_style = str(cfg.get("caption_style", "yellow_white"))
    bgm_mood = str(cfg.get("bgm_mood", "suspense_piano"))
    narr_mode = str(cfg.get("narrative_mode", "domino_cascade"))
    cur_dur = float(cfg.get("duration") or 0.0)
    scenes = cfg.get("scenes") or []
    avg_cut = round(cur_dur / len(scenes), 3) if scenes and cur_dur > 0 else 0.0

    # 1. Visual / Audio Diversity across last <= 10 channel projects (TubeBuddy 10-video test)
    same_layout = sum(1 for s in siblings if str(s.get("layout_theme", "cinema_dark")) == layout)
    same_bgm = sum(1 for s in siblings if str(s.get("bgm_mood", "suspense_piano")) == bgm_mood and not s.get("bgm_path"))
    same_caption = sum(1 for s in siblings if str(s.get("caption_style", "yellow_white")) == caption_style)
    same_narr = sum(1 for s in siblings if str(s.get("narrative_mode", "domino_cascade")) == narr_mode)

    if siblings:
        n_sib = len(siblings)
        if same_layout >= max(1, n_sib if n_sib <= 2 else int(n_sib * 0.8)):
            score -= 18
            warnings.append(
                f"10-Video Layout Repetition: {same_layout}/{n_sib} recent project(s) also use layout_theme='{layout}'. "
                "Rotate layout_theme so uploads do not look template-cloned."
            )
        if same_bgm >= max(1, n_sib if n_sib <= 2 else int(n_sib * 0.8)) and not cfg.get("bgm_path"):
            score -= 12
            warnings.append(
                f"10-Video BGM Repetition: {same_bgm}/{n_sib} recent project(s) also use bgm_mood='{bgm_mood}'."
            )
        if same_caption >= max(2, int(n_sib * 0.8)) and n_sib >= 2:
            score -= 8
            warnings.append(
                f"Caption Styling Repetition: {same_caption}/{n_sib} recent project(s) use caption_style='{caption_style}'."
            )
        if same_narr >= max(2, int(n_sib * 0.8)) and n_sib >= 2:
            score -= 10
            warnings.append(
                f"Narrative Template Repetition: {same_narr}/{n_sib} recent project(s) share narrative_mode='{narr_mode}'."
            )

        # Title "Swap-the-Title" check against recent videos
        high_sim_titles = []
        for s in siblings:
            st = _title_from_cfg(s)
            if st and _word_jaccard(title, st) >= 0.55:
                high_sim_titles.append(st)
        if high_sim_titles:
            score -= 14
            warnings.append(
                f"Swap-the-Title Risk: header '{title}' closely mirrors recent title(s): {high_sim_titles[:3]}."
            )

    # 1b. Cross-device Swap-the-Title check against GitHub-backed memory/episodes_journal.jsonl
    try:
        from .repo_memory import load_repo_memory

        journal_eps = load_repo_memory(recent_episodes=10).get("recent_episodes") or []
        journal_matches = []
        for ep in journal_eps:
            ep_t = str(ep.get("title_yt") or ep.get("topic") or "").strip()
            if ep_t and ep_t.lower() != title.lower() and _word_jaccard(title, ep_t) >= 0.65:
                journal_matches.append(ep_t)
        if journal_matches:
            score -= 10
            warnings.append(
                f"Memory Journal Similarity Risk: header '{title}' closely overlaps past GitHub episode(s): {journal_matches[:2]}."
            )
    except Exception:
        pass

    # 2. Reused Content Check against reference/competitor transcripts
    max_ref_overlap = 0.0
    cur_3g = _ngrams(script_text, 3)
    for idx, ref_txt in enumerate(reference_transcripts or []):
        ref_3g = _ngrams(ref_txt, 3)
        if cur_3g and ref_3g:
            overlap = len(cur_3g & ref_3g) / max(1, min(len(cur_3g), len(ref_3g)))
            max_ref_overlap = max(max_ref_overlap, overlap)
            if overlap >= 0.22:
                score -= 25
                errors.append(
                    f"Reused Content Risk vs Reference #{idx + 1}: {overlap * 100:.1f}% 3-gram phrasing overlap. "
                    "Rewrite from independent primary facts with distinct story beats."
                )

    # 3. AI Persona on Sensitive Topics check (YouTube July 2025 / Nov 2026 policy Pillar #3)
    combined_meta = f"{title} {script_text}".lower()
    triggered_sensitive = []
    for label, pat in _SENSITIVE_AI_PERSONA_PATTERNS:
        if re.search(pat, combined_meta):
            triggered_sensitive.append(label)
    if triggered_sensitive:
        score -= 18
        warnings.append(
            f"Sensitive Topic Flag ({', '.join(triggered_sensitive)}): Avoid presenting synthetic/AI personas "
            "as human doctors, financial advisors, or legal experts under YouTube's Inauthentic Content policy."
        )

    # 4. Editorial Effort & Comprehension Pacing Check (1.2s-2.5s medium target vs >3.25s slow or <0.85s flash fatigue)
    unique_files = len({s.get("file") for s in scenes})
    if scenes and unique_files < len(scenes):
        score -= 25
        errors.append(f"Repeated scene frames inside project ({unique_files}/{len(scenes)} unique).")
    if avg_cut > 3.25:
        score -= 15
        warnings.append(f"Slow slideshow pacing detected (avg {avg_cut:.2f}s/cut). Keep comic beats dynamic at 1.2s-2.5s.")
    elif 0 < avg_cut < 0.85:
        score -= 8
        warnings.append(
            f"Hyper-fast flash pacing detected (avg {avg_cut:.2f}s/cut < 0.85s comprehension floor). "
            "Target 1.4s-2.0s medium pacing so viewers absorb each illustration comfortably."
        )
    if not cfg.get("auto_sfx") and not cfg.get("sfx"):
        score -= 6
        recommendations.append("Enable auto_sfx=true and sound punctuation so audio track has dynamic layered pacing.")
    if cfg.get("voice_fx", "none") in ("none", "", None):
        score -= 5
        recommendations.append("Enable voice_fx ('clarity', 'broadcast', or 'warm_story') to elevate TTS vocal warmth.")

    # 5. Next-episode recommended varied preset + YPP Appeal & Licensing checklist
    suggested = choose_varied_presets(
        seed_text=f"{title}:{len(siblings) + 1}:next",
        projects_dir=scan_dir,
    )
    if warnings and score < 85:
        recommendations.append(
            f"Apply varied presets for variety: layout='{suggested['layout_theme']}', "
            f"caption='{suggested['caption_style']}', bgm='{suggested['bgm_mood']}', narrative='{suggested['narrative_mode']}'."
        )
    recommendations.extend([
        "Keep raw script drafts, Flow prompt JSONs, continuity_plan.json, and project.json archived per episode for 5-min YPP Appeal evidence.",
        "If using Cartesia AI voices commercially on monetized YouTube, maintain an active paid Pro ($5/mo+) or higher tier.",
        "Stylized 2D cartoon comics generally do not require YouTube's 'Altered/synthetic' label unless depicting realistic people/events, but always disclose realistic scenes.",
    ])

    score = max(0, min(100, score))
    risk = "low" if score >= 80 and not errors else ("medium" if score >= 55 and not errors else "high")
    return {
        "config_path": str(cfg_path),
        "siblings_inspected": len(siblings),
        "monetization_readiness_score": score,
        "risk_level": risk,
        "current_presets": {
            "layout_theme": layout,
            "caption_style": caption_style,
            "bgm_mood": bgm_mood,
            "narrative_mode": narr_mode,
            "voice_fx": cfg.get("voice_fx", "none"),
            "avg_cut_sec": avg_cut,
            "unique_scene_ratio": round(unique_files / max(1, len(scenes)), 3),
        },
        "max_reference_overlap": round(max_ref_overlap, 3),
        "suggested_varied_presets": suggested,
        "errors": errors,
        "warnings": warnings,
        "recommendations": recommendations,
    }
