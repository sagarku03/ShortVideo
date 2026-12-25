"""@SochWhatIf 'What If Scenarios' Shorts & Reels growth engine: 21 bilingual EN/Hinglish hook formulas,
hook scorer, title/header packaging linter, retention leak analyzer, and outlier ranker.
"""

import csv
import json
import re
import statistics
from pathlib import Path

HOOK_FORMULAS = [
    {
        "id": "the-statistic",
        "name": "The Statistic",
        "shape": "A striking number, speed, or year in a What-If trigger, stated flat, then its chain reaction.",
        "example": "Agar aaj Prithvi 5 second ke liye ghumna band kar de, toh samundar 1,600 km/h se shehron mein ghus jayega.",
        "fails_when": "Number feels fake or vague; anchor to a concrete year, percentage, speed, or count.",
        "match": [
            r"\b\d+(\.\d+)?\s?%",
            r"\b\d+\s+(out of|in|mein se)\s+\d+\b",
            r"\b(1[6-9]\d{2}|20\d{2})\b",
            r"\b\d+\s?(crore|lakh|karod|million|billion|km|k)\b",
        ],
    },
    {
        "id": "someone-elses-result",
        "name": "Alternate Timeline Shift",
        "shape": "Point to a specific historic/real event or timeline and flip its outcome.",
        "example": "Agar Titanic us raat iceberg se bach jaati, toh aaj 1,500 logon aur ocean laws ka itihaas kya hota?",
        "fails_when": "Vague hypothetical with no concrete baseline event.",
        "match": [
            r"\b(this|ye|is)\s+(ship|kingdom|city|country|empire|planet|event|raja)\b",
            r"\bwent from .* to\b",
            r"\b\d+\s+se\s+\d+",
        ],
    },
    {
        "id": "the-mistake",
        "name": "The Misconception Flip",
        "shape": "Call out what most people wrongly assume would happen in this What-If scenario.",
        "example": "Agar aap sochte ho Chand gayab hone se sirf raat andheri hogi, toh pehle 24 ghante mein hi duniya palat jayegi.",
        "fails_when": "Common assumption is missing or trivial.",
        "match": [
            r"\b(you('re| are)|aap|tum)\s+(probably |still |bhi )?(think|assume|sochte|maante)\b",
            r"\bthe (mistake|myth|reason)\s+(everyone|most people|nobody)\b",
            r"\b(sabse badi galatfehmi|sirf itna nahi|stop thinking)\b",
        ],
    },
    {
        "id": "contrarian-flip",
        "name": "Contrarian What-If",
        "shape": "State what everyone imagines would happen in a scenario, then reveal the real chain reaction.",
        "example": "Sab sochte hain Sona unlimited mil jaye toh sab ameer honge — par 48 ghante mein poori economy crash ho jayegi.",
        "fails_when": "Reads like clickbait if the first domino beat lacks proof.",
        "match": [
            r"\b(everyone|sab log|log)\s+(says|thinks|imagines|kehte|sochte)\b",
            r"\bis (actually )?wrong\b",
            r"\b(nobody tells|koi nahi sochta|galat hai|bilkul ulta|sach toh)\b",
        ],
    },
    {
        "id": "the-reveal",
        "name": "The What-If Reveal",
        "shape": "Drop the exact 'What If' premise directly in Frame 1.",
        "example": "Agar 1849 mein Kohinoor kabhi Bharat se bahar na gaya hota, toh aaj 2026 mein wo kis vault mein hota?",
        "fails_when": "Delays the core 'What If' twist past 3 seconds.",
        "match": [
            r"\b(what if|imagine if|suppose|here('s| is) what happens)\b",
            r"\b(agar\s+.*\s+(hota|hoti|na )|socho agar|kya hota agar|dekho)\b",
        ],
    },
    {
        "id": "the-superlative",
        "name": "The Extreme Scale",
        "shape": "Take the largest, deepest, fastest, or rarest subject into a What-If test.",
        "example": "Agar duniya ki sabse gehri Mariana Trench aaj poori sookh jaye, toh 72 ghante mein neeche kya dikhega?",
        "fails_when": "Generic adjectives ('amazing/crazy') instead of real scale.",
        "match": [
            r"\bthe (deepest|largest|fastest|coldest|only|most expensive|oldest|biggest)\b",
            r"\b(sabse|duniya ka sabse|sabse bada)\b",
        ],
    },
    {
        "id": "the-clock",
        "name": "The Countdown Scenario",
        "shape": "Track the What-If fallout across exact seconds, hours, or days.",
        "example": "Agle 60 seconds mein dekho — agar Internet 7 din ke liye poori duniya mein band ho jaye toh kya hoga?",
        "fails_when": "Timeline skips randomly instead of escalating by the clock.",
        "match": [
            r"\bin (the next )?\d+\s+(seconds|minutes|hours|days|years)\b",
            r"\b(agle|sirf|pehle)\s+\d+\s+(second|seconds|minute|ghante|din|saal)\b",
            r"\b(for \d+ (seconds|hours|days)|ke liye band)\b",
        ],
    },
    {
        "id": "i-tried-it",
        "name": "Instant Simulation",
        "shape": "Drop the viewer right inside Minute 1 of a hypothetical physics/world shift.",
        "example": "Imagine karo 10 minute ke liye gravity 50% kam ho gayi — aapke shehar mein pehli cheez kya udegi?",
        "fails_when": "Stays abstract instead of showing concrete Minute-1 sights.",
        "match": [
            r"\b(imagine|suppose|maan lo|socho)\s+(karo|for|if|ek)\b",
            r"\bfor \d+\s+(seconds|minutes|days)\b|\b\d+\s+(minute|din|ghante)\s+ke liye\b",
        ],
    },
    {
        "id": "the-question",
        "name": "The What-If Question",
        "shape": "Open straight with a sharp speculative question nobody can stop watching.",
        "example": "Agar kal se duniya ki saari nadiyan ulta behne lagein, toh kaunsa shehar sabse pehle doobega?",
        "fails_when": "Feels vague instead of visually concrete.",
        "match": [
            r"^(what|why|how|when|which|could|would|agar|kya|kyun|kaise|kaun)\b",
            r"\?\s*$",
        ],
    },
    {
        "id": "the-before-after",
        "name": "Timeline Before & After",
        "shape": "Contrast normal baseline reality against the altered What-If world.",
        "example": "Pehle ek shant subah thi — par agar Suraj 1 ghante pehle doob jaye toh har desh mein kya badlega?",
        "fails_when": "Both states look identical.",
        "match": [
            r"\bbefore\b.*\bafter\b|\bpehle\b.*\b(ab|aaj|par agar)\b",
            r"\bused to\b|\bnormal .* vs\b",
        ],
    },
    {
        "id": "the-teardown",
        "name": "Domino Chain Breakdown",
        "shape": "Trace a massive What-If scenario step by step from Trigger to Fallout.",
        "example": "Chaliye step-by-step dekhte hain — agar Sahara desert aaj hara jungle ban jaye toh Amazon ka kya hoga?",
        "fails_when": "Jumps to conclusions without showing the chain reaction.",
        "match": [
            r"\b(break(ing)? down|step[- ]by[- ]step|chain reaction)\b",
            r"\b(tod kar|step by step|domino)\b",
        ],
    },
    {
        "id": "the-stack",
        "name": "Two Forces Collide",
        "shape": "Smash two eras, systems, or natural forces together in one What-If scenario.",
        "example": "Agar 1900 ki steam train aur aaj ka AI grid ek hi din takraya toh sabse pehle kya fail hoga?",
        "fails_when": "Combined elements do not clash meaningfully.",
        "match": [
            r"\b\w+\s+(plus|\+|aur)\s+\w+\b",
            r"\b(collide|takra|together|dono mil)\b",
        ],
    },
    {
        "id": "the-warning",
        "name": "The Fragile System Warning",
        "shape": "Show how quickly an everyday Earth/tech/history pillar collapses if removed.",
        "example": "Agar kal samundar ka saara namak achanak gayab ho jaye, toh 7 din mein Earth ka weather system toot jayega.",
        "fails_when": "Exaggerated panic with no physical mechanism.",
        "match": [
            r"\b(collapse|disappear|vanish|run out|stop working)\b",
            r"\b(gayab ho|band ho jaye|toot jayega|ruk jaye)\b",
        ],
    },
    {
        "id": "the-list",
        "name": "Numbered Fallout",
        "shape": "Declare the exact 3–5 domino effects before they rapid-fire across the screen.",
        "example": "3 cheezein jo 5 minute mein hongi agar kal se poori duniya ki bijli chali jaye!",
        "fails_when": "Items repeat the same consequence.",
        "match": [
            r"^\d+\s+\w+",
            r"\b(here are|these|\d+\s+(things|cheezein|events|steps))\b",
        ],
    },
    {
        "id": "the-receipt",
        "name": "The Historical / Scientific Artifact",
        "shape": "Anchor the What-If scenario in a real map, treaty, fossil, or measurement.",
        "example": "Ye 1912 ka asli route map hai — agar ship sirf 3 degree left mudi hoti toh aaj itihaas kya hota?",
        "fails_when": "Fake data or invented quote.",
        "match": [
            r"\b(map|treaty|data|record|fossil|measurement|proof)\b",
            r"\b(asli naksha|asli record|ye dekho|itihaas mein)\b",
        ],
    },
    {
        "id": "the-insider",
        "name": "Hidden Chain Reaction",
        "shape": "Expose the unexpected secondary domino effect nobody predicts first.",
        "example": "Agar sab ped ek saal ke liye patte girana band kar dein, toh pehla asar oxygen par nahi mitti par padega.",
        "fails_when": "Stating an obvious first-order guess.",
        "match": [
            r"\b(nobody predicts|actually|first to fall|hidden effect)\b",
            r"\b(koi nahi sochta|asli asar|chhupa asar|pehle is par)\b",
        ],
    },
    {
        "id": "the-impossible",
        "name": "Counterintuitive Physics / History",
        "shape": "A bizarre yet real consequence that happens in a counterfactual scenario.",
        "example": "Bina kisi war ya bomb ke, sirf ek asteroid pass hone par Prithvi ka 1 din 26 ghante ka ho sakta hai.",
        "fails_when": "Breaks logic instead of following real cause-and-effect.",
        "match": [
            r"\b(without|even without|zero|never)\b",
            r"\b(bina kisi|bina ek|aaj bhi ho sakta)\b",
        ],
    },
    {
        "id": "the-comparison",
        "name": "Scenario vs Scenario",
        "shape": "Compare two alternate What-If timelines head-to-head.",
        "example": "Bina Chand ki Prithvi vs Bina Suraj ke 24 ghante — dono mein se pehle zindagi kahan rukegi?",
        "fails_when": "No sharp difference in outcome.",
        "match": [
            r"\b(vs\.?|versus|which (one )?(survives|wins|falls)|fark|muqabla)\b",
        ],
    },
    {
        "id": "the-origin",
        "name": "The Turning Point Fork",
        "shape": "Zoom onto the single split-second fork where history or nature could have gone left instead of right.",
        "example": "Agar 6.6 crore saal pehle wo asteroid miss ho gaya hota, toh aaj in shehron mein kaun raj kar raha hota?",
        "fails_when": "Slow textbook background before the fork appears.",
        "match": [
            r"\b(turning point|missed|never happened|fork in)\b",
            r"\b(miss ho|na hua hota|us ek pal)\b",
        ],
    },
    {
        "id": "the-deadline",
        "name": "Present-Day Clock Freeze",
        "shape": "Apply the What-If trigger straight to TODAY'S exact year so the stakes feel immediate.",
        "example": "2026 mein aaj ke din agar ek mahine ke liye saari flights ruk jayein, toh world supply kitne ghante mein rukegi?",
        "fails_when": "Disconnected past tense with no concrete modern impact.",
        "match": [
            r"\b((right now|today|this month|for \d+ (hours|days)))\b",
            r"\b(aaj ke din|202[5-9]|is waqt|abhi)\b",
        ],
    },
    {
        "id": "the-direct-address",
        "name": "Viewer Inside The Scenario",
        "shape": "Place the viewer physically inside Frame 1 of the What-If shift in the first 6 words.",
        "example": "Agar aap is waqt 10th floor par khade ho aur gravity 3 second ke liye ulta chal pade, toh aap kahan honge?",
        "fails_when": "Generic greetings instead of dropping the viewer straight inside the event.",
        "match": [
            r"^(if you|imagine you|agar aap|agar tum)\b",
            r"\b(where would you|aap kahan|aapke aas-paas|tumhare ghar)\b",
        ],
    },
]

