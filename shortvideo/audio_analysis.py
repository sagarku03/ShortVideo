"""Audio analysis, pause-tightening, and script-to-audio phrase alignment using ffprobe, ffmpeg, and Python wave."""

import json
import math
import os
import re
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

_HINGLISH_CLAUSE_SPLIT_RE = re.compile(
    r"\s+(?=(?:kyunki|lekin|magar|par|aur|toh|jab|tab|agar|taaki|isliye|jisse|phir|क्योंकि|लेकिन|मगर|और|तो|अगर|ताकि|इसलिए)\b)",
    re.I,
)
_DANGLING_TAIL_CONNECTORS = {
    "ka", "ki", "ke", "ko", "mein", "me", "se", "par", "aur", "ya", "ek", "woh", "ye", "yeh",
    "is", "us", "kyunki", "lekin", "magar", "toh", "agar", "jab", "the", "a", "an", "in", "of", "to",
}


def _detect_speech_onnx(audio_path: str, duration: float) -> list[dict] | None:
    """Run optional local ONNX voice-activity detector if user configured SHORTVIDEO_VAD_ONNX locally (no auto-download)."""
    env_model = os.environ.get("SHORTVIDEO_VAD_ONNX", "").strip()
    default_model = Path.home() / ".config" / "shortvideo" / "models" / "vad.onnx"
    model_path = Path(env_model).expanduser() if env_model else default_model
    if not model_path.is_file():
        return None
    try:
        import numpy as np
        import onnxruntime as ort
    except ImportError:
        return None
    tmp_pcm = Path(tempfile.gettempdir()) / f"sv_vad_{os.getpid()}.wav"
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", audio_path, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(tmp_pcm)],
            capture_output=True,
            check=True,
        )
        with wave.open(str(tmp_pcm), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if samples.size < 512:
            return None
        sess = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        in_names = {inp.name for inp in sess.get_inputs()}
        if not {"input", "sr"}.issubset(in_names):
            return None
        win = 512
        state = np.zeros((2, 1, 128), dtype=np.float32)
        sr_arr = np.array([16000], dtype=np.int64)
        context = np.zeros((1, 64), dtype=np.float32)
        probs: list[float] = []
        for start in range(0, len(samples) - win + 1, win):
            chunk = samples[start : start + win].reshape(1, win)
            inp = np.concatenate([context, chunk], axis=1)
            feed = {"input": inp, "state": state, "sr": sr_arr}
            out, state = sess.run(None, feed)
            probs.append(float(out[0][0]))
            context = chunk[:, -64:]
        if not probs:
            return None
        step_sec = win / 16000.0
        segs: list[dict] = []
        in_speech = False
        seg_start = 0.0
        for i, p in enumerate(probs):
            t = i * step_sec
            if not in_speech and p >= 0.48:
                in_speech = True
                seg_start = t
            elif in_speech and p < 0.30:
                if t - seg_start >= 0.10:
                    segs.append({"start": round(seg_start, 3), "end": round(min(duration, t), 3)})
                in_speech = False
        if in_speech and duration - seg_start >= 0.10:
            segs.append({"start": round(seg_start, 3), "end": round(duration, 3)})
        return segs or None
    except Exception:
        return None
    finally:
        tmp_pcm.unlink(missing_ok=True)


def build_speech_gap_duck_filter(
    speech_segments: list[dict],
    buffer_sec: float = 0.25,
    vol_speech: float = 0.14,
    vol_gap: float = 0.28,
) -> str:
    """Build an FFmpeg volume filter expression ducking BGM under speech and lifting slightly in narration pauses."""
    if not speech_segments:
        return f"volume={vol_gap:.3f}"
    conditions = []
    for seg in speech_segments:
        s = max(0.0, float(seg["start"]) - buffer_sec)
        e = float(seg["end"]) + buffer_sec
        conditions.append(f"between(t,{s:.2f},{e:.2f})")
    if len(conditions) > 48:
        # Compact long expression chains so FFmpeg filter parser stays fast
        return f"volume={vol_speech:.3f}"
    expr = "+".join(conditions)
    return f"volume='if({expr},{vol_speech:.3f},{vol_gap:.3f})':eval=frame"


def get_duration(audio_path: str | Path) -> float:
    """Return total audio duration in seconds via ffprobe."""
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        text=True,
    ).strip()
    return round(float(out), 3)


