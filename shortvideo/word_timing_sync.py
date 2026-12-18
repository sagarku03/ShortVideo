"""Groq Whisper word-level 3-digit millisecond timing & script-aligned VTT engine."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from difflib import SequenceMatcher
from pathlib import Path

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
DEFAULT_GROQ_MODEL = "whisper-large-v3"

# Spoken weight multipliers for expanding numeric compounds cleanly across duration
_NUM_WORDS = {
    "crore", "karod", "karor", "lakh", "laakh", "hazaar", "hazar", "thousand",
    "sau", "hundred", "percent", "pratishat", "rupaye", "rupees", "rs",
}

_DEV_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n", "ज़": "z",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "ड़": "r", "ढ़": "rh",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "f", "फ़": "f", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "s", "ष": "s", "स": "s", "ह": "h",
    "क़": "k", "ख़": "kh", "ग़": "g", "य़": "y",
}
_DEV_VOWELS = {
    "अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ं": "n", "ँ": "n", "ः": "h",
}
_NUKTA_PAIRS = {
    "ज\u093c": "z", "फ\u093c": "f", "क\u093c": "k", "ख\u093c": "kh",
    "ग\u093c": "g", "ड\u093c": "r", "ढ\u093c": "rh",
}


def resolve_env_secret(var_name: str, explicit: str | None = None) -> str:
    """Resolve an API secret from explicit arg, process env, or ~/.bashrc / ~/.profile without shell eval."""
    if explicit and str(explicit).strip():
        return str(explicit).strip()
    env_val = os.environ.get(var_name, "").strip()
    if env_val:
        return env_val

    home = Path.home()
    pattern = re.compile(rf"^\s*(?:export\s+)?{re.escape(var_name)}\s*=\s*(.+?)\s*$")
    for rc_file in (home / ".bashrc", home / ".profile", home / ".zshenv"):
        if not rc_file.exists():
            continue
        try:
            for line in rc_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                m = pattern.match(line)
                if not m:
                    continue
                val = m.group(1).strip()
                if (len(val) >= 2) and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
                    val = val[1:-1]
                if val:
                    return val
        except OSError:
            continue
    return ""


def format_vtt_ts(seconds: float) -> str:
    """Format seconds strictly as WebVTT 3-digit millisecond HH:MM:SS.mmm."""
    ms_total = max(0, int(round(float(seconds) * 1000)))
    h = ms_total // 3600000
    m = (ms_total % 3600000) // 60000
    s = (ms_total % 60000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _transliterate_token(token: str) -> str:
    """Convert Devanagari or Roman token into a compact phonetic Latin skeleton for alignment."""
    t = token.strip()
    for pair, repl in _NUKTA_PAIRS.items():
        t = t.replace(pair, repl)
    out = []
    for ch in t:
        if ch in _DEV_CONSONANTS:
            out.append(_DEV_CONSONANTS[ch])
        elif ch in _DEV_VOWELS:
            out.append(_DEV_VOWELS[ch])
        elif ch == "्":
            continue
        elif ch.isalnum():
            out.append(ch.lower())
    s = "".join(out)
    # Collapse common Hinglish/English phonetic variants
    s = re.sub(r"ph", "f", s)
    s = re.sub(r"w", "v", s)
    s = re.sub(r"z", "j", s)
    s = re.sub(r"q", "k", s)
    s = re.sub(r"(.)\1+", r"\1", s)
    return s


def _strip_vowels(skel: str) -> str:
    if not skel:
        return ""
    head = skel[0]
    rest = re.sub(r"[aeiou]", "", skel[1:])
    return head + rest


def _is_digits_like(token: str) -> bool:
    clean = re.sub(r"[,._%₹$+-]", "", token.strip())
    return bool(clean and clean.isdigit())


def _token_similarity(a: str, b: str) -> float:
    """Score phonetic similarity [0.0..1.0] across Devanagari/Roman Hinglish/numeric pairs."""
    if _is_digits_like(a) and _is_digits_like(b):
        na = re.sub(r"[^0-9]", "", a)
        nb = re.sub(r"[^0-9]", "", b)
        if na == nb:
            return 1.0
        if na and nb and (na.startswith(nb) or nb.startswith(na)):
            return 0.72
        return 0.25

    sa = _transliterate_token(a)
    sb = _transliterate_token(b)
    if not sa or not sb:
        return 0.1
    if sa == sb:
        return 1.0

    r_full = SequenceMatcher(None, sa, sb).ratio()
    ca, cb = _strip_vowels(sa), _strip_vowels(sb)
    r_cons = SequenceMatcher(None, ca, cb).ratio() if (ca and cb) else 0.0
    score = max(r_full, 0.88 * r_cons + 0.12 * r_full)
    if sa[0] == sb[0]:
        score = min(1.0, score + 0.06)
    return round(score, 4)


def _is_speakable_token(tok: str) -> bool:
    """Return True only when a token contains spoken alphanumeric/Devanagari characters (skip lone punctuation like '—')."""
    return bool(re.search(r"[A-Za-z0-9\u0900-\u097F]", str(tok or "")))


def _spoken_weight(word: str) -> float:
    clean = re.sub(r"[^0-9a-zA-Z\u0900-\u097F]", "", word)
    if not clean:
        return 1.0
    if clean.isdigit():
        return max(1.2, min(4.5, 0.8 + 0.7 * len(clean)))
    return max(1.0, len(clean) ** 0.75)


def _group_expansion_score(groq_tok: str, script_group: list[str]) -> float:
    """Score 1 Groq token matching K script tokens (numbers or strict non-punctuated splits only)."""
    k = len(script_group)
    if k <= 1:
        return _token_similarity(groq_tok, script_group[0])

    # Never span a 1->K expansion across sentence-ending punctuation
    if any(t.rstrip().endswith((".", "?", "!")) for t in script_group[:-1]):
        return -1.5

    # Numeric expression expansion (e.g., 1,30,000 -> 1 lakh 30 hazaar / 9% -> 9 percent)
    if _is_digits_like(groq_tok) or groq_tok.endswith("%"):
        digits_g = re.sub(r"[^0-9]", "", groq_tok)
        joined_digits = "".join(re.sub(r"[^0-9]", "", t) for t in script_group)
        all_num_compat = all(_is_digits_like(t) or t.lower().strip(".,?!") in _NUM_WORDS for t in script_group)
        if all_num_compat and digits_g and (digits_g == joined_digits or digits_g.startswith(joined_digits)):
            return 0.92 * k - 0.10
        if all_num_compat:
            return 0.65 * k - 0.15

    # Only allow phonetic compound split (e.g. लेकर -> le kar) when merged form matches much better than splitting
    if k <= 2:
        merged_script = "".join(script_group)
        sim = _token_similarity(groq_tok, merged_script)
        if sim >= 0.86 and not _is_digits_like(groq_tok):
            return sim * k - 0.42
    return -1.5


def _spoken_year_words_match(words_list: list[str], candidate_token: str) -> bool:
    """Match split spoken year words like ['nineteen', 'forty-seven'] or ['19', '47'] onto '1947'."""
    clean_num = re.sub(r"[^0-9]", "", str(candidate_token or ""))
    if not (len(clean_num) == 4 and clean_num.isdigit()):
        return False
    hi, lo = int(clean_num[:2]), int(clean_num[2:])
    joined_digits = "".join(re.sub(r"[^0-9]", "", w) for w in words_list)
    if joined_digits == clean_num:
        return True
    toks = [re.sub(r"[^a-z]", "", w.lower()) for w in words_list if re.sub(r"[^a-z]", "", w.lower())]
    century_map = {14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty"}
    if len(toks) >= 2 and toks[0] == century_map.get(hi):
        return True
    if hi == 20 and len(toks) >= 2 and toks[0] == "two" and toks[1] == "thousand":
        return True
    return False


def _merge_contraction_score(groq_group: list[dict], script_tok: str) -> float:
    """Score K Groq tokens matching 1 script token without crossing pauses, numbers, or sentence boundaries."""
    if groq_group[0]["word"].rstrip().endswith((".", "?", "!")):
        return -1.5
    if (groq_group[1]["start"] - groq_group[0]["end"]) > 0.14:
        return -1.5
    if _spoken_year_words_match([g["word"] for g in groq_group], script_tok):
        return 0.94 * len(groq_group)
    if any(_is_digits_like(g["word"]) for g in groq_group) and not any(ch.isalpha() for ch in script_tok):
        return -1.5
    if any(_is_digits_like(g["word"]) for g in groq_group) and _is_digits_like(script_tok):
        return -1.5
    merged_groq = "".join(g["word"] for g in groq_group)
    sim = _token_similarity(merged_groq, script_tok)
    if sim >= 0.86:
        return sim * len(groq_group) - 0.45
    return -1.5


def _clean_word_boundaries(words_out: list[dict], min_word_sec: float = 0.020) -> list[dict]:
    """Ensure monotonic non-overlapping 3-digit ms boundaries and valid durations."""
    if not words_out:
        return []
    cleaned = [dict(w) for w in words_out]
    for i, item in enumerate(cleaned):
        st = max(0.0, float(item["start"]))
        en = max(st + min_word_sec, float(item["end"]))
        if i > 0 and st < cleaned[i - 1]["end"]:
            prev_end = cleaned[i - 1]["end"]
            # Prefer shifting Whisper segment-start overlap forward when the word still keeps >=80ms tail
            if en - prev_end >= max(0.080, min_word_sec):
                st = prev_end
            else:
                mid = round((prev_end + st) / 2.0, 3)
                cleaned[i - 1]["end"] = round(max(cleaned[i - 1]["start"] + min_word_sec, mid), 3)
                cleaned[i - 1]["duration_ms"] = int(round((cleaned[i - 1]["end"] - cleaned[i - 1]["start"]) * 1000))
                st = cleaned[i - 1]["end"]
                en = max(st + min_word_sec, en)
        item["start"] = round(st, 3)
        item["end"] = round(en, 3)
        item["duration_ms"] = max(1, int(round((item["end"] - item["start"]) * 1000)))
    return cleaned


def align_groq_words_to_phrases(groq_words: list[dict], phrases: list[dict]) -> list[dict]:
    """Align Groq Whisper word timestamps 1-to-1 onto script phrases using phonetic + numeric DP."""
    if not phrases:
        return []

    phrase_word_lists: list[list[str]] = []
    flat_script: list[tuple[int, str]] = []
    for p_idx, ph in enumerate(phrases):
        toks = [t for t in str(ph.get("text", "")).split() if _is_speakable_token(t)]
        phrase_word_lists.append(toks)
        for t in toks:
            flat_script.append((p_idx, t))

    g_items = [
        {
            "word": str(w.get("word", w.get("text", ""))).strip(),
            "start": float(w["start"]),
            "end": max(float(w["start"]) + 0.02, float(w["end"])),
        }
        for w in groq_words
        if _is_speakable_token(w.get("word", w.get("text", ""))) and w.get("start") is not None and w.get("end") is not None
    ]
    n, m = len(g_items), len(flat_script)
    if n == 0 or m == 0:
        return [dict(p) for p in phrases]

    neg_inf = -1e9
    dp = [[neg_inf] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple[int, int, str] | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0

    for i in range(n + 1):
        for j in range(m + 1):
            cur = dp[i][j]
            if cur <= neg_inf / 2:
                continue

            # 1 -> 1 substitution/match
            if i < n and j < m:
                sc = cur + _token_similarity(g_items[i]["word"], flat_script[j][1])
                if sc > dp[i + 1][j + 1]:
                    dp[i + 1][j + 1] = sc
                    back[i + 1][j + 1] = (i, j, "1:1")

            # 1 -> K expansion (numbers / compound splits up to 6 words)
            if i < n and j + 1 < m:
                max_k = min(6, m - j)
                for k in range(2, max_k + 1):
                    grp = [flat_script[j + off][1] for off in range(k)]
                    g_sc = _group_expansion_score(g_items[i]["word"], grp)
                    if g_sc > 0:
                        sc = cur + g_sc
                        if sc > dp[i + 1][j + k]:
                            dp[i + 1][j + k] = sc
                            back[i + 1][j + k] = (i, j, f"1:{k}")

            # K -> 1 contraction (split word in Whisper merged into 1 script word)
            if i + 1 < n and j < m:
                grp_g = [g_items[i], g_items[i + 1]]
                m_sc = _merge_contraction_score(grp_g, flat_script[j][1])
                if m_sc > 0:
                    sc = cur + m_sc
                    if sc > dp[i + 2][j + 1]:
                        dp[i + 2][j + 1] = sc
                        back[i + 2][j + 1] = (i, j, "2:1")

            # Allow small gap/insertion penalties so alignment never deadlocks
            if i < n:
                sc = cur - 0.55
                if sc > dp[i + 1][j]:
                    dp[i + 1][j] = sc
                    back[i + 1][j] = (i, j, "skip_g")
            if j < m:
                sc = cur - 0.65
                if sc > dp[i][j + 1]:
                    dp[i][j + 1] = sc
                    back[i][j + 1] = (i, j, "skip_s")

    # Backtrack optimal path
    steps = []
    ci, cj = n, m
    while ci > 0 or cj > 0:
        prev = back[ci][cj]
        if prev is None:
            break
        pi, pj, op = prev
        steps.append((pi, ci, pj, cj, op))
        ci, cj = pi, pj
    steps.reverse()

    assigned: list[dict | None] = [None] * m
    for gi0, gi1, sj0, sj1, op in steps:
        if op == "skip_g" or sj1 <= sj0:
            continue
        if op == "skip_s":
            continue
        st = g_items[gi0]["start"]
        en = g_items[gi1 - 1]["end"]
        dur = max(0.025 * (sj1 - sj0), en - st)
        sub_tokens = [flat_script[sidx][1] for sidx in range(sj0, sj1)]
        weights = [_spoken_weight(tok) for tok in sub_tokens]
        total_w = sum(weights) or float(len(sub_tokens))
        cursor = st
        for offset, (tok, wt) in enumerate(zip(sub_tokens, weights)):
            t_end = (st + dur) if offset == len(sub_tokens) - 1 else (cursor + dur * (wt / total_w))
            assigned[sj0 + offset] = {
                "word": tok,
                "start": round(cursor, 3),
                "end": round(max(cursor + 0.020, t_end), 3),
            }
            cursor = t_end

    # Interpolate any unmatched script tokens cleanly between neighbor anchors
    for idx in range(m):
        if assigned[idx] is not None:
            continue
        prev_end = 0.0
        for p in range(idx - 1, -1, -1):
            if assigned[p] is not None:
                prev_end = assigned[p]["end"]
                break
        next_start = g_items[-1]["end"]
        gap_cnt = 1
        for q in range(idx + 1, m):
            if assigned[q] is not None:
                next_start = assigned[q]["start"]
                break
            gap_cnt += 1
        step = max(0.030, (next_start - prev_end) / max(1, gap_cnt))
        assigned[idx] = {
            "word": flat_script[idx][1],
            "start": round(prev_end, 3),
            "end": round(prev_end + step, 3),
        }

    cleaned_words = _clean_word_boundaries([a for a in assigned if a is not None])

    # Reconstruct phrase-grouped structure with exact 3-digit ms phrase + word boundaries
    out_phrases: list[dict] = []
    cursor_idx = 0
    for p_idx, ph in enumerate(phrases):
        toks = phrase_word_lists[p_idx]
        cnt = len(toks)
        if cnt == 0:
            continue
        slice_words = cleaned_words[cursor_idx : cursor_idx + cnt]
        cursor_idx += cnt
        out_phrases.append({
            "index": int(ph.get("index", len(out_phrases) + 1)),
            "start": slice_words[0]["start"],
            "end": slice_words[-1]["end"],
            "text": str(ph.get("text", " ".join(toks))).strip(),
            "words": slice_words,
        })
    return out_phrases


def phrases_to_word_vtt(
    phrases: list[dict],
    out_vtt_path: Path | str | None = None,
) -> dict:
    """Export strictly monotonic 1-word-per-cue WebVTT with 3-digit millisecond precision."""
    raw_words: list[dict] = []
    for ph in phrases:
        words = ph.get("words") if isinstance(ph.get("words"), list) else []
        if words:
            for w in words:
                tok = str(w.get("word", w.get("text", ""))).strip()
                if _is_speakable_token(tok) and w.get("start") is not None and w.get("end") is not None:
                    raw_words.append({"word": tok, "start": float(w["start"]), "end": float(w["end"])})
        else:
            toks = [t for t in str(ph.get("text", "")).split() if _is_speakable_token(t)]
            if not toks:
                continue
            ps, pe = float(ph["start"]), max(float(ph["start"]) + 0.05 * len(toks), float(ph["end"]))
            weights = [_spoken_weight(t) for t in toks]
            tot = sum(weights) or 1.0
            cur = ps
            for tok, wt in zip(toks, weights):
                nxt = cur + (pe - ps) * (wt / tot)
                raw_words.append({"word": tok, "start": cur, "end": nxt})
                cur = nxt

    cleaned = _clean_word_boundaries(raw_words)
    lines = ["WEBVTT", ""]
    for item in cleaned:
        lines.append(f"{format_vtt_ts(item['start'])} --> {format_vtt_ts(item['end'])}")
        lines.append(item["word"])
        lines.append("")
    vtt_text = "\n".join(lines)

    saved_path = None
    if out_vtt_path is not None:
        vp = Path(out_vtt_path).resolve()
        vp.parent.mkdir(parents=True, exist_ok=True)
        vp.write_text(vtt_text, encoding="utf-8")
        saved_path = str(vp)

    return {
        "vtt_path": saved_path,
        "vtt_text": vtt_text,
        "word_count": len(cleaned),
        "duration": cleaned[-1]["end"] if cleaned else 0.0,
        "precision": "3-digit-ms",
    }


def fetch_groq_word_timestamps(
    audio_path: Path | str,
    api_key: str | None = None,
    model: str = DEFAULT_GROQ_MODEL,
    timeout: int = 90,
) -> dict:
    """Call Groq Whisper STT API for raw 3-digit millisecond word-level timestamps."""
    token = resolve_env_secret("GROQ_API_KEY", explicit=api_key)
    if not token:
        raise ValueError("Missing GROQ_API_KEY. Set GROQ_API_KEY in environment or ~/.bashrc.")

    src = Path(audio_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Audio file not found: {src}")

    with tempfile.TemporaryDirectory() as td:
        upload_file = src
        # Keep upload tiny/fast (<2 MB) so mobile connections finish in 1-3s without 25 MB limit issues
        if src.suffix.lower() != ".mp3" or src.stat().st_size > 8 * 1024 * 1024:
            mp3_tmp = Path(td) / "groq_stt.mp3"
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", "-b:a", "64k", str(mp3_tmp)],
                capture_output=True,
                check=True,
                timeout=60,
            )
            upload_file = mp3_tmp

        cmd = [
            "curl", "-sS", "-w", "\nHTTP_CODE:%{http_code}",
            "-K", "-",
            "-X", "POST", GROQ_STT_URL,
            "-F", f"file=@{upload_file}",
            "-F", f"model={model}",
            "-F", "response_format=verbose_json",
            "-F", "timestamp_granularities[]=word",
            "-F", "temperature=0",
        ]
        res = subprocess.run(
            cmd,
            input=f'header = "Authorization: Bearer {token}"\n',
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Groq curl request failed: {res.stderr.strip()}")

    body, _, code_str = res.stdout.rpartition("\nHTTP_CODE:")
    status = int(code_str.strip() or 0)
    data = json.loads(body) if body.strip() else {}
    if status < 200 or status >= 300:
        err_msg = data.get("error", {}).get("message") if isinstance(data.get("error"), dict) else body[:300]
        raise RuntimeError(f"Groq STT HTTP {status}: {err_msg}")

    raw_words = data.get("words") or []
    return {
        "model": model,
        "language": data.get("language"),
        "duration": data.get("duration"),
        "text": data.get("text", ""),
        "word_count": len(raw_words),
        "words": raw_words,
    }


def _groq_words_to_phrases(groq_words: list[dict]) -> list[dict]:
    """Group raw Groq word timestamps into clean monotonic phrases when no script phrases are provided."""
    raw = [
        {"word": str(w.get("word", w.get("text", ""))).strip(), "start": float(w["start"]), "end": float(w["end"])}
        for w in groq_words
        if _is_speakable_token(w.get("word", w.get("text", ""))) and w.get("start") is not None and w.get("end") is not None
    ]
    cleaned = _clean_word_boundaries(raw)
    out: list[dict] = []
    cur: list[dict] = []
    for item in cleaned:
        cur.append(item)
        if item["word"].endswith((".", "?", "!")) or len(cur) >= 12:
            out.append({"index": len(out) + 1, "start": cur[0]["start"], "end": cur[-1]["end"], "text": " ".join(w["word"] for w in cur), "words": cur})
            cur = []
    if cur:
        out.append({"index": len(out) + 1, "start": cur[0]["start"], "end": cur[-1]["end"], "text": " ".join(w["word"] for w in cur), "words": cur})
    return out


def sync_phrases_with_groq(
    audio_path: Path | str,
    phrases: list[dict] | None = None,
    out_phrases_json: Path | str | None = None,
    out_vtt_path: Path | str | None = None,
    api_key: str | None = None,
    model: str = DEFAULT_GROQ_MODEL,
    fallback_on_error: bool = True,
) -> dict:
    """Upgrade phrase + word timestamps via Groq Whisper 3-digit ms STT aligned to exact script tokens."""
    token = resolve_env_secret("GROQ_API_KEY", explicit=api_key)
    used_source = "fallback_existing"
    groq_meta: dict = {}
    synced_phrases = [dict(p) for p in (phrases or [])]

    if token:
        try:
            groq_res = fetch_groq_word_timestamps(audio_path, api_key=token, model=model)
            groq_words = groq_res.get("words") or []
            if groq_words:
                if synced_phrases:
                    synced_phrases = align_groq_words_to_phrases(groq_words, synced_phrases)
                    used_source = f"groq_{model.replace('-', '_')}_script_aligned"
                else:
                    synced_phrases = _groq_words_to_phrases(groq_words)
                    used_source = f"groq_{model.replace('-', '_')}_raw"
                groq_meta = {
                    "groq_language": groq_res.get("language"),
                    "groq_raw_word_count": groq_res.get("word_count", 0),
                    "groq_duration": groq_res.get("duration"),
                }
        except Exception as exc:
            if not fallback_on_error:
                raise
            groq_meta["groq_fallback_reason"] = str(exc)

    vtt_res = phrases_to_word_vtt(synced_phrases, out_vtt_path=out_vtt_path)

    saved_phrases_path = None
    if out_phrases_json is not None:
        pj = Path(out_phrases_json).resolve()
        pj.parent.mkdir(parents=True, exist_ok=True)
        pj.write_text(json.dumps(synced_phrases, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        saved_phrases_path = str(pj)

    return {
        "phrases": synced_phrases,
        "phrases_path": saved_phrases_path,
        "word_vtt_path": vtt_res["vtt_path"],
        "word_count": vtt_res["word_count"],
        "duration": vtt_res["duration"],
        "word_timestamp_source": used_source,
        "precision": "3-digit-ms",
        **groq_meta,
    }