FILLER_WORDS = {
    "basically", "actually", "literally", "just", "really", "very", "so", "kind", "sort", "like",
    "guys", "hey", "welcome", "today", "video", "subscribe", "channel",
    "dosto", "namaste", "hello", "aaj", "hum", "baat", "karne", "wale", "hain",
}
VAGUE_WORDS = {
    "amazing", "incredible", "insane", "crazy", "huge", "massive", "game", "changer", "secret",
    "powerful", "ultimate", "best", "revolutionary", "mind", "blowing", "unbelievable", "epic",
    "perfect", "complete", "everything", "khatarnak", "gazab", "zabardast", "kamaal",
}
STOP_WORDS = {
    "the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "are", "with", "your",
    "you", "my", "i", "this", "that", "it", "how", "what", "why",
    "ka", "ki", "ke", "ko", "mein", "me", "se", "aur", "hai", "hain", "ho", "toh", "ye", "yeh",
    "ek", "par", "bhi", "kya", "kyun", "kaise", "aap", "tum", "hum",
}

CONCRETE_RE = re.compile(
    r"(?:\b\d[\d,.]*\s?(?:%|k|m|x|s|h|km|crore|lakh|karod|million|billion)?\b|\$\d|\₹\s?\d|"
    r"\b\d+\s?(?:second|seconds|minute|minutes|hour|hours|day|days|week|weeks|month|months|year|years|din|saal|ghante)\b)",
    re.I,
)
YOU_RE = re.compile(r"(?:\b(?:you|your|you're|youre|yourself|aap|aapka|aapki|aapko|tum|tumhara|tumhe|apna|apne|duniya|earth|bharat)\b|आप|आपका|आपकी|आपको|तुम|तुम्हारा|अपना|अपने|दुनिया|धरती|भारत)", re.I)
STAKE_RE = re.compile(
    r"(?:\b(?:lose|lost|collapse|vanish|freeze|crash|destroy|wipeout|extinct|explode|shutdown|flood|war|fail|cost|risk|stop|never|die|dead|"
    r"khatam|nuksan|barbaad|chheen|cheen|qaid|tabah|doob|band|toot|palat|paltega|ruk|ruke|rukega|rukegi|gayab|udega|ukhad|"
    r"badlega|badlegi|badlenge|aage|kaisi|kaisa|timeline|nayi\s+duniya|asar|banegi|banega|bachega|chalegi|milegi|hisaab|hungama|sannata)\b|"
    r"खत्म|नुकसान|बर्बाद|तबाह|डूब|बंद|गायब|धमाका|भूकंप|खतरा|बदलेगा|बदलेगी|आगे)",
    re.I,
)
CURIOSITY_RE = re.compile(
    r"(?:\b(?:what if|imagine|suppose|why|how|what|which|until|before|but|nobody|almost|except|reason|actually|"
    r"agar|kya hota|hota toh|kyun|kyu|kaise|kya|kaun|par|lekin|zara socho|socho|maan lo|dekho)\b|"
    r"अगर|क्या होता|क्यों|कैसे|क्या|कौन|सोचो|मान लो|देखो)",
    re.I,
)
CLOSED_LOOP_RE = re.compile(r"\b(?:because|so that|which means|kyunki|isliye|iska matlab)\b", re.I)

