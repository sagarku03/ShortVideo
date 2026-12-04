"""One-step cross-platform installer for ShortVideo (Skill + Plugin + MCP + CLI + Dependencies)."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent


def check_dependencies():
    """Verify Python >= 3.9 and check ffmpeg/ffprobe availability."""
    if sys.version_info < (3, 9):
        raise SystemExit(f"Python 3.9+ required, found {sys.version}")
    missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
    if missing:
        print(f"WARNING: Missing system tools: {', '.join(missing)}")
        print("Install them with:")
        print("  Termux (Android): pkg install ffmpeg")
        print("  Ubuntu / Debian : sudo apt install -y ffmpeg")
        print("  macOS           : brew install ffmpeg")
    else:
        print("[OK] ffmpeg & ffprobe found")


def setup_python_env(use_system: bool = False) -> Path:
    """Install ShortVideo package and Pillow into .venv or current Python."""
    if use_system:
        py = Path(sys.executable)
    else:
        venv_dir = REPO_ROOT / ".venv"
        if not venv_dir.exists():
            print(f"[..] Creating virtual environment at {venv_dir}")
            subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
        py = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    print(f"[..] Installing ShortVideo + dependencies using {py}")
    subprocess.run([str(py), "-m", "pip", "install", "--upgrade", "pip"], check=False)
    subprocess.run([str(py), "-m", "pip", "install", "-e", str(REPO_ROOT)], check=True)
    print("[OK] ShortVideo CLI and MCP server installed")
    return py


def install_skills():
    """Install SKILL.md into standard cross-agent skill directories."""
    skill_src = REPO_ROOT / "SKILL.md"
    home = Path.home()
    targets = [
        home / ".agents" / "skills" / "shortvideo",
        home / ".claude" / "skills" / "shortvideo",
        home / ".codex" / "skills" / "shortvideo",
    ]
    gemini_skills = home / ".gemini" / "config" / "skills"
    if gemini_skills.exists():
        targets.append(gemini_skills / "shortvideo")

    for target_dir in targets:
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(skill_src, target_dir / "SKILL.md")
        print(f"[OK] Installed skill -> {target_dir / 'SKILL.md'}")


def register_mcp_configs(python_bin: Path):
    """Optionally register shortvideo MCP server into Claude / Gemini / project .mcp.json."""
    mcp_entry = {"command": str(python_bin), "args": ["-m", "mcp_server"]}
    home = Path.home()

    candidates = [home / ".claude.json"]
    gemini_settings = home / ".gemini" / "settings.json"
    if gemini_settings.exists():
        candidates.append(gemini_settings)

    for cfg_path in candidates:
        data = {}
        if cfg_path.exists():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
            except Exception:
                continue
        servers = data.setdefault("mcpServers", {})
        servers["shortvideo"] = mcp_entry
        cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] Registered MCP server in {cfg_path}")


def main():
    parser = argparse.ArgumentParser(description="Install ShortVideo Skill, MCP Server, Plugin, and CLI.")
    parser.add_argument("--system-python", action="store_true", help="Install into current Python instead of .venv")
    parser.add_argument("--register-mcp", action="store_true", help="Auto-register MCP server in Claude/Gemini JSON configs")
    args = parser.parse_args()

    check_dependencies()
    py = setup_python_env(use_system=args.system_python)
    install_skills()
    if args.register_mcp:
        register_mcp_configs(py)

    print("\n=== MCP Configuration (for any agent) ===")
    print(json.dumps({"mcpServers": {"shortvideo": {"command": str(py), "args": ["-m", "mcp_server"]}}}, indent=2))
    print("\n=== Codex (~/.codex/config.toml) ===")
    print(f'[mcp_servers.shortvideo]\ncommand = "{py}"\nargs = ["-m", "mcp_server"]')
    print("\nDone! Run `python3 scripts/smoke_test.py` to verify everything.")


if __name__ == "__main__":
    main()
