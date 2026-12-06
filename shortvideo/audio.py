"""Audio analysis, pause-tightening, and script-to-audio phrase alignment using ffprobe, ffmpeg, and Python wave."""

import json
import re
import struct
import subprocess
import wave
from pathlib import Path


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
    max_pause: float = 0.20,
    noise_db: str = "-35dB",
    min_silence: float = 0.22,
) -> dict:
    """Compress long pauses above max_pause down to max_pause for tight @sochozaratv pacing."""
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
    pad_samples = int(0.04 * sr)  # tiny natural breath cushion on each side of a spoken phrase
    pause_samples = int(max_pause * sr)
    fade_len = int(0.015 * sr)

    for idx, seg in enumerate(segs):
        left_pad = int(0.015 * sr) if idx == 0 else pad_samples
        right_pad = int(0.015 * sr) if idx == len(segs) - 1 else pad_samples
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
            orig_gap = float(segs[idx + 1]["start"]) - float(seg["end"])
            kept_gap = min(orig_gap, max_pause)
            gap_n = max(int(0.08 * sr), int(kept_gap * sr))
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


def _phrase_spoken_weight(text: str) -> float:
    """Estimate spoken duration weight of a phrase (counting digits and punctuation breath cues)."""
    words = text.split()
    if not words:
        return 1.0
    total = 0.0
    for w in words:
        clean = w.strip(".,?!-\"'()[]")
        if re.fullmatch(r"\d{4}", clean):
            wt = 18.0
        elif re.fullmatch(r"\d+", clean):
            wt = max(4.0, len(clean) * 3.8)
        else:
            wt = max(2.5, float(len(clean)))
        if w and w[-1] in ".?!।":
            wt += 3.0
        elif w and w[-1] in ",;:":
            wt += 1.4
        total += wt
    return max(2.5, total)


def split_script_into_phrases(script_text: str) -> list[str]:
    """Split raw narration script into ordered spoken clauses/sentences for audio alignment."""
    lines = [ln.strip() for ln in script_text.strip().splitlines() if ln.strip()]
    out = []
    for ln in lines:
        parts = re.split(r"(?<=[.?!।])\s+", ln)
        for p in parts:
            p = p.strip()
            if p:
                out.append(p)
    return out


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
        items = data.get("phrases") or data.get("segments") or (data if isinstance(data, list) else [])
        return [
            {
                "start": round(float(it["start"]), 3),
                "end": round(float(it["end"]), 3),
                "text": str(it.get("text", "")).strip(),
            }
            for it in items
            if str(it.get("text", "")).strip()
        ]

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


def align_phrases_to_audio(
    audio_path: str | Path,
    phrases: list[str],
    noise_db: str = "-28dB",
    min_silence: float = 0.06,
) -> dict:
    """Align spoken script phrases monotonically to real acoustic pauses in an audio file."""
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
    import math
    return math.log(max(1e-6, x))