HOOK_FIXES = {
    "SPECIFICITY": "Swap vague words for a concrete year, number, speed, city, or historical/scientific trigger.",
    "ADDRESS": "Drop the viewer or world directly into the first 6 words ('Agar aap...', 'What if...', 'Aapke shehar mein...').",
    "STAKES": "Name the exact physical, historical, or systemic consequence if this 'What If' trigger flips.",
    "CURIOSITY": "Leave the What-If outcome open as a sharp '?' or tension gap instead of answering it immediately.",
    "BREVITY": "Keep Shorts What-If hooks tight: 6 to 22 words (~2-4 seconds spoken at 150 WPM).",
}


def _extract_tokens(text: str) -> list[str]:
    """Extract alphanumeric/Indic tokens for cross-language English, Hinglish, and Hindi scoring."""
    return re.findall(r"[a-z0-9\u0900-\u097f'%$₹.]+", text.lower())


def _split_sentences_decimal_safe(text: str) -> list[str]:
    """Split script into sentences cleanly without breaking inside decimals like 2.5 crore or 6.6%."""
    protected = re.sub(r"(\d)\.(\d)", r"\1__DEC__\2", str(text or "").strip())
    parts = re.findall(r"[^.!?\n।]+[.!?।]?", protected)
    return [p.replace("__DEC__", ".").strip() for p in parts if _extract_tokens(p)]


def _classify_formula(text: str) -> tuple[str, int]:
    best, hits = None, 0
    for formula in HOOK_FORMULAS:
        matches = sum(1 for pat in formula["match"] if re.search(pat, text, re.I))
        if matches > hits:
            best, hits = formula, matches
    return (best["name"] if best else "Unclassified"), hits


def score_single_hook(text: str, mode: str = "shorts") -> dict:
    """Score one opening hook across 5 dimensions (0-100) using weakest-link weighting."""
    clean = text.strip()
    toks = _extract_tokens(clean)
    n_words = len(toks)
    if n_words == 0:
        return {
            "hook": clean,
            "properties": {k: 0 for k in HOOK_FIXES},
            "verdict": 0,
            "band": "WEAK",
            "formula": "Unclassified",
            "matched": 0,
            "weakest": "BREVITY",
            "fix": HOOK_FIXES["BREVITY"],
        }

    nums = len(CONCRETE_RE.findall(clean))
    vague = sum(1 for x in toks if x in VAGUE_WORDS)
    filler = sum(1 for x in toks if x in FILLER_WORDS)
    named = sum(1 for x in clean.split()[1:] if x[:1].isupper())
    specificity = max(0, min(100, 34 + nums * 22 - vague * 16 - filler * 5 + min(18, 6 * named)))

    you_hits = len(YOU_RE.findall(clean))
    first_six = " ".join(clean.split()[:6])
    address = max(0, min(100, 26 + you_hits * 20 + (30 if YOU_RE.search(first_six) else 0)))

    stake_hits = len(STAKE_RE.findall(clean))
    stakes = max(0, min(100, 22 + stake_hits * 26 + (14 if nums else 0)))

    cur_hits = len(CURIOSITY_RE.findall(clean))
    has_q = 18 if clean.endswith("?") else 0
    closed = -18 if CLOSED_LOOP_RE.search(clean) else 0
    curiosity = max(0, min(100, 24 + cur_hits * 17 + has_q + closed))

    lo, hi = (6, 22) if mode == "shorts" else (9, 24)
    if lo <= n_words <= hi:
        brevity = 100
    elif n_words < lo:
        brevity = max(30, 100 - (lo - n_words) * 12)
    else:
        brevity = max(10, 100 - (n_words - hi) * 7)

    props = {
        "SPECIFICITY": specificity,
        "ADDRESS": address,
        "STAKES": stakes,
        "CURIOSITY": curiosity,
        "BREVITY": brevity,
    }
    vals = list(props.values())
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    band = "STRONG" if verdict >= 72 else ("WORKABLE" if verdict >= 55 else "WEAK")
    formula, hits = _classify_formula(clean)
    weakest = min(props, key=props.get)

    return {
        "hook": clean,
        "word_count": n_words,
        "properties": props,
        "verdict": verdict,
        "band": band,
        "formula": formula,
        "matched": hits,
        "weakest": weakest,
        "fix": HOOK_FIXES[weakest],
    }


def check_loop_bridge(hook_line: str, closing_line: str) -> dict:
    """Evaluate Peak-End satisfaction and conceptual loop return back into Frame 1 without CTA bloat."""
    h_clean = hook_line.strip()
    c_clean = closing_line.strip()
    outro_killers = re.findall(
        r"\b(?:subscribe|like karo|comment below|(?:video |reel |isey )?share\s*(?:karo|kardo|this|it)|follow|thanks for watching|dhanyawad|bye|milte hain)\b",
        c_clean,
        re.I,
    )
    abrupt_cut = bool(
        re.search(
            r"(?:\byeh hai ki|\bsawal ye(?:h)? hai ki|\braaz ye(?:h)? hai ki|"
            r"\bkyunki|\bbecause|\bki|\band|\bbut|\bor|,|\.\.\.)\s*$",
            c_clean,
            re.I,
        )
    )
    conceptual_loop = bool(
        re.search(
            r"(?:socho|toh phir|par sawal|ab aap|yaad rakh|aaj bhi|phir bhi|"
            r"leaving .* wondering|imagine|ask yourself|back to|what would you|think about|every single time)",
            c_clean,
            re.I,
        )
    )
    has_payoff_end = bool(re.search(r"[.?!।]$", c_clean)) and not abrupt_cut
    combined = f"{c_clean.rstrip('.!?।')} {h_clean}".strip()
    issues = []
    score = 65
    if outro_killers:
        score -= 45
        issues.append(f"Outro killer breaks loop illusion: {outro_killers}. Remove CTA words so viewers don't swipe.")
    if abrupt_cut:
        loop_style = "abrupt_mid_sentence"
        score -= 10
        issues.append(
            "Abrupt mid-sentence cutoff ('...ki'/'because') risks Curiosity-Gap Frustration (Peak-End drop). "
            "Deliver the core payoff first, then add a clean conceptual callback into Frame 1."
        )
    elif conceptual_loop and has_payoff_end:
        loop_style = "satisfied_conceptual_loop"
        score += 30
    elif has_payoff_end:
        loop_style = "clean_payoff"
        score += 20
    elif conceptual_loop:
        loop_style = "conceptual_bridge"
        score += 25
    else:
        loop_style = "flat_ending"
        issues.append("Closing line lacks either a decisive climax payoff or a conceptual reflective callback.")

    if len(_extract_tokens(c_clean)) <= 18:
        score += 5
    else:
        issues.append("Keep closing line concise (<= 18 words) so Peak-End impact lands cleanly.")

    score = max(0, min(100, score))
    return {
        "hook": h_clean,
        "closing_line": c_clean,
        "loop_preview": combined,
        "loop_style": loop_style,
        "peak_end_satisfied": has_payoff_end and not abrupt_cut,
        "score": score,
        "seamless": score >= 80 and not outro_killers and not abrupt_cut,
        "issues": issues,
    }


