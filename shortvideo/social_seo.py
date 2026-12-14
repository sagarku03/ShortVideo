"""Multi-platform Shorts/Reels SEO, YouTube AI Citation (GEO) packager, caption linters, and humanizer guard."""

from __future__ import annotations

import json
import re
import statistics
import textwrap
import unicodedata
from pathlib import Path

PLATFORM_SEO_LIMITS = {
    "instagram": {
        "max_hashtags": 5,
        "recommended_hashtags": (3, 5),
        "max_chars": 2200,
        "visible_before_more": 125,
    },
    "facebook": {
        "max_hashtags": 2,
        "recommended_hashtags": (1, 2),
        "max_chars": 63206,
        "ideal_chars": (40, 80),
    },
    "youtube": {
        "max_hashtags": 15,
        "recommended_hashtags": (3, 5),
        "title_max_chars": 100,
        "title_visible_chars": 70,
        "description_max_chars": 5000,
        "visible_before_more": 100,
    },
}

FILLER_HASHTAGS = {
    "#viral", "#fyp", "#explore", "#explorepage", "#foryou", "#foryoupage",
    "#trending", "#instagood", "#love", "#follow", "#like4like", "#reels",
    "#reelsinstagram", "#viralreels", "#instadaily", "#shortsyoutube", "#ytshorts",
}

_SLOP_REPLACEMENTS = [
    ("in today's fast-paced world", "aaj ke time mein"),
    ("let's dive in", "seedha dekhte hain"),
    ("dive deep into", "asli kaaran dekhte hain"),
    ("deep dive", "breakdown"),
    ("delve into", "dekhte hain"),
    ("delve", "dekhein"),
    ("game-changer", "bada badlav"),
    ("game changer", "bada badlav"),
    ("unlock the secrets", "asli raaz dekho"),
    ("unleash the power", "asli asar dekho"),
    ("revolutionize", "poori tarah badal de"),
    ("tapestry", "jaal"),
    ("synergy", "taalmel"),
    ("leverage", "use"),
    ("utilize", "use"),
    ("harness", "use"),
    ("embark on", "shuru karein"),
    ("in conclusion", "isliye"),
    ("without further ado", "seedha baat"),
]

_TYPO_CLEANUPS = [
    ("\u2014", ", "),
    ("\u2013", "-"),
    ("\u2018", "'"),
    ("\u2019", "'"),
    ("\u201c", '"'),
    ("\u201d", '"'),
    ("\u2026", "..."),
]

_STOPWORDS_SEO = {
    "what", "when", "where", "which", "would", "could", "should", "there", "their",
    "about", "this", "that", "with", "from", "have", "will", "your", "into",
    "agar", "kya", "hoga", "hota", "hoti", "hogi", "honge", "toh", "mein", "liye",
    "poori", "duniya", "aaj", "kal", "aapke", "aapka", "aapki", "bhi", "nahi",
    "sirf", "par", "aur", "jaye", "jayega", "jayengi", "lage", "rahe", "dekho",
    "socho", "batao", "sab", "saara", "saari", "saare", "kare", "karega",
    "karenge", "karne", "mile", "band", "wala", "wali", "wale", "hai", "hain",
}
_SHORT_DOMAIN_TOKENS = {"ai", "vr", "ar", "ev", "5g", "4k", "3d", "2d", "uk", "us", "un", "uv", "ph"}

