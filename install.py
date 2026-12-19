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
    """Install SKILL.md and RULES.md into standard cross-agent skill directories."""
    skill_src = REPO_ROOT / "SKILL.md"
    rules_src = REPO_ROOT / "RULES.md"
    home = Path.home()
    targets = [
        home / ".agents" / "skills" / "shortvideo",
        home / ".claude" / "skills" / "shortvideo",
        home / ".codex" / "skills" / "shortvideo",
    ]
    gemini_skills = home / ".gemini" / "config" / "skills"
    if gemini_skills.exists():
        targets.append(gemini_skills / "shortvideo")
    opencode_skills = home / ".config" / "opencode" / "skills"
    if (home / ".config" / "opencode").exists():
        targets.append(opencode_skills / "shortvideo")

    for target_dir in targets:
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(skill_src, target_dir / "SKILL.md")
        if rules_src.exists():
            shutil.copy2(rules_src, target_dir / "RULES.md")
        print(f"[OK] Installed skill -> {target_dir / 'SKILL.md'}")


def register_mcp_configs(python_bin: Path):
    """Register shortvideo MCP server across AntiGem, Gemini, Claude, Cursor, and Codex configs."""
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

    # AntiGem / Antigravity / Gemini / Claude / Cursor JSON configs
    json_targets = [
        (home / ".gemini" / "antigravity-cli" / "mcp_config.json", (home / ".gemini" / "antigravity-cli").exists()),
        (home / ".gemini" / "antigravity" / "mcp_config.json", (home / ".gemini" / "antigravity").exists()),
        (home / ".gemini" / "config" / "mcp_config.json", (home / ".gemini" / "config").exists()),
        (home / ".gemini" / "settings.json", (home / ".gemini").exists() and (home / ".gemini" / "settings.json").exists()),
        (home / ".claude.json", (home / ".claude").exists() or (home / ".claude.json").exists()),
        (home / ".cursor" / "mcp.json", (home / ".cursor").exists()),
    ]

    for cfg_path, enabled in json_targets:
        if not enabled:
            continue
        data = {}
        if cfg_path.exists():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
            except Exception:
                continue
        servers = data.setdefault("mcpServers", {})
        servers["shortvideo"] = mcp_entry
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] Registered MCP server in {cfg_path}")

    codex_dir = home / ".codex"
    if codex_dir.exists():
        codex_cfg = codex_dir / "config.toml"
        existing = codex_cfg.read_text(encoding="utf-8") if codex_cfg.exists() else ""
        if "[mcp_servers.shortvideo]" not in existing:
            block = (
                f'\n[mcp_servers.shortvideo]\n'
                f'command = "{python_bin}"\n'
                f'args = ["-m", "mcp_server"]\n'
                f'env = {{ PYTHONPATH = "{REPO_ROOT}" }}\n'
            )
            codex_cfg.write_text(existing.rstrip() + "\n" + block, encoding="utf-8")
            print(f"[OK] Registered MCP server in {codex_cfg}")

    opencode_cfg = home / ".config" / "opencode" / "opencode.jsonc"
    if opencode_cfg.exists():
        try:
            oc_data = json.loads(opencode_cfg.read_text(encoding="utf-8"))
            if isinstance(oc_data, dict):
                mcp_obj = oc_data.setdefault("mcp", {})
                servers_obj = mcp_obj.setdefault("servers", {})
                servers_obj["shortvideo"] = {
                    "type": "local",
                    "command": [str(python_bin), "-m", "mcp_server"],
                    "protocol": "legacy",
                    "environment": env_block,
                }
                opencode_cfg.write_text(json.dumps(oc_data, indent=2) + "\n", encoding="utf-8")
                print(f"[OK] Registered MCP server in {opencode_cfg}")
        except Exception:
            pass


def _dirs_match_files(src_dir: Path, dst_dir: Path) -> bool:
    """Return True if src_dir and dst_dir have the exact same relative files and matching JS/JSON/MD contents."""
    if not dst_dir.exists():
        return False
    src_rels: set[Path] = set()
    for p in src_dir.rglob("*"):
        if not p.is_file() or p.name == ".antigem-source.json":
            continue
        rel = p.relative_to(src_dir)
        src_rels.add(rel)
        target = dst_dir / rel
        if not target.exists():
            return False
        if p.suffix in (".js", ".json", ".md") and p.read_bytes() != target.read_bytes():
            return False
    for p in dst_dir.rglob("*"):
        if not p.is_file() or p.name == ".antigem-source.json":
            continue
        if p.relative_to(dst_dir) not in src_rels:
            return False
    return True


