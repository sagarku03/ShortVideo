"""Expressive Cartesia AI TTS voiceover generator with per-phrase WAV stitching and exact caption timings."""

import json
import os
import struct
import urllib.request
import wave
from pathlib import Path

from .audio import split_script_into_phrases

CARTESIA_ENDPOINT = "https://api.cartesia.ai/tts/bytes"
CARTESIA_VERSION = "2025-04-16"
DEFAULT_ROHAN_VOICE_ID = "e07c00bc-4134-4eae-9ea4-1a55fb45746b"

VOICE_STYLE_PRESETS = {
    "storyteller": {"speed": "normal", "emotion": ["curiosity:medium"], "recommended_fx": "warm_story"},
    "urgent": {"speed": "fast", "emotion": ["surprise:high", "curiosity:high"], "recommended_fx": "clarity"},
    "mysterious": {"speed": "slow", "emotion": ["curiosity:high"], "recommended_fx": "broadcast"},
    "dramatic": {"speed": "normal", "emotion": ["anger:low", "curiosity:high"], "recommended_fx": "broadcast"},
    "documentary": {"speed": "normal", "emotion": [], "recommended_fx": "clarity"},
}


def _pause_seconds_for_phrase(text: str) -> float:
    """Choose natural breathing pause length after sentence punctuation to avoid flat robotic cadence."""
    t = text.strip()
    if t.endswith("!") or "!!" in t:
        return 0.24
    if t.endswith("?"):
        return 0.28
    if t.endswith(","):
        return 0.14
    return 0.20


def stitch_phrase_wavs(
    phrase_items: list[tuple[str, bytes]],
    out_wav: Path,
    sample_rate: int = 44100,
    lead_silence: float = 0.10,
) -> dict:
    """Concatenate mono 16-bit PCM chunks with natural micro-pauses and return exact millisecond timestamps."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm_parts: list[bytes] = []
    phrases_out: list[dict] = []

    if lead_silence > 0:
        pcm_parts.append(b"\x00\x00" * int(round(lead_silence * sample_rate)))
    cursor = lead_silence

    for idx, (text, pcm_bytes) in enumerate(phrase_items):
        # Align to 2-byte mono int16 samples
        even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
        chunk = pcm_bytes[:even_len]
        dur = (even_len // 2) / float(sample_rate)
        start_t = round(cursor, 3)
        end_t = round(cursor + dur, 3)
        pcm_parts.append(chunk)
        phrases_out.append({
            "index": idx + 1,
            "start": start_t,
            "end": end_t,
            "text": text.strip(),
        })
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
    # Fast RIFF data chunk scan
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
                # Downmix stereo interleaved int16 -> mono
                vals = struct.unpack(f"<{len(pcm) // 2}h", pcm)
                mono = [int((vals[i] + vals[i + 1]) / 2) for i in range(0, len(vals) - 1, 2)]
                pcm = struct.pack(f"<{len(mono)}h", *mono)
            return sr, pcm
        pos += clen + (clen % 2)
    raise ValueError("WAV payload missing 'data' chunk.")


def generate_cartesia_voiceover(
    script_text: str,
    out_wav: Path,
    api_key: str | None = None,
    voice_id: str | None = None,
    language: str = "hi",
    style: str = "storyteller",
    model_id: str = "sonic-2",
    out_phrases_json: Path | None = None,
    sample_rate: int = 44100,
) -> dict:
    """Synthesize expressive phrase-by-phrase Cartesia narration and write sample-accurate timestamps."""
    token = (api_key or os.environ.get("CARTESIA_API_KEY", "")).strip()
    if not token:
        raise ValueError(
            "Missing Cartesia API key. Pass api_key or set CARTESIA_API_KEY in environment (never hardcode keys in files)."
        )

    phrases = split_script_into_phrases(script_text)
    if not phrases:
        raise ValueError("Script text produced no spoken phrases.")

    style_cfg = VOICE_STYLE_PRESETS.get(style.strip().lower(), VOICE_STYLE_PRESETS["storyteller"])
    vid = (voice_id or DEFAULT_ROHAN_VOICE_ID).strip()

    chunks: list[tuple[str, bytes]] = []
    detected_sr = sample_rate
    for ph in phrases:
        payload = {
            "model_id": model_id,
            "transcript": ph,
            "voice": {
                "mode": "id",
                "id": vid,
                "__experimental_controls": {
                    "speed": style_cfg["speed"],
                    "emotion": style_cfg["emotion"],
                },
            },
            "output_format": {
                "container": "wav",
                "encoding": "pcm_s16le",
                "sample_rate": detected_sr,
            },
            "language": language,
        }
        req = urllib.request.Request(
            CARTESIA_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "X-API-Key": token,
                "Cartesia-Version": CARTESIA_VERSION,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw_wav = resp.read()
        sr, pcm = _read_wav_pcm(raw_wav)
        detected_sr = sr
        chunks.append((ph, pcm))

    res = stitch_phrase_wavs(chunks, out_wav.resolve(), sample_rate=detected_sr)
    if out_phrases_json is not None:
        pj = out_phrases_json.resolve()
        pj.parent.mkdir(parents=True, exist_ok=True)
        pj.write_text(json.dumps(res["phrases"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        res["phrases_path"] = str(pj)

    res["style"] = style
    res["recommended_voice_fx"] = style_cfg["recommended_fx"]
    res["commercial_license_note"] = (
        "YouTube monetization requires a paid Cartesia plan (Pro $5/mo+ grants commercial license; Free $0 tier does not)."
    )
    return res
