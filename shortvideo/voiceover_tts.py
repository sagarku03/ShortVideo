"""Expressive Cartesia AI TTS voiceover generator with native SSE word-level millisecond timestamps."""

import base64
import functools
import json
import os
import re
import struct
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

from .audio_analysis import align_phrases_to_audio, align_words_in_phrases, detect_speech_segments, split_script_into_phrases, tighten_pauses
from .word_timing_sync import resolve_env_secret, sync_phrases_with_groq


def _tts_retry(max_retries: int = 2, base_delay: float = 1.2):
    """Retry transient 429/5xx/network failures without retrying 4xx client/auth errors."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except urllib.error.HTTPError as exc:
                    last_exc = exc
                    if exc.code not in {408, 425, 429, 500, 502, 503, 504} or attempt >= max_retries:
                        raise
                except Exception as exc:
                    last_exc = exc
                    if attempt >= max_retries:
                        raise
                time.sleep(base_delay * (2 ** attempt))
            if last_exc is not None:
                raise last_exc
        return wrapper
    return decorator

CARTESIA_BYTES_ENDPOINT = "https://api.cartesia.ai/tts/bytes"
CARTESIA_SSE_ENDPOINT = "https://api.cartesia.ai/tts/sse"
CARTESIA_VERSION = "2026-08-14"
DEFAULT_ROHAN_VOICE_ID = "4877b818-c7fe-4c89-b1cf-eadf8e23da72"

# Cartesia Sonic-3 / 3.6 generation_config defaults tuned for clear ~145-160 WPM Hinglish storytelling (15-50 age clarity, zero rushed word clipping)
VOICE_STYLE_PRESETS = {
    "storyteller": {
        "speed": "normal",
        "speed_ratio": 0.99,
        "emotion": ["curiosity:medium"],
        "sonic3_emotion": "curious",
        "recommended_fx": "clarity",
    },
    "urgent": {
        "speed": "normal",
        "speed_ratio": 1.02,
        "emotion": ["surprise:high", "curiosity:high"],
        "sonic3_emotion": "excited",
        "recommended_fx": "clarity",
    },
    "mysterious": {
        "speed": "normal",
        "speed_ratio": 0.96,
        "emotion": ["curiosity:high"],
        "sonic3_emotion": "mysterious",
        "recommended_fx": "broadcast",
    },
    "dramatic": {
        "speed": "normal",
        "speed_ratio": 0.98,
        "emotion": ["anger:low", "curiosity:high"],
        "sonic3_emotion": "determined",
        "recommended_fx": "broadcast",
    },
    "documentary": {
        "speed": "normal",
        "speed_ratio": 0.99,
        "emotion": [],
        "sonic3_emotion": "confident",
        "recommended_fx": "clarity",
    },
}

_PRESERVE_UPPER_ACRONYMS = {
    "AI", "ATM", "COVID", "DNA", "EMI", "EU", "GDP", "GPS", "GST", "INR", "ISRO", "IMF",
    "LED", "MRI", "NASA", "NPCI", "OTP", "PDF", "PIN", "RBI", "SIM", "TV", "UAE", "UK",
    "UN", "UPI", "USA", "USD", "USB", "WHO",
}
_SPELL_SPACED_ACRONYMS = {
    "UPI": "U-P-I",
    "RBI": "R-B-I",
    "OTP": "O-T-P",
    "GST": "G-S-T",
    "EMI": "E-M-I",
    "GDP": "G-D-P",
    "NPCI": "N-P-C-I",
    "DNA": "D-N-A",
    "GPS": "G-P-S",
    "ATM": "A-T-M",
    "SIM": "S-I-M",
    "DRDO": "D-R-D-O",
    "UIDAI": "U-I-D-A-I",
    "FSSAI": "F-S-S-A-I",
}
_PHONETIC_FIX_MAP = {
    "navic": "Naavik",
    "brics": "Briks",
    "saarc": "Saark",
    "niti": "Neeti",
    "unesco": "Yunesko",
}
_PHONETIC_FIX_RE = re.compile(r"\b(" + "|".join(_PHONETIC_FIX_MAP.keys()) + r")\b", re.I)
_EMOJI_STRIP_RE = re.compile(r"[\U00010000-\U0010ffff\u231A-\u231B\u23E9-\u23FA\u2600-\u27bf\u2B05-\u2B07\u2B1B-\u2B1C\u2B50\u2B55\ufe0f]", flags=re.UNICODE)

_ONES_WORDS = {
    0: "zero", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
    8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen",
    14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen",
}
_TENS_WORDS = {
    20: "twenty", 30: "thirty", 40: "forty", 50: "fifty",
    60: "sixty", 70: "seventy", 80: "eighty", 90: "ninety",
}
_YEAR_QTY_UNIT_RE = re.compile(
    r"^\s*(?:rupaye|rupaiye|rupee|rupees|dollars?|rs\.?|inr|usd|saal|sal|years?|year|"
    r"km|meters?|metres?|m|kg|grams?|gm|litres?|liters?|mahine|months?|month|ghante|hours?|hour|"
    r"din|days?|day|words?|shabd|bar|baar|guna|times|percent|%|crore|karod|lakh|laakh|hazaar|hazar|"
    r"million|billion|mah)\b",
    re.I,
)


def _two_digit_word(n: int) -> str:
    if n < 20:
        return _ONES_WORDS[n]
    tens = (n // 10) * 10
    rem = n % 10
    return f"{_TENS_WORDS[tens]}-{_ONES_WORDS[rem]}" if rem else _TENS_WORDS[tens]


_HI_0_99: tuple[str, ...] = (
    "shunya", "ek", "do", "teen", "chaar", "paanch", "chhah", "saat", "aath", "nau",
    "das", "gyarah", "baarah", "terah", "chaudah", "pandrah", "solah", "satrah", "atharah", "unnees",
    "bees", "ikkees", "baaees", "teeis", "chaubees", "pachchees", "chhabbees", "sattaaees", "atthaaees", "untees",
    "tees", "ikattees", "battees", "taintees", "chauntees", "paintees", "chhattees", "saintees", "adtees", "untaalis",
    "chaalees", "iktaalis", "bayaalis", "taintaalis", "chauvaalis", "paintaalis", "chhiyaalis", "saintaalis", "adtaalis", "unchaas",
    "pachaas", "ikyaavan", "baavan", "tirpan", "chauvan", "pachpan", "chhappan", "sattaavan", "atthaavan", "unsath",
    "saath", "iksath", "baasath", "tirsath", "chausath", "painsath", "chhiyasath", "sadsath", "adsath", "unhattar",
    "sattar", "ikhattar", "bahattar", "tihattar", "chauhattar", "pachhattar", "chhihattar", "satahattar", "athhattar", "unaasi",
    "assi", "ikyaasi", "bayaasi", "tiraasi", "chauraasi", "pachhaasi", "chhiyaasi", "sataasi", "atthaasi", "navaasi",
    "nabbe", "ikyaanve", "baanve", "tiraanve", "chauraanve", "pachaanve", "chhiyaanve", "sataanve", "atthaanve", "ninyaanve",
)


def _int_to_hindi_words(n: int) -> str:
    """Convert non-negative integer into crisp natural Roman Hindi words (Indian numbering: hazaar/lakh/crore)."""
    if n < 0:
        return f"minus {_int_to_hindi_words(-n)}"
    if n < 100:
        return _HI_0_99[n]
    parts: list[str] = []
    if n >= 10_000_000:
        cr, n = divmod(n, 10_000_000)
        parts.append(f"{_int_to_hindi_words(cr)} crore")
    if n >= 100_000:
        lk, n = divmod(n, 100_000)
        parts.append(f"{_HI_0_99[lk]} lakh")
    if n >= 1_000:
        th, n = divmod(n, 1_000)
        parts.append(f"{_HI_0_99[th]} hazaar")
    if n >= 100:
        hu, n = divmod(n, 100)
        parts.append(f"{_HI_0_99[hu]} sau")
    if n > 0:
        parts.append(_HI_0_99[n])
    return " ".join(parts)


def _number_token_to_hindi(raw_num: str) -> str:
    """Convert integer or decimal token (e.g. '1,220', '1.22', '10') into spoken Roman Hindi words."""
    clean = raw_num.replace(",", "").strip()
    if "." in clean:
        ip, fp = clean.split(".", 1)
        head = _int_to_hindi_words(int(ip)) if ip.isdigit() else ip
        tail = " ".join(_HI_0_99[int(ch)] for ch in fp if ch.isdigit())
        return f"{head} dashamlav {tail}".strip() if tail else head
    if clean.isdigit():
        return _int_to_hindi_words(int(clean))
    return raw_num


def _expand_year_to_spoken(year: int, *, hindi: bool = True) -> str:
    """Convert 4-digit historical year (1100-2099) into natural spoken year."""
    if hindi:
        if 2000 <= year <= 2099:
            return _int_to_hindi_words(year)
        hi, lo = divmod(year, 100)
        if lo == 0:
            return f"{_HI_0_99[hi]} sau"
        return f"{_HI_0_99[hi]} sau {_HI_0_99[lo]}"
    if 2000 <= year <= 2009:
        return "two thousand" if year == 2000 else f"two thousand {_ONES_WORDS[year - 2000]}"
    hi = year // 100
    lo = year % 100
    hi_word = _two_digit_word(hi)
    if lo == 0:
        return f"{hi_word} hundred"
    if lo < 10:
        return f"{hi_word} oh {_ONES_WORDS[lo]}"
    return f"{hi_word} {_two_digit_word(lo)}"


def normalize_hinglish_for_tts(text: str, language: str = "hi") -> str:
    """Normalize Hinglish script for crisp Cartesia Sonic-3.6 Hindi pronunciation (numbers & Rs -> Hindi words)."""
    is_hindi = str(language or "hi").strip().lower().startswith("hi")
    t = clean_manual_punctuation(text)
    t = _EMOJI_STRIP_RE.sub("", t)
    t = re.sub(r"[*_`#]", "", t)
    # Currency expansions FIRST (scale-aware so 'Rs 10 lakh' -> '10 lakh rupaye', not '10 rupaye lakh')
    def _rs_scale(m: re.Match) -> str:
        num = m.group(1)
        scale = m.group(2)
        return f"{num} {scale.lower()} rupaye"

    t = re.sub(
        r"(?:₹|\bRs\.?|\bINR)\s*(\d[\d,]*(?:\.\d+)?)\s+(crore|karod|lakh|laakh|hazaar|hazar|million|billion)\b",
        _rs_scale,
        t,
        flags=re.I,
    )
    t = re.sub(r"(?:₹|\bRs\.?|\bINR)\s*(\d[\d,]*(?:\.\d+)?)\b", r"\1 rupaye", t, flags=re.I)
    t = re.sub(
        r"(?:\$|\bUSD)\s*(\d[\d,]*(?:\.\d+)?)\s+(million|billion|trillion|crore|lakh)\b",
        lambda m: f"{m.group(1)} {m.group(2).lower()} dollars",
        t,
        flags=re.I,
    )
    t = re.sub(r"(?:\$|\bUSD)\s*(\d[\d,]*(?:\.\d+)?)\b", r"\1 dollars", t, flags=re.I)
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s*%", r"\1 percent", t)
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s*°\s*C\b", r"\1 degree Celsius", t, flags=re.I)
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s*°\s*F\b", r"\1 degree Fahrenheit", t, flags=re.I)
    t = re.sub(r"\b(\d[\d,]*(?:\.\d+)?)\s*km/h\b", r"\1 kilometer per hour", t, flags=re.I)
    t = re.sub(r"\b(\d[\d,]*(?:\.\d+)?)\s*m/s\b", r"\1 meter per second", t, flags=re.I)
    t = re.sub(r"\b(\d+(?:\.\d+)?)x\b", r"\1 guna", t, flags=re.I)

    # Convert 4-digit calendar years (1100-2099, un-comma'd, not followed by quantity/unit) -> natural spoken years
    def _replace_year(m: re.Match) -> str:
        start, end = m.span()
        prev_ch = t[start - 1] if start > 0 else " "
        if prev_ch in (",", ".", "₹", "$", "#"):
            return m.group(0)
        tail = t[end : end + 24]
        if _YEAR_QTY_UNIT_RE.match(tail):
            return m.group(0)
        yr = int(m.group(1))
        if 1100 <= yr <= 2099:
            return _expand_year_to_spoken(yr, hindi=is_hindi)
        return m.group(0)

    t = re.sub(r"\b(1[1-9]\d{2}|20\d{2})\b", _replace_year, t)

    # Convert ALL remaining cardinal digits/decimals to spoken Hindi words for Hindi voice synthesis
    if is_hindi:
        t = re.sub(r"\b\d[\d,]*(?:\.\d+)?\b", lambda m: _number_token_to_hindi(m.group(0)), t)
        t = _PHONETIC_FIX_RE.sub(lambda m: _PHONETIC_FIX_MAP.get(m.group(1).lower(), m.group(1)), t)

    def _fix_upper_token(m: re.Match) -> str:
        tok = m.group(0)
        if tok in _SPELL_SPACED_ACRONYMS:
            return _SPELL_SPACED_ACRONYMS[tok]
        if tok in _PRESERVE_UPPER_ACRONYMS or len(tok) <= 1:
            return tok
        # Accidental ALL-CAPS emphasis words get read letter-by-letter unless lowercased
        return tok.lower()

    t = re.sub(r"\b[A-Z]{2,}\b", _fix_upper_token, t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()

_REHOOK_CUE_RE = re.compile(
    r"\b(?:lekin|par|magar|asli|tabhi|suddenly|however|but|actually|twist|sach toh)\b",
    re.I,
)
_ALARM_CUE_RE = re.compile(
    r"\b(?:tabah|crash|flood|band|doob|khaali|khatam|collapse|danger|emergency|alert|freeze|explode)\b",
    re.I,
)


def clean_manual_punctuation(text: str) -> str:
    """Strip hacky repeated commas while keeping natural punctuation (periods, ?, !, —, ...) intact."""
    t = re.sub(r"\s*,\s*,+", ", ", text.strip())
    t = re.sub(r"\s+([,.?!।])", r"\1", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()


def format_storytelling_script(
    script_text: str,
    style: str = "storyteller",
    model_id: str = "sonic-3.6",
    language: str = "hi",
) -> dict:
    """Format narration with clean natural punctuation (SSML emotion tags only when language=='en' per Cartesia docs)."""
    raw_phrases = split_script_into_phrases(script_text)
    cleaned_phrases = [clean_manual_punctuation(p) for p in raw_phrases if clean_manual_punctuation(p)]
    if not cleaned_phrases:
        return {"phrases": [], "annotated_phrases": [], "continuous_transcript": "", "uses_ssml": False}

    style_key = style.strip().lower()
    cfg = VOICE_STYLE_PRESETS.get(style_key, VOICE_STYLE_PRESETS["storyteller"])
    base_emo = cfg["sonic3_emotion"]
    is_english = str(language).strip().lower().startswith("en")
    uses_ssml = str(model_id).startswith("sonic-3") and is_english

    if not uses_ssml:
        # Preserve original sentence punctuation for continuous prosody (never slap fake periods onto comma clauses)
        full_sentences = [
            normalize_hinglish_for_tts(s, language=language)
            for ln in script_text.strip().splitlines()
            if ln.strip()
            for s in re.split(r"(?<=[.?!।])\s+", ln.strip())
            if normalize_hinglish_for_tts(s, language=language)
        ]
        if not full_sentences:
            full_sentences = [normalize_hinglish_for_tts(p, language=language) for p in cleaned_phrases]
        annotated_hi = [s if s[-1] in ".?!।—" else (s + ".") for s in full_sentences]
        return {
            "phrases": cleaned_phrases,
            "annotated_phrases": [normalize_hinglish_for_tts(p, language=language) for p in cleaned_phrases],
            "continuous_transcript": " ".join(annotated_hi),
            "uses_ssml": False,
        }

    annotated: list[str] = []
    n = len(cleaned_phrases)
    for idx, ph in enumerate(cleaned_phrases):
        # Respect pre-authored SSML if caller already embedded tags
        if "<emotion" in ph or "<break" in ph:
            annotated.append(ph)
            continue

        # Ensure clean terminal punctuation per Cartesia docs (mandatory for natural intonation)
        if ph[-1] not in ".?!।—":
            ph_punct = ph + "."
        else:
            ph_punct = ph

        if idx == 0:
            emo = base_emo
            prefix = f'<emotion value="{emo}"/> '
        elif idx == n - 1:
            emo = "contemplative" if style_key in ("storyteller", "mysterious", "documentary") else "determined"
            prefix = f'<break time="260ms"/><emotion value="{emo}"/><speed ratio="0.96"/> '
        elif _REHOOK_CUE_RE.search(ph_punct):
            emo = "alarmed" if _ALARM_CUE_RE.search(ph_punct) else "amazed"
            prefix = f'<break time="280ms"/><emotion value="{emo}"/> '
        elif _ALARM_CUE_RE.search(ph_punct):
            prefix = '<emotion value="anxious"/> '
        elif ph_punct.endswith("?"):
            prefix = '<emotion value="curious"/> '
        else:
            prefix = ""

        suffix = ' <break time="300ms"/>' if (ph_punct.endswith("?") and idx < n - 1) else ""
        annotated.append(f"{prefix}{ph_punct}{suffix}".strip())

    return {
        "phrases": cleaned_phrases,
        "annotated_phrases": annotated,
        "continuous_transcript": " ".join(annotated),
        "uses_ssml": True,
    }


def _pause_seconds_for_phrase(text: str) -> float:
    """Choose natural storytelling breathing and dramatic-reveal pause length (<= 0.28s)."""
    t = text.strip()
    if t.endswith("?"):
        return 0.26
    if t.endswith("!") or "!!" in t or t.endswith("...") or t.endswith("—"):
        return 0.24
    if t.endswith(","):
        return 0.12
    return 0.18


def _map_words_to_tokens(phrase_text: str, rel_words: list[dict], cursor: float, dur: float) -> list[dict]:
    """Map streamed word timestamps onto phrase display tokens preserving exact millisecond onsets."""
    tokens = [w for w in phrase_text.split() if w.strip()]
    if not rel_words or not tokens:
        return []
    out: list[dict] = []
    if len(rel_words) == len(tokens):
        for tok, wobj in zip(tokens, rel_words):
            ws = round(cursor + max(0.0, min(dur, float(wobj["start"]))), 3)
            we = round(cursor + max(0.0, min(dur, float(wobj["end"]))), 3)
            out.append({"word": tok, "start": ws, "end": max(ws + 0.03, we)})
        return out

    # Preserve sequential streamed words directly if normalization merged/split tokens (e.g. numbers)
    for wobj in rel_words:
        wtxt = str(wobj.get("word", "")).strip()
        if not wtxt:
            continue
        ws = round(cursor + max(0.0, min(dur, float(wobj["start"]))), 3)
        we = round(cursor + max(0.0, min(dur, float(wobj["end"]))), 3)
        out.append({"word": wtxt, "start": ws, "end": max(ws + 0.03, we)})
    return out


def stitch_phrase_wavs(
    phrase_items: list[tuple],
    out_wav: Path,
    sample_rate: int = 44100,
    lead_silence: float = 0.10,
) -> dict:
    """Concatenate mono 16-bit PCM chunks with natural pauses and exact word/phrase millisecond timestamps."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm_parts: list[bytes] = []
    phrases_out: list[dict] = []

    if lead_silence > 0:
        pcm_parts.append(b"\x00\x00" * int(round(lead_silence * sample_rate)))
    cursor = lead_silence

    for idx, item in enumerate(phrase_items):
        if len(item) >= 3:
            text, pcm_bytes, rel_words = item[0], item[1], item[2]
        else:
            text, pcm_bytes, rel_words = item[0], item[1], None

        even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
        chunk = pcm_bytes[:even_len]
        dur = (even_len // 2) / float(sample_rate)
        start_t = round(cursor, 3)
        end_t = round(cursor + dur, 3)
        pcm_parts.append(chunk)

        ph_entry = {
            "index": idx + 1,
            "start": start_t,
            "end": end_t,
            "text": text.strip(),
        }
        if rel_words:
            mapped = _map_words_to_tokens(text.strip(), rel_words, cursor, dur)
            if mapped:
                ph_entry["words"] = mapped
        phrases_out.append(ph_entry)

        cursor += dur
        if idx < len(phrase_items) - 1:
            gap = _pause_seconds_for_phrase(text)
            pcm_parts.append(b"\x00\x00" * int(round(gap * sample_rate)))
            cursor += gap

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"".join(pcm_parts))

    return {
        "audio_path": str(out_wav),
        "sample_rate": sample_rate,
        "duration": round(cursor, 3),
        "phrase_count": len(phrases_out),
        "phrases": phrases_out,
    }