def check_three_component_hook(
    spoken_hook: str,
    header_text: str | None = None,
    visual_prompt: str | None = None,
) -> dict:
    """Enforce non-duplication across 0-3s Visual Action, Spoken Line, and Header Overlay."""
    sp_toks = {w for w in _extract_tokens(spoken_hook or "") if w not in STOP_WORDS}
    hd_toks = {w for w in _extract_tokens(header_text or "") if w not in STOP_WORDS}
    vis_toks = {w for w in _extract_tokens(visual_prompt or "") if w not in STOP_WORDS}

    issues: list[str] = []
    header_overlap = round(len(sp_toks & hd_toks) / max(1, min(len(sp_toks), len(hd_toks))), 2) if (sp_toks and hd_toks) else 0.0
    visual_overlap = round(len(sp_toks & vis_toks) / max(1, min(len(sp_toks), len(vis_toks))), 2) if (sp_toks and vis_toks) else 0.0

    if header_overlap >= 0.72:
        issues.append(
            f"Header duplicates {int(header_overlap * 100)}% of spoken hook words; pair complementary stakes/frames instead."
        )
    if visual_prompt and len(visual_prompt.strip().split()) < 6:
        issues.append("Visual hook action is too brief (<6 words); describe concrete 0-3s comic action.")

    score = max(0, min(100, round(100 - max(0.0, header_overlap - 0.45) * 85 - len(issues) * 10)))
    return {
        "score": score,
        "complementary": not issues,
        "header_vs_spoken_overlap": header_overlap,
        "visual_vs_spoken_overlap": visual_overlap,
        "issues": issues,
    }


def score_hooks(
    hooks: list[str],
    mode: str = "shorts",
    include_formulas: bool = False,
    closing_line: str | None = None,
    header_text: str | None = None,
    visual_prompt: str | None = None,
) -> dict:
    """Rank multiple hook options and return weakest-link diagnostics plus optional 21-formula catalog."""
    cleaned = [h.strip() for h in hooks if h and h.strip()]
    results = [score_single_hook(h, mode=mode) for h in cleaned]
    results.sort(key=lambda r: (-r["verdict"], -r["properties"]["SPECIFICITY"]))
    out = {
        "mode": mode,
        "count": len(results),
        "winner": results[0] if results else None,
        "ranked": results,
    }
    if closing_line and results:
        out["loop_bridge"] = check_loop_bridge(results[0]["hook"], closing_line)
    if results and (header_text or visual_prompt):
        out["three_component_matrix"] = check_three_component_hook(
            results[0]["hook"],
            header_text=header_text,
            visual_prompt=visual_prompt,
        )
    if include_formulas:
        out["formulas"] = [{"id": f["id"], "name": f["name"], "shape": f["shape"], "example": f["example"]} for f in HOOK_FORMULAS]
    return out


def lint_packaging(
    title: str,
    header_text: str | None = None,
    caption_ig: str | None = None,
    caption_fb: str | None = None,
    description_yt: str | None = None,
    target_keywords: list[str] | None = None,
    spoken_hook: str | None = None,
    visual_prompt: str | None = None,
) -> dict:
    """Lint video title and Top Header / thumbnail text as one click unit (mobile + desktop truncation)."""
    t = title.strip()
    n = len(t)
    issues, good = [], []

    if n > 100:
        issues.append({"code": "length", "message": f"{n} chars exceeds YouTube's 100-char hard limit"})
    elif n > 60:
        issues.append({"code": "length", "message": f"{n} chars — desktop search truncates near 60"})
    else:
        good.append(f"{n} chars fits inside the 60-char desktop window")

    if n > 40:
        head = t[:40].rsplit(" ", 1)[0]
        issues.append({"code": "mobile", "message": f'Mobile feed cuts near "{head}..." — check subject survives'})
    else:
        good.append(f"{n} chars fits cleanly on mobile feeds (<=40)")

    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        issues.append({"code": "shouting", "message": f"{len(caps)} all-caps words (>2 reads as spam)"})
    elif caps:
        good.append(f"{len(caps)} emphasis caps word(s)")

    toks = _extract_tokens(t)
    vague = sorted(set(w for w in toks if w in VAGUE_WORDS))
    if vague:
        issues.append({"code": "vague", "message": f"Vague hype ({', '.join(vague)}) — swap for concrete detail"})

    nums = CONCRETE_RE.findall(t)
    t_no_em = re.sub(r"[\U0001F300-\U0001FAFF\u231A-\u231B\u23E9-\u23FA\u2600-\u27BF\u2B05-\u2B07\u2B1B-\u2B1C\u2B50\u2B55\uFE0F]+", "", t).strip()
    is_open_q = t_no_em.endswith("?")
    is_hinglish_whatif_q = is_open_q and len(t_no_em) <= 55 and bool(
        re.search(r"\b(?:kya\s+hoga|toh|agar|kaise|kyun)\b", t_no_em, re.I)
    )
    if nums:
        good.append(f"Concrete figure present ({', '.join(str(x).strip() for x in nums[:3])})")
    elif is_hinglish_whatif_q:
        good.append("Natural Hinglish search question without clutter")
    else:
        issues.append({"code": "no-number", "message": "No number, year, or timeframe — add concrete stakes"})

    if is_open_q:
        good.append("Open curiosity question in title")

    front = [w for w in toks[:3] if w not in STOP_WORDS]
    if not front:
        issues.append({"code": "front-load", "message": "First 3 words are filler — move core subject forward"})

    if header_text and header_text.strip():
        ht = header_text.strip()
        tw = {w for w in toks if w not in STOP_WORDS}
        hw = {w for w in _extract_tokens(ht) if w not in STOP_WORDS}
        shared = sorted(tw & hw)
        if shared and len(shared) >= max(2, len(hw)):
            issues.append({
                "code": "duplicate",
                "message": f"Top header/thumbnail repeats title words ({', '.join(shared)}) — pair them with complementary info",
            })
        else:
            good.append("Title and Top Header/thumbnail complement each other without full duplication")

        h_words = ht.split()
        if len(h_words) > 8:
            issues.append({"code": "header-length", "message": f"{len(h_words)} words in header — keep under 8 words for instant 0.5s glance readability"})

    score = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))
    out = {
        "title": t,
        "header_text": header_text.strip() if header_text else None,
        "chars": n,
        "mobile_preview": (t[:40].rsplit(" ", 1)[0] + "...") if n > 40 else t,
        "score": score,
        "issues": issues,
        "good": good,
    }
    if caption_ig is not None or caption_fb is not None or description_yt is not None:
        from .social_seo import lint_facebook_post, lint_human_copy, lint_instagram_caption

        plat_lints = {}
        if caption_ig is not None:
            plat_lints["instagram_reels"] = lint_instagram_caption(caption_ig, target_keywords=target_keywords)
        if caption_fb is not None:
            plat_lints["facebook_reels"] = lint_facebook_post(caption_fb)
        if description_yt is not None:
            plat_lints["youtube_humanizer"] = lint_human_copy(description_yt)
        out["platform_lints"] = plat_lints
    if spoken_hook and (header_text or visual_prompt):
        out["three_component_hook"] = check_three_component_hook(
            spoken_hook,
            header_text=header_text,
            visual_prompt=visual_prompt,
        )
    return out


def _parse_ts(ts: str) -> float:
    parts = ts.strip().replace(",", ".").split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(parts[0])


