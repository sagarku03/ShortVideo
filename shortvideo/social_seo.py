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
    "about", "this", "that", "with", "from", "have", "will", "your", "into", "if",
    "never", "ever", "got", "get", "gone", "became", "become", "stopped", "stop",
    "agar", "kya", "hoga", "hota", "hoti", "hogi", "honge", "toh", "mein", "liye",
    "poori", "duniya", "aaj", "kal", "aapke", "aapka", "aapki", "bhi", "nahi",
    "nahin", "sirf", "par", "aur", "jaye", "jayega", "jayengi", "lage", "rahe",
    "dekho", "socho", "batao", "sab", "saara", "saari", "saare", "kare", "karega",
    "karenge", "karne", "mile", "milta", "band", "wala", "wali", "wale", "hai",
    "hain", "tha", "thi", "the", "ek", "pehle", "baad", "din", "tak", "kar",
    "iski", "uska", "unki", "apna", "apni", "apne", "behtar", "zaroor",
    "koi", "kisi", "kuch", "kabhi", "hamesha", "chale", "chala", "chali", "bina",
    "har", "ka", "ke", "ki", "ko", "se", "ne", "sabhi", "log", "logon", "cheez",
    "baat", "tarah", "jaise", "aisa", "aisi", "waisa", "woh", "yeh", "jab", "tab",
    "phir", "abhi", "magar", "lekin", "kyun", "kahan", "kaise", "kaun", "mil",
    "mili", "milegi", "milega", "sakta", "sakti", "sakte", "padega", "padegi",
    "dega", "degi", "denge", "raha", "rahi", "desh",
    "saath", "subah", "shaam", "raat", "samay", "waqt", "dukaan", "dukaanon",
    "asli", "bada", "badi", "bade", "chhota", "zyada", "sabse", "poore",
    "yehi", "wahi", "isse", "usse", "isliye", "kyunki", "jabki",
    "kaisa", "kaisi", "kaise", "karod",
}
_GENERIC_HASHTAG_TOKENS = {
    "subah", "shaam", "raat", "din", "saal", "ghante", "hafte", "mahine",
    "saath", "kal", "aaj", "dukaanon", "dukaan", "cheez", "log", "logon", "kaam",
    "toota", "toote", "utaari", "utaare", "sookh", "sookhe", "khatam", "bache",
    "bachega", "hota", "hoti", "hote", "paida", "copy", "kaisi", "kaisa",
    "crore", "lakh", "hazaar", "karod", "million", "billion",
}
_SHORT_DOMAIN_TOKENS = {"ai", "vr", "ar", "ev", "5g", "4k", "3d", "2d", "uk", "us", "un", "uv", "ph"}

_HASHTAG_RE = re.compile(r"(?:^|\s)(#[A-Za-z0-9_\u0900-\u097F]+)")
_URL_RE = re.compile(r"https?://\S+|\bwww\.\S+|\b[a-z0-9-]+\.(?:com|co|io|net|org|in|ai|app)/\S*", re.I)
_EMOJI_ALL_RE = re.compile(r"[\U0001F300-\U0001FAFF\u231A-\u231B\u23E9-\u23FA\u2600-\u27BF\u2B05-\u2B07\u2B1B-\u2B1C\u2B50\u2B55\uFE0F]+")
_EMOJI_START_RE = re.compile(r"^[\U0001F300-\U0001FAFF\u231A-\u231B\u23E9-\u23FA\u2600-\u27BF\u2B05-\u2B07\u2B1B-\u2B1C\u2B50\u2B55]")
_GREETING_START_RE = re.compile(r"^(?:hello|hi|hey|guys|dosto|namaste|welcome|friends)\b", re.I)
_ENGAGE_ASK_RE = re.compile(
    r"(?:\bcomment\b|\bsave\b|\bshare\b|\blikho\b|\bbatao\b|\bbataiye\b|\bsocho\b|\?)",
    re.I,
)


def _looks_mostly_english(text: str) -> bool:
    """Return True when text contains standard English structure words rather than Roman Hinglish."""
    low = f" {text.lower()} "
    en_markers = (" the ", " what ", " if ", " why ", " how ", " never ", " got ", " without ", " disappeared ", " vanished ", " stopped ", " became ", " would ")
    hi_markers = (" agar ", " kya ", " hota ", " hoti ", " hogi ", " nahin ", " nahi ", " bina ", " sabhi ", " duniya ", " bharat ", " desh ", " aapka ", " aapki ")
    en_hits = sum(1 for w in en_markers if w in low)
    hi_hits = sum(1 for w in hi_markers if w in low)
    return en_hits > hi_hits