def install_flow_extension():
    """Package bundled shortvideo-google-flow WebView extension ZIP + skills cleanly (never pre-copy unregistered folder)."""
    import zipfile

    src_ext = REPO_ROOT / "extensions" / "shortvideo-google-flow"
    if not src_ext.exists():
        return
    home = Path.home()
    dst_ext = home / "extensions" / "shortvideo-google-flow"

    # Only sync if AntiGem already registered/installed it via ZIP; otherwise leave ~/extensions/ free for 1-time webview_extension_install
    if dst_ext.exists() and not _dirs_match_files(src_ext, dst_ext):
        shutil.rmtree(dst_ext)
        shutil.copytree(src_ext, dst_ext)
        print(f"[OK] Synced bundled Flow WebView extension -> {dst_ext}")

    # Install shortvideo-google-flow skills into agent skill folders cleanly
    src_skill = src_ext / "SKILL.md"
    if src_skill.exists():
        skill_targets = [
            home / ".agents" / "skills" / "shortvideo-google-flow",
            home / ".claude" / "skills" / "shortvideo-google-flow",
        ]
        if (home / ".gemini" / "config" / "skills").exists():
            skill_targets.append(home / ".gemini" / "config" / "skills" / "shortvideo-google-flow")
        if (home / ".config" / "opencode").exists():
            skill_targets.append(home / ".config" / "opencode" / "skills" / "shortvideo-google-flow")
        for tdir in skill_targets:
            tdir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_skill, tdir / "SKILL.md")

    # Build clean installable ZIP outside repo in ~/.config/shortvideo/
    zip_out = home / ".config" / "shortvideo" / "shortvideo-google-flow.zip"
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(src_ext.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=p.relative_to(src_ext))
    print(f"[OK] Built ShortVideo Google Flow Studio ZIP -> {zip_out}")
    print("     If webview_extension_list shows shortvideo-google-flow not loaded yet, call webview_extension_install(zip_path=...) ONCE and approve Install.")


def install_secret_guard_hook():
    """Ensure local .git/hooks/pre-commit secret-leak guard and 0700 external vault dirs are present."""
    if os.name != "nt":
        for d in (Path.home() / ".config" / "shortvideo", Path.home() / ".local" / "share" / "shortvideo"):
            d.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(d, 0o700)
            except OSError:
                pass
    hooks_dir = REPO_ROOT / ".git" / "hooks"
    if hooks_dir.is_dir():
        hook = hooks_dir / "pre-commit"
        if not hook.exists():
            hook.write_text(
                "#!/usr/bin/env bash\n"
                "# Secret-leak guard: blocks accidental commits containing API keys or secret files.\n"
                "if git diff --cached --name-only | grep -qiE '(^|/)(\\.env|.*secret.*\\.json|.*credentials.*\\.json|zernio.*\\.json|.*\\.(key|pem))$'; then\n"
                "  echo 'BLOCKED: Secret/credential file staged for commit!'\n"
                "  exit 1\n"
                "fi\n"
                "if git diff --cached -U0 | grep -E '^\\+' | grep -qE '(Bearer [-A-Za-z0-9._+/=]{16,}|whsec_[-A-Za-z0-9+/=_]{12,}|EAAG[A-Za-z0-9]{16,}|(zn|sk|live)_[-A-Za-z0-9._]{16,})'; then\n"
                "  echo 'BLOCKED: Potential API key/token detected in staged diff!'\n"
                "  exit 1\n"
                "fi\n"
                "exit 0\n",
                encoding="utf-8",
            )
        if os.name != "nt":
            try:
                hook.chmod(0o700)
            except OSError:
                pass
        print(f"[OK] Secret-leak guard active -> {hook} & 0700 vault dirs")


def main():
    parser = argparse.ArgumentParser(description="Install ShortVideo Skill, MCP Server, Plugin, and CLI.")
    parser.add_argument("--system-python", action="store_true", help="Install into current Python instead of .venv")
    parser.add_argument("--register-mcp", action="store_true", help="Auto-register MCP server in AntiGem/Claude/Gemini configs")
    args = parser.parse_args()

    check_dependencies()
    py = setup_python_env(use_system=args.system_python)
    install_skills()
    install_flow_extension()
    install_secret_guard_hook()
    if args.register_mcp:
        register_mcp_configs(py)

    try:
        hyd_res = subprocess.run(
            [str(py), "-c", "import json; from shortvideo.published_history import hydrate_ledger_on_install; print(json.dumps(hydrate_ledger_on_install()))"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        if hyd_res.returncode == 0 and hyd_res.stdout.strip():
            hyd = json.loads(hyd_res.stdout.strip())
            print(f"[OK] Hydrated channel memory ledger ({hyd.get('published_count', 0)} published / {hyd.get('hydrated_count', 0)} tracked)")
    except Exception:
        pass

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
