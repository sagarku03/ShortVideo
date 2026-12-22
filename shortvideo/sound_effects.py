"""Procedural micro-SFX synthesizer, loudness peak aligner, Voice EQ builder, and timed SFX planner."""

import math
import random
import re
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

SFX_PRESETS = ("boom", "whoosh", "riser", "subdrop", "shutter", "click", "pop", "tick", "correct", "subtle")
_ROLLING_SFX_RE = re.compile(r"(?:^|/|_)(?:tick|counter|counting|odometer|typing|rolling)(?:_|\.|$)", re.I)

VOICE_FX_PRESETS = {
    "clarity": "Mobile speaker clarity: 85Hz HPF, -2.5dB muddy cut @350Hz, +3.2kHz presence, soft de-esser @6.5kHz & gentle headroom-preserving compression (LRA >= 2.5 LU).",
    "broadcast": "Studio 85Hz HPF, -2.5dB @350Hz, +3.1kHz presence, soft de-esser & warm broadcast compression preserving vocal dynamics.",
    "warm_story": "Adds gentle 115Hz storytelling warmth, crisp 2.8kHz articulation, soft de-esser @6.5kHz & gentle dynamic control.",
    "compress": "Evens out loud and quiet spoken syllables gently without crushing natural emotion.",
    "bass": "Adds subtle low-end vocal warmth around 110Hz.",
    "radio": "Narrow band-limited lo-fi telephone vocal filter.",
}


def build_voice_fx_filter(voice_fx) -> str:
    """Convert voice_fx preset string or {effect, strength} dict into an FFmpeg filter string."""
    if not voice_fx or voice_fx == "none":
        return ""
    if isinstance(voice_fx, str):
        effect = voice_fx.strip().lower()
        strength = 50.0
    elif isinstance(voice_fx, dict):
        effect = str(voice_fx.get("effect", "none")).strip().lower()
        strength = max(0.0, min(100.0, float(voice_fx.get("strength", 50.0))))
    else:
        return ""

    if effect == "none" or strength <= 0:
        return ""

    ratio = strength / 100.0
    if effect == "clarity":
        gain = 1.5 + ratio * 5.0
        return (
            f"equalizer=f=3200:t=q:w=1.0:g={gain:.2f},highpass=f=85,"
            f"equalizer=f=350:t=q:w=1.2:g=-2.5,equalizer=f=6500:t=q:w=1.2:g=-2.8,"
            f"acompressor=threshold=0.28:ratio=1.65:attack=18:release=200"
        )
    if effect == "broadcast":
        gain = 1.8 + ratio * 3.5
        return (
            f"highpass=f=85,equalizer=f=350:t=q:w=1.2:g=-2.5,equalizer=f=3100:t=q:w=1.0:g={gain:.2f},"
            f"equalizer=f=6500:t=q:w=1.2:g=-3.0,acompressor=threshold=0.26:ratio=1.75:attack=16:release=200"
        )
    if effect == "warm_story":
        warm = 1.5 + ratio * 3.2
        pres = 1.2 + ratio * 2.8
        return (
            f"highpass=f=80,equalizer=f=360:t=q:w=1.2:g=-2.0,bass=g={warm:.2f}:f=115,"
            f"equalizer=f=2800:t=q:w=1.1:g={pres:.2f},equalizer=f=6500:t=q:w=1.2:g=-2.5,"
            f"acompressor=threshold=0.28:ratio=1.65:attack=18:release=200"
        )
    if effect == "bass":
        gain = 1.5 + ratio * 7.5
        return f"bass=g={gain:.2f}:f=110"
    if effect == "compress":
        thresh_db = -8.0 - ratio * 8.0
        thresh_lin = 10 ** (thresh_db / 20.0)
        return f"acompressor=threshold={thresh_lin:.4f}:ratio=2.0:attack=16:release=200"
    if effect == "radio":
        return "highpass=f=320,lowpass=f=3200,acompressor=threshold=0.20:ratio=4"
    return ""