def detect_speech_segments(
    audio_path: str | Path,
    noise_db: str = "-35dB",
    min_silence: float = 0.15,
) -> dict:
    """Extract duration, silence intervals, and spoken phrase windows from an audio file."""
    path_str = str(audio_path)
    duration = get_duration(path_str)
    onnx_speech = _detect_speech_onnx(path_str, duration)
    if onnx_speech:
        silences = []
        cursor = 0.0
        for seg in onnx_speech:
            if seg["start"] - cursor >= min_silence:
                silences.append((cursor, seg["start"]))
            cursor = max(cursor, seg["end"])
        if duration - cursor >= min_silence:
            silences.append((cursor, duration))
        return {
            "audio_path": path_str,
            "duration": duration,
            "detector": "onnx_vad",
            "silences": [{"start": round(a, 3), "end": round(b, 3)} for a, b in silences],
            "speech_segments": onnx_speech,
        }

    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            path_str,
            "-af",
            f"silencedetect=noise={noise_db}:d={min_silence}",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    silences = []
    cur_start = None
    for line in proc.stderr.splitlines():
        m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m_start:
            cur_start = float(m_start.group(1))
            continue
        m_end = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m_end and cur_start is not None:
            silences.append((cur_start, float(m_end.group(1))))
            cur_start = None
    if cur_start is not None:
        silences.append((cur_start, duration))

    speech = []
    cursor = 0.0
    for s_start, s_end in silences:
        if s_start - cursor > 0.08:
            speech.append({"start": round(cursor, 3), "end": round(s_start, 3)})
        cursor = max(cursor, s_end)
    if duration - cursor > 0.08:
        speech.append({"start": round(cursor, 3), "end": round(duration, 3)})

    return {
        "audio_path": path_str,
        "duration": duration,
        "silences": [{"start": round(a, 3), "end": round(b, 3)} for a, b in silences],
        "speech_segments": speech,
    }


