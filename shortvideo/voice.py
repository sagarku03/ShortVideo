"""Expressive Cartesia AI TTS voiceover generator with native SSE word-level millisecond timestamps."""

import base64
import json
import os
import struct
import urllib.request
import wave
from pathlib import Path

from .audio import align_words_in_phrases, split_script_into_phrases

CARTESIA_BYTES_ENDPOINT = "https://api.cartesia.ai/tts/bytes"
CARTESIA_SSE_ENDPOINT = "https://api.cartesia.ai/tts/sse"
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
    """Choose natural breathing and dramatic-reveal pause length (0.25-0.32s on twists/questions)."""
    t = text.strip()
    if t.endswith("?"):
        return 0.30
    if t.endswith("!") or "!!" in t or t.endswith("...") or t.endswith("—"):
        return 0.26
    if t.endswith(","):
        return 0.15
    return 0.22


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
                rel_words.append({"word": str(w), "start": float(s), "end": float(e)})
        elif ev_type == "done":
            break

    return b"".join(pcm_chunks), rel_words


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
    voice_obj: dict = {"mode": "id", "id": voice_id}
    if not str(model_id).startswith("sonic-3"):
        voice_obj["__experimental_controls"] = {
            "speed": style_cfg["speed"],
            "emotion": style_cfg["emotion"],
        }
    payload: dict = {
        "model_id": model_id,
        "transcript": transcript,
        "voice": voice_obj,
        "output_format": {
            "container": "raw",
            "encoding": "pcm_s16le",
            "sample_rate": sample_rate,
        },
        "language": language,
        "add_timestamps": True,
        "use_normalized_timestamps": True,
    }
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
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw_text = resp.read().decode("utf-8", "replace")
    return parse_cartesia_sse_events(raw_text.splitlines())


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
    payload = {
        "model_id": model_id,
        "transcript": transcript,
        "voice": {
            "mode": "id",
            "id": voice_id,
            "__experimental_controls": {
                "speed": style_cfg["speed"],
                "emotion": style_cfg["emotion"],
            },
        },
        "output_format": {
            "container": "wav",
            "encoding": "pcm_s16le",
            "sample_rate": sample_rate,
        },
        "language": language,
    }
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
    """Synthesize expressive phrase-by-phrase Cartesia narration and write word-level millisecond timestamps."""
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

    chunks: list[tuple] = []
    detected_sr = sample_rate
    sse_words_used = 0
    for ph in phrases:
        try:
            pcm, rel_words = _synthesize_phrase_sse(ph, token, vid, language, style_cfg, model_id, detected_sr)
            if not pcm:
                raise ValueError("Empty PCM stream from SSE")
            if rel_words:
                sse_words_used += len(rel_words)
            chunks.append((ph, pcm, rel_words))
        except Exception:
            sr, pcm = _synthesize_phrase_bytes(ph, token, vid, language, style_cfg, model_id, detected_sr)
            detected_sr = sr
            chunks.append((ph, pcm, None))

    out_resolved = out_wav.resolve()
    res = stitch_phrase_wavs(chunks, out_resolved, sample_rate=detected_sr)
    # Fill any phrase missing SSE word timestamps via on-device 10ms RMS acoustic onset alignment
    if any("words" not in p for p in res["phrases"]):
        res["phrases"] = align_words_in_phrases(out_resolved, res["phrases"])
        word_source = "cartesia_sse+acoustic_fallback" if sse_words_used else "acoustic_rms_aligner"
    else:
        word_source = "cartesia_sse_native"

    if out_phrases_json is not None:
        pj = out_phrases_json.resolve()
        pj.parent.mkdir(parents=True, exist_ok=True)
        pj.write_text(json.dumps(res["phrases"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        res["phrases_path"] = str(pj)

    res["style"] = style
    res["word_timestamp_source"] = word_source
    res["recommended_voice_fx"] = style_cfg["recommended_fx"]
    res["commercial_license_note"] = (
        "YouTube monetization requires a paid Cartesia plan (Pro $5/mo+ grants commercial license; Free $0 tier does not)."
    )
    return res