def _read_wav_pcm(raw_wav: bytes) -> tuple[int, bytes]:
    """Extract sample rate and raw mono int16 PCM payload from an in-memory WAV byte buffer."""
    if len(raw_wav) < 44 or raw_wav[:4] != b"RIFF":
        raise ValueError("Cartesia response did not return a valid RIFF/WAV stream.")
    sr = struct.unpack_from("<I", raw_wav, 24)[0]
    channels = struct.unpack_from("<H", raw_wav, 22)[0]
    pos = 12
    while pos + 8 <= len(raw_wav):
        cid = raw_wav[pos : pos + 4]
        clen = struct.unpack_from("<I", raw_wav, pos + 4)[0]
        pos += 8
        if cid == b"data":
            pcm = raw_wav[pos : pos + clen]
            if channels == 2:
                vals = struct.unpack(f"<{len(pcm) // 2}h", pcm)
                mono = [int((vals[i] + vals[i + 1]) / 2) for i in range(0, len(vals) - 1, 2)]
                pcm = struct.pack(f"<{len(mono)}h", *mono)
            return sr, pcm
        pos += clen + (clen % 2)
    raise ValueError("WAV payload missing 'data' chunk.")


def parse_cartesia_sse_events(sse_lines: list[str]) -> tuple[bytes, list[dict]]:
    """Parse Cartesia /tts/sse lines into raw PCM bytes and relative {word, start, end} timestamps."""
    pcm_chunks: list[bytes] = []
    rel_words: list[dict] = []

    for raw_ln in sse_lines:
        ln = raw_ln.strip()
        if not ln.startswith("data:"):
            continue
        body = ln[5:].strip()
        if not body or body == "[DONE]":
            continue
        try:
            ev = json.loads(body)
        except json.JSONDecodeError:
            continue

        ev_type = ev.get("type")
        if ev_type == "error":
            raise RuntimeError(f"Cartesia SSE error: {ev.get('message') or ev}")
        if ev_type == "chunk" and ev.get("data"):
            pcm_chunks.append(base64.b64decode(ev["data"]))
        elif ev_type == "timestamps":
            wt = ev.get("word_timestamps") or {}
            words = wt.get("words") or []
            starts = wt.get("start") or []
            ends = wt.get("end") or []
            for w, s, e in zip(words, starts, ends):
                w_str = str(w).strip()
                # Skip SSML tags if any model emits markup in timestamp tokens
                if not w_str or (w_str.startswith("<") and w_str.endswith(">")):
                    continue
                rel_words.append({"word": w_str, "start": float(s), "end": float(e)})
        elif ev_type == "done":
            break

    return b"".join(pcm_chunks), rel_words