def _clean_seo_phrase(text: str) -> str:
    """Strip emojis, commas/semicolons (preventing tag CSV splitting), and excess punctuation."""
    s = _EMOJI_ALL_RE.sub("", str(text or ""))
    s = re.sub(r"[,;|]+", " ", s)
    return re.sub(r"\s+", " ", s).strip(" ?!.:-")


def _extract_contiguous_phrases(text: str) -> list[str]:
    """Extract clean 2-3 word contiguous noun/subject chunks without gluing unrelated words across stopwords."""
    cleaned = _clean_seo_phrase(text).lower()
    raw_toks = re.findall(r"[a-z0-9\u0900-\u097F]+", cleaned)
    chunks: list[str] = []
    seen = set()
    scale_words = {"hazaar", "lakh", "crore", "karod", "million", "billion"}
    unit_words = {"saal", "year", "years", "din", "day", "days", "rupaye", "rs", "km", "kg", "kilo", "litre", "liter", "percent", "ghante", "mahine", "log", "ghar"}
    for idx in range(len(raw_toks)):
        if raw_toks[idx].isdigit() and idx + 1 < len(raw_toks):
            nxt = raw_toks[idx + 1]
            if nxt in scale_words and idx + 2 < len(raw_toks) and raw_toks[idx + 2] in unit_words:
                phr = f"{raw_toks[idx]} {nxt} {raw_toks[idx + 2]}"
            elif nxt not in _STOPWORDS_SEO and len(nxt) >= 2:
                phr = f"{raw_toks[idx]} {nxt}"
            else:
                phr = ""
            if phr and phr not in seen:
                seen.add(phr)
                chunks.append(phr)
        if raw_toks[idx] in _STOPWORDS_SEO or raw_toks[idx].isdigit():
            continue
        if idx + 1 < len(raw_toks):
            nxt = raw_toks[idx + 1]
            if nxt not in _STOPWORDS_SEO and nxt not in _GENERIC_HASHTAG_TOKENS and len(raw_toks[idx]) >= 3 and len(nxt) >= 3:
                pair = f"{raw_toks[idx]} {nxt}"
                if pair not in seen:
                    seen.add(pair)
                    chunks.append(pair)
    return chunks


def expand_seo_seed_keywords(
    topic: str,
    title: str = "",
    script_text: str = "",
    header_text: str = "",
) -> list[str]:
    """Generate clean, comma-free English + Hinglish search keywords without chopped disjoint noun pairs."""
    clean_topic = _clean_seo_phrase(topic)
    clean_title = _clean_seo_phrase(title)
    clean_header = _clean_seo_phrase(header_text)

    combined = f"{clean_topic} {clean_header} {clean_title}".strip()
    raw_words = re.findall(r"[A-Za-z0-9\u0900-\u097F]+", combined)
    entities: list[str] = []
    seen = set()
    i = 0
    while i < len(raw_words):
        w = raw_words[i]
        lw = w.lower()
        if lw.isdigit() and i + 1 < len(raw_words):
            nxt = raw_words[i + 1].lower()
            scale_words = {"hazaar", "lakh", "crore", "karod", "million", "billion"}
            unit_words = {"saal", "year", "years", "din", "day", "days", "rupaye", "rs", "km", "kg", "kilo", "litre", "liter", "percent", "ghante", "mahine", "log", "ghar"}
            if nxt in scale_words and i + 2 < len(raw_words) and raw_words[i + 2].lower() in unit_words:
                phrase = f"{lw} {nxt} {raw_words[i + 2].lower()}"
                if phrase not in seen:
                    seen.add(phrase)
                    entities.append(phrase)
                i += 3
                continue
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
            if lw in _STOPWORDS_SEO or lw in _GENERIC_HASHTAG_TOKENS or lw.isdigit():
                continue
            if len(lw) < 4 and lw not in _SHORT_DOMAIN_TOKENS:
                continue
            if lw not in seen:
                seen.add(lw)
                entities.append(lw)
                if len(entities) >= 8:
                    break

    contiguous = _extract_contiguous_phrases(f"{clean_header} {clean_topic} {clean_title}")
    specific_singles = [
        e for e in entities
        if e not in _GENERIC_HASHTAG_TOKENS
        and (len(e) >= 5 or e in _SHORT_DOMAIN_TOKENS or " " in e)
        and e not in {"ghar", "india", "gift", "skin", "paudhon", "pet", "bhare", "lage", "insaan"}
    ]
    core_lead = (
        contiguous[0]
        if contiguous
        else (specific_singles[0] if specific_singles else (entities[0] if entities else "science"))
    )

    seeds: list[str] = []
    for base_cand in (clean_topic, clean_header, clean_title):
        lc = base_cand.lower()
        if lc and 6 <= len(lc) <= 58:
            seeds.append(lc)
    for ch in contiguous[:3]:
        seeds.append(ch)
        if len(ch) <= 32:
            seeds.append(f"{ch} what if hindi")
    if core_lead:
        seeds.append(f"{core_lead} hindi facts" if not _looks_mostly_english(clean_topic) else f"what if {core_lead}")
        seeds.append(f"{core_lead} science facts hindi" if "science" in clean_topic.lower() or len(core_lead) <= 20 else f"{core_lead} shorts")
    seeds.extend([
        "what if hindi",
        "facts in hindi",
        "amazing facts in hindi",
        "science facts in hindi",
        "hindi facts shorts",
        "soch what if",
    ])
    for e in specific_singles[:4]:
        if " " in e or len(e) >= 6:
            seeds.append(e)
    out: list[str] = []
    seen_out = set()
    for raw_s in seeds:
        s = _clean_seo_phrase(raw_s).lower()
        if s and s not in seen_out:
            seen_out.add(s)
            out.append(s)
        if len(out) >= 13:
            break
    return out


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
    cleaned = re.sub(r"[ \t]+([,.;!?])", r"\1", cleaned)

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


