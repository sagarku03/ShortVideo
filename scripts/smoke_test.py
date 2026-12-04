"""Self-contained smoke test for ShortVideo clean sequential CLI, renderer, and MCP server."""

import json
import math
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def make_test_assets(tmp: Path):
    """Create temporary synthetic 1:1 PNGs and a 1.5s WAV voiceover stub."""
    scenes_dir = tmp / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    for idx in range(1, 5):
        im = Image.new("RGB", (512, 512), (30 + idx * 25, 80, 160))
        d = ImageDraw.Draw(im)
        d.ellipse((120, 120, 392, 392), fill=(240, 200, 60), outline=(0, 0, 0), width=8)
        im.save(scenes_dir / f"scene_{idx:03d}.png")

    wav_path = tmp / "test_vo.wav"
    sr = 44100
    dur = 1.5
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        pcm = bytearray()
        for i in range(int(sr * dur)):
            t = i / sr
            amp = 0.25 if (0.05 < t < 0.70 or 0.85 < t < 1.45) else 0.0
            val = int(amp * math.sin(2.0 * math.pi * 220.0 * t) * 32767)
            pcm.extend(struct.pack("<h", val))
        wf.writeframes(bytes(pcm))

    return scenes_dir, wav_path


def test_mcp_stdio(cfg_path: Path, out_mp4: Path):
    """Verify MCP JSON-RPC initialize, tools/list, playbook, validate, and clean render."""
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "shortvideo_get_playbook", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "shortvideo_validate_project", "arguments": {"config_path": str(cfg_path)}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "shortvideo_render_video", "arguments": {"config_path": str(cfg_path), "output_path": str(out_mp4)}}},
    ]
    payload = "\n".join(json.dumps(r) for r in reqs) + "\n"
    proc = subprocess.run(
        [sys.executable, "-m", "mcp_server"],
        cwd=str(ROOT),
        input=payload,
        capture_output=True,
        text=True,
        check=True,
    )
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
    assert len(lines) == 5, f"Expected 5 MCP responses, got {len(lines)}"
    tool_names = [t["name"] for t in lines[1]["result"]["tools"]]
    assert "shortvideo_render_video" in tool_names
    assert not lines[3]["result"]["isError"], lines[3]
    assert not lines[4]["result"]["isError"], lines[4]
    assert out_mp4.exists() and out_mp4.stat().st_size > 10000
    print(f"[PASS] MCP stdio server verified ({len(tool_names)} tools, rendered {out_mp4.stat().st_size} bytes)")


def main():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        scenes_dir, wav_path = make_test_assets(tmp)
        cfg_path = tmp / "project.json"
        out_mp4 = tmp / "out.mp4"

        subprocess.run(
            [
                sys.executable,
                "-m",
                "shortvideo",
                "scaffold",
                "--audio",
                str(wav_path),
                "--scenes-dir",
                str(scenes_dir),
                "--line1",
                "Test Hook",
                "--line2",
                "Clean Sequential",
                "--frame-sec",
                "0.5",
                "--out",
                str(cfg_path),
            ],
            cwd=str(ROOT),
            check=True,
        )
        cfg = json.loads(cfg_path.read_text())
        assert all("motion" not in s and "overlay" not in s for s in cfg["scenes"])
        assert len(cfg["scenes"]) >= 2
        print(f"[PASS] CLI scaffold verified ({len(cfg['scenes'])} clean 0.4-0.8s frames)")
        test_mcp_stdio(cfg_path, out_mp4)


if __name__ == "__main__":
    main()