def _build_cartesia_payload(
    transcript: str,
    voice_id: str,
    language: str,
    style_cfg: dict,
    model_id: str,
    sample_rate: int,
    container: str,
    add_timestamps: bool,
) -> dict:
    """Build Cartesia payload using Sonic-3 generation_config or legacy Sonic-2 experimental controls."""
    is_sonic3 = str(model_id).startswith("sonic-3")
    voice_obj: dict = {"mode": "id", "id": voice_id}
    if not is_sonic3:
        voice_obj["__experimental_controls"] = {
            "speed": style_cfg["speed"],
            "emotion": style_cfg["emotion"],
        }
    payload: dict = {
        "model_id": model_id,
        "transcript": transcript,
        "voice": voice_obj,
        "output_format": {
            "container": container,
            "encoding": "pcm_s16le",
            "sample_rate": sample_rate,
        },
        "language": language,
    }
    if is_sonic3:
        gen_cfg = {
            "speed": float(style_cfg.get("speed_ratio", 1.09)),
            "volume": 1.0,
        }
        # Emotion controls apply strictly to English transcripts; omitting on Hindi avoids voice distortion
        if str(language).strip().lower().startswith("en") and style_cfg.get("sonic3_emotion"):
            gen_cfg["emotion"] = style_cfg["sonic3_emotion"]
        payload["generation_config"] = gen_cfg
        # Keep Hindi normalization strictly 'hi-IN' since digits/currency are already expanded to Hindi words
        if str(language).strip().lower().startswith("hi"):
            payload["normalization"] = "hi-IN"
    if add_timestamps:
        payload["add_timestamps"] = True
        payload["use_normalized_timestamps"] = True
    return payload


