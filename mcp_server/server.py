"""Spec-compliant MCP stdio JSON-RPC 2.0 server for ShortVideo (zero external MCP SDK required)."""

import json
import sys
from pathlib import Path

from shortvideo.audio import detect_speech_segments, tighten_pauses
from shortvideo.renderer import build_video, validate_project
from shortvideo.templates import PLAYBOOK, build_project_scaffold
from . import __version__

PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "shortvideo_get_playbook",
        "description": (
            "Return the complete ShortVideo 2D comic production playbook: 1080x1920 3-zone black letterbox "
            "layout specs, 4-act viral script formula, 2025-2026 monetization safety rules, and master style_lock prompt."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "shortvideo_analyze_audio",
        "description": (
            "Analyze a voiceover audio file (.wav, .mp3, .m4a) using ffprobe and ffmpeg silencedetect "
            "to return exact duration and non-silent speech segments for scene/caption alignment."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_path": {"type": "string", "description": "Absolute path to voiceover audio file."},
                "noise_db": {"type": "string", "description": "Silence threshold (default -35dB)."},
                "min_silence": {"type": "number", "description": "Minimum pause length in seconds (default 0.15)."},
            },
            "required": ["audio_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_tighten_audio",
        "description": (
            "Compress dead silence pauses above max_pause (default 0.20s) in a voiceover file to create "
            "tight @sochozaratv-style pacing and return the new exact duration and speech_segments."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_path": {"type": "string", "description": "Input voiceover file."},
                "output_wav": {"type": "string", "description": "Output tightened .wav file path."},
                "max_pause": {"type": "number", "description": "Max silence pause in seconds (default 0.20)."},
            },
            "required": ["audio_path", "output_wav"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_scaffold_project",
        "description": (
            "Generate a generic project.json template aligned to voiceover speech segments and optionally write it to disk."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_path": {"type": "string", "description": "Path to voiceover audio file."},
                "scenes_dir": {"type": "string", "description": "Directory containing 1:1 comic scene images."},
                "line1_text": {"type": "string", "description": "Header line 1 text."},
                "line2_text": {"type": "string", "description": "Header line 2 text."},
                "watermark": {"type": "string", "description": "Optional @handle watermark inside bottom artwork edge."},
                "output_config_path": {"type": "string", "description": "Optional path to save project.json."},
            },
            "required": ["audio_path", "scenes_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_validate_project",
        "description": "Validate a project.json file (schema, audio path, and every scene image file) before rendering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "Path to project.json."},
            },
            "required": ["config_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "shortvideo_render_video",
        "description": (
            "Render a 1080x1920 30fps MP4 Short/Reel from project.json with tight White/Yellow hook, "
            "focal multi-angle cuts, Ken Burns/shake/flash motion, comic overlays, word-by-word Yellow pop captions, "
            "and -16 LUFS normalized 3-act musical BGM/SFX."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "Path to project.json."},
                "output_path": {"type": "string", "description": "Output MP4 file path."},
                "max_duration": {"type": "number", "description": "Optional max seconds cap for preview renders."},
            },
            "required": ["config_path", "output_path"],
            "additionalProperties": False,
        },
    },
]


def handle_tool_call(name: str, args: dict) -> dict:
    """Dispatch MCP tool invocation to shared shortvideo modules."""
    if name == "shortvideo_get_playbook":
        return {"version": __version__, **PLAYBOOK}

    if name == "shortvideo_analyze_audio":
        return detect_speech_segments(
            args["audio_path"],
            args.get("noise_db", "-35dB"),
            float(args.get("min_silence", 0.15)),
        )

    if name == "shortvideo_tighten_audio":
        return tighten_pauses(
            args["audio_path"],
            args["output_wav"],
            float(args.get("max_pause", 0.20)),
        )

    if name == "shortvideo_scaffold_project":
        ana = detect_speech_segments(args["audio_path"])
        cfg = build_project_scaffold(
            args.get("line1_text", "Hook Line One"),
            args.get("line2_text", "Hook Line Two"),
            args["audio_path"],
            args["scenes_dir"],
            ana["speech_segments"],
            watermark=args.get("watermark", ""),
        )
        out_cfg = args.get("output_config_path")
        if out_cfg:
            p = Path(out_cfg).resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return cfg

    if name == "shortvideo_validate_project":
        return validate_project(Path(args["config_path"]).resolve())

    if name == "shortvideo_render_video":
        return build_video(
            Path(args["config_path"]).resolve(),
            Path(args["output_path"]).resolve(),
            args.get("max_duration"),
        )

    raise ValueError(f"Unknown tool: {name}")


def _read_message():
    """Read either newline-delimited JSON-RPC or Content-Length framed JSON-RPC."""
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None, False
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = sys.stdin.buffer.readline()
                if not hdr or hdr.strip() == b"":
                    break
            body = sys.stdin.buffer.read(length)
            return json.loads(body.decode("utf-8")), True
        return json.loads(stripped.decode("utf-8")), False


def _write_message(payload: dict, framed: bool):
    """Write JSON-RPC response in matching framing mode."""
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if framed:
        sys.stdout.buffer.write(f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)
    else:
        sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


def serve():
    """Run the MCP stdio loop."""
    while True:
        msg, framed = _read_message()
        if msg is None:
            break

        msg_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}

        if msg_id is None:
            continue

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "shortvideo-mcp", "version": __version__},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                t_name = params.get("name", "")
                t_args = params.get("arguments") or {}
                out = handle_tool_call(t_name, t_args)
                result = {
                    "content": [{"type": "text", "text": json.dumps(out, indent=2, ensure_ascii=False)}],
                    "isError": False,
                }
            else:
                _write_message(
                    {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}},
                    framed,
                )
                continue

            _write_message({"jsonrpc": "2.0", "id": msg_id, "result": result}, framed)
        except Exception as exc:
            if method == "tools/call":
                _write_message(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
                    },
                    framed,
                )
            else:
                _write_message(
                    {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32000, "message": str(exc)}},
                    framed,
                )


if __name__ == "__main__":
    serve()