def _extract_topic_subject(topic: str, base_title: str, header_text: str | None = None) -> str:
    """Prefer clean Hinglish subject phrase over raw English topic clauses without trailing commas."""
    for cand in (header_text or "", base_title or "", topic or ""):
        clean = _clean_seo_phrase(cand)
        if not clean:
            continue
        # Skip raw English sentence if clean Hinglish header/title is available
        if cand != (topic or "") or not header_text:
            clean = re.sub(r"^(?:agar\s+|what\s+if\s+|socho\s+agar\s+)", "", clean, flags=re.I)
            clean = re.sub(r"\b(?:toh kya hoga|toh kya|ho jaye)\b.*$", "", clean, flags=re.I).strip(" ?!.,:-")
            words = clean.split()
            if words and not _looks_mostly_english(clean):
                # Keep up to 6 tokens when '&' / connectors appear so outcome verbs like 'Band' are never chopped
                cap = 6 if "&" in words[:6] else 5
                return " ".join(words[:cap]).strip()
    clean_fallback = _clean_seo_phrase(header_text or base_title or topic or "")
    clean_fallback = re.sub(r"^(?:agar\s+|what\s+if\s+|socho\s+agar\s+)", "", clean_fallback, flags=re.I).strip(" ?!.,:-")
    return " ".join(clean_fallback.split()[:5]).strip() or "Ye Cheez"