@_tts_retry(max_retries=2, base_delay=1.2)
def _synthesize_phrase_sse(
    transcript: str,
    token: str,
    voice_id: str,
    language: str,
    style_cfg: dict,
    model_id: str,
    sample_rate: int,
) -> tuple[bytes, list[dict]]:
    """Request Cartesia /tts/sse with add_timestamps=True for sample-exact audio + word timestamps."""
    payload = _build_cartesia_payload(
        transcript, voice_id, language, style_cfg, model_id, sample_rate, container="raw", add_timestamps=True
    )
    req = urllib.request.Request(
        CARTESIA_SSE_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "X-API-Key": token,
            "Cartesia-Version": CARTESIA_VERSION,
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw_text = resp.read().decode("utf-8", "replace")
    return parse_cartesia_sse_events(raw_text.splitlines())


@_tts_retry(max_retries=2, base_delay=1.2)
def _synthesize_phrase_bytes(
    transcript: str,
    token: str,
    voice_id: str,
    language: str,
    style_cfg: dict,
    model_id: str,
    sample_rate: int,
) -> tuple[int, bytes]:
    """Fallback Cartesia /tts/bytes endpoint returning sample rate and mono PCM audio."""
    payload = _build_cartesia_payload(
        transcript, voice_id, language, style_cfg, model_id, sample_rate, container="wav", add_timestamps=False
    )
    req = urllib.request.Request(
        CARTESIA_BYTES_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "X-API-Key": token,
            "Cartesia-Version": CARTESIA_VERSION,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return _read_wav_pcm(resp.read())


def _map_continuous_stream_to_phrases(
    plain_phrases: list[str],
    stream_words: list[dict],
    total_dur: float,
) -> tuple[list[dict], bool]:
    """Align full-context Cartesia SSE word_timestamps sequentially back onto clean display phrases."""
    tokens_per_phrase = [[w for w in p.split() if w.strip()] for p in plain_phrases]
    total_display = sum(len(tp) for tp in tokens_per_phrase)
    if not stream_words:
        return [], False

    out: list[dict] = []
    if len(stream_words) == total_display:
        w_cursor = 0
        for idx, (ph_text, ph_toks) in enumerate(zip(plain_phrases, tokens_per_phrase), start=1):
            slice_w = stream_words[w_cursor : w_cursor + len(ph_toks)]
            w_cursor += len(ph_toks)
            mapped = [
                {
                    "word": tok,
                    "start": round(max(0.0, float(wo["start"])), 3),
                    "end": round(max(float(wo["start"]) + 0.03, float(wo["end"])), 3),
                }
                for tok, wo in zip(ph_toks, slice_w)
            ]
            p_start = mapped[0]["start"] if mapped else round(total_dur * ((idx - 1) / max(1, len(plain_phrases))), 3)
            p_end = mapped[-1]["end"] if mapped else round(total_dur * (idx / max(1, len(plain_phrases))), 3)
            out.append({"index": idx, "start": p_start, "end": p_end, "text": ph_text, "words": mapped})
        return out, True

    # Proportional distribution across normalized words when TTS splits/merges digits
    cursor = 0
    for idx, (ph_text, ph_toks) in enumerate(zip(plain_phrases, tokens_per_phrase), start=1):
        share = max(1, round((len(ph_toks) / max(1, total_display)) * len(stream_words)))
        if idx == len(plain_phrases):
            slice_w = stream_words[cursor:]
        else:
            slice_w = stream_words[cursor : cursor + share]
        cursor += len(slice_w)
        if slice_w:
            p_start = round(float(slice_w[0]["start"]), 3)
            p_end = round(max(p_start + 0.1, float(slice_w[-1]["end"])), 3)
            mapped = [
                {"word": str(wo["word"]), "start": round(float(wo["start"]), 3), "end": round(float(wo["end"]), 3)}
                for wo in slice_w
            ]
            out.append({"index": idx, "start": p_start, "end": p_end, "text": ph_text, "words": mapped})
        else:
            prev_end = out[-1]["end"] if out else 0.0
            out.append({"index": idx, "start": prev_end, "end": round(min(total_dur, prev_end + 0.2), 3), "text": ph_text})
    return out, False


def _extract_interaction_binary(resp_json: dict, media_type: str) -> bytes:
    """Extract base64 media bytes (audio/image) from Gemini Interactions API steps payload."""
    for step in reversed(resp_json.get("steps") or []):
        if step.get("type") != "model_output":
            continue
        for block in reversed(step.get("content") or []):
            if block.get("type") == media_type and block.get("data"):
                return base64.b64decode(block["data"])
    raise RuntimeError(f"Gemini Interactions response did not contain '{media_type}' output.")


def append_wav_tail_silence(wav_path: Path, tail_sec: float = 0.25) -> float:
    """Ensure WAV ends with a clean ~250ms silent breathing tail + 12ms micro-fade so final syllable never cuts abruptly."""
    try:
        with wave.open(str(wav_path), "rb") as wf:
            params = wf.getparams()
            if params.sampwidth != 2 or params.framerate <= 0:
                return 0.0
            raw = wf.readframes(wf.getnframes())
        sr = params.framerate
        ch = max(1, params.nchannels)
        if not raw:
            return 0.0
        samples = list(struct.unpack(f"<{len(raw) // 2}h", raw))
        tail_thresh = 260
        scan = min(len(samples), int(sr * ch * 0.50))
        trailing_sil = 0
        for val in reversed(samples[-scan:]):
            if abs(val) <= tail_thresh:
                trailing_sil += 1
            else:
                break
        trailing_sec = trailing_sil / float(sr * ch)
        if trailing_sec >= max(0.18, float(tail_sec) * 0.72):
            return round((len(samples) / ch) / float(sr), 3)
        fade_n = min(len(samples), int(sr * 0.012) * ch)
        if fade_n > 0:
            base = len(samples) - fade_n
            for k in range(fade_n):
                w = 1.0 - (k / float(fade_n))
                samples[base + k] = int(samples[base + k] * w)
        add_sec = max(0.0, float(tail_sec) - trailing_sec)
        pad_samples = int(round(add_sec * sr)) * ch
        if pad_samples > 0:
            samples.extend([0] * pad_samples)
        tmp_p = wav_path.with_name(f".{wav_path.stem}.tail.wav")
        with wave.open(str(tmp_p), "wb") as wf:
            wf.setparams(params)
            wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
        os.replace(tmp_p, wav_path)
        return round((len(samples) / ch) / float(sr), 3)
    except Exception:
        return 0.0


def _ensure_wav_headroom(wav_path: Path, target_peak_ratio: float = 0.89) -> bool:
    """Prevent near-0dB PCM clipping in raw TTS WAVs by keeping peaks at or below ~-1.0 dBFS."""
    try:
        with wave.open(str(wav_path), "rb") as wf:
            params = wf.getparams()
            if params.sampwidth != 2:
                return False
            raw = wf.readframes(wf.getnframes())
        if not raw:
            return False
        samples = struct.unpack(f"<{len(raw) // 2}h", raw)
        peak = max((abs(s) for s in samples), default=0)
        limit = int(round(32767 * target_peak_ratio))
        if peak <= limit or peak == 0:
            return False
        scale = limit / float(peak)
        scaled = [int(round(s * scale)) for s in samples]
        tmp_p = wav_path.with_name(f".{wav_path.stem}.norm.wav")
        with wave.open(str(tmp_p), "wb") as wf:
            wf.setparams(params)
            wf.writeframes(struct.pack(f"<{len(scaled)}h", *scaled))
        os.replace(tmp_p, wav_path)
        return True
    except Exception:
        return False


def _trim_dead_air_and_realign(
    out_resolved: Path,
    phrases: list[dict],
    duration: float,
    word_source: str,
    max_pause_sec: float = 0.36,
) -> tuple[list[dict], float, bool, float, str]:
    """Compress only excessive long pauses (>=0.45s) while protecting soft word endings and natural breathing."""
    try:
        min_sil = max(0.45, float(max_pause_sec))
        vad_info = detect_speech_segments(out_resolved, noise_db="-40dB", min_silence=min_sil)
        segs = vad_info.get("speech_segments") or []
        has_lead_air = bool(segs and float(segs[0]["start"]) > 0.14)
        has_long_gaps = bool(vad_info.get("silences"))
        if segs and (has_lead_air or has_long_gaps):
            tight_tmp = out_resolved.with_name(f".{out_resolved.stem}.tight.wav")
            tight_res = tighten_pauses(
                out_resolved,
                tight_tmp,
                max_pause=max_pause_sec,
                noise_db="-40dB",
                min_silence=min_sil,
            )
            os.replace(tight_tmp, out_resolved)
            new_dur = float(tight_res["new_duration"])
            orig_dur = float(tight_res["original_duration"])
            realigned = align_phrases_to_audio(out_resolved, [p["text"] for p in phrases])
            return realigned["phrases"], new_dur, True, orig_dur, f"{word_source}+tightened_vad_sync"
    except Exception:
        pass
    return phrases, duration, False, duration, word_source


def synthesize_gemini_tts_wav(
    script_text: str,
    out_wav: Path,
    gemini_api_key: str | None = None,
    voice_name: str = "Kore",
    style: str = "storyteller",
    out_phrases_json: Path | None = None,
    out_vtt_path: Path | None = None,
    tighten_dead_air: bool = True,
    max_pause_sec: float = 0.36,
    tail_pad_sec: float = 0.25,
    sync_groq_words: bool = True,
    groq_api_key: str | None = None,
) -> dict:
    """Backup TTS provider using Gemini 3.8 Interactions API + acoustic 10ms RMS phrase/word aligner."""
    g_key = resolve_env_secret("GEMINI_API_KEY", explicit=gemini_api_key) or resolve_env_secret("GOOGLE_API_KEY")
    if not g_key:
        raise ValueError("Missing GEMINI_API_KEY / GOOGLE_API_KEY for Gemini TTS fallback.")

    plain_phrases = [clean_manual_punctuation(p) for p in split_script_into_phrases(script_text)]
    plain_phrases = [p for p in plain_phrases if p]
    if not plain_phrases:
        raise ValueError("Script text produced no spoken phrases.")

    style_desc = {
        "storyteller": "Engaging warm cinematic storyteller pacing with clear pauses",
        "urgent": "Brisk energetic urgent documentary narrator",
        "mysterious": "Low suspenseful intriguing documentary voice",
        "dramatic": "Dramatic intense cliffhanger narrator",
        "documentary": "Clear authoritative documentary voice",
    }.get(style.strip().lower(), "Engaging cinematic storyteller")

    payload = {
        "model": "gemini-3.8-flash-tts",
        "input": [{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": " ".join(plain_phrases),
                "annotations": [{"type": "speech_metadata", "style": style_desc}],
            }],
        }],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice_name}]},
    }
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/interactions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "x-goog-api-key": g_key,
            "Content-Type": "application/json",
            "Api-Revision": "2026-05-20",
        },
        method="POST",
    )
    @_tts_retry(max_retries=2, base_delay=1.5)
    def _post_gemini_tts() -> dict:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))

    data = _post_gemini_tts()
    wav_bytes = _extract_interaction_binary(data, "audio")
    out_resolved = out_wav.resolve()
    out_resolved.parent.mkdir(parents=True, exist_ok=True)
    out_resolved.write_bytes(wav_bytes)

    from .audio_analysis import get_duration

    dur = get_duration(out_resolved)
    aligned_res = align_phrases_to_audio(out_resolved, plain_phrases)
    phrases = aligned_res["phrases"]
    word_source = "acoustic_rms_aligner"
    dead_air_trimmed = False
    orig_dur = dur
    if tighten_dead_air:
        phrases, dur, dead_air_trimmed, orig_dur, word_source = _trim_dead_air_and_realign(
            out_resolved, phrases, dur, word_source, max_pause_sec=max_pause_sec,
        )
    _ensure_wav_headroom(out_resolved)
    if float(tail_pad_sec or 0.0) > 0.0:
        padded_dur = append_wav_tail_silence(out_resolved, tail_sec=float(tail_pad_sec))
        if padded_dur > dur:
            dur = padded_dur

    resolved_vtt = (
        out_vtt_path.resolve()
        if out_vtt_path is not None
        else (out_phrases_json.resolve().with_name("word_timings.vtt") if out_phrases_json is not None else out_resolved.with_name("word_timings.vtt"))
    )
    extra_meta: dict = {}
    if sync_groq_words:
        sync_res = sync_phrases_with_groq(
            out_resolved,
            phrases,
            out_phrases_json=out_phrases_json,
            out_vtt_path=resolved_vtt,
            api_key=groq_api_key,
            fallback_on_error=True,
        )
        phrases = sync_res["phrases"]
        if sync_res.get("word_vtt_path"):
            extra_meta["word_vtt_path"] = sync_res["word_vtt_path"]
        extra_meta["word_count"] = sync_res.get("word_count", 0)
        extra_meta["word_timestamp_precision"] = sync_res.get("precision", "3-digit-ms")
        if sync_res.get("word_timestamp_source") != "fallback_existing":
            word_source = sync_res["word_timestamp_source"]
        if sync_res.get("phrases_path"):
            extra_meta["phrases_path"] = sync_res["phrases_path"]
    elif out_phrases_json is not None:
        pj = out_phrases_json.resolve()
        pj.parent.mkdir(parents=True, exist_ok=True)
        pj.write_text(json.dumps(phrases, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        extra_meta["phrases_path"] = str(pj)

    return {
        "audio_path": str(out_resolved),
        "duration": round(dur, 3),
        "dead_air_trimmed": dead_air_trimmed,
        "original_duration": round(orig_dur, 3),
        "phrase_count": len(phrases),
        "phrases": phrases,
        "provider": "gemini_interactions_tts",
        "model_id": "gemini-3.8-flash-tts",
        "style": style,
        "word_timestamp_source": word_source,
        "recommended_voice_fx": VOICE_STYLE_PRESETS.get(style.strip().lower(), VOICE_STYLE_PRESETS["storyteller"])["recommended_fx"],
        **extra_meta,
    }


def generate_cartesia_voiceover(
    script_text: str,
    out_wav: Path,
    api_key: str | None = None,
    voice_id: str | None = None,
    language: str = "hi",
    style: str = "storyteller",
    model_id: str = "sonic-3.6",
    out_phrases_json: Path | None = None,
    out_vtt_path: Path | None = None,
    sample_rate: int = 44100,
    continuous: bool = True,
    annotate_storytelling: bool = True,
    fallback_gemini: bool = True,
    tighten_dead_air: bool = True,
    max_pause_sec: float = 0.36,
    tail_pad_sec: float = 0.25,
    sync_groq_words: bool = True,
    groq_api_key: str | None = None,
) -> dict:
    """Synthesize continuous expressive Sonic-3.6 Hindi Rohan narration and sync 3-digit ms word timings via Groq."""
    token = resolve_env_secret("CARTESIA_API_KEY", explicit=api_key)
    if not token:
        g_key = resolve_env_secret("GEMINI_API_KEY") or resolve_env_secret("GOOGLE_API_KEY")
        if fallback_gemini and g_key:
            return synthesize_gemini_tts_wav(
                script_text, out_wav, gemini_api_key=g_key, style=style, out_phrases_json=out_phrases_json
            )
        raise ValueError(
            "Missing Cartesia API key. Pass api_key or set CARTESIA_API_KEY (or set GEMINI_API_KEY for Gemini TTS fallback)."
        )

    fmt = format_storytelling_script(script_text, style=style, model_id=model_id, language=language) if annotate_storytelling else {
        "phrases": [clean_manual_punctuation(p) for p in split_script_into_phrases(script_text)],
        "annotated_phrases": [clean_manual_punctuation(p) for p in split_script_into_phrases(script_text)],
        "continuous_transcript": " ".join(clean_manual_punctuation(p) for p in split_script_into_phrases(script_text)),
        "uses_ssml": False,
    }
    plain_phrases = fmt["phrases"]
    spoken_phrases = fmt["annotated_phrases"]
    if not plain_phrases:
        raise ValueError("Script text produced no spoken phrases.")

    style_cfg = VOICE_STYLE_PRESETS.get(style.strip().lower(), VOICE_STYLE_PRESETS["storyteller"])
    vid = (voice_id or DEFAULT_ROHAN_VOICE_ID).strip()
    out_resolved = out_wav.resolve()
    out_resolved.parent.mkdir(parents=True, exist_ok=True)

    res: dict | None = None
    word_source = "cartesia_sse_native"
    prosody_mode = "continuous_full_context"

    # Preferred path: single continuous context request so breathing, arc & emotion shifts stay natural
    if continuous and len(plain_phrases) >= 1:
        try:
            pcm, stream_words = _synthesize_phrase_sse(
                fmt["continuous_transcript"], token, vid, language, style_cfg, model_id, sample_rate
            )
            if pcm:
                even_len = len(pcm) - (len(pcm) % 2)
                pcm_clean = pcm[:even_len]
                dur = round((even_len // 2) / float(sample_rate), 3)
                with wave.open(str(out_resolved), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sample_rate)
                    wf.writeframes(pcm_clean)
                mapped_phrases, exact = _map_continuous_stream_to_phrases(plain_phrases, stream_words, dur)
                if not mapped_phrases or any("words" not in p for p in mapped_phrases):
                    mapped_phrases = align_words_in_phrases(
                        out_resolved,
                        mapped_phrases
                        or [
                            {"index": i + 1, "start": round(dur * (i / len(plain_phrases)), 3), "end": round(dur * ((i + 1) / len(plain_phrases)), 3), "text": t}
                            for i, t in enumerate(plain_phrases)
                        ],
                    )
                    word_source = "continuous_sse+acoustic_fallback" if stream_words else "continuous_acoustic_rms"
                elif not exact:
                    word_source = "cartesia_sse_normalized_continuous"
                res = {
                    "audio_path": str(out_resolved),
                    "sample_rate": sample_rate,
                    "duration": dur,
                    "phrase_count": len(mapped_phrases),
                    "phrases": mapped_phrases,
                }
        except Exception:
            res = None

    # Fallback path: phrase-by-phrase synthesis + punctuation pause stitching
    if res is None:
        prosody_mode = "phrase_stitched_fallback"
        chunks: list[tuple] = []
        detected_sr = sample_rate
        sse_words_used = 0
        for plain_ph, spoken_ph in zip(plain_phrases, spoken_phrases):
            try:
                pcm, rel_words = _synthesize_phrase_sse(spoken_ph, token, vid, language, style_cfg, model_id, detected_sr)
                if not pcm:
                    raise ValueError("Empty PCM stream from SSE")
                if rel_words:
                    sse_words_used += len(rel_words)
                chunks.append((plain_ph, pcm, rel_words))
            except Exception:
                sr, pcm = _synthesize_phrase_bytes(spoken_ph, token, vid, language, style_cfg, model_id, detected_sr)
                detected_sr = sr
                chunks.append((plain_ph, pcm, None))

        res = stitch_phrase_wavs(chunks, out_resolved, sample_rate=detected_sr)
        if any("words" not in p for p in res["phrases"]):
            res["phrases"] = align_words_in_phrases(out_resolved, res["phrases"])
            word_source = "cartesia_sse+acoustic_fallback" if sse_words_used else "acoustic_rms_aligner"

    if res is not None and tighten_dead_air:
        new_ph, new_dur, trimmed, orig_d, word_source = _trim_dead_air_and_realign(
            out_resolved, res["phrases"], float(res["duration"]), word_source, max_pause_sec=max_pause_sec,
        )
        if trimmed:
            res["phrases"] = new_ph
            res["duration"] = new_dur
            res["dead_air_trimmed"] = True
            res["original_duration"] = orig_d
    if res is not None and out_resolved.exists():
        res["peak_headroom_clamped"] = _ensure_wav_headroom(out_resolved)
        if float(tail_pad_sec or 0.0) > 0.0:
            padded_dur = append_wav_tail_silence(out_resolved, tail_sec=float(tail_pad_sec))
            if padded_dur > float(res.get("duration") or 0.0):
                res["duration"] = padded_dur
                res["tail_pad_sec"] = round(float(tail_pad_sec), 3)

    resolved_vtt = (
        out_vtt_path.resolve()
        if out_vtt_path is not None
        else (out_phrases_json.resolve().with_name("word_timings.vtt") if out_phrases_json is not None else out_resolved.with_name("word_timings.vtt"))
    )
    if res is not None and sync_groq_words:
        sync_res = sync_phrases_with_groq(
            out_resolved,
            res["phrases"],
            out_phrases_json=out_phrases_json,
            out_vtt_path=resolved_vtt,
            api_key=groq_api_key,
            fallback_on_error=True,
        )
        res["phrases"] = sync_res["phrases"]
        if sync_res.get("word_vtt_path"):
            res["word_vtt_path"] = sync_res["word_vtt_path"]
        res["word_count"] = sync_res.get("word_count", 0)
        res["word_timestamp_precision"] = sync_res.get("precision", "3-digit-ms")
        if sync_res.get("word_timestamp_source") != "fallback_existing":
            word_source = sync_res["word_timestamp_source"]
        if sync_res.get("groq_fallback_reason"):
            res["groq_fallback_reason"] = sync_res["groq_fallback_reason"]
        if sync_res.get("phrases_path"):
            res["phrases_path"] = sync_res["phrases_path"]
    elif out_phrases_json is not None:
        pj = out_phrases_json.resolve()
        pj.parent.mkdir(parents=True, exist_ok=True)
        pj.write_text(json.dumps(res["phrases"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        res["phrases_path"] = str(pj)

    res["model_id"] = model_id
    res["voice_id"] = vid
    res["style"] = style
    res["prosody_mode"] = prosody_mode
    res["uses_ssml_tags"] = fmt["uses_ssml"]
    res["annotated_transcript_preview"] = fmt["continuous_transcript"][:420]
    res["word_timestamp_source"] = word_source
    res["recommended_voice_fx"] = style_cfg["recommended_fx"]
    res["commercial_license_note"] = (
        "YouTube monetization requires a paid Cartesia plan (Pro $5/mo+ grants commercial license; Free $0 tier does not)."
    )
    return res