_HASHTAG_RE = re.compile(r"(?:^|\s)(#[A-Za-z0-9_\u0900-\u097F]+)")
_URL_RE = re.compile(r"https?://\S+|\bwww\.\S+|\b[a-z0-9-]+\.(?:com|co|io|net|org|in|ai|app)/\S*", re.I)
_EMOJI_START_RE = re.compile(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_GREETING_START_RE = re.compile(r"^(?:hello|hi|hey|guys|dosto|namaste|welcome|friends)\b", re.I)
_ENGAGE_ASK_RE = re.compile(
    r"(?:\bcomment\b|\bsave\b|\bshare\b|\blikho\b|\bbatao\b|\bbataiye\b|\bsocho\b|\?)",
    re.I,
)


def _format_chapter_ts(seconds: float) -> str:
    sec = max(0, int(round(float(seconds))))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def expand_seo_seed_keywords(topic: str, title: str = "", script_text: str = "") -> list[str]:
    """Generate deterministic Hinglish & English searchable seed keywords preserving concrete numbers + nouns."""
    combined = f"{topic} {title}".strip()
    raw_words = re.findall(r"[A-Za-z0-9\u0900-\u097F]+", combined)
    entities: list[str] = []
    seen = set()
    i = 0
    while i < len(raw_words):
        w = raw_words[i]
        lw = w.lower()
        # Preserve number + unit/noun bigrams (e.g., "7 din", "8 minute", "500 saal")
        if lw.isdigit() and i + 1 < len(raw_words):
            nxt = raw_words[i + 1].lower()
            if nxt not in _STOPWORDS_SEO and len(nxt) >= 2:
                phrase = f"{lw} {nxt}"
                if phrase not in seen:
                    seen.add(phrase)
                    entities.append(phrase)
                i += 2
                continue
            i += 1
            continue
        if lw in _STOPWORDS_SEO or lw.isdigit():
            i += 1
            continue
        if len(lw) < 3 and lw not in _SHORT_DOMAIN_TOKENS:
            i += 1
            continue
        if lw not in seen:
            seen.add(lw)
            entities.append(lw)
        i += 1

    if script_text:
        for w in re.findall(r"[A-Za-z0-9\u0900-\u097F]{2,}", script_text):
            lw = w.lower()
            if lw in _STOPWORDS_SEO or lw.isdigit():
                continue
            if len(lw) < 4 and lw not in _SHORT_DOMAIN_TOKENS:
                continue
            if lw not in seen:
                seen.add(lw)
                entities.append(lw)
                if len(entities) >= 8:
                    break

    primary = " ".join(entities[:2]) if len(entities) >= 2 else (entities[0] if entities else "science")
    lead = entities[0] if entities else "science"
    seeds = [
        f"{primary} what if",
        f"agar {primary} kya hoga",
        f"{lead} hindi facts",
        f"{primary} science explained",
        "what if hindi",
        "what if scenario",
        "soch what if",
    ]
    for e in entities[:6]:
        if e not in seen:
            continue
        seeds.append(e)
    return list(dict.fromkeys(s.strip() for s in seeds if s.strip()))[:12]


def lint_human_copy(text: str) -> dict:
    """Detect AI-slop phrasing, invisible Unicode fingerprints, and spam hashtags, returning cleaned copy."""
    raw = str(text or "")
    invisible_count = sum(1 for ch in raw if unicodedata.category(ch) == "Cf")
    nbsp_count = sum(raw.count(ch) for ch in "\u00a0\u202f\u2009\u2007\u2003\u2002")
    em_dash_count = raw.count("\u2014")
    curly_count = sum(raw.count(ch) for ch in "\u2018\u2019\u201c\u201d")
    ellip_count = raw.count("\u2026")

    slop_hits: list[str] = []
    cleaned = "".join(ch for ch in raw if unicodedata.category(ch) != "Cf")
    for ch in "\u00a0\u202f\u2009\u2007\u2003\u2002":
        cleaned = cleaned.replace(ch, " ")
    for old, new in _TYPO_CLEANUPS:
        cleaned = cleaned.replace(old, new)

    for phrase, repl in _SLOP_REPLACEMENTS:
        pat = re.compile(r"\b" + re.escape(phrase) + r"\b", re.I)
        if pat.search(cleaned):
            slop_hits.append(phrase)
            cleaned = pat.sub(repl, cleaned)

    found_tags = [t.strip() for t in _HASHTAG_RE.findall(cleaned)]
    filler_tags = [t for t in found_tags if t.lower() in FILLER_HASHTAGS]

    sents = [s.strip() for s in re.split(r"[.!?\n]+", cleaned) if len(s.split()) >= 2]
    burstiness_cv = 0.0
    if len(sents) >= 3:
        lens = [len(s.split()) for s in sents]
        mean_l = statistics.mean(lens)
        burstiness_cv = round(statistics.pstdev(lens) / mean_l, 2) if mean_l else 0.0

    nums = len(re.findall(r"\b\d[\d,.]*%?\b", cleaned))
    words_n = max(1, len(re.findall(r"[A-Za-z0-9\u0900-\u097F]+", cleaned)))
    concrete_per_100 = round(nums * 100.0 / words_n, 1)

    issues: list[str] = []
    penalty = 0
    if invisible_count or nbsp_count:
        penalty += 15
        issues.append(f"Removed {invisible_count + nbsp_count} invisible/non-breaking Unicode characters.")
    if em_dash_count or curly_count or ellip_count:
        penalty += min(10, (em_dash_count + curly_count + ellip_count) * 2)
    if slop_hits:
        penalty += min(35, len(slop_hits) * 12)
        issues.append(f"AI-slop phrases replaced: {', '.join(slop_hits[:5])}.")
    if filler_tags:
        penalty += min(25, len(filler_tags) * 6)
        issues.append(f"Generic filler hashtags found ({', '.join(filler_tags[:5])}); swap for specific topic tags.")
    if len(sents) >= 4 and burstiness_cv < 0.25:
        penalty += 8
        issues.append(f"Uniform sentence length (burstiness CV={burstiness_cv}); vary short punch + detail.")

    human_score = max(0, min(100, 100 - penalty))
    return {
        "human_score": human_score,
        "passed": human_score >= 75 and not slop_hits and not filler_tags,
        "invisible_chars": invisible_count + nbsp_count,
        "typographic_marks": em_dash_count + curly_count + ellip_count,
        "slop_hits": slop_hits,
        "filler_hashtags": filler_tags,
        "burstiness_cv": burstiness_cv,
        "concrete_per_100": concrete_per_100,
        "issues": issues,
        "humanized_text": re.sub(r"[ \t]{2,}", " ", cleaned).strip(),
    }


def lint_instagram_caption(
    caption: str,
    target_keywords: list[str] | None = None,
    truncate: int = 125,
) -> dict:
    """Lint an Instagram Reels caption: 125-char '...more' preview, <=5 topic hashtags, search keywords in body."""
    raw = str(caption or "").strip()
    lines = [l.strip() for l in raw.splitlines()]
    first_line = next((l for l in lines if l), "")
    visible = raw if len(raw) <= truncate else raw[:truncate]
    truncated = len(raw) > truncate

    wrapped = []
    for ln in visible.splitlines():
        wrapped.extend(textwrap.wrap(ln, width=48) or [""])
    preview_box = "\n".join(wrapped) + ("... more" if truncated else "")

    hashtags = [t.strip() for t in _HASHTAG_RE.findall(raw)]
    filler_tags = [t for t in hashtags if t.lower() in FILLER_HASHTAGS]
    links = _URL_RE.findall(raw)
    ask_present = bool(_ENGAGE_ASK_RE.search(raw))

    body_no_tags = _HASHTAG_RE.sub("", raw).lower()
    kws = [k.strip() for k in (target_keywords or []) if k and k.strip()]
    kw_in_body = [k for k in kws if k.lower() in body_no_tags]
    kw_missing = [k for k in kws if k.lower() not in body_no_tags]

    issues: list[dict] = []
    good: list[str] = []

    if len(raw) > PLATFORM_SEO_LIMITS["instagram"]["max_chars"]:
        issues.append({"code": "length", "message": f"{len(raw)} chars exceeds Instagram 2,200 char limit."})
    else:
        good.append(f"{len(raw)} chars fits cleanly inside Instagram 2,200 cap")

    if not first_line:
        issues.append({"code": "empty", "message": "Caption is empty."})
    else:
        if _GREETING_START_RE.search(first_line):
            issues.append({"code": "greeting", "message": "Line 1 opens with greeting; front-load hook/ask before '...more'."})
        if first_line.startswith("#"):
            issues.append({"code": "leading-hashtag", "message": "Line 1 opens with a hashtag inside the 125-char fold."})
        if _EMOJI_START_RE.search(first_line):
            issues.append({"code": "leading-emoji", "message": "Line 1 starts with an emoji; lead with readable text."})

    if len(hashtags) > PLATFORM_SEO_LIMITS["instagram"]["max_hashtags"]:
        issues.append({
            "code": "hashtag-cap",
            "message": f"{len(hashtags)} hashtags exceeds Instagram's max 5 hashtag cap.",
        })
    elif 2 <= len(hashtags) <= 5:
        good.append(f"{len(hashtags)} targeted hashtags within 3-5 limit")

    if filler_tags:
        issues.append({
            "code": "filler-hashtags",
            "message": f"Remove zero-reach filler tags ({', '.join(filler_tags[:5])}); use topic labels only.",
        })
    if links:
        issues.append({"code": "unclickable-link", "message": "Links in Instagram captions are unclickable; remove URL."})
    if not ask_present:
        issues.append({"code": "no-ask", "message": "Add one clear comment/save/debate question."})
    if kws and not kw_in_body:
        issues.append({
            "code": "missing-search-terms",
            "message": f"Include natural search words in body sentences (not just tags): {', '.join(kws[:3])}.",
        })
    elif kw_in_body:
        good.append(f"Search phrases embedded naturally in body ({', '.join(kw_in_body[:3])})")

    score = max(0, min(100, 100 - 15 * len(issues) + 3 * len(good)))
    return {
        "platform": "instagram_reels",
        "chars": len(raw),
        "visible_before_more": visible,
        "truncated": truncated,
        "preview_box": preview_box,
        "hashtag_count": len(hashtags),
        "hashtags": hashtags,
        "filler_hashtags": filler_tags,
        "keywords_in_body": kw_in_body,
        "missing_keywords": kw_missing,
        "score": score,
        "issues": issues,
        "good": good,
    }


def lint_facebook_post(caption: str) -> dict:
    """Lint Facebook Reels caption against 40-80 char punch target, 1-2 hashtag cap, and link rules."""
    raw = str(caption or "").strip()
    hashtags = [t.strip() for t in _HASHTAG_RE.findall(raw)]
    body_chars = len(_HASHTAG_RE.sub("", raw).strip())
    links = _URL_RE.findall(raw)
    issues: list[dict] = []
    good: list[str] = []

    if len(hashtags) > PLATFORM_SEO_LIMITS["facebook"]["max_hashtags"]:
        issues.append({
            "code": "fb-hashtags",
            "message": f"{len(hashtags)} hashtags on Facebook hurts clarity; keep 1-2 max.",
        })
    else:
        good.append(f"{len(hashtags)} hashtag(s) matches Facebook 1-2 rule")

    if body_chars > 180:
        issues.append({
            "code": "fb-length",
            "message": f"{body_chars} body chars is long for Facebook Reels; aim for 40-80 punchy chars (<=140).",
        })
    elif 35 <= body_chars <= 140:
        good.append(f"{body_chars} body chars fits crisp Facebook Reels engagement band")

    if links:
        issues.append({"code": "fb-link", "message": "External link inside Facebook Reels caption suppresses distribution."})

    score = max(0, min(100, 100 - 16 * len(issues) + 4 * len(good)))
    return {
        "platform": "facebook_reels",
        "chars": len(raw),
        "body_chars": body_chars,
        "hashtag_count": len(hashtags),
        "hashtags": hashtags,
        "score": score,
        "issues": issues,
        "good": good,
    }


def _extract_topic_subject(topic: str, base_title: str) -> str:
    clean = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+", "", topic or base_title or "").strip()
    clean = re.sub(r"^(?:agar\s+|what\s+if\s+|socho\s+agar\s+)", "", clean, flags=re.I)
    clean = re.sub(r"\b(?:toh kya hoga|toh kya|band ho jaye)\b.*$", "", clean, flags=re.I).strip(" ?!.,:-")
    words = clean.split()
    return " ".join(words[:5]).strip() or "Ye Cheez"


def generate_title_variants(
    topic: str,
    base_title: str,
    header_text: str | None = None,
    script_text: str = "",
) -> list[dict]:
    """Generate 5 distinct High-CTR Hinglish title variants across 5 psychological angles, scored by lint_packaging."""
    from .hook_retention_scoring import lint_packaging

    subj = _extract_topic_subject(topic, base_title)
    num_match = re.search(
        r"\b(\d+(?:[.,]\d+)?\s?(?:sec|second|din|day|days|saal|year|years|%|percent|x|km|ghante|hafte|crore|lakh|million|billion)?)\b",
        f"{topic} {base_title} {script_text}",
        re.I,
    )
    concrete = num_match.group(1).strip() if num_match else "24 Ghante"
    concrete = re.sub(r"\s+percent\b", "%", concrete, flags=re.I)
    emoji_m = re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+", f"{base_title} {header_text or ''}")
    em = f" {emoji_m.group(0)}" if emoji_m else ""

    raw_candidates = [
        ("Curiosity Question", f"{base_title.strip() or subj + ' Badal Jaye Toh?'}"),
        ("Misconception Flip", f"{subj}: Sabse Pehle Kya Rukega?"),
        ("Countdown / Scale", f"{concrete} Mein {subj} Ka Asli Asar{em}"),
        ("Contrarian Shock", f"Asli Khatra Kuch Aur Hai: {subj}"),
        ("Search-Intent Query", f"What If {subj}? ({concrete} Science)"),
    ]

    variants: list[dict] = []
    seen = set()
    for angle, raw_t in raw_candidates:
        t = re.sub(r"\s+", " ", raw_t).strip()
        if len(t) > 68:
            t = t[:68].rsplit(" ", 1)[0].rstrip(" ,:-") + ("?" if raw_t.endswith("?") else "")
        if t.lower() in seen:
            continue
        seen.add(t.lower())
        lint = lint_packaging(t, header_text=header_text)
        variants.append({
            "angle": angle,
            "title": t,
            "chars": len(t),
            "mobile_preview": lint["mobile_preview"],
            "packaging_score": lint["score"],
            "issues": lint["issues"],
        })
    variants.sort(key=lambda x: (-x["packaging_score"], x["chars"]))
    return variants


def build_youtube_ai_citation_pack(
    topic: str,
    title: str,
    script_text: str,
    phrases: list[dict] | None,
    seed_keywords: list[str],
    watermark: str = "@SochWhatIf",
) -> dict:
    """Build YouTube Shorts + AI Search (GEO) description, chapters, 3-5 hashtags, and pinned summary."""
    sents = [s.strip() for s in re.split(r"(?<=[.?!।])\s+", script_text.strip()) if s.strip()]
    lead_q = title.strip()
    if "?" not in lead_q:
        lead_q = f"{lead_q}?"
    lead_q = lead_q[:95]

    summary_line = sents[0] if sents else topic
    key_points = sents[1:4] if len(sents) > 1 else [summary_line]

    chapters: list[str] = []
    step = max(1, len(phrases or []) // 3) if phrases else 1
    if phrases:
        for i in range(0, len(phrases), step):
            ph = phrases[i]
            ts = _format_chapter_ts(float(ph.get("start", 0.0)))
            lbl = " ".join(str(ph.get("text", "")).split()[:6]).rstrip(",.")
            if lbl:
                chapters.append(f"{ts} {lbl}")
            if len(chapters) >= 4:
                break

    topic_tags: list[str] = []
    for kw in seed_keywords:
        tok = re.sub(r"[^a-zA-Z0-9]", "", kw.title())
        if len(tok) >= 4 and f"#{tok}".lower() not in FILLER_HASHTAGS:
            tag = f"#{tok}"
            if tag.lower() not in {x.lower() for x in topic_tags}:
                topic_tags.append(tag)
        if len(topic_tags) >= 3:
            break
    yt_hashtags = list(dict.fromkeys(["#WhatIfHindi", "#SochWhatIf", "#Shorts", *topic_tags]))[:5]

    desc_parts = [
        f"{summary_line}",
        "",
        "Is What-If scenario ke 3 asli scientific/real-world domino steps:",
        *[f"- {kp}" for kp in key_points],
    ]
    if chapters:
        desc_parts.extend(["", "Chapters:", *chapters])
    desc_parts.extend([
        "",
        f"Channel: {watermark} | Speculative Science, History & World What-Ifs",
        " ".join(yt_hashtags),
    ])
    yt_desc = "\n".join(desc_parts).strip()[:5000]

    core_takeaway = key_points[-1] if key_points else summary_line
    closing_sent = sents[-1] if sents else ""
    if closing_sent and "?" in closing_sent and re.search(r"\b(?:ya|vs|option|chunoge|chahiye)\b", closing_sent, re.I):
        pinned_comment = f"Apni team chuno: {closing_sent} Option 1 ya Option 2 comment mein likho! 👇"
    else:
        pinned_comment = (
            f"Quick Summary: {core_takeaway} "
            "Option A ya Option B — aapke hisaab se pehle kya hoga? Neeche likho! 👇"
        )

    visible_100 = yt_desc[:100]
    checklist = {
        "question_shaped_title": "?" in lead_q,
        "spoken_complete_answers": len(sents) >= 4,
        "cleaned_srt_captions": True,
        "chapters_included": bool(chapters),
        "structured_text_breakdown": len(key_points) >= 2,
        "pinned_summary_comment": bool(pinned_comment),
        "hashtag_count_within_15": len(yt_hashtags) <= 15,
    }
    return {
        "title": lead_q,
        "visible_before_more_100": visible_100,
        "description": yt_desc,
        "hashtags": yt_hashtags,
        "top3_title_bar_hashtags": yt_hashtags[:3],
        "tags": seed_keywords[:14],
        "chapters": chapters,
        "pinned_comment": pinned_comment,
        "ai_citation_checklist": checklist,
        "ai_citation_score": round(sum(1 for v in checklist.values() if v) / len(checklist) * 100),
    }


def _extract_title_lines_text(cfg: dict) -> str:
    """Safely join title_lines supporting both tokenized list-of-dicts and plain strings."""
    title_parts = []
    for line in cfg.get("title_lines") or []:
        if isinstance(line, str):
            if line.strip():
                title_parts.append(line.strip())
        elif isinstance(line, list):
            txt = "".join(
                str(t.get("text", "")) if isinstance(t, dict) and t.get("type", "text") == "text" else (str(t) if isinstance(t, str) else "")
                for t in line
            ).strip()
            if txt:
                title_parts.append(txt)
    return " ".join(title_parts).strip()


def build_multiplatform_seo_pack(
    cfg: dict,
    out_video: Path,
    srt_path: Path | None = None,
    cover_path: Path | None = None,
    out_json: Path | None = None,
) -> dict:
    """Build unified YouTube Shorts + Instagram Reels + Facebook Reels SEO pack with humanizer & platform lints."""
    header_title = _extract_title_lines_text(cfg)
    phrases = cfg.get("phrases") or []
    full_script = " ".join(str(p.get("text", "") if isinstance(p, dict) else p).strip() for p in phrases).strip()
    first_line = (str(phrases[0].get("text", "") if isinstance(phrases[0], dict) else phrases[0]).strip()) if phrases else header_title

    raw_topic = str(cfg.get("topic") or "").strip()
    if raw_topic and "_" in raw_topic and " " not in raw_topic:
        raw_topic = header_title or first_line or raw_topic.replace("_", " ").strip().title()
    topic_str = (raw_topic or header_title or first_line).strip()
    raw_base = str(cfg.get("seo_title") or cfg.get("title") or "").strip()
    if raw_base and "_" in raw_base and " " not in raw_base:
        raw_base = ""
    base_title = (raw_base or header_title or first_line or topic_str).strip()
    watermark = str(cfg.get("watermark") or "@SochWhatIf").strip()

    seed_keywords = expand_seo_seed_keywords(topic_str, base_title, full_script)
    title_variants = generate_title_variants(topic_str, base_title, header_text=header_title, script_text=full_script)
    best_title = (title_variants[0]["title"] if title_variants else base_title)[:60].strip()

    yt_pack = build_youtube_ai_citation_pack(
        topic=topic_str,
        title=best_title,
        script_text=full_script or topic_str,
        phrases=phrases,
        seed_keywords=seed_keywords,
        watermark=watermark,
    )

    yt_pack["tags_csv"] = ", ".join(yt_pack["tags"])

    # Instagram Reels caption + title + topics
    ig_tags_raw = [t for t in yt_pack["hashtags"] if t.lower() not in {"#shorts", "#ytshorts"} and t.lower() not in FILLER_HASHTAGS]
    if "#WhatIfIndia" not in ig_tags_raw:
        ig_tags_raw.append("#WhatIfIndia")
    if "#ScienceHindi" not in ig_tags_raw:
        ig_tags_raw.append("#ScienceHindi")
    ig_hashtags = ig_tags_raw[:4]
    ig_body_hook = (first_line[:95].rsplit(" ", 1)[0] if len(first_line) > 95 and " " in first_line[:95] else first_line[:95]).rstrip(" ,")
    if "?" not in ig_body_hook and "!" not in ig_body_hook:
        ig_body_hook += "?"
    k0, k1, k2 = (seed_keywords + ["what if scenario", "real-world science", "world facts"])[:3]
    ig_caption = (
        f"{ig_body_hook} Aap kya karoge agar yeh kal sach ho jaye?\n\n"
        f"Is reel mein dekhiye {k0} aur {k1} ke peeche ka asli asar. "
        f"Aise aur {k2} breakdown ke liye save karein aur apna hisaab comment mein likho!\n\n"
        + " ".join(ig_hashtags)
    )
    ig_human = lint_human_copy(ig_caption)
    ig_caption_clean = ig_human["humanized_text"]
    ig_lint = lint_instagram_caption(ig_caption_clean, target_keywords=seed_keywords[:3], truncate=125)
    ig_title = (title_variants[2]["title"] if len(title_variants) > 2 else best_title)[:60].strip()

    # Facebook Reels: crisp 40-80 char hook + 1-2 tags + dedicated title & topics
    fb_hook = (header_title or first_line).strip()
    if len(fb_hook) > 76:
        fb_hook = (fb_hook[:76].rsplit(" ", 1)[0] if " " in fb_hook[:76] else fb_hook[:76]) + "?"
    fb_hashtags = ig_hashtags[:2]
    fb_caption_raw = f"{fb_hook} Aapka pehla step kya hoga?\n\n" + " ".join(fb_hashtags)
    fb_caption = lint_human_copy(fb_caption_raw)["humanized_text"]
    fb_lint = lint_facebook_post(fb_caption)
    fb_title = (title_variants[1]["title"] if len(title_variants) > 1 else best_title)[:60].strip()
    fb_tags = seed_keywords[:10]

    human_audit = lint_human_copy(yt_pack["description"] + "\n" + ig_caption_clean + "\n" + fb_caption + "\n" + yt_pack["pinned_comment"])

    seo_txt_path = out_json.with_name(f"{out_video.stem}_seo.txt") if out_json is not None else None
    pack = {
        "video_path": str(out_video),
        "srt_path": str(srt_path) if srt_path else None,
        "cover_path": str(cover_path) if cover_path else None,
        "seo_txt_path": str(seo_txt_path) if seo_txt_path else None,
        "recommended_title": best_title,
        "title_mobile_chars": len(best_title),
        "description": yt_pack["description"],
        "pinned_debate_comment": yt_pack["pinned_comment"],
        "hashtags": ig_hashtags,
        "tags": seed_keywords[:14],
        "seo_seed_keywords": seed_keywords,
        "title_variants": title_variants,
        "youtube_shorts": yt_pack,
        "instagram_reels": {
            "title": ig_title,
            "caption": ig_caption_clean,
            "hashtags": ig_hashtags,
            "topics": seed_keywords[:3],
            "tags": seed_keywords[:8],
            "tags_csv": ", ".join(seed_keywords[:8]),
            "pinned_comment": yt_pack["pinned_comment"],
            "visible_before_more_125": ig_lint["visible_before_more"],
            "preview_box": ig_lint["preview_box"],
            "lint": ig_lint,
        },
        "facebook_reels": {
            "title": fb_title,
            "caption": fb_caption,
            "hashtags": fb_hashtags,
            "tags": fb_tags,
            "tags_csv": ", ".join(fb_tags),
            "pinned_comment": yt_pack["pinned_comment"],
            "lint": fb_lint,
        },
        "humanizer_audit": {
            "human_score": human_audit["human_score"],
            "passed": human_audit["passed"],
            "slop_hits": human_audit["slop_hits"],
            "filler_hashtags": human_audit["filler_hashtags"],
            "issues": human_audit["issues"],
        },
    }
    copy_md = format_seo_copy_blocks_markdown(pack)
    pack["copy_paste_markdown"] = copy_md
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if seo_txt_path is not None:
            seo_txt_path.write_text(copy_md + "\n", encoding="utf-8")
    return pack


def format_seo_copy_blocks_markdown(pack: dict) -> str:
    """Render each SEO field into its OWN standalone 1-click copyable Markdown code block across all 3 platforms."""
    yt = pack.get("youtube_shorts") or {}
    ig = pack.get("instagram_reels") or {}
    fb = pack.get("facebook_reels") or {}

    def _blk(label: str, value: str) -> str:
        clean = str(value or "").replace("```", "").strip()
        return f"**{label}:**\n```text\n{clean}\n```"

    sections = [
        "### 1. YouTube Shorts",
        _blk("Title", str(yt.get("title") or "")),
        _blk("Description", str(yt.get("description") or "")),
        _blk("Tags (tags_csv)", str(yt.get("tags_csv") or "")),
        _blk("Hashtags", " ".join(yt.get("hashtags") or [])),
        _blk("Pinned Comment", str(yt.get("pinned_comment") or "")),
        "",
        "### 2. Instagram Reels",
        _blk("Cover / Alt Title", str(ig.get("title") or "")),
        _blk("Caption", str(ig.get("caption") or "")),
        _blk("Topics", ", ".join(ig.get("topics") or [])),
        _blk("Tags (tags_csv)", str(ig.get("tags_csv") or "")),
        _blk("Hashtags", " ".join(ig.get("hashtags") or [])),
        _blk("Pinned Comment", str(ig.get("pinned_comment") or "")),
        "",
        "### 3. Facebook Reels",
        _blk("Title", str(fb.get("title") or "")),
        _blk("Description / Caption", str(fb.get("caption") or "")),
        _blk("Tags (tags_csv)", str(fb.get("tags_csv") or "")),
        _blk("Hashtags", " ".join(fb.get("hashtags") or [])),
        _blk("Pinned Comment", str(fb.get("pinned_comment") or "")),
    ]
    return "\n\n".join(sections)