def _write_mono_wav(out_wav: Path, samples: list[float], sr: int = 44100) -> Path:
    """Write normalized float samples [-1, 1] to 16-bit mono PCM WAV."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm = struct.pack(
        f"<{len(samples)}h",
        *(int(max(-0.95, min(0.95, s)) * 32767) for s in samples),
    )
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)
    return out_wav


def synthesize_sfx_preset(preset: str, out_wav: Path, sr: int = 44100) -> Path:
    """Generate a clean copyright-free procedural micro-SFX WAV matching preset name."""
    kind = preset.strip().lower()
    if kind not in SFX_PRESETS:
        raise ValueError(f"Unknown SFX preset '{preset}'. Supported: {SFX_PRESETS}")

    rng = random.Random(42)
    tau = 2.0 * math.pi
    samples: list[float] = []

    if kind == "boom":
        dur = 0.65
        n = int(sr * dur)
        phase = 0.0
        for i in range(n):
            t = i / sr
            freq = 115.0 * math.exp(-t * 6.5) + 36.0
            phase += tau * freq / sr
            env = min(1.0, t / 0.008) * math.exp(-t * 5.2)
            thump = math.sin(phase) * 0.85 + math.sin(phase * 2.0) * 0.15
            samples.append(thump * env * 0.72)

    elif kind == "whoosh":
        dur = 0.38
        n = int(sr * dur)
        lp = 0.0
        hp_prev = 0.0
        for i in range(n):
            t = i / sr
            env = math.sin(math.pi * (t / dur)) ** 1.4
            noise = rng.uniform(-1.0, 1.0)
            cutoff = 0.06 + 0.35 * math.sin(math.pi * (t / dur))
            lp = lp + cutoff * (noise - lp)
            hp = lp - hp_prev * 0.92
            hp_prev = lp
            samples.append(hp * env * 0.55)

    elif kind == "shutter":
        dur = 0.14
        n = int(sr * dur)
        for i in range(n):
            t = i / sr
            pulse1 = math.exp(-t * 140.0) * math.sin(tau * 1650.0 * t)
            t2 = max(0.0, t - 0.042)
            pulse2 = (math.exp(-t2 * 160.0) * math.sin(tau * 2100.0 * t2)) if t >= 0.042 else 0.0
            noise = rng.uniform(-0.35, 0.35) * (math.exp(-t * 110.0) + (math.exp(-t2 * 130.0) if t >= 0.042 else 0.0))
            samples.append((0.55 * pulse1 + 0.65 * pulse2 + 0.40 * noise) * 0.7)

    elif kind == "click":
        dur = 0.075
        n = int(sr * dur)
        for i in range(n):
            t = i / sr
            freq = 1850.0 - 950.0 * min(1.0, t / 0.025)
            env = min(1.0, t / 0.002) * math.exp(-t * 75.0)
            samples.append(math.sin(tau * freq * t) * env * 0.55)

    elif kind == "pop":
        dur = 0.11
        n = int(sr * dur)
        phase = 0.0
        for i in range(n):
            t = i / sr
            freq = 240.0 + 540.0 * min(1.0, (t / 0.045) ** 0.7)
            phase += tau * freq / sr
            env = min(1.0, t / 0.003) * math.exp(-t * 36.0)
            samples.append(math.sin(phase) * env * 0.62)

    elif kind == "tick":
        dur = 0.048
        n = int(sr * dur)
        for i in range(n):
            t = i / sr
            env = min(1.0, t / 0.001) * math.exp(-t * 115.0)
            val = 0.65 * math.sin(tau * 3150.0 * t) + 0.35 * math.sin(tau * 1450.0 * t)
            samples.append(val * env * 0.52)

    elif kind == "correct":
        dur = 0.42
        n = int(sr * dur)
        for i in range(n):
            t = i / sr
            tone1 = math.sin(tau * 523.25 * t) * min(1.0, t / 0.008) * math.exp(-t * 9.0)
            t2 = max(0.0, t - 0.09)
            tone2 = (math.sin(tau * 783.99 * t2) * min(1.0, t2 / 0.008) * math.exp(-t2 * 7.5)) if t >= 0.09 else 0.0
            samples.append((tone1 * 0.5 + tone2 * 0.65) * 0.65)

    elif kind == "riser":
        dur = 1.25
        n = int(sr * dur)
        phase = 0.0
        lp = 0.0
        for i in range(n):
            t = i / sr
            prog = t / dur
            freq = 90.0 + 520.0 * (prog ** 2.2)
            phase += tau * freq / sr
            env = (prog ** 1.8) * (1.0 - max(0.0, (prog - 0.94) / 0.06))
            noise = rng.uniform(-0.35, 0.35)
            lp = lp + (0.04 + 0.38 * prog) * (noise - lp)
            tone = 0.60 * math.sin(phase) + 0.40 * lp
            samples.append(tone * env * 0.58)

    elif kind == "subdrop":
        dur = 0.85
        n = int(sr * dur)
        phase = 0.0
        for i in range(n):
            t = i / sr
            freq = 145.0 * math.exp(-t * 3.8) + 32.0
            phase += tau * freq / sr
            env = min(1.0, t / 0.006) * math.exp(-t * 3.4)
            samples.append(math.sin(phase) * env * 0.78)

    else:  # subtle
        dur = 0.28
        n = int(sr * dur)
        for i in range(n):
            t = i / sr
            env = min(1.0, t / 0.012) * math.exp(-t * 11.0)
            val = 0.72 * math.sin(tau * 587.33 * t) + 0.28 * math.sin(tau * 1174.66 * t) * math.exp(-t * 18.0)
            samples.append(val * env * 0.45)

    return _write_mono_wav(out_wav, samples, sr=sr)


def _wav_rms_peak_sec(wav_path: Path, window_ms: float = 12.0) -> float:
    """Measure the exact loudness-peak timestamp (in seconds) inside a WAV file via sliding RMS."""
    try:
        with wave.open(str(wav_path), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
    except Exception:
        return 0.0

    if not raw or sw != 2 or sr <= 0:
        return 0.0
    total_samples = len(raw) // 2
    pcm = struct.unpack(f"<{total_samples}h", raw)
    if ch > 1:
        mono = [sum(pcm[i : i + ch]) / ch for i in range(0, len(pcm) - (len(pcm) % ch), ch)]
    else:
        mono = pcm

    hop = max(1, int(sr * (window_ms / 1000.0)))
    if len(mono) <= hop:
        return 0.0

    best_rms = -1.0
    best_idx = 0
    for idx in range(0, len(mono) - hop + 1, hop):
        win = mono[idx : idx + hop]
        rms = sum(v * v for v in win) / hop
        if rms > best_rms:
            best_rms = rms
            best_idx = idx
    return round((best_idx + hop * 0.5) / sr, 3)


def find_audio_peak_sec(audio_path: Path) -> float:
    """Return loudness peak offset in seconds for WAV or compressed (.mp3/.m4a) SFX clips."""
    p = Path(audio_path)
    if not p.exists():
        return 0.0
    if p.suffix.lower() == ".wav":
        return _wav_rms_peak_sec(p)
    try:
        with tempfile.TemporaryDirectory() as td:
            tmp_wav = Path(td) / "peak_probe.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(p), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(tmp_wav)],
                capture_output=True,
                check=True,
            )
            return _wav_rms_peak_sec(tmp_wav)
    except Exception:
        return 0.0


def build_auto_sfx_events(phrases: list[dict], act_switches: list[float] | None, duration: float) -> list[dict]:
    """Place restrained micro-SFX cues (opening hook pulse, peak-synced tension risers before twists, soft pops on '?' / '!')."""
    events: list[dict] = []
    last_t = -2.0

    def _add(t: float, preset: str, volume: float, is_vacuum_target: bool = False):
        nonlocal last_t
        if 0.02 <= t <= max(0.2, duration - 0.25) and (t - last_t) >= 1.6:
            events.append({"at": round(t, 3), "preset": preset, "volume": volume, "vacuum_drop": is_vacuum_target})
            last_t = t

    if duration >= 1.2:
        _add(0.04, "whoosh", 0.28, is_vacuum_target=False)

    for idx_sw, sw in enumerate(act_switches or []):
        sw_t = float(sw)
        if idx_sw == 0 and sw_t > 2.2:
            # Peak alignment will pull the 1.25s riser climax straight onto the Act transition beat
            _add(sw_t, "riser", 0.38, is_vacuum_target=True)
        else:
            _add(sw_t, "whoosh", 0.40, is_vacuum_target=False)

    for idx, ph in enumerate(phrases or []):
        txt = str(ph.get("text", "")).strip()
        ts = float(ph.get("start", 0.0))
        if idx == 0:
            continue
        if txt.endswith("?"):
            _add(ts, "pop", 0.36, is_vacuum_target=False)
        elif txt.endswith("!") or "!!" in txt:
            _add(ts, "boom", 0.44, is_vacuum_target=True)

    events.sort(key=lambda e: e["at"])
    return events


def build_bgm_silence_vacuum_filter(sfx_clips: list[dict], base_vol: float) -> str:
    """Create a 0.16s pre-climax BGM acoustic-vacuum dip before dramatic boom/riser cues so twists hit sharply."""
    windows: list[tuple[float, float]] = []
    last_end = -1.0
    for clip in sorted(sfx_clips or [], key=lambda c: float(c.get("cue_at", c.get("at", 0.0)))):
        if not clip.get("vacuum_drop"):
            continue
        cue = float(clip.get("cue_at", clip.get("at", 0.0)))
        if cue < 2.0:
            continue
        st = round(max(0.0, cue - 0.18), 3)
        en = round(max(st + 0.05, cue - 0.02), 3)
        if st - last_end >= 2.5:
            windows.append((st, en))
            last_end = en
        if len(windows) >= 4:
            break
    if not windows:
        return ""
    cond = "+".join(f"between(t,{st:.3f},{en:.3f})" for st, en in windows)
    dip_vol = max(0.03, round(float(base_vol) * 0.08, 3))
    return f"volume=volume='if({cond},{dip_vol},{float(base_vol):.3f})':eval=frame"


def resolve_sfx_clips(
    cfg: dict,
    tmp_dir: Path,
    cfg_dir: Path,
    duration: float,
) -> list[dict]:
    """Materialize explicit or auto-generated SFX clips with loudness peak-alignment ready for FFmpeg adelay mixing."""
    specs = list(cfg.get("sfx") or [])
    if not specs and cfg.get("auto_sfx"):
        specs = build_auto_sfx_events(cfg.get("phrases", []), cfg.get("act_switches"), duration)

    resolved: list[dict] = []
    preset_cache: dict[str, Path] = {}
    peak_cache: dict[str, float] = {}

    for idx, item in enumerate(specs):
        cue_at = float(item.get("at", 0.0))
        if cue_at < 0 or cue_at >= duration:
            continue
        vol = max(0.0, min(1.5, float(item.get("volume", 0.45))))
        src_path = None
        preset_name = ""
        if item.get("path"):
            p = Path(str(item["path"]))
            if not p.is_absolute():
                p = (cfg_dir / p).resolve()
            if p.exists():
                src_path = p
        elif item.get("preset"):
            preset_name = str(item["preset"]).strip().lower()
            if preset_name in SFX_PRESETS:
                if preset_name not in preset_cache:
                    preset_cache[preset_name] = synthesize_sfx_preset(preset_name, tmp_dir / f"sfx_preset_{preset_name}.wav")
                src_path = preset_cache[preset_name]

        if src_path is not None:
            is_rolling = bool(item.get("rolling", False)) or bool(
                _ROLLING_SFX_RE.search(preset_name or src_path.name)
            )
            want_peak_align = bool(item.get("peak_align", True)) and not is_rolling and item.get("offset") is None
            peak_sec = 0.0
            if want_peak_align:
                k_src = str(src_path)
                if k_src not in peak_cache:
                    peak_cache[k_src] = find_audio_peak_sec(src_path)
                peak_sec = peak_cache[k_src]

            aligned_at = round(max(0.0, cue_at - peak_sec), 3) if want_peak_align and peak_sec > 0.02 else round(cue_at, 3)
            resolved.append({
                "path": str(src_path),
                "at": aligned_at,
                "cue_at": round(cue_at, 3),
                "peak_sec": peak_sec,
                "volume": vol,
                "offset": float(item.get("offset", 0.0)),
                "duration": float(item["duration"]) if item.get("duration") is not None else None,
                "fade_in": float(item.get("fade_in", 0.0)),
                "fade_out": float(item.get("fade_out", 0.04)),
                "vacuum_drop": bool(item.get("vacuum_drop", False) or preset_name in ("boom", "riser")),
            })
    return resolved