def _load_transcript_cues(path: Path) -> list[tuple[float, float, str]]:
    """Parse .srt, .vtt, or whisper .json transcript timestamps into (start, end, text) cues."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        segs = data.get("segments", data if isinstance(data, list) else data.get("phrases", []))
        return [(float(s["start"]), float(s["end"]), (s.get("text") or "").strip()) for s in segs]

    cues, cur = [], None
    for line in raw.splitlines():
        m = re.match(r"\s*(\d[\d:.,]+)\s*-->\s*(\d[\d:.,]+)", line)
        if m:
            cur = [_parse_ts(m.group(1)), _parse_ts(m.group(2)), []]
            cues.append(cur)
        elif cur is not None and line.strip() and not line.strip().isdigit():
            cur[2].append(line.strip())
    return [(a, b, " ".join(c)) for a, b, c in cues]


def analyze_retention(
    csv_path: Path,
    transcript_path: Path | None = None,
    duration: float | None = None,
    short_form: bool = True,
) -> dict:
    """Read a YouTube Studio audience-retention CSV export and isolate Hook Leak, Cliffs, and Slide."""
    rows = []
    with csv_path.open(newline="", encoding="utf-8-sig", errors="replace") as fh:
        for row in csv.reader(fh):
            vals = []
            for cell in row:
                cleaned = cell.strip().replace("%", "").replace(",", "")
                if not cleaned:
                    continue
                if ":" in cleaned and all(part.replace(".", "", 1).isdigit() for part in cleaned.split(":")):
                    vals.append(_parse_ts(cleaned))
                    continue
                try:
                    vals.append(float(cleaned))
                except ValueError:
                    pass
            if len(vals) >= 2:
                rows.append((vals[0], vals[1]))

    if len(rows) < 8:
        raise ValueError(f"Expected >= 8 numeric data points in {csv_path}, found {len(rows)}")

    xs = [r[0] for r in rows]
    ys = [r[1] for r in rows]
    pct_axis = max(xs) <= 100.5
    hook_sec = 5.0 if short_form else 30.0
    cutoff = hook_sec if not pct_axis else ((hook_sec / duration * 100.0) if duration else 10.0)

    def _to_seconds(x_val: float):
        if not pct_axis:
            return x_val
        return (x_val / 100.0 * duration) if duration else None

    start_val = ys[0] if ys[0] > 0 else 100.0
    hook_floor = min((y for x, y in rows if x <= cutoff), default=start_val)
    hook_leak = round(start_val - hook_floor, 2)

    drops = []
    for i in range(1, len(rows)):
        delta = ys[i - 1] - ys[i]
        span = (xs[i] - xs[i - 1]) or 1.0
        drops.append((delta / span, xs[i - 1], xs[i], delta))
    drops.sort(reverse=True)

    cliffs = []
    for _, x0, x1, delta in drops[:5]:
        if delta > 0.8:
            sec = _to_seconds(x0)
            cliffs.append({
                "from": round(x0, 2),
                "to": round(x1, 2),
                "lost_pct": round(delta, 2),
                "at_seconds": round(sec, 1) if sec is not None else None,
            })

    mid_drops = [delta for _, x0, _, delta in drops if x0 > cutoff]
    slide = round(sum(mid_drops) / len(mid_drops), 3) if mid_drops else 0.0

    said_at_cliffs = {}
    if transcript_path and transcript_path.exists():
        cues = _load_transcript_cues(transcript_path)
        for c in cliffs:
            t_sec = c["at_seconds"]
            if t_sec is None:
                continue
            near = [txt for s0, s1, txt in cues if s0 <= t_sec + 3.0 and s1 >= t_sec - 3.0]
            said_at_cliffs[str(c["from"])] = " ".join(near)[:160]

    verdict = "healthy" if hook_leak < 25 else ("leaking" if hook_leak < 40 else "severe")
    report = {
        "csv_path": str(csv_path),
        "points": len(rows),
        "short_form_window_sec": hook_sec if (not pct_axis or duration) else "first_10_percent",
        "start_pct": round(ys[0], 2),
        "end_pct": round(ys[-1], 2),
        "hook_leak_pct": hook_leak,
        "hook_verdict": verdict,
        "cliffs": cliffs,
        "slide_per_point": slide,
        "said_at_cliffs": said_at_cliffs,
    }
    try:
        from .analytics_memory import record_retention_learning
        record_retention_learning(report)
    except Exception:
        pass
    return report


def rank_outliers(videos: list[dict] | Path, min_multiple: float = 1.5) -> dict:
    """Rank niche videos by views / channel-median multiple and classify their opening title formulas."""
    if isinstance(videos, Path):
        loaded = json.loads(videos.read_text(encoding="utf-8"))
        rows = loaded.get("videos", []) if isinstance(loaded, dict) else loaded
    else:
        rows = videos

    by_channel: dict[str, list[dict]] = {}
    for row in rows:
        by_channel.setdefault(str(row.get("channel", "?")), []).append(row)

    outliers = []
    skipped_thin = []
    for channel, vids in by_channel.items():
        if len(vids) < 4:
            skipped_thin.append({"channel": channel, "video_count": len(vids)})
            continue
        views = [float(v.get("views", 0) or 0) for v in vids]
        med = statistics.median(views) if views else 0.0
        for v in vids:
            v_views = float(v.get("views", 0) or 0)
            mult = round(v_views / med, 2) if med else 0.0
            if mult >= min_multiple:
                title = str(v.get("title", ""))
                formula, _ = _classify_formula(title)
                outliers.append({
                    "channel": channel,
                    "title": title,
                    "views": int(v_views),
                    "channel_median": int(med),
                    "multiple": mult,
                    "formula": formula,
                    "url": str(v.get("url", "")),
                })

    outliers.sort(key=lambda r: -r["multiple"])
    formula_counts: dict[str, int] = {}
    for r in outliers:
        formula_counts[r["formula"]] = formula_counts.get(r["formula"], 0) + 1

    out_report = {
        "total_videos": len(rows),
        "channels_evaluated": len(by_channel) - len(skipped_thin),
        "min_multiple": min_multiple,
        "outlier_count": len(outliers),
        "outliers": outliers[:30],
        "top_formulas": dict(sorted(formula_counts.items(), key=lambda kv: -kv[1])),
        "skipped_thin_channels": skipped_thin,
    }
    try:
        from .analytics_memory import record_outlier_learning, save_outlier_swipe_bank
        record_outlier_learning(out_report)
        bank = save_outlier_swipe_bank(out_report, min_multiple=max(2.0, float(min_multiple)))
        out_report["swipe_bank_count"] = bank.get("count", 0)
    except Exception:
        pass
    return out_report


_REHOOK_RE = re.compile(
    r"(?:(?:^|[.!?\n,;:—-]\s*)(?:par|lekin|magar|but|however)\b|"
    r"\b(?:lekin|magar|however|actually|asli|twist|shocking|galat|ulta|tabhi|suddenly|"
    r"yahan tak|sirf itna nahi|sach toh|aur suno|ab dekho|sabse bada)\b|"
    r"लेकिन|मगर|असली|उल्टा|तभी|अचानक|सबसे बड़ा|(?:^|[.!?\n,;:—-]\s*)पर\b)",
    re.I | re.M,
)
_CAUSAL_RE = re.compile(
    r"(?:\b(?:isliye|isi wajah se|is karan|toh|result|therefore|because|kyunki|"
    r"lekin|par|magar|but|consequently|means|matlab)\b|"
    r"इसलिए|इसी वजह से|तो|क्योंकि|लेकिन|पर|मगर|मतलब)",
    re.I,
)
_AND_STARTER_RE = re.compile(
    r"^(?:aur|and|also|plus|saath hi|iske alawa|phir|और|फिर)\b",
    re.I,
)
_TEXTBOOK_JARGON_RE = re.compile(
    r"(?:\b(?:telomeres?|senescence|mitochondria|photosynthesis|homeostasis|macroeconomic|"
    r"geopolitics|demographics|exponentially|bureaucracy|jurisdiction|legislative|constitution|"
    r"compound\s+interest|micro-?organism|thermodynamics|neurotransmitter|"
    r"arthvyavastha|paryavaran|janasankhya|vyavastha|parinaam|nateeja|sankat|kanooni)\b|"
    r"अर्थव्यवस्था|पर्यावरण|जनसंख्या|संविधान|प्रौद्योगिकी)",
    re.I,
)
_RELATABLE_MIRROR_RE = re.compile(
    r"\b(ghar|rasoi|kitchen|chai|padosi|dost|office|school|metro|bazaar|dukaan|sabzi|"
    r"tanki|pankha|salary|mummy|papa|family|neend|khaana|bill|rent|bike|train|exam|"
    r"jeb|pocket|breakfast|subah|raat|paani|doodh|aata)\b",
    re.I,
)
_DEBATE_CHOICE_RE = re.compile(
    r"(?:\b(?:ya|chahiye\s+ya|chunoge|kaun\s+jeetega|ha\s+ya\s+na|behtar|tik\s+paoge|"
    r"bhagoge|sach\s+batana|apni\s+side|kya\s+karoge|kaunsa\s+rasta|option)\b.*\?|"
    r"\b(?:kaisa|kaisi|kaise|kya\s+badlega|kya\s+hota|socho|lagta|sabse\s+pehle|apne\s+ghar|duniya\s+kaisi)\b.*\?|"
    r"\b(90%|zyada\s+tar\s+log)\b)",
    re.I,
)
_GROSS_HUMOR_RE = re.compile(
    r"\b(?:susu|potty|tatti|fart|poop|pee|toilet\s+humor|vomit|ultee|gobar)\b",
    re.I,
)
_SCALE_ANALOGY_RE = re.compile(
    r"\b(?:cup|glass|balti|bottle|chammach|dabba|dabbe|soan\s+papdi|qutub\s+minar|"
    r"taj\s+mahal|stadium|cricket|bumrah|kohli|train|local\s+train|bus|metro|"
    r"manzil|floors?|saal\s+lag|guna|mohalla|biscuit|parle|roti|thali|tanki|"
    r"bucket|olympic|kumbh|mount\s+everest|football\s+field)\b",
    re.I,
)
_DRY_MACRO_JARGON_RE = re.compile(
    r"\b(?:budget|gdp|fiscal|treasury|deficit|inflation|khazana|tax\s+badhayegi|"
    r"macroeconomic|balance\s+sheet|central\s+bank|subsidy|tariff|revenue|export\s+bill)\b",
    re.I,
)


def score_script(
    script_text: str,
    wpm: float = 155.0,
    closing_line: str | None = None,
    mode: str = "shorts",
) -> dict:
    """Audit narration script for 40-62s clear Hindi storytelling (15-50 comprehension, plausible trigger, branching flow, natural close)."""
    clean = script_text.strip()
    raw_sentences = _split_sentences_decimal_safe(clean)
    tokens = _extract_tokens(clean)
    word_count = len(tokens)
    rate = max(90.0, float(wpm or 155.0))
    est_dur = round((word_count / rate) * 60.0, 1)

    if word_count == 0 or not raw_sentences:
        return {
            "word_count": 0,
            "estimated_duration_sec": 0.0,
            "verdict": 0,
            "band": "REWRITE_NEEDED",
            "fixes": ["Provide non-empty narration script text."],
        }

    # 1. Duration / pacing target (28-62s band scores 100, with 40-60s peak immersion; flexible up to 70s = 92)
    if mode == "shorts":
        if 28.0 <= est_dur <= 62.0:
            dur_score = 100
        elif 62.0 < est_dur <= 70.0:
            dur_score = 92
        elif 24.0 <= est_dur < 28.0 or 70.0 < est_dur <= 76.0:
            dur_score = 84
        elif est_dur > 76.0:
            dur_score = max(30, round(84 - (est_dur - 76.0) * 2.5))
        else:
            dur_score = max(45, round(50 + est_dur * 1.1))
    else:
        dur_score = 90 if 60.0 <= est_dur <= 180.0 else 68

    # 2. Spoken sentence brevity + 7-year-old simple everyday Hindi clarity
    sent_word_counts = [len(_extract_tokens(s)) for s in raw_sentences]
    avg_sent_w = round(sum(sent_word_counts) / max(1, len(sent_word_counts)), 1)
    long_sentences = [
        {"sentence_index": idx + 1, "words": wc, "text": raw_sentences[idx]}
        for idx, wc in enumerate(sent_word_counts)
        if wc >= 15
    ]
    jargon_hits = list(dict.fromkeys(m.group(0).lower() for m in _TEXTBOOK_JARGON_RE.finditer(clean)))
    clarity_score = (
        100
        - len(long_sentences) * 14
        - max(0, int((avg_sent_w - 13.0) * 6))
        - min(32, len(jargon_hits) * 10)
    )
    clarity_score = max(20, min(100, clarity_score))

    # 3. Opening Hook + First Micro-Payoff (<= 8s / first ~25 words) + <=3.5s Hook Pacing + <=5s First Twist Gate
    hook_res = score_single_hook(raw_sentences[0], mode=mode)
    hook_words_cnt = sent_word_counts[0]
    has_heavy_year_in_hook = bool(re.search(r"\b(?:1[1-9]\d{2}|20\d{2})\b", raw_sentences[0]))
    hook_sluggish = mode == "shorts" and (hook_words_cnt >= 14 or (hook_words_cnt >= 12 and has_heavy_year_in_hook))
    opening_window = " ".join(raw_sentences[:2])
    early_payoff_hits = len(CONCRETE_RE.findall(opening_window)) + len(STAKE_RE.findall(opening_window))

    early_shock_in_s1 = (
        hook_words_cnt <= 14
        and bool(CONCRETE_RE.search(raw_sentences[0]))
        and bool(STAKE_RE.search(raw_sentences[0]))
    )
    cum_w = 0
    first_twist_est_sec = est_dur
    for s_txt, s_wc in zip(raw_sentences, sent_word_counts):
        if _REHOOK_RE.search(s_txt):
            first_twist_est_sec = round((cum_w / rate) * 60.0, 1)
            break
        cum_w += s_wc
    if early_shock_in_s1:
        first_twist_est_sec = min(first_twist_est_sec, round((hook_words_cnt / rate) * 60.0, 1))
    twist_within_5s = bool(early_shock_in_s1 or first_twist_est_sec <= 5.5)
    slow_twist_past_5s = mode == "shorts" and len(raw_sentences) >= 3 and not twist_within_5s

    hook_payoff_score = max(
        0,
        round(
            hook_res["verdict"] * 0.65
            + min(35, 10 + early_payoff_hits * 12)
            - (8 if hook_sluggish else 0)
            - (10 if slow_twist_past_5s else 0)
        ),
    )

    # 4. Dual Mid-Story Re-Hooks (~20-52% & ~52-82% for 1-minute hold) + ABT Causal Flow
    n_s = len(raw_sentences)
    mid_lo = max(1, int(n_s * 0.20))
    mid_hi = max(mid_lo + 1, min(n_s - 1, int(round(n_s * 0.56)))) if n_s >= 3 else n_s
    mid_slice = " ".join(raw_sentences[mid_lo:mid_hi])
    has_mid_rehook = bool(_REHOOK_RE.search(mid_slice))

    late_lo = max(mid_hi, int(n_s * 0.56))
    late_hi = max(late_lo + 1, int(n_s * 0.90))
    late_slice = " ".join(raw_sentences[late_lo:late_hi]) if n_s >= 7 and late_lo < n_s else ""
    has_late_rehook = bool(_REHOOK_RE.search(late_slice)) if late_slice else True

    causal_turns = sum(1 for s in raw_sentences[1:] if _CAUSAL_RE.search(s))
    max_consec_and = 0
    cur_and = 0
    for s in raw_sentences:
        if _AND_STARTER_RE.search(s):
            cur_and += 1
            max_consec_and = max(max_consec_and, cur_and)
        else:
            cur_and = 0
    list_fatigue = max_consec_and >= 3 or (n_s >= 5 and causal_turns == 0)

    you_hits = len(YOU_RE.findall(clean))
    abt_score = 48
    if has_mid_rehook:
        abt_score += 20
    if has_late_rehook:
        abt_score += 8
    if causal_turns >= 2:
        abt_score += 14
    elif causal_turns == 1:
        abt_score += 7
    if you_hits >= 2:
        abt_score += 10
    elif you_hits == 1:
        abt_score += 5
    if list_fatigue:
        abt_score -= 22
    abt_score = max(20, min(100, abt_score))

    # 5. Peak-End Climax & Loop Check
    end_line = (closing_line or raw_sentences[-1]).strip()
    loop_res = check_loop_bridge(raw_sentences[0], end_line)
    peak_end_score = loop_res["score"]

    # 6. Cognitive Load (Max 2-3 Stats in Single Story) & Wholesome DM-Share Triggers
    unique_stats = list(dict.fromkeys(m.strip() for m in CONCRETE_RE.findall(clean) if m and m.strip()))
    stats_count = len(unique_stats)
    stats_overload = mode == "shorts" and est_dur <= 62.0 and stats_count >= 5
    relatable_hits = list(dict.fromkeys(m.group(0).lower() for m in _RELATABLE_MIRROR_RE.finditer(clean)))
    has_relatable_mirror = len(relatable_hits) >= 1
    scale_analogy_hits = list(dict.fromkeys(m.group(0).lower() for m in _SCALE_ANALOGY_RE.finditer(clean)))
    dry_macro_hits = list(dict.fromkeys(m.group(0).lower() for m in _DRY_MACRO_JARGON_RE.finditer(clean)))
    gross_humor_hits = list(dict.fromkeys(m.group(0).lower() for m in _GROSS_HUMOR_RE.finditer(clean)))
    tail_window = " ".join(raw_sentences[-2:])
    has_debate_choice = bool(_DEBATE_CHOICE_RE.search(tail_window))
    has_natural_ending = has_debate_choice or bool(loop_res.get("peak_end_satisfied"))
    opening_3 = " ".join(raw_sentences[:3])
    has_plausible_trigger = bool(
        re.search(r"\b(?:agar|socho|maan\s+lo|kyunki|wajah|asteroid|takra|storm|crash|fail|niyam|law|science|faisla|pehle|roz|hamari)\b", opening_3, re.I)
    )

    eng_score = (
        45
        + (22 if has_relatable_mirror else 0)
        + (18 if has_natural_ending else 0)
        + (9 if you_hits >= 2 else 0)
        + (8 if scale_analogy_hits else 0)
    )
    mid_window = " ".join(raw_sentences[max(1, n_s // 4):max(2, (3 * n_s) // 4)]) if n_s >= 4 else ""
    mid_macro_cnt = len(_DRY_MACRO_JARGON_RE.findall(mid_window)) if mid_window else 0
    mid_stat_cnt = len(CONCRETE_RE.findall(mid_window)) if mid_window else 0
    mid_personal_cnt = (
        len(_RELATABLE_MIRROR_RE.findall(mid_window)) + len(_SCALE_ANALOGY_RE.findall(mid_window))
        if mid_window
        else 0
    )
    middle_act_dry_cliff = bool(mid_window and (mid_macro_cnt >= 1 or mid_stat_cnt >= 2) and mid_personal_cnt == 0)
    if stats_overload:
        eng_score -= 15
    if middle_act_dry_cliff:
        eng_score -= 10
    if len(dry_macro_hits) >= 2 and not scale_analogy_hits:
        eng_score -= 10
    if gross_humor_hits:
        eng_score -= 28
    eng_score = max(15, min(100, eng_score))

    dims = {
        "PACING_DURATION": dur_score,
        "SENTENCE_CLARITY": clarity_score,
        "HOOK_AND_PAYOFF": hook_payoff_score,
        "ABT_REHOOK": abt_score,
        "PEAK_END_LOOP": peak_end_score,
        "NO_CTA_ENGAGEMENT": eng_score,
    }
    vals = list(dims.values())
    verdict = round(0.65 * (sum(vals) / len(vals)) + 0.35 * min(vals))
    band = "VIRAL_READY" if verdict >= 78 else ("WORKABLE" if verdict >= 58 else "REWRITE_NEEDED")

    swipe_risks = []
    fixes = []
    if mode == "shorts" and est_dur > 70.0:
        swipe_risks.append(f"Duration ~{est_dur}s ({word_count}w) exceeds Shorts 28-70s retention band.")
        fixes.append("Tighten to 40-60s immersion (28-62s band / 90-180 words) so completion stays high.")
    elif mode == "shorts" and est_dur < 25.0:
        swipe_risks.append(f"Duration ~{est_dur}s ({word_count}w) is under 25s — too rushed to explain What-If dominoes cleanly.")
        fixes.append("Expand story dominoes into 40-60s peak immersion (~120-165 words @ 170 WPM) with 1-2 vivid Indian scenes.")

    if jargon_hits:
        swipe_risks.append(f"Heavy textbook/bookish words ({jargon_hits[:5]}) break 7-year-old simple everyday Hindi clarity.")
        fixes.append(
            f"Replace textbook words {jargon_hits[:5]} with simple daily spoken words (e.g. 'chhoti ghadi', 'log', 'kaam', 'paisa', 'sarkari rok') so even a 7-year-old understands instantly."
        )

    if long_sentences:
        idxs = ", ".join(f"S{item['sentence_index']} ({item['words']}w)" for item in long_sentences[:4])
        swipe_risks.append(f"Working-memory overload: {len(long_sentences)} sentences >= 15 words ({idxs}).")
        fixes.append(f"Split long clauses ({idxs}) into punchy 6-12 word spoken phrases (<=14w cap).")

    if early_payoff_hits == 0:
        swipe_risks.append("0-8s Micro-Payoff weak: lacks concrete scale/number/stake in first 2 sentences.")
        fixes.append("Put a physical number or immediate visible fallout inside Sentence 1-2 (<8s).")
    if hook_sluggish:
        fixes.append(f"Sentence 1 has {hook_words_cnt} words (~>3.5s) — tighten opening hook to <=10-12 crisp spoken words for 0-3s stop.")
    if slow_twist_past_5s:
        swipe_risks.append(
            f"Slow Shorts opening: first contrast twist hits around ~{first_twist_est_sec}s (>5.5s gate), hurting YouTube Shorts swipe-rate."
        )
        fixes.append(
            f"Move first 'Par/Lekin/Asli' twist or concrete shock inside first ~5s (<=14 words); currently delayed until ~{first_twist_est_sec}s."
        )

    if not has_mid_rehook and n_s >= 4:
        swipe_risks.append("Early/Mid Re-Hook missing (~20-52% mark) — needed to hold viewers into Act 2.")
        fixes.append("Add a contrast turn around ~15-25s ('Par asli musibat ab shuru hoti hai...').")
    if est_dur >= 45.0 and not has_late_rehook:
        swipe_risks.append("Late Re-Hook missing (~52-82% mark) — 1-minute Shorts need a second twist near 35-45s.")
        fixes.append("Add a second escalation twist around 35-45s ('Lekin sabse bada jhatka abhi baaki hai...').")

    if list_fatigue:
        swipe_risks.append("Narrative flatline ('And... And...' factual list fatigue without ABT causal turns).")
        fixes.append("Replace repetitive 'Aur...' sentences with 'Par/Isliye/Kyunki' causal conversational links.")

    if you_hits == 0:
        fixes.append("Add second-person 'Aap / Your' framing so viewers feel inside the scenario.")
    if stats_overload:
        swipe_risks.append(f"Cognitive overload: {stats_count} numbers/stats packed into {est_dur}s — reads like a report instead of 1 hero timeline.")
        fixes.append("Keep at most 2-3 punchy stats in a 40-50s What-If story; tell the rest through 1 unbroken cause-and-effect chain.")
    if gross_humor_hits:
        swipe_risks.append(f"Gross/toilet humor ({gross_humor_hits[:4]}) kills Instagram DM Sends-per-Reach.")
        fixes.append("Remove toilet/fart words and replace with wholesome everyday Indian relatable humor so viewers share freely in DMs.")
    if len(dry_macro_hits) >= 2 and not scale_analogy_hits:
        swipe_risks.append(f"Dry macro/news phrasing ({dry_macro_hits[:4]}) lacks visual scale comparison.")
        fixes.append("Translate large numbers into concrete Indian everyday scale comparisons (e.g., Qutub Minar height, chai cups, train coaches, 15 crore soan papdi dabbe).")
    if middle_act_dry_cliff:
        swipe_risks.append("12-25s middle-act dry macro cliff: numbers/policy jargon without a personal/ghar/everyday twist in the middle.")
        fixes.append("Insert a personal/family/ghar-level twist around 12-25s (e.g., Mummy ka rasoi bill, office chai, ghar ke taane) before zooming out.")
    if not has_relatable_mirror:
        fixes.append("Add 1 relatable everyday Indian scene (ghar, chai, office, padosi, bill, phone) to trigger organic Likes & DM Shares.")
    social_share_cues = [
        w for w in relatable_hits
        if w in {"dost", "mummy", "papa", "family", "office", "padosi", "school", "chai", "ghar", "kitchen", "rasoi", "metro"}
    ]
    if mode == "shorts" and not social_share_cues:
        fixes.append("Include 1 human/social DM-share cue (dost, mummy, papa, office, padosi) so Instagram Reels earn Sends-per-Reach.")
    if not has_natural_ending:
        fixes.append("Close the branching story with a clear consequence realization or natural viewer reflection (no forced 'Option 1 ya Option 2' template).")
    if not has_plausible_trigger:
        fixes.append("Ground the opening 1-3 sentences with normal context and how/why this branching change happens so ages 15-50 follow immediately.")

    if loop_res["issues"]:
        swipe_risks.extend(loop_res["issues"])
        fixes.extend(loop_res["issues"])

    return {
        "mode": mode,
        "word_count": word_count,
        "wpm_assumed": rate,
        "estimated_duration_sec": est_dur,
        "ideal_shorts_window_sec": "40-60s storytelling immersion (28-62s band, ~125-170w, max 2-3 stats + relatable Desi scale comparison)",
        "sentence_count": n_s,
        "avg_sentence_words": avg_sent_w,
        "long_sentences_gt_14w": long_sentences,
        "jargon_words_found": jargon_hits,
        "early_micro_payoff_hits": early_payoff_hits,
        "first_twist_est_sec": first_twist_est_sec,
        "twist_within_5s": twist_within_5s,
        "has_mid_rehook": has_mid_rehook,
        "has_late_rehook": has_late_rehook,
        "abt_causal_turns": causal_turns,
        "list_fatigue_detected": list_fatigue,
        "second_person_hits": you_hits,
        "cognitive_load_audit": {
            "stats_count": stats_count,
            "stats_found": unique_stats[:8],
            "stats_overload": stats_overload,
            "recommended_max_stats": 2,
        },
        "engagement_triggers": {
            "has_relatable_mirror": has_relatable_mirror,
            "relatable_anchors": relatable_hits[:6],
            "scale_analogies": scale_analogy_hits[:6],
            "dry_macro_phrases": dry_macro_hits[:6],
            "middle_act_dry_cliff": middle_act_dry_cliff,
            "gross_humor_flags": gross_humor_hits[:4],
            "has_debate_choice": has_debate_choice,
            "dm_share_cues": social_share_cues[:6],
            "has_natural_ending": has_natural_ending,
            "has_plausible_trigger": has_plausible_trigger,
        },
        "hook_score": hook_res,
        "loop_bridge": loop_res,
        "dimensions": dims,
        "verdict": verdict,
        "band": band,
        "swipe_risk_zones": swipe_risks,
        "fixes": list(dict.fromkeys(fixes)),
    }


def calculate_social_metrics(posts: list[dict], persist_memory: bool = True) -> dict:
    """Compute engagement rate, save/share rates, and CTR across IG/YT/FB posts and update memory."""
    if not posts:
        raise ValueError("Provide at least 1 post metrics entry.")

    def _safe_div(num: float, den: float) -> float:
        return round((num / den) * 100.0, 2) if den > 0 else 0.0

    by_plat: dict[str, dict] = {}
    by_pillar: dict[str, dict] = {}
    enriched_posts: list[dict] = []

    for row in posts:
        plat = str(row.get("platform") or "unknown").lower().strip()
        pillar = str(row.get("pillar") or row.get("category") or "").lower().strip()
        views = max(0, int(row.get("views", row.get("reach", 0)) or 0))
        impressions = max(0, int(row.get("impressions", views) or 0))
        clicks = max(0, int(row.get("clicks", 0) or 0))
        likes = max(0, int(row.get("likes", 0) or 0))
        comments = max(0, int(row.get("comments", 0) or 0))
        shares = max(0, int(row.get("shares", 0) or 0))
        saves = max(0, int(row.get("saves", 0) or 0))
        eng = likes + comments + shares + saves

        er = _safe_div(eng, views)
        save_r = _safe_div(saves, views)
        share_r = _safe_div(shares, views)
        ctr = _safe_div(clicks, impressions)

        enriched_posts.append({
            "title": str(row.get("title") or ""),
            "platform": plat,
            "pillar": pillar or None,
            "reach_or_views": views,
            "engagements": eng,
            "engagement_rate_pct": er,
            "save_rate_pct": save_r,
            "share_rate_pct": share_r,
            "ctr_pct": ctr,
        })

        pb = by_plat.setdefault(plat, {"posts": 0, "reach": 0, "eng": 0, "saves": 0, "shares": 0, "clicks": 0, "impr": 0})
        pb["posts"] += 1
        pb["reach"] += views
        pb["eng"] += eng
        pb["saves"] += saves
        pb["shares"] += shares
        pb["clicks"] += clicks
        pb["impr"] += impressions

        if pillar:
            plb = by_pillar.setdefault(pillar, {"posts": 0, "reach": 0, "eng": 0})
            plb["posts"] += 1
            plb["reach"] += views
            plb["eng"] += eng

    plat_summary = {
        k: {
            "posts": v["posts"],
            "total_reach": v["reach"],
            "total_engagements": v["eng"],
            "engagement_rate_pct": _safe_div(v["eng"], v["reach"]),
            "save_rate_pct": _safe_div(v["saves"], v["reach"]),
            "share_rate_pct": _safe_div(v["shares"], v["reach"]),
            "ctr_pct": _safe_div(v["clicks"], v["impr"]),
        }
        for k, v in by_plat.items()
    }
    pillar_summary = {
        k: {
            "posts": v["posts"],
            "total_reach": v["reach"],
            "engagement_rate_pct": _safe_div(v["eng"], v["reach"]),
        }
        for k, v in by_pillar.items()
    }

    tot_reach = sum(v["reach"] for v in by_plat.values())
    tot_eng = sum(v["eng"] for v in by_plat.values())
    report = {
        "post_count": len(enriched_posts),
        "overall_engagement_rate_pct": _safe_div(tot_eng, tot_reach),
        "by_platform": plat_summary,
        "by_pillar": pillar_summary,
        "posts": enriched_posts,
    }
    if persist_memory:
        try:
            from .analytics_memory import record_post_metrics
            record_post_metrics(report)
        except Exception:
            pass
    return report