def tighten_pauses(
    audio_path: str | Path,
    output_wav: str | Path,
    max_pause: float = 0.16,
    noise_db: str = "-35dB",
    min_silence: float = 0.18,
) -> dict:
    """Compress excessive pauses so total inter-phrase silence never exceeds max_pause (0.16s Shorts default)."""
    src = Path(audio_path)
    dst = Path(output_wav)
    dst.parent.mkdir(parents=True, exist_ok=True)

    # Normalize input into 44.1kHz mono 16-bit PCM in memory/temp via ffmpeg if not already standard WAV
    tmp_pcm = dst.with_suffix(".src_tmp.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(tmp_pcm)],
        capture_output=True,
        check=True,
    )

    info = detect_speech_segments(tmp_pcm, noise_db=noise_db, min_silence=min_silence)
    segs = info["speech_segments"]

    with wave.open(str(tmp_pcm), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    samples = struct.unpack(f"<{len(raw) // 2}h", raw)

    if tmp_pcm.exists():
        tmp_pcm.unlink()

    out_samples = []
    new_segments = []
    pad_sec = 0.025  # tiny interior breath cushion per side (0.05s combined inside max_pause budget)
    pad_samples = int(pad_sec * sr)
    fade_len = int(0.015 * sr)

    for idx, seg in enumerate(segs):
        left_pad = int(0.012 * sr) if idx == 0 else pad_samples
        right_pad = int(0.012 * sr) if idx == len(segs) - 1 else pad_samples
        s_idx = max(0, int(seg["start"] * sr) - left_pad)
        e_idx = min(len(samples), int(seg["end"] * sr) + right_pad)
        chunk = list(samples[s_idx:e_idx])

        # Gentle micro-fade at edges to prevent clicks
        for k in range(min(fade_len, len(chunk) // 4)):
            w = k / max(1, fade_len)
            chunk[k] = int(chunk[k] * w)
            chunk[-(k + 1)] = int(chunk[-(k + 1)] * w)

        t0 = len(out_samples) / sr
        out_samples.extend(chunk)
        t1 = len(out_samples) / sr
        new_segments.append({"start": round(t0, 3), "end": round(t1, 3)})

        if idx < len(segs) - 1:
            orig_gap = max(0.0, float(segs[idx + 1]["start"]) - float(seg["end"]))
            target_total_gap = min(orig_gap, max_pause)
            # Subtract interior breath cushions already attached to seg[idx] right & seg[idx+1] left
            net_zero_gap = max(0.04, target_total_gap - (2.0 * pad_sec))
            gap_n = int(round(net_zero_gap * sr))
            out_samples.extend([0] * gap_n)

    with wave.open(str(dst), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(out_samples)}h", *out_samples))

    new_dur = round(len(out_samples) / sr, 3)
    return {
        "output_wav": str(dst),
        "original_duration": info["duration"],
        "new_duration": new_dur,
        "speech_segments": new_segments,
    }


_DEV_VOWELS_RE = re.compile(r"[\u0904-\u0914\u0960-\u0961]")
_DEV_CONSONANTS_RE = re.compile(r"[\u0915-\u0939\u0958-\u095f]")
_DEV_CONJUNCT_KILL_RE = re.compile(r"[\u0915-\u0939\u0958-\u095f]\u094d")


def count_word_syllables(word: str) -> int:
    """Count phonetic syllables (Devanagari aksharas or Latin vowel nuclei) accurately."""
    has_dev = bool(re.search(r"[\u0900-\u097f]", word))
    if has_dev:
        dev_only = re.sub(r"[^\u0900-\u097f]", "", word)
        reduced = _DEV_CONJUNCT_KILL_RE.sub("", dev_only)
        aksharas = len(_DEV_VOWELS_RE.findall(reduced)) + len(_DEV_CONSONANTS_RE.findall(reduced))
        return max(1, aksharas)

    clean = word.lower().strip(".,?!-\"'()[]।:;")
    if not clean:
        return 1
    if len(clean) <= 3:
        return 1
    if clean.endswith("e") and not clean.endswith("le") and len(clean) > 3:
        clean = clean[:-1]
    return max(1, len(re.findall(r"[aeiouy]+", clean)))


def _word_spoken_weight(word: str) -> float:
    """Estimate acoustic spoken duration weight (Devanagari aksharas, Latin syllables, digits & punctuation)."""
    w_raw = str(word or "").strip()
    clean = w_raw.strip(".,?!-\"'()[]।:;")
    if re.fullmatch(r"\d{4}", clean):
        wt = 18.0
    elif re.fullmatch(r"\d+", clean):
        wt = max(4.0, len(clean) * 3.8)
    elif re.search(r"[\u0900-\u097f]", clean):
        sylls = count_word_syllables(clean)
        wt = max(2.6, sylls * 2.35 + (0.6 if len(clean) > 4 else 0.0))
    else:
        sylls = count_word_syllables(clean)
        wt = max(2.2, len(clean) * 0.55 + sylls * 1.65)

    if "..." in w_raw or "…" in w_raw:
        wt += 3.6
    elif w_raw and w_raw[-1] in ".।":
        wt += 2.8
    elif w_raw and w_raw[-1] in "?!":
        wt += 2.2
    elif w_raw and w_raw[-1] in ",;:":
        wt += 1.4
    elif w_raw.endswith(("—", "–")):
        wt += 2.0
    return wt


def _phrase_spoken_weight(text: str) -> float:
    """Estimate spoken duration weight of a phrase (counting digits and punctuation breath cues)."""
    words = text.split()
    if not words:
        return 1.0
    return max(2.5, sum(_word_spoken_weight(w) for w in words))


def split_script_into_phrases(script_text: str, max_clause_words: int = 12) -> list[str]:
    """Split narration script into meaning-aware spoken Hinglish/Hindi clauses without dangling connectors."""
    lines = [ln.strip() for ln in script_text.strip().splitlines() if ln.strip()]
    out: list[str] = []
    for ln in lines:
        parts = re.split(r"(?<=[.?!।])\s+", ln)
        for p in parts:
            p = p.strip()
            if not p:
                continue
            words = p.split()
            if len(words) <= max_clause_words:
                out.append(p)
                continue
            # Prefer natural punctuation pauses (, ; —) or Hinglish conjunction boundaries
            comma_chunks = [c.strip() for c in re.split(r"(?<=[,;—–])\s+", p) if c.strip()]
            for chunk in comma_chunks:
                if len(chunk.split()) <= max_clause_words:
                    out.append(chunk)
                    continue
                sub_chunks = [s.strip() for s in _HINGLISH_CLAUSE_SPLIT_RE.split(chunk) if s.strip()]
                for sub in sub_chunks:
                    sub_words = sub.split()
                    if len(sub_words) <= max_clause_words:
                        out.append(sub)
                    else:
                        # If still long, split gently near middle avoiding dangling trailing prepositions
                        mid = len(sub_words) // 2
                        if sub_words[mid - 1].lower().strip(",.?!") in _DANGLING_TAIL_CONNECTORS and mid > 3:
                            mid -= 1
                        out.append(" ".join(sub_words[:mid]))
                        out.append(" ".join(sub_words[mid:]))
    return [item for item in out if item]


def _parse_srt_ts(ts_str: str) -> float:
    clean = ts_str.strip().replace(",", ".")
    parts = clean.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(clean)


def load_caption_phrases(captions_path: str | Path) -> list[dict]:
    """Load pre-timed phrases from .srt, .vtt, or Whisper/JSON transcript."""
    p = Path(captions_path)
    raw = p.read_text(encoding="utf-8")
    suf = p.suffix.lower()
    if suf == ".json":
        data = json.loads(raw)
        items = data if isinstance(data, list) else (data.get("phrases") or data.get("segments") or [])
        out = []
        for it in items:
            txt = str(it.get("text", "")).strip()
            if not txt:
                continue
            entry = {
                "start": round(float(it["start"]), 3),
                "end": round(float(it["end"]), 3),
                "text": txt,
            }
            if isinstance(it.get("words"), list) and it["words"]:
                entry["words"] = [
                    {
                        "word": str(w.get("word", w.get("text", ""))).strip(),
                        "start": round(float(w["start"]), 3),
                        "end": round(float(w["end"]), 3),
                    }
                    for w in it["words"]
                    if w.get("start") is not None and w.get("end") is not None
                ]
            out.append(entry)
        return out

    # SRT / VTT block parsing
    phrases = []
    blocks = re.split(r"\r?\n\r?\n+", raw.replace("\ufeff", "").strip())
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines or lines[0].upper().startswith("WEBVTT"):
            continue
        ts_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if ts_idx is None:
            continue
        left, right = [s.strip().split()[0] for s in lines[ts_idx].split("-->", 1)]
        text = " ".join(lines[ts_idx + 1 :]).strip()
        if text:
            phrases.append({"start": round(_parse_srt_ts(left), 3), "end": round(_parse_srt_ts(right), 3), "text": text})
    return phrases


def align_words_in_phrases(
    audio_path: str | Path,
    phrases: list[dict],
) -> list[dict]:
    """Attach word-level {word, start, end} timestamps inside each phrase via 10ms RMS onset/valley forced alignment."""
    if not phrases:
        return []

    src = Path(audio_path)
    need_align = [
        p for p in phrases
        if not (isinstance(p.get("words"), list) and len(p["words"]) == len(str(p.get("text", "")).split()))
    ]
    if not need_align or not src.exists():
        return [dict(p) for p in phrases]

    # Convert audio once to lightweight 16 kHz mono PCM WAV for exact fast energy envelope extraction
    samples: list[int] = []
    sr = 16000
    with tempfile.TemporaryDirectory() as td:
        tmp_wav = Path(td) / "align_16k.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(tmp_wav)],
            capture_output=True,
            check=True,
        )
        with wave.open(str(tmp_wav), "rb") as wf:
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        samples = list(struct.unpack(f"<{len(raw) // 2}h", raw))

    hop = max(1, int(0.010 * sr))  # 10ms RMS frame step
    n_frames = len(samples) // hop
    rms = []
    for fi in range(n_frames):
        off = fi * hop
        frame = samples[off : off + hop]
        rms.append(math.sqrt(sum(s * s for s in frame) / hop))

    out_phrases: list[dict] = []
    for ph in phrases:
        copied = dict(ph)
        tokens = [w for w in str(ph.get("text", "")).split() if w.strip()]
        if not tokens:
            out_phrases.append(copied)
            continue
        if isinstance(ph.get("words"), list) and len(ph["words"]) == len(tokens):
            out_phrases.append(copied)
            continue

        p_start = float(ph["start"])
        p_end = max(p_start + 0.05, float(ph["end"]))
        f0 = max(0, int(p_start * 100))
        f1 = min(n_frames, max(f0 + 2, int(p_end * 100)))
        win_rms = rms[f0:f1]

        # Trim edge silence so words start strictly when speech onset begins
        nonzero = sorted(v for v in win_rms if v > 80.0)
        med = nonzero[len(nonzero) // 2] if nonzero else 120.0
        onset_thresh = max(65.0, med * 0.16)
        speech_idxs = [i for i, v in enumerate(win_rms) if v >= onset_thresh]
        s0 = (f0 + speech_idxs[0]) * 0.010 if speech_idxs else p_start
        s1 = (f0 + speech_idxs[-1] + 1) * 0.010 if speech_idxs else p_end
        s0 = max(p_start, min(p_end - 0.05, s0))
        s1 = min(p_end, max(s0 + 0.05, s1))

        weights = [_word_spoken_weight(w) for w in tokens]
        total_w = max(0.001, sum(weights))
        if len(tokens) == 1:
            copied["words"] = [{"word": tokens[0], "start": round(s0, 3), "end": round(s1, 3)}]
            out_phrases.append(copied)
            continue

        # Detect local low-energy word-boundary valleys (>= 20ms below 30% median energy inside [s0, s1])
        dip_thresh = max(60.0, med * 0.30)
        valleys: list[float] = []
        i_s = max(f0 + 2, int(s0 * 100) + 2)
        i_e = min(f1 - 2, int(s1 * 100) - 2)
        k = i_s
        while k < i_e:
            if rms[k] < dip_thresh:
                run_start = k
                while k < i_e and rms[k] < dip_thresh:
                    k += 1
                run_end = k
                if (run_end - run_start) >= 2:
                    # Speech for the NEXT word starts as energy exits the dip!
                    onset_t = min(s1 - 0.03, run_end * 0.010)
                    if not valleys or (onset_t - valleys[-1]) >= 0.08:
                        valleys.append(onset_t)
            else:
                k += 1

        span_dur = max(0.08, s1 - s0)
        cum_w = [0.0]
        for w in weights:
            cum_w.append(cum_w[-1] + w)
        exp_t = [s0 + span_dur * (cw / total_w) for cw in cum_w]

        # Snap intermediate word boundaries onto nearby acoustic valleys monotonically
        bound_times = list(exp_t)
        bound_times[0] = s0
        bound_times[-1] = s1
        last_t = s0
        used_v = -1
        for b in range(1, len(tokens)):
            target_t = exp_t[b]
            best_v = None
            best_dist = 0.24  # Snap only within +-240ms of acoustic expectation
            for vi, vt in enumerate(valleys):
                if vi <= used_v or vt <= last_t + 0.06:
                    continue
                dist = abs(vt - target_t)
                if dist < best_dist:
                    best_dist = dist
                    best_v = vi
            if best_v is not None and valleys[best_v] < s1 - 0.04:
                bound_times[b] = valleys[best_v]
                used_v = best_v
            else:
                bound_times[b] = max(last_t + 0.05, min(s1 - 0.03 * (len(tokens) - b), target_t))
            last_t = bound_times[b]

        word_list = []
        for idx_w, tok in enumerate(tokens):
            ws = round(bound_times[idx_w], 3)
            we = round(max(ws + 0.04, bound_times[idx_w + 1]), 3)
            word_list.append({"word": tok, "start": ws, "end": we})
        copied["words"] = word_list
        out_phrases.append(copied)

    return out_phrases


def align_phrases_to_audio(
    audio_path: str | Path,
    phrases: list[str],
    noise_db: str = "-28dB",
    min_silence: float = 0.06,
    include_words: bool = True,
) -> dict:
    """Align spoken script phrases and word onsets monotonically to real acoustic pauses/valleys in audio."""
    clean_phrases = [str(p).strip() for p in phrases if str(p).strip()]
    duration = get_duration(audio_path)
    if not clean_phrases:
        return {"audio_path": str(audio_path), "duration": duration, "phrases": []}

    coarse = detect_speech_segments(audio_path, noise_db="-35dB", min_silence=0.14)
    fine = detect_speech_segments(audio_path, noise_db=noise_db, min_silence=min_silence)

    coarse_segs = coarse["speech_segments"] or [{"start": 0.0, "end": duration}]
    fine_segs = fine["speech_segments"] or coarse_segs
    first_start = float(fine_segs[0]["start"])
    last_end = float(fine_segs[-1]["end"])

    n = len(clean_phrases)
    if n == 1:
        aligned = [{"start": round(first_start, 3), "end": round(last_end, 3), "text": clean_phrases[0]}]
        if include_words:
            aligned = align_words_in_phrases(audio_path, aligned)
        return {"audio_path": str(audio_path), "duration": duration, "phrases": aligned}

    # Compute cumulative active-speech clock (excludes silences so pauses don't skew word timings)
    seg_active_cum = [0.0]
    for s in fine_segs:
        seg_active_cum.append(seg_active_cum[-1] + max(0.0, float(s["end"]) - float(s["start"])))
    total_active = max(0.25, seg_active_cum[-1])

    def _active_time_at(t: float) -> float:
        for i, s in enumerate(fine_segs):
            s0, s1 = float(s["start"]), float(s["end"])
            if t <= s0:
                return seg_active_cum[i]
            if t <= s1:
                return seg_active_cum[i] + (t - s0)
        return total_active

    def _wall_time_at_active(a: float) -> float:
        a = max(0.0, min(total_active, a))
        for i, s in enumerate(fine_segs):
            a0, a1 = seg_active_cum[i], seg_active_cum[i + 1]
            if a <= a1 or i == len(fine_segs) - 1:
                return float(s["start"]) + (a - a0)
        return last_end

    # Build candidate acoustic pause gaps (pause_start, pause_end, gap_dur, active_pos)
    gaps = []
    for idx in range(len(fine_segs) - 1):
        g0 = float(fine_segs[idx]["end"])
        g1 = float(fine_segs[idx + 1]["start"])
        if g1 > g0:
            gaps.append((g0, g1, g1 - g0, seg_active_cum[idx + 1]))

    weights = [_phrase_spoken_weight(p) for p in clean_phrases]
    total_w = sum(weights)
    avg_active_rate = total_w / total_active

    cum_w = [0.0]
    for w in weights:
        cum_w.append(cum_w[-1] + w)
    expected_a = [total_active * (cw / total_w) for cw in cum_w]

    punct_scale = [
        1.5 if clean_phrases[b - 1][-1] in ".?!।" else (1.15 if clean_phrases[b - 1][-1] in ",;:" else 0.70)
        for b in range(1, n)
    ]

    max_active_drift = max(2.2, min(5.5, total_active * 0.12))
    m = len(gaps)

    # dp[b][g_slot] = (score, prev_slot, last_snapped_gap_idx, last_snapped_b)
    dp: list[dict[int, tuple[float, int | None, int | None, int]]] = [{} for _ in range(n)]
    dp[0][-1] = (0.0, None, None, 0)

    for b in range(1, n):
        a_exp = expected_a[b]
        p_scale = punct_scale[b - 1]
        cand_slots = [-1] + [
            gi for gi, (_, _, _, a_pos) in enumerate(gaps)
            if abs(a_pos - a_exp) <= max_active_drift
        ]
        for g_cur in cand_slots:
            if g_cur == -1:
                best_val = -1e18
                best_prev = None
                best_meta = (None, 0)
                for g_prev, (prev_score, _, last_snapped_g, last_snapped_b) in dp[b - 1].items():
                    score = prev_score + 0.5
                    if score > best_val:
                        best_val = score
                        best_prev = g_prev
                        best_meta = (last_snapped_g, last_snapped_b)
                if best_prev is not None:
                    dp[b][-1] = (best_val, best_prev, best_meta[0], best_meta[1])
                continue

            a_cur = gaps[g_cur][3]
            g_dur = gaps[g_cur][2]
            if g_dur >= 0.18:
                gap_bonus = min(0.45, g_dur) * 24.0 * p_scale
            else:
                gap_bonus = g_dur * 2.0 * p_scale
            da = abs(a_cur - a_exp)
            drift_pen = da * 0.65 + (da * 0.30) ** 2

            best_val = -1e18
            best_prev = None
            for g_prev, (prev_score, _, last_snapped_g, last_snapped_b) in dp[b - 1].items():
                if last_snapped_g is not None and g_cur <= last_snapped_g:
                    continue
                a_anchor = 0.0 if last_snapped_g is None else gaps[last_snapped_g][3]
                active_dt = a_cur - a_anchor
                block_w = cum_w[b] - cum_w[last_snapped_b]
                exp_block_active = block_w / avg_active_rate
                if active_dt < max(0.20, exp_block_active * 0.62):
                    continue
                if active_dt > max(1.6, exp_block_active * 1.90):
                    continue

                rate_ratio = (block_w / active_dt) / avg_active_rate
                rate_pen = abs(math_log_ratio(rate_ratio)) * 6.5

                score = prev_score + gap_bonus - drift_pen - rate_pen
                if score > best_val:
                    best_val = score
                    best_prev = g_prev
            if best_prev is not None:
                dp[b][g_cur] = (best_val, best_prev, g_cur, b)

    chosen_slots: list[int] = [-1] * (n + 1)
    if dp[n - 1]:
        # Validate final trailing block active speaking rate before picking terminal slot
        valid_ends = []
        for k, (_, _, lsg, lsb) in dp[n - 1].items():
            g_end = k if k != -1 else lsg
            b_end = (n - 1) if k != -1 else lsb
            a_end = 0.0 if g_end is None else gaps[g_end][3]
            tail_dt = total_active - a_end
            tail_w = cum_w[n] - cum_w[b_end]
            exp_tail = tail_w / avg_active_rate
            if tail_dt >= max(0.14, exp_tail * 0.45):
                valid_ends.append(k)
        pool = valid_ends or list(dp[n - 1].keys())
        cur_slot = max(pool, key=lambda k: dp[n - 1][k][0])
        for b in range(n - 1, 0, -1):
            chosen_slots[b] = cur_slot
            cur_slot = dp[b][cur_slot][1] if dp[b][cur_slot][1] is not None else -1

    # Convert chosen gaps into tight phrase [start, end] spans, subdividing active speech across unsnapped boundaries
    phrase_bounds = [[first_start, last_end] for _ in range(n)]
    anchored = [(0, first_start, first_start, 0.0)]
    for b in range(1, n):
        gi = chosen_slots[b]
        if gi != -1:
            g0, g1, _, a_pos = gaps[gi]
            anchored.append((b, g0, g1, a_pos))
    anchored.append((n, last_end, last_end, total_active))

    for idx_a in range(len(anchored) - 1):
        b_left, _, t_left_start, a_left = anchored[idx_a]
        b_right, t_right_end, _, a_right = anchored[idx_a + 1]
        a_span = max(0.10, a_right - a_left)
        sub_w = sum(weights[b_left:b_right])
        a_cursor = a_left
        for k in range(b_left, b_right):
            da_k = a_span * (weights[k] / max(0.001, sub_w))
            s_t = t_left_start if k == b_left else _wall_time_at_active(a_cursor)
            a_cursor += da_k
            e_t = t_right_end if k == b_right - 1 else _wall_time_at_active(a_cursor)
            phrase_bounds[k][0] = s_t
            phrase_bounds[k][1] = max(s_t + 0.12, e_t)

    aligned = [
        {
            "start": round(max(0.0, s), 3),
            "end": round(min(duration, e), 3),
            "text": clean_phrases[idx],
        }
        for idx, (s, e) in enumerate(phrase_bounds)
    ]
    if include_words:
        aligned = align_words_in_phrases(audio_path, aligned)
    return {
        "audio_path": str(audio_path),
        "duration": duration,
        "speech_bounds": {"start": round(first_start, 3), "end": round(last_end, 3)},
        "candidate_pauses": m,
        "snapped_boundaries": len(anchored) - 2,
        "phrases": aligned,
    }


def math_log_ratio(x: float) -> float:
    """Safe natural log helper for speaking-rate ratios."""
    return math.log(max(1e-6, x))