def generate_title_variants(
    topic: str,
    base_title: str,
    header_text: str | None = None,
    script_text: str = "",
) -> list[dict]:
    """Generate 5 distinct High-CTR Hinglish/English title variants across 5 psychological angles, scored by lint_packaging."""
    from .hook_retention_scoring import lint_packaging

    subj = _extract_topic_subject(topic, base_title, header_text=header_text)
    clean_hdr = _EMOJI_ALL_RE.sub("", str(header_text or "")).strip()
    clean_topic = _EMOJI_ALL_RE.sub("", str(topic or "")).strip()
    num_candidates = list(re.finditer(
        r"\b(\d+(?:[.,]\d+)?(?:\s+(?:hazaar\s+crore|lakh\s+crore|hazaar|karod|crore|lakh|million|billion)(?:\s+(?:saal|year|years|din|day|days|rupaye|rs|km|kg|kilo|litre|liter|percent|ghante|mahine|log|ghar))?|\s+(?:sec|second|seconds|din|day|days|saal|year|years|percent|km|ghante|hafte|mahine|rupaye|kilo|kg|litre|liter)|[x%])?)\b",
        f"{topic} {base_title} {script_text}",
        re.I,
    ))
    best_num = next(
        (m.group(1).strip() for m in num_candidates if re.search(r"[a-z%]", m.group(1), re.I)),
        num_candidates[0].group(1).strip() if num_candidates else "",
    )
    concrete = re.sub(r"\s+percent\b", "%", best_num, flags=re.I)
    concrete = re.sub(r"\bhazaar\s+crore\b", "Hazaar Cr", concrete, flags=re.I)
    concrete = re.sub(r"\blakh\s+crore\b", "Lakh Cr", concrete, flags=re.I)
    concrete = " ".join(w.capitalize() if w.isalpha() and w.islower() else w for w in concrete.split())
    emoji_m = _EMOJI_ALL_RE.search(f"{base_title} {header_text or ''}")
    em = f" {emoji_m.group(0)}" if emoji_m else ""

    q_base = (clean_hdr or base_title or topic or "").strip()
    if q_base and not q_base.endswith("?"):
        q_base += "?"

    hi_lead = subj if not _looks_mostly_english(subj) else (clean_hdr.rstrip("?!") or subj)
    hdr_content = [
        w for w in re.findall(r"[A-Za-z0-9\u0900-\u097F]+", clean_hdr.lower())
        if w not in _STOPWORDS_SEO and len(w) >= 2
    ]
    hi_words = hi_lead.split()
    if hdr_content and len(hdr_content) >= 3 and len(hi_words) >= 3:
        # Leave at least 1 header keyword out so complementary title angles avoid exact duplicate warnings,
        # while NEVER chopping off the trailing core noun when the lead opens with a currency/number (e.g. "Rs 10 Litre Petrol").
        keep_n = max(2, min(len(hi_words) - 1, len(hdr_content) - 1))
        if re.match(r"^(?:rs\.?|₹|\d+)", hi_words[0], re.I) and len(hi_words) >= 3:
            qty_prefix = (
                hi_words[:2]
                if len(hi_words) >= 4 and (
                    re.match(r"^(?:rs\.?|₹)$", hi_words[0], re.I)
                    or re.match(r"^(?:sec|second|seconds|min|din|ghante|saal|mahine|kg|litre|liter|lakh|crore|hazaar)$", hi_words[1], re.I)
                )
                else [hi_words[0]]
            )
            qty_fillers = {
                "aaj", "kal", "ab", "abhi", "mile", "ho", "toh", "hoga", "hogi", "honge",
                "litre", "liter", "kilo", "kg", "din", "saal", "mahine", "sec", "second", "min",
                "mein", "par", "pe", "se", "ka", "ke", "ki", "ko", "aur", "ya", "rupaye", "rupees",
            }
            rest_words = hi_words[len(qty_prefix):]
            rest_content = [
                w for w in rest_words
                if w.lower().strip(":,-?!") not in qty_fillers
            ]
            if len(rest_content) >= 2:
                trimmed_words = qty_prefix + rest_content[:2]
            elif rest_content:
                trimmed_words = qty_prefix + [rest_content[0]]
            else:
                trimmed_words = list(hi_words[:3])
        else:
            trimmed_words = list(hi_words[:keep_n])
            # Ensure at least 2 real content words (never stop on 'Saanp Ki' or 'Duniya Ke')
            content_count = sum(1 for w in trimmed_words if w.lower().strip(":,-?!") not in _STOPWORDS_SEO and w.lower().strip(":,-?!") not in {"tarah", "jaisa", "jaisi", "wale", "wali"})
            idx_c = keep_n
            while content_count < 2 and idx_c < len(hi_words) and len(trimmed_words) < 4:
                nxt_w = hi_words[idx_c]
                trimmed_words.append(nxt_w)
                if nxt_w.lower().strip(":,-?!") not in _STOPWORDS_SEO and nxt_w.lower().strip(":,-?!") not in {"tarah", "jaisa", "jaisi", "wale", "wali"}:
                    content_count += 1
                idx_c += 1
            # Preserve critical What-If outcome verbs (e.g. "Band", "Gayab", "Toota") & paired negation ("Na Toota")
            outcome_verbs = {
                "band", "bandh", "gayab", "free", "maaf", "sasta", "mehenga", "khatam",
                "zero", "ruk", "double", "aadha", "ulta", "toota", "toote", "sookh",
                "sookhe", "utaari", "utaare", "copy", "leak", "gir", "bahe", "badle", "chhile",
                "skin",
            }
            dropped = hi_words[len(trimmed_words):]
            verb_idx = next((idx for idx, w in enumerate(dropped) if w.lower().strip(":,-?!") in outcome_verbs), None)
            if verb_idx is not None:
                key_verb = dropped[verb_idx]
                neg_tok = dropped[verb_idx - 1] if verb_idx > 0 and dropped[verb_idx - 1].lower().strip(":,-?!") in {"na", "nahi", "nahin"} else None
                if all(w.lower().strip(":,-?!") != key_verb.lower().strip(":,-?!") for w in trimmed_words):
                    temporal_fill = {"aaj", "kal", "ab", "abhi", "se", "mein", "par"}
                    if neg_tok is not None:
                        trimmed_words.extend([neg_tok, key_verb])
                    elif len(trimmed_words) >= 3 and trimmed_words[-1].lower().strip(":,-?!") in temporal_fill:
                        trimmed_words[-1] = key_verb
                    else:
                        trimmed_words.append(key_verb)
        trailing_fillers = {"aur", "ya", "ka", "ke", "ki", "ko", "se", "mein", "par", "pe", "and", "or", "in", "on", "of", "the", "a", "an", "kal", "aaj", "kabhi", "na", "nahi", "nahin", "bhi", "toh", "tarah"}
        while len(trimmed_words) > 1 and trimmed_words[-1].lower().strip(":,-") in trailing_fillers:
            trimmed_words.pop()
        short_lead = " ".join(trimmed_words).strip()
    else:
        short_lead = hi_lead

    en_topic = clean_topic if _looks_mostly_english(clean_topic) else f"What If {hi_lead}?"
    if not en_topic.lower().startswith("what if"):
        en_topic = f"What If {en_topic}?"
    elif not en_topic.endswith("?"):
        en_topic += "?"

    scale_line = (
        f"{short_lead}: {concrete} Ka Asar?{em}"
        if concrete and concrete.lower() not in short_lead.lower()
        else f"{short_lead}: Sabse Pehle Kya Badlega?{em}"
    )

    curiosity_title = q_base
    if (
        curiosity_title
        and not _looks_mostly_english(curiosity_title)
        and not re.search(r"\b(?:kya\s+hoga|ho\s+jaye\s+toh)\b", curiosity_title, re.I)
    ):
        trimmed_q = curiosity_title.rstrip(" ?!.,:-")
        if re.search(r"\btoh$", trimmed_q, re.I):
            expanded_q = f"{trimmed_q} Kya Hoga?{em}"
        elif re.search(r"\b(?:band|bandh|free|maaf|sookh|gayab|khatam|mile|chale|toota|toote|utaari|utaare|copy|hote)\b", trimmed_q, re.I):
            expanded_q = f"{trimmed_q} Toh Kya Hoga?{em}"
        else:
            expanded_q = ""
        if expanded_q and len(expanded_q) <= 54:
            curiosity_title = expanded_q

    raw_candidates = [
        ("Curiosity Question", curiosity_title),
        ("Misconception Flip", f"{short_lead}: Asli Sach Kya Hota?{em}"),
        ("Countdown / Scale", scale_line),
        ("Contrarian Shock", f"Asli Khatra Kuch Aur Tha: {short_lead}"),
        ("Search-Intent Query", en_topic),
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
    variants.sort(key=lambda x: (-x["packaging_score"], len(x["issues"]), x["chars"]))
    return variants


def _select_top_domino_points(candidates: list[str], limit: int = 3) -> list[str]:
    """Rank narrative domino beats by numeric stats & timeline specificity while preserving chronological order."""
    clean = [
        c.strip() for c in candidates
        if c and len(c.split()) >= 5
        and not re.match(r"^(?:par\s+yahin|socho|ab\s+batao|toh\s+batao|lekin\s+asli)\b", c.strip(), re.I)
    ]
    if not clean:
        return [c.strip() for c in candidates if c and c.strip()][:limit]

    scored: list[tuple[int, int, str]] = []
    for idx, sent in enumerate(clean):
        pts = 0
        if re.search(r"\b\d+(?:[.,]\d+)?\s*(?:%|percent|crore|lakh|hazaar|karod|billion|million|ghante|din|saal)?\b", sent, re.I):
            pts += 5
        if re.search(r"\b(?:pehle|hour|ghante|din|teesre|saatve|24|48|7)\b", sent, re.I):
            pts += 3
        if re.search(r"\b(?:bharat|india|delhi|assam|rbi|bank|bijli|paani|petrol|kheti|workers|metro|hospital|chai|ganga|yamuna)\b", sent, re.I):
            pts += 2
        scored.append((pts, -idx, sent))

    top = sorted(scored, key=lambda item: (-item[0], -item[1]))[:limit]
    order_map = {id(sent): i for i, sent in enumerate(clean)}
    return [item[2] for item in sorted(top, key=lambda item: order_map[id(item[2])])]


def build_youtube_ai_citation_pack(
    topic: str,
    title: str,
    script_text: str,
    phrases: list[dict] | None,
    seed_keywords: list[str],
    watermark: str = "@SochWhatIf",
) -> dict:
    """Build YouTube Shorts SEO description (NO chapters, NO comma keyword stuffing), topic tags, and pinned debate."""
    sents = [s.strip() for s in re.split(r"(?<=[.?!।])\s+", script_text.strip()) if s.strip()]
    lead_q = title.strip()
    if "?" not in lead_q:
        lead_q = f"{lead_q}?"
    lead_q = lead_q[:95]

    summary_line = sents[0] if sents else topic
    mid_pool = sents[1:-1] if len(sents) > 3 else sents[1:]
    key_points = _select_top_domino_points(mid_pool, limit=3) or [summary_line]

    topic_tags: list[str] = []
    ordered_kw = [
        kw for kw in seed_keywords
        if len(kw.split()) <= 2 and not re.search(r"\b(?:what if|hindi facts|shorts)\b", kw, re.I)
    ] + list(seed_keywords)
    for kw in ordered_kw:
        tok = re.sub(r"[^a-zA-Z0-9]", "", kw.title())
        if tok.lower() in _GENERIC_HASHTAG_TOKENS:
            continue
        if 4 <= len(tok) <= 24 and f"#{tok}".lower() not in FILLER_HASHTAGS:
            tag = f"#{tok}"
            if tag.lower() not in {x.lower() for x in topic_tags}:
                topic_tags.append(tag)
        if len(topic_tags) >= 2:
            break
    niche_fact_tag = (
        "#ScienceFacts"
        if re.search(r"\b(?:physics|time|roshni|light|space|skin|photosynthesis|dhoop|ocean|paani|samundar|oxygen|brain|earth|gravity|science)\b", f"{topic} {script_text}", re.I)
        else "#HindiFacts"
    )
    # Place high-discovery format + topic + Hindi niche hashtags FIRST so YouTube's 3 clickable above-title links build reach.
    ordered_hashtags = ["#Shorts", *topic_tags[:1], niche_fact_tag, "#WhatIfHindi", *topic_tags[1:], "#SochWhatIf"]
    yt_hashtags = list(dict.fromkeys(ordered_hashtags))[:5]

    long_horizon = bool(re.search(r"\b(?:crore\s+saal|lakh\s+saal|hazaar\s+saal|century|sadiyon|itihaas|history|pangea)\b", f"{topic} {script_text}", re.I))
    short_horizon = not long_horizon and bool(re.search(r"\b(?:hour|ghante|din|day|days|week|hafte|kal|subah|24|48|7\s+din)\b", f"{topic} {script_text}", re.I))
    timeline_clause = (
        "Pehle pal se aakhir tak kya-kya badalta:"
        if short_horizon
        else "Is What-If scenario mein aage kya-kya badalta:"
    )
    cta_variants = [
        f"Roz naye Hindi What-If & Science breakdowns: {watermark}",
        f"Aise aur What-If stories Hindi mein dekhne ke liye: {watermark}",
        f"Science aur real-life What-If scenarios in Hindi: {watermark}",
        f"Har din ek naya What-If experiment Hindi mein: {watermark}",
    ]
    cta_line = cta_variants[sum(ord(ch) for ch in (topic or lead_q)) % len(cta_variants)]
    desc_parts = [
        f"{summary_line}",
        "",
        timeline_clause,
        *[f"- {kp}" for kp in key_points],
        "",
        cta_line,
        " ".join(yt_hashtags),
    ]
    yt_desc = "\n".join(desc_parts).strip()[:5000]

    core_takeaway = key_points[-1] if key_points else summary_line
    closing_sent = sents[-1] if sents else ""
    if closing_sent and "?" in closing_sent:
        clean_closing = _clean_debate_question(closing_sent)
        pinned_comment = clean_closing if len(clean_closing) >= 18 else closing_sent.strip()
    else:
        pinned_comment = (
            f"Aapke hisaab se {core_takeaway.rstrip('.?!')} ke baad sabse pehle zindagi mein kya badalta? 👇"
        )

    visible_100 = yt_desc[:100]
    checklist = {
        "question_shaped_title": "?" in lead_q,
        "spoken_complete_answers": len(sents) >= 4,
        "cleaned_srt_captions": True,
        "no_chapters_shorts_compliant": True,
        "structured_text_breakdown": len(key_points) >= 2,
        "pinned_summary_comment": bool(pinned_comment),
        "hashtag_count_within_5_in_desc": 3 <= len(yt_hashtags) <= 5,
    }
    return {
        "title": lead_q,
        "visible_before_more_100": visible_100,
        "description": yt_desc,
        "hashtags": yt_hashtags,
        "top3_title_bar_hashtags": yt_hashtags[:3],
        "tags": seed_keywords[:14],
        "chapters": [],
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


def _build_ig_first_line_hook(first_line: str, header_title: str, fallback: str) -> str:
    """Create a crisp complete-word Hinglish curiosity hook (<=95 chars) that invites tapping '...more'."""
    raw = (first_line or header_title or fallback or "").strip()
    raw = re.sub(r"\s+", " ", raw)
    if len(raw) <= 50:
        suffix = "Par 99% log aage ka twist miss kar dete hain..."
        if len(raw) + 1 + len(suffix) <= 95:
            return f"{raw} {suffix}"
        return raw
    if len(raw) <= 58:
        suffix = "Par asli twist abhi baaki hai..."
        if len(raw) + 1 + len(suffix) <= 95:
            return f"{raw} {suffix}"
        return raw
    if len(raw) <= 95:
        return raw
    trimmed = raw[:92].rsplit(" ", 1)[0].rstrip(" ,.-?!")
    return f"{trimmed}..."


def _clean_debate_question(sent: str) -> str:
    """Strip leading 'Ab batao,' / 'Toh kya chunoge' filler before phrasing caption debate questions."""
    s = re.sub(
        r"^(?:(?:toh|ab|phir)\s+)?(?:kya\s+chunoge|batao|socho|aap\s+kya\s+chunoge)[,:\s—-]+",
        "",
        str(sent or "").strip(),
        flags=re.I,
    )
    if s:
        s = s[0].upper() + s[1:]
    return s


def build_multiplatform_seo_pack(
    cfg: dict,
    out_video: Path,
    srt_path: Path | None = None,
    cover_path: Path | None = None,
    out_json: Path | None = None,
) -> dict:
    """Build unified YouTube Shorts, Instagram Reels, and Facebook Reels SEO pack matching exact platform upload UIs."""
    header_title = _extract_title_lines_text(cfg)
    phrases = cfg.get("phrases") or []
    sents_all = []
    full_script = " ".join(str(p.get("text", "") if isinstance(p, dict) else p).strip() for p in phrases).strip()
    if full_script:
        sents_all = [s.strip() for s in re.split(r"(?<=[.?!।])\s+", full_script) if s.strip()]
    first_line = (sents_all[0] if sents_all else ((str(phrases[0].get("text", "") if isinstance(phrases[0], dict) else phrases[0]).strip()) if phrases else header_title))

    raw_topic = str(cfg.get("topic") or "").strip()
    if raw_topic and "_" in raw_topic and " " not in raw_topic:
        raw_topic = header_title or first_line or raw_topic.replace("_", " ").strip().title()
    topic_str = (raw_topic or header_title or first_line).strip()
    raw_base = str(cfg.get("seo_title") or cfg.get("title") or "").strip()
    if raw_base and "_" in raw_base and " " not in raw_base:
        raw_base = ""
    base_title = (raw_base or header_title or first_line or topic_str).strip()
    watermark = str(cfg.get("watermark") or "@SochWhatIf").strip()

    seed_keywords = expand_seo_seed_keywords(topic_str, base_title, full_script, header_text=header_title)
    title_variants = generate_title_variants(topic_str, base_title, header_text=header_title, script_text=full_script)
    non_dup = [
        v for v in title_variants
        if not any((i.get("code") == "duplicate") for i in (v.get("issues") or []))
    ]
    best_variant = (
        non_dup[0]
        if non_dup and title_variants and non_dup[0]["packaging_score"] >= max(65, title_variants[0]["packaging_score"] - 10)
        else (title_variants[0] if title_variants else None)
    )
    best_title = (best_variant["title"] if best_variant else base_title)[:60].strip()

    yt_pack = build_youtube_ai_citation_pack(
        topic=topic_str,
        title=best_title,
        script_text=full_script or topic_str,
        phrases=phrases,
        seed_keywords=seed_keywords,
        watermark=watermark,
    )
    yt_pack["tags_csv"] = ", ".join(yt_pack["tags"])

    # Instagram Reels: ONLY ONE field (Caption) with scroll-stopping Line 1 before '...more' + natural story context + 3-5 hashtags inside caption
    ig_tags_raw = [t for t in yt_pack["hashtags"] if t.lower() not in {"#shorts", "#ytshorts"} and t.lower() not in FILLER_HASHTAGS]
    if "#WhatIfIndia" not in ig_tags_raw:
        ig_tags_raw.append("#WhatIfIndia")
    ig_hashtags = ig_tags_raw[:5]

    ig_hook_line1 = _build_ig_first_line_hook(first_line, header_title, topic_str)
    # Keep final Act-3 twist/takeaway unspoiled inside the video when script has >=5 sentences
    ig_mid_slice = sents_all[1:-2] if len(sents_all) >= 5 else sents_all[1:-1]
    story_points = _select_top_domino_points(
        [
            s for s in ig_mid_slice
            if len(s.split()) >= 6 and not re.match(r"^(?:par\s+yahin|socho|haan,)\b", s, re.I)
        ],
        limit=2,
    )
    closing_sent = sents_all[-1] if sents_all else ""
    clean_q = _clean_debate_question(closing_sent)
    debate_line = (
        clean_q
        if clean_q and "?" in clean_q
        else "Aapke hisaab se is scenario mein aage sabse pehle kya badlega? Comment mein batao!"
    )
    natural_search_kw = next(
        (
            re.sub(r"\s+(?:kya\s+hoga|kya\s+hota)$", "", re.sub(r"^(?:agar\s+)", "", kw, flags=re.I), flags=re.I).strip()
            for kw in seed_keywords
            if len(kw.split()) >= 2 and len(kw.split()) <= 5 and "&" not in kw and "_" not in kw
            and not re.search(r"\b(?:what\s+if|hindi\s+facts|shorts|soch\s+what\s+if)\b", kw, re.I)
        ),
        seed_keywords[0] if seed_keywords else topic_str,
    )
    natural_search_kw = re.sub(r"\s+(?:kya\s+hoga|kya\s+hota)$", "", re.sub(r"^(?:agar\s+)", "", natural_search_kw, flags=re.I), flags=re.I).strip() or topic_str
    body_mid = " ".join(story_points).strip()
    if body_mid:
        if natural_search_kw.lower() not in body_mid.lower() and natural_search_kw.lower() not in ig_hook_line1.lower():
            body_mid = f"{body_mid} Is {natural_search_kw} scenario ka asar seedha roz ki zindagi par padta hai."
    else:
        body_mid = f"{natural_search_kw} badalte hi sabse pehle aapka daily routine hilega."

    dm_nudges = [
        "Apne us dost ko DM mein bhejo jo is par sabse pehle react karega!",
        "Friends ya family group mein bhejo — dekhte hain kaun sahi nikalta hai!",
        "Yeh fact save karke rakho aur best friend ko send karo — woh kya chunega?",
    ]
    nudge = dm_nudges[sum(ord(c) for c in (topic_str or "x")) % len(dm_nudges)]
    ig_caption = (
        f"{ig_hook_line1}\n\n"
        f"{body_mid}\n\n"
        f"{debate_line} {nudge}\n\n"
        + " ".join(ig_hashtags)
    )
    ig_human = lint_human_copy(ig_caption)
    ig_caption_clean = ig_human["humanized_text"]
    ig_lint = lint_instagram_caption(ig_caption_clean, target_keywords=[natural_search_kw], truncate=125)

    # Facebook Reels: Title + Description (hashtags inside Description) + Tags + Pinned Comment
    fb_hook = (first_line or header_title).strip()
    if len(fb_hook) > 95:
        fb_hook = (fb_hook[:95].rsplit(" ", 1)[0] if " " in fb_hook[:95] else fb_hook[:95]) + "..."
    fb_hashtags = ig_hashtags[:2]
    fb_desc_line2 = debate_line if "?" in debate_line else "Aapka pehla step kya hoga? Comment mein batao!"
    fb_caption_raw = f"{fb_hook}\n{fb_desc_line2}\n\n" + " ".join(fb_hashtags)
    fb_description = lint_human_copy(fb_caption_raw)["humanized_text"]
    fb_lint = lint_facebook_post(fb_description)
    fb_variant = next((v for v in (non_dup + title_variants) if v["title"][:60].strip() != best_title), None)
    fb_title = (fb_variant["title"] if fb_variant else best_title)[:60].strip()
    fb_tags = seed_keywords[:10]

    human_audit = lint_human_copy(yt_pack["description"] + "\n" + ig_caption_clean + "\n" + fb_description + "\n" + yt_pack["pinned_comment"])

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
            "caption": ig_caption_clean,
            "first_line_hook": ig_hook_line1,
            "hashtags": ig_hashtags,
            "visible_before_more_125": ig_lint["visible_before_more"],
            "preview_box": ig_lint["preview_box"],
            "lint": ig_lint,
        },
        "facebook_reels": {
            "title": fb_title,
            "description": fb_description,
            "caption": fb_description,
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
    """Render platform-exact 1-click copyable Markdown code blocks (YT: 4, IG: 1 Caption only, FB: 4)."""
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
        _blk("Pinned Comment", str(yt.get("pinned_comment") or "")),
        "",
        "### 2. Instagram Reels",
        _blk("Caption", str(ig.get("caption") or "")),
        "",
        "### 3. Facebook Reels",
        _blk("Title", str(fb.get("title") or "")),
        _blk("Description", str(fb.get("description") or fb.get("caption") or "")),
        _blk("Tags (tags_csv)", str(fb.get("tags_csv") or "")),
        _blk("Pinned Comment", str(fb.get("pinned_comment") or "")),
    ]
    return "\n\n".join(sections)
