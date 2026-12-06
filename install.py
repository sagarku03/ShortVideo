"""One-step cross-platform installer for ShortVideo (Skill + Plugin + MCP + CLI + Dependencies)."""

import argparse
import json
import os
import shutil
import site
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


def _install_pth_and_shims(py: Path):
    """Link REPO_ROOT via site-packages .pth and create ~/.local/bin CLI wrappers (zero setuptools needed)."""
    site_dirs = site.getsitepackages() if hasattr(site, "getsitepackages") else []
    user_site = site.getusersitepackages() if hasattr(site, "getusersitepackages") else None
    target_site = next((Path(d) for d in site_dirs if os.access(d, os.W_OK)), None)
    if target_site is None and user_site:
        target_site = Path(user_site)
        target_site.mkdir(parents=True, exist_ok=True)
    if target_site is not None:
        pth = target_site / "shortvideo_editable.pth"
        pth.write_text(str(REPO_ROOT) + "\n", encoding="utf-8")
        print(f"[OK] Linked package path -> {pth}")

    if os.name != "nt":
        bin_dir = Path.home() / ".local" / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        for cmd_name, module in (("shortvideo", "shortvideo"), ("shortvideo-mcp", "mcp_server")):
            shim = bin_dir / cmd_name
            shim.write_text(
                f"#!/usr/bin/env bash\nexec \"{py}\" -m {module} \"$@\"\n",
                encoding="utf-8",
            )
            shim.chmod(0o755)
        print(f"[OK] Installed CLI shims -> {bin_dir}/shortvideo & shortvideo-mcp")


def setup_python_env(use_system: bool = False) -> Path:
    """Install ShortVideo package and Pillow into .venv or current Python."""
    if use_system:
        py = Path(sys.executable)
        has_pil = subprocess.run([str(py), "-c", "import PIL"], capture_output=True).returncode == 0
        has_setuptools = subprocess.run([str(py), "-c", "import setuptools"], capture_output=True).returncode == 0
        if has_setuptools:
            subprocess.run([str(py), "-m", "pip", "install", "--no-build-isolation", "-e", str(REPO_ROOT)], check=True)
        else:
            if not has_pil:
                subprocess.run([str(py), "-m", "pip", "install", "Pillow>=10.0.0"], check=True)
            _install_pth_and_shims(py)
    else:
        venv_dir = REPO_ROOT / ".venv"
        if not venv_dir.exists():
            print(f"[..] Creating virtual environment at {venv_dir}")
            subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
        py = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        print(f"[..] Installing ShortVideo + dependencies using {py}")
        subprocess.run([str(py), "-m", "pip", "install", "--upgrade", "pip"], check=False)
        subprocess.run([str(py), "-m", "pip", "install", "-e", str(REPO_ROOT)], check=True)

    print("[OK] ShortVideo CLI and MCP server ready")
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
    """Register shortvideo MCP server into AntiGem, Claude, and Gemini MCP configs."""
    home = Path.home()
    env_block = {
        "PYTHONPATH": str(REPO_ROOT),
        "PATH": os.environ.get("PATH", ""),
    }
    mcp_entry = {
        "command": str(python_bin),
        "args": ["-m", "mcp_server"],
        "env": env_block,
    }

    candidates = [
        home / ".gemini" / "antigravity-cli" / "mcp_config.json",
        home / ".gemini" / "antigravity" / "mcp_config.json",
        home / ".gemini" / "config" / "mcp_config.json",
        home / ".claude.json",
        home / ".gemini" / "settings.json",
    ]

    for cfg_path in candidates:
        if not cfg_path.exists() and cfg_path.name != "mcp_config.json":
            continue
        if cfg_path.name == "mcp_config.json" and not cfg_path.parent.exists():
            continue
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
    parser.add_argument("--register-mcp", action="store_true", help="Auto-register MCP server in AntiGem/Claude/Gemini configs")
    args = parser.parse_args()

    check_dependencies()
    py = setup_python_env(use_system=args.system_python)
    install_skills()
    if args.register_mcp:
        register_mcp_configs(py)

    print("\n=== MCP Configuration (for any agent) ===")
    print(
        json.dumps(
            {
                "mcpServers": {
                    "shortvideo": {
                        "command": str(py),
                        "args": ["-m", "mcp_server"],
                        "env": {"PYTHONPATH": str(REPO_ROOT)},
                    }
                }
            },
            indent=2,
        )
    )
    print("\n=== Codex (~/.codex/config.toml) ===")
    print(f'[mcp_servers.shortvideo]\ncommand = "{py}"\nargs = ["-m", "mcp_server"]\nenv = {{ PYTHONPATH = "{REPO_ROOT}" }}')
    print("\nDone! Run `python3 scripts/smoke_test.py` to verify everything.")


if __name__ == "__main__":
    main()
