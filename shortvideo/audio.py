"""Audio analysis and pause-tightening utilities using ffprobe, ffmpeg, and Python wave."""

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
