"""Shorts & Reels growth engine: 21 hook formulas, bilingual EN/Hinglish hook scorer,
title/header packaging linter, audience-retention leak analyzer, and niche outlier ranker.

Adapted and extended for vertical Shorts/Reels + Hinglish/Hindi from
Jakeschincariol/youtube-agent-skill (MIT License).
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
        "shape": "A striking number or year the viewer did not expect, stated flat, then the consequence.",
        "example": "1849 mein ek chhote se prince ke haath se duniya ka sabse keemti heera chheen liya gaya.",
        "fails_when": "Number feels fake or vague; anchor to a concrete year, percentage, or count.",
        "match": [
            r"\b\d+(\.\d+)?\s?%",
            r"\b\d+\s+(out of|in|mein se)\s+\d+\b",
            r"\b(1[6-9]\d{2}|20\d{2})\b",
            r"\b\d+\s?(crore|lakh|karod|million|billion|k)\b",
        ],
    },
    {
        "id": "someone-elses-result",
        "name": "Someone Else's Result",
        "shape": "A named person/kingdom/creator outcome, then the hidden mechanism.",
        "example": "Is chhote creator ne 90 din mein 400 se 2 lakh followers bana liye — kaise?",
        "fails_when": "Anonymous vague praise with no measurable before/after shift.",
        "match": [
            r"\b(this|ye|is)\s+(channel|guy|creator|account|ladke|bande|raja)\b",
            r"\bwent from .* to\b",
            r"\b\d+\s+se\s+\d+",
        ],
    },
    {
        "id": "the-mistake",
        "name": "The Mistake",
        "shape": "Name the exact mistake the viewer is making right now.",
        "example": "Aapki pehli 3 second hi decide karti hai ki viewer rukega ya swipe karega.",
        "fails_when": "Only lands if the viewer can recognize the mistake immediately.",
        "match": [
            r"\b(you('re| are)|aap|tum)\s+(probably |still |bhi )?(doing|making|kar rahe)\b",
            r"\bthe (mistake|reason)\s+(everyone|most people|nobody)\b",
            r"\b(sabse badi galti|ye galti|stop doing|mat karo|band karo)\b",
        ],
    },
    {
        "id": "contrarian-flip",
        "name": "Contrarian Flip",
        "shape": "State accepted wisdom or popular myth, then flip it immediately.",
        "example": "Sab kehte hain roz upload karo — par asal sach bilkul ulta hai.",
        "fails_when": "Reads like cheap clickbait if the next 5 seconds lack evidence.",
        "match": [
            r"\b(everyone|sab log|log)\s+(says|thinks|tells you|kehte|sochte)\b",
            r"\bis (actually )?wrong\b",
            r"\b(nobody tells|koi nahi bata|galat hai|jhoot hai|sach toh)\b",
        ],
    },
    {
        "id": "the-reveal",
        "name": "The Reveal / What If",
        "shape": "Open an unmistakable curiosity reveal or alternate-reality premise immediately.",
        "example": "Par zara socho, agar us din Kohinoor Bharat se kabhi na jaata toh aaj kya hota?",
        "fails_when": "Delays showing the payoff past the opening window.",
        "match": [
            r"\b(i('m| am) going to show|here('s| is) (the|exactly)|on screen)\b",
            r"\b(agar\s+.*\s+(hota|hoti|na )|socho agar|what if|asli sach|dekho)\b",
        ],
    },
    {
        "id": "the-superlative",
        "name": "The Superlative",
        "shape": "The single biggest, costliest, fastest, or darkest case in a category.",
        "example": "Duniya ka sabse keemti heera aaj bhi ek court case aur army lockup mein qaid hota.",
        "fails_when": "Generic adjectives ('best/amazing') without earning the extreme.",
        "match": [
            r"\bthe (best|worst|fastest|easiest|only|most expensive|darkest)\b",
            r"\b(sabse|duniya ka sabse|number one)\b",
        ],
    },
    {
        "id": "the-clock",
        "name": "The Clock",
        "shape": "Bound the tension or payoff in exact seconds/minutes/days.",
        "example": "Agle 45 seconds mein aapko dikhega 1849 ka wo faisla jo aaj tak chubhta hai.",
        "fails_when": "Pacing drags past the stated clock.",
        "match": [
            r"\bin (the next )?\d+\s+(seconds|minutes|hours|days)\b",
            r"\b(agle|sirf)\s+\d+\s+(second|seconds|minute|din|ghante)\b",
            r"\b(by the end of this|under \d+|video ke end tak)\b",
        ],
    },
    {
        "id": "i-tried-it",
        "name": "I Tried It",
        "shape": "First-person experiment with a concrete personal cost.",
        "example": "Maine 30 din tak sirf is rule se Reels banayi — aur result ne sab badal diya.",
        "fails_when": "No real risk, cost, or measurable experiment.",
        "match": [
            r"\b(i|maine)\s+(tried|spent|tested|let|gave|try kiya|test kiya)\b",
            r"\bfor \d+\s+(days|weeks|months)\b|\b\d+\s+(din|hafte|mahine)\s+tak\b",
            r"\bso you don'?t have to\b",
        ],
    },
    {
        "id": "the-question",
        "name": "The Question",
        "shape": "Ask the exact sharp question already sitting in the viewer's head.",
        "example": "Kyun mehnat ke baad bhi kuch log raaton ko sukoon se so nahi paate?",
        "fails_when": "Feels rhetorical and generic instead of piercing and specific.",
        "match": [
            r"^(why|how|what|when|should|can|do|does|is|kyun|kyu|kaise|kya|kab|kaun)\b",
            r"\?\s*$",
        ],
    },
    {
        "id": "the-before-after",
        "name": "Before and After",
        "shape": "Two contrasting states separated by a sharp visual cut.",
        "example": "Pehle ek khali kamra tha, aaj wahi taqat ka sabse bada pinjra ban gaya.",
        "fails_when": "No visible contrast between State A and State B.",
        "match": [
            r"\bbefore\b.*\bafter\b|\bpehle\b.*\b(ab|aaj)\b",
            r"\bthis was\b.*\bthis is\b|\bused to\b",
        ],
    },
    {
        "id": "the-teardown",
        "name": "The Teardown",
        "shape": "Dissect a real event, system, or hit format step by step.",
        "example": "Humne 50 viral Shorts tod kar dekhe aur un sab mein ek hi pattern mila.",
        "fails_when": "One anecdote dressed up as deep analysis.",
        "match": [
            r"\b(broke|break|breaking) (it )?down\b",
            r"\b(teardown|analys(ed|is|e)|i pulled|tod kar|postmortem)\b",
        ],
    },
    {
        "id": "the-stack",
        "name": "The Stack",
        "shape": "Combine two familiar forces or tools into one surprising outcome.",
        "example": "Ek shahi taj aur modern lalach — jab dono milte hain toh sukoon khatam hota hai.",
        "fails_when": "Forced pairing that does not create a real collision.",
        "match": [
            r"\b\w+\s+(plus|\+|aur)\s+\w+\b",
            r"\b(combine|together|dono mil)\b",
        ],
    },
    {
        "id": "the-warning",
        "name": "The Warning",
        "shape": "Name a silent cost the viewer is about to pay.",
        "example": "Apna sukoon bech kar kisi aise Kohinoor ke peeche mat bhagna.",
        "fails_when": "Trivial stakes disguised as an emergency.",
        "match": [
            r"\b(do not|don'?t (upload|post|publish|start|chase)|before you|stop)\b",
            r"\b(mat karo|mat bhag|sab kuch kho|sambhal jao|ruk jao)\b",
        ],
    },
    {
        "id": "the-list",
        "name": "The List",
        "shape": "A crisp numbered breakdown declared right in the first sentence.",
        "example": "3 kadve sach jo har insaan ko 25 ki umar se pehle jaan lene chahiye.",
        "fails_when": "Padding the count with weak filler points.",
        "match": [
            r"^\d+\s+\w+",
            r"\b(here are|these are|ye|yeh)\s+\d+\b",
        ],
    },
    {
        "id": "the-receipt",
        "name": "The Receipt",
        "shape": "Put the concrete artifact or historical receipt in frame line 1.",
        "example": "Ye 1849 ki asli treaty hai jisne ek samrajya ki taqdeer badal di.",
        "fails_when": "Talking about proof without showing a visual receipt.",
        "match": [
            r"\b(this is (the|my)|screenshot|proof|receipts?)\b",
            r"\b(asli saboot|ye dekho|gawah hai)\b",
        ],
    },
    {
        "id": "the-insider",
        "name": "The Insider",
        "shape": "Reveal the hidden rule operating behind the scenes.",
        "example": "Itihaas ke pannon mein chhupi wo baat jo school textbooks mein nahi milti.",
        "fails_when": "Claims fake secrecy about common knowledge.",
        "match": [
            r"\b(nobody|almost nobody|most people|koi)\s+(knows?|opens?|uses?|jaanta)\b",
            r"\b(hidden|buried|chhupi|parde ke peeche|andar ki baat)\b",
        ],
    },
    {
        "id": "the-impossible",
        "name": "The Impossible Claim",
        "shape": "Open with something counterintuitive that demands an immediate explanation.",
        "example": "Bina ek goli chalaye ek chhote se kagaz ne duniya ka sabse keemti heera chheen liya.",
        "fails_when": "Sounds gimmicky if not grounded immediately.",
        "match": [
            r"\b(without|never|in one|zero)\b",
            r"\b(bina kisi|bina ek|ek bhi nahi)\b",
        ],
    },
    {
        "id": "the-comparison",
        "name": "The Comparison",
        "shape": "Pit two concrete forces, eras, or choices head-to-head.",
        "example": "Shahi khazana vs modern jail — donon mein ek hi cheez azaadi chheenti hai.",
        "fails_when": "Comparison has no real loser or insight.",
        "match": [
            r"\b(vs\.?|versus|which (one )?(is|wins)|fark|muqabla)\b",
        ],
    },
    {
        "id": "the-origin",
        "name": "The Origin",
        "shape": "Trace a present-day obsession back to its single dramatic root.",
        "example": "Insaani lalach ki ye kahani us ek chhote se sheeshe ke box se shuru hoti hai.",
        "fails_when": "Slow textbook history dump with zero emotional tension.",
        "match": [
            r"\b(it all (starts|started)|the (real )?reason)\b",
            r"\b(shuru hoti hai|asli shuruat|asli wajah)\b",
        ],
    },
    {
        "id": "the-deadline",
        "name": "The Deadline",
        "shape": "Urgency tied to a real date, era shift, or closing window.",
        "example": "2026 mein aaj bhi wahi lalach har roz aapka waqt aur neend chheen raha hai.",
        "fails_when": "Fake urgency with no real consequence.",
        "match": [
            r"\b((this|next) (week|month|year)|is changing|no longer|as of)\b",
            r"\b(aaj bhi|202[5-9]|waqt nikal)\b",
        ],
    },
    {
        "id": "the-direct-address",
        "name": "The Direct Address",
        "shape": "Point directly at a specific viewer type within the first six words.",
        "example": "Agar aap bhi din-raat bas paison ke peeche bhaag rahe ho, toh ye suno.",
        "fails_when": "Broad address like 'Hello dosto' or 'If you live on Earth'.",
        "match": [
            r"^(if you|agar aap|agar tum)\b",
            r"\b(for (anyone|everyone|people) who|you specifically|aapke liye)\b",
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
    r"(?:\b\d[\d,.]*\s?(?:%|k|m|x|s|h|crore|lakh|karod|rupaye|rs)?\b|\$\d|\₹\s?\d|"
    r"\b\d+\s?(?:second|seconds|minute|minutes|hour|hours|day|days|week|weeks|month|months|year|years|din|saal|ghante)\b)",
    re.I,
)
YOU_RE = re.compile(r"\b(?:you|your|you're|youre|yourself|aap|aapka|aapki|aapko|tum|tumhara|tumhe|apna|apne)\b", re.I)
STAKE_RE = re.compile(
    r"\b(?:lose|lost|wasting|waste|quit|fail|broke|cost|risk|before|stop|never|die|dying|dead|"
    r"khatam|nuksan|barbaad|chheen|cheen|qaid|dhoka|pachtao|haar|sukoon|akela|bechain|lalach)\b",
    re.I,
)
CURIOSITY_RE = re.compile(
    r"\b(?:why|how|what|which|until|before|but|nobody|almost|except|reason|actually|"
    r"kyun|kyu|kaise|kya|kaun|agar|par|lekin|zara socho|socho|asli|pata)\b",
    re.I,
)
CLOSED_LOOP_RE = re.compile(r"\b(?:because|so that|which means|kyunki|isliye|iska matlab)\b", re.I)

HOOK_FIXES = {
    "SPECIFICITY": "Swap vague adjectives for a concrete number, year, city, or named character.",
    "ADDRESS": "Pull the viewer directly into the first 6 words ('you' / 'aap' / 'agar aap').",
    "STAKES": "Name the exact risk, loss, betrayal, or emotional cost if they swipe past.",
    "CURIOSITY": "Cut the half that answers itself — leave one crisp unanswered tension gap or '?'.",
    "BREVITY": "Keep Shorts hooks tight: 6 to 22 words (~2-4 seconds spoken at 150 WPM).",
}


def _extract_tokens(text: str) -> list[str]:
    """Extract alphanumeric/Indic tokens for cross-language English, Hinglish, and Hindi scoring."""
    return re.findall(r"[a-z0-9\u0900-\u097f'%$₹.]+", text.lower())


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


def score_hooks(hooks: list[str], mode: str = "shorts", include_formulas: bool = False) -> dict:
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
    if include_formulas:
        out["formulas"] = [{"id": f["id"], "name": f["name"], "shape": f["shape"], "example": f["example"]} for f in HOOK_FORMULAS]
    return out


def lint_packaging(title: str, header_text: str | None = None) -> dict:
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
    if nums:
        good.append(f"Concrete figure present ({', '.join(str(x).strip() for x in nums[:3])})")
    else:
        issues.append({"code": "no-number", "message": "No number, year, or timeframe — add concrete stakes"})

    if t.endswith("?"):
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
    return {
        "title": t,
        "header_text": header_text.strip() if header_text else None,
        "chars": n,
        "mobile_preview": (t[:40].rsplit(" ", 1)[0] + "...") if n > 40 else t,
        "score": score,
        "issues": issues,
        "good": good,
    }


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
    return {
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

    return {
        "total_videos": len(rows),
        "channels_evaluated": len(by_channel) - len(skipped_thin),
        "min_multiple": min_multiple,
        "outlier_count": len(outliers),
        "outliers": outliers[:30],
        "top_formulas": dict(sorted(formula_counts.items(), key=lambda kv: -kv[1])),
        "skipped_thin_channels": skipped_thin,
    }
