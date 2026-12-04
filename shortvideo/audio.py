"""Audio analysis utilities using ffprobe and ffmpeg silencedetect."""

import re
import subprocess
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
