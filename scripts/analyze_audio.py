"""Analyze voiceover audio duration and silence pauses using ffprobe and ffmpeg silencedetect."""

import argparse
import json
import re
import subprocess
import sys


def get_duration(audio_path: str) -> float:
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
            audio_path,
        ],
        text=True,
    ).strip()
    return round(float(out), 3)


def detect_speech_segments(audio_path: str, noise_db: str = "-35dB", min_silence: float = 0.15):
    """Detect non-silent speech windows from ffmpeg silencedetect output."""
    duration = get_duration(audio_path)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            audio_path,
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
    stderr = proc.stderr

    silences = []
    cur_start = None
    for line in stderr.splitlines():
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
        "audio_path": audio_path,
        "duration": duration,
        "silences": [{"start": round(a, 3), "end": round(b, 3)} for a, b in silences],
        "speech_segments": speech,
    }


def main():
    parser = argparse.ArgumentParser(description="Extract voiceover duration and speech segments.")
    parser.add_argument("--audio", required=True, help="Path to voiceover audio (.wav, .mp3, .m4a)")
    parser.add_argument("--noise-db", default="-35dB", help="Silence threshold (default: -35dB)")
    parser.add_argument("--min-silence", type=float, default=0.15, help="Minimum silence duration in seconds")
    parser.add_argument("--out", help="Optional output JSON file path")
    args = parser.parse_args()

    result = detect_speech_segments(args.audio, args.noise_db, args.min_silence)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
