"""Self-update checker and GitHub updater for ShortVideo (MCP + CLI + Skills + Flow Extension)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .google_flow_bridge import inspect_bundled_flow_extension
from .published_history import (
    DEFAULT_REPO_LEDGER_PATH,
    hydrate_ledger_on_install,
    load_published_ledger,
    save_published_ledger,
)

GITHUB_OWNER = "sagarku03"
GITHUB_REPO = "ShortVideo"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
GITHUB_GIT_URL = f"{GITHUB_REPO_URL}.git"
GITHUB_API_BASE = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}"
GITHUB_RAW_VERSION_URL = f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/VERSION"
DEFAULT_BRANCH = "main"

_LEDGER_REL_FILES = {
    "registry/published_videos.json",
    "registry/suggested_topics.json",
    "memory/CREATOR_PROFILE.md",
    "memory/CHANNEL_MEMORY.md",
    "memory/CONTENT_STRATEGY.md",
    "memory/videos_journal.jsonl",
    "memory/lessons_ledger.jsonl",
    "memory/analytics_snapshots.jsonl",
    "memory/seo_changes.jsonl",
}


def get_repo_root() -> Path:
    """Return ShortVideo package repository root directory."""
    return Path(__file__).resolve().parent.parent


def _parse_semver(ver: str | None) -> tuple[int, ...]:
    """Parse version string like 'v1.1.41' into comparable integer tuple."""
    if not ver:
        return (0, 0, 0)
    cleaned = str(ver).strip().lstrip("vV")
    core = cleaned.split("-", 1)[0].split("+", 1)[0]
    nums: list[int] = []
    for part in core.split("."):
        m = re.match(r"^(\d+)", part.strip())
        if m:
            nums.append(int(m.group(1)))
    return tuple(nums) if nums else (0, 0, 0)


def _format_semver(ver: str | None) -> str:
    """Normalize version display without leading 'v'."""
    return str(ver or "0.0.0").strip().lstrip("vV")


def _sanitize_git_url(url: str | None) -> str:
    """Strip any embedded credentials from git remote URL before returning."""
    if not url:
        return ""
    return re.sub(r"://[^/@]+@", "://", str(url).strip())


def _is_official_github_remote(url: str | None) -> bool:
    """Return True if git remote URL points to sagarku03/ShortVideo."""
    if not url:
        return False
    low = _sanitize_git_url(url).lower().rstrip("/")
    if low.endswith(".git"):
        low = low[:-4]
    return low.endswith(f"/{GITHUB_OWNER.lower()}/{GITHUB_REPO.lower()}") or (
        low.endswith(f":{GITHUB_OWNER.lower()}/{GITHUB_REPO.lower()}")
    )


def _read_local_version(repo_root: Path) -> str:
    """Read local VERSION file if present, else package __version__."""
    vf = repo_root / "VERSION"
    if vf.exists():
        txt = vf.read_text(encoding="utf-8", errors="ignore").strip()
        if txt:
            return _format_semver(txt)
    return _format_semver(__version__)


def _run_git(
    repo_root: Path,
    args: list[str],
    timeout: float = 20.0,
) -> subprocess.CompletedProcess[str]:
    """Run git command inside repo_root with non-interactive env."""
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def _inspect_local_git(repo_root: Path) -> dict:
    """Inspect local git checkout, branch, commit SHA, origin URL, and dirty files."""
    is_git = (repo_root / ".git").exists()
    info = {
        "is_git_repo": is_git,
        "repo_root": str(repo_root),
        "branch": None,
        "local_commit": None,
        "local_commit_short": None,
        "origin_url": None,
        "origin_matches_official": False,
        "dirty_files": [],
        "ledger_dirty_files": [],
        "code_dirty_files": [],
    }
    if not is_git:
        return info

    for key, cmd in (
        ("branch", ["rev-parse", "--abbrev-ref", "HEAD"]),
        ("local_commit", ["rev-parse", "HEAD"]),
        ("local_commit_short", ["rev-parse", "--short", "HEAD"]),
        ("origin_url", ["remote", "get-url", "origin"]),
    ):
        try:
            r = _run_git(repo_root, cmd, timeout=5.0)
            if r.returncode == 0:
                val = r.stdout.strip()
                info[key] = _sanitize_git_url(val) if key == "origin_url" else val
        except Exception:
            pass

    info["origin_matches_official"] = _is_official_github_remote(info["origin_url"])

    try:
        st = _run_git(repo_root, ["status", "--porcelain"], timeout=8.0)
        if st.returncode == 0:
            dirty: list[str] = []
            ledger_dirty: list[str] = []
            code_dirty: list[str] = []
            for raw in st.stdout.splitlines():
                if not raw.strip():
                    continue
                is_untracked = raw.startswith("?? ")
                path_part = raw[3:].strip()
                if " -> " in path_part:
                    path_part = path_part.split(" -> ", 1)[1].strip()
                path_part = path_part.strip('"')
                if is_untracked:
                    continue
                dirty.append(path_part)
                if path_part in _LEDGER_REL_FILES:
                    ledger_dirty.append(path_part)
                else:
                    code_dirty.append(path_part)
            info["dirty_files"] = dirty
            info["ledger_dirty_files"] = ledger_dirty
            info["code_dirty_files"] = code_dirty
    except Exception:
        pass

    return info


def _http_get_text(url: str, timeout: float = 8.0, accept: str = "application/vnd.github+json") -> str | None:
    """Fetch HTTPS URL text safely with short timeout."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"ShortVideo-Updater/{__version__}",
            "Accept": accept,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _fetch_github_api_metadata(branch: str = DEFAULT_BRANCH, timeout: float = 8.0) -> dict:
    """Query GitHub API releases/latest, raw VERSION, and recent commits."""
    out: dict = {
        "api_reachable": False,
        "release_version": None,
        "release_tag": None,
        "release_url": None,
        "release_notes": None,
        "release_published_at": None,
        "raw_version": None,
        "remote_head_commit": None,
        "remote_head_short": None,
        "recent_commits": [],
        "errors": [],
    }

    try:
        raw_ver = _http_get_text(
            f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/{branch}/VERSION",
            timeout=timeout,
            accept="text/plain",
        )
        if raw_ver and raw_ver.strip():
            out["raw_version"] = _format_semver(raw_ver)
            out["api_reachable"] = True
    except Exception as exc:
        out["errors"].append(f"raw VERSION fetch failed: {exc}")

    try:
        rel_txt = _http_get_text(f"{GITHUB_API_BASE}/releases/latest", timeout=timeout)
        if rel_txt:
            rel = json.loads(rel_txt)
            tag = str(rel.get("tag_name") or "").strip()
            out["release_tag"] = tag or None
            out["release_version"] = _format_semver(tag) if tag else None
            out["release_url"] = rel.get("html_url")
            out["release_notes"] = (rel.get("body") or "").strip()[:1200] or None
            out["release_published_at"] = rel.get("published_at")
            out["api_reachable"] = True
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            out["errors"].append(f"GitHub releases/latest HTTP {exc.code}")
    except Exception as exc:
        out["errors"].append(f"GitHub releases/latest failed: {exc}")

    try:
        commits_txt = _http_get_text(f"{GITHUB_API_BASE}/commits?sha={branch}&per_page=10", timeout=timeout)
        if commits_txt:
            rows = json.loads(commits_txt)
            if isinstance(rows, list) and rows:
                out["api_reachable"] = True
                top_sha = str(rows[0].get("sha") or "")
                out["remote_head_commit"] = top_sha or None
                out["remote_head_short"] = top_sha[:7] if top_sha else None
                parsed_commits = []
                for row in rows:
                    sha = str(row.get("sha") or "")
                    c_obj = row.get("commit") or {}
                    msg = str(c_obj.get("message") or "").splitlines()[0].strip()
                    dt = ((c_obj.get("author") or {}).get("date")) or ""
                    parsed_commits.append({"sha": sha[:7], "full_sha": sha, "message": msg, "date": dt})
                out["recent_commits"] = parsed_commits
    except Exception as exc:
        out["errors"].append(f"GitHub commits fetch failed: {exc}")

    return out


def _resolve_fetch_target(local_git: dict) -> str:
    """Pick 'origin' when it matches sagarku03/ShortVideo, else canonical GITHUB_GIT_URL."""
    if local_git.get("origin_matches_official"):
        return "origin"
    return GITHUB_GIT_URL


def _git_fetch_remote(repo_root: Path, target_remote: str, branch: str, timeout: float = 20.0) -> dict:
    """Fetch remote branch + tags into FETCH_HEAD without touching working tree."""
    res = {
        "git_fetch_ok": False,
        "fetch_remote": _sanitize_git_url(target_remote),
        "fetch_head_commit": None,
        "fetch_head_short": None,
        "fetch_head_version": None,
        "commits_behind": 0,
        "commits_ahead": 0,
        "behind_commits": [],
        "error": None,
    }
    try:
        f_proc = _run_git(repo_root, ["fetch", "--tags", target_remote, branch], timeout=timeout)
        if f_proc.returncode != 0:
            res["error"] = (f_proc.stderr or f_proc.stdout).strip()[:300]
            return res
        res["git_fetch_ok"] = True

        fh = _run_git(repo_root, ["rev-parse", "FETCH_HEAD"], timeout=5.0)
        if fh.returncode == 0:
            full_sha = fh.stdout.strip()
            res["fetch_head_commit"] = full_sha
            res["fetch_head_short"] = full_sha[:7]

        fv = _run_git(repo_root, ["show", "FETCH_HEAD:VERSION"], timeout=5.0)
        if fv.returncode == 0 and fv.stdout.strip():
            res["fetch_head_version"] = _format_semver(fv.stdout)

        cnt_behind = _run_git(repo_root, ["rev-list", "--count", "HEAD..FETCH_HEAD"], timeout=5.0)
        if cnt_behind.returncode == 0 and cnt_behind.stdout.strip().isdigit():
            res["commits_behind"] = int(cnt_behind.stdout.strip())

        cnt_ahead = _run_git(repo_root, ["rev-list", "--count", "FETCH_HEAD..HEAD"], timeout=5.0)
        if cnt_ahead.returncode == 0 and cnt_ahead.stdout.strip().isdigit():
            res["commits_ahead"] = int(cnt_ahead.stdout.strip())

        if res["commits_behind"] > 0:
            log_proc = _run_git(
                repo_root,
                ["log", "--format=%h%x09%s", "-n", "15", "HEAD..FETCH_HEAD"],
                timeout=8.0,
            )
            if log_proc.returncode == 0:
                items = []
                for line in log_proc.stdout.splitlines():
                    if "\t" in line:
                        sha, msg = line.split("\t", 1)
                        items.append({"sha": sha.strip(), "message": msg.strip()})
                res["behind_commits"] = items
    except Exception as exc:
        res["error"] = str(exc)

    return res


def check_for_updates(
    branch: str = DEFAULT_BRANCH,
    check_remote: bool = True,
    timeout: float = 15.0,
    repo_root: Path | None = None,
) -> dict:
    """Check installed ShortVideo version vs latest release & commits on GitHub (sagarku03/ShortVideo)."""
    root = Path(repo_root).resolve() if repo_root else get_repo_root()
    installed_version = _read_local_version(root)
    local_git = _inspect_local_git(root)
    ext_info = inspect_bundled_flow_extension()

    api_meta = _fetch_github_api_metadata(branch=branch, timeout=min(timeout, 10.0)) if check_remote else {}
    git_meta = (
        _git_fetch_remote(root, _resolve_fetch_target(local_git), branch=branch, timeout=timeout)
        if (check_remote and local_git.get("is_git_repo"))
        else {}
    )

    candidate_versions = [
        v
        for v in (
            installed_version,
            api_meta.get("release_version"),
            api_meta.get("raw_version"),
            git_meta.get("fetch_head_version"),
        )
        if v
    ]
    latest_version = max(candidate_versions, key=_parse_semver) if candidate_versions else installed_version
    version_update_available = _parse_semver(latest_version) > _parse_semver(installed_version)

    remote_commit = git_meta.get("fetch_head_commit") or api_meta.get("remote_head_commit")
    remote_commit_short = git_meta.get("fetch_head_short") or api_meta.get("remote_head_short")
    commits_behind = int(git_meta.get("commits_behind") or 0)

    # Non-git fallback commit comparison when GitHub API returned HEAD SHA
    if not local_git.get("is_git_repo") and api_meta.get("recent_commits") and version_update_available:
        commits_behind = max(commits_behind, 1)

    behind_commits = git_meta.get("behind_commits") or []
    changelog_items = list(behind_commits)
    if not changelog_items and version_update_available and api_meta.get("recent_commits"):
        changelog_items = [
            {"sha": c["sha"], "message": c["message"]}
            for c in api_meta["recent_commits"][:8]
        ]

    # Classify whether behind commits are only [skip ci] memory sync or real code/version changes
    non_memory_commits = [
        c for c in changelog_items
        if not c.get("message", "").startswith("chore(memory):")
    ]
    update_available = bool(version_update_available or commits_behind > 0)
    if version_update_available:
        update_kind = "new_version"
    elif non_memory_commits:
        update_kind = "new_commits"
    elif commits_behind > 0:
        update_kind = "memory_sync_only"
    else:
        update_kind = "up_to_date"

    reachable = bool(git_meta.get("git_fetch_ok") or api_meta.get("api_reachable")) if check_remote else False

    if not check_remote:
        summary = f"Local ShortVideo v{installed_version} checked offline."
        question = None
    elif not reachable:
        summary = (
            f"Installed ShortVideo v{installed_version}. Could not reach GitHub ({GITHUB_REPO_URL}) to verify latest release."
        )
        question = None
    elif update_available:
        diff_desc = (
            f"v{installed_version} -> v{latest_version}"
            if version_update_available
            else f"{commits_behind} new commit(s) on GitHub main ({local_git.get('local_commit_short') or '?'} -> {remote_commit_short or '?'})"
        )
        summary = f"New ShortVideo update available on GitHub ({diff_desc})."
        question = (
            f"ShortVideo ka new update available hai ({diff_desc}). Kya aapko update karna hai?"
        )
    else:
        summary = f"ShortVideo is already up to date on latest v{installed_version} ({local_git.get('local_commit_short') or 'package'})."
        question = None

    return {
        "checked": True,
        "remote_reachable": reachable,
        "github_repo_url": GITHUB_REPO_URL,
        "github_git_url": GITHUB_GIT_URL,
        "branch": branch,
        "installed_version": installed_version,
        "installed_commit": local_git.get("local_commit_short"),
        "latest_version": latest_version,
        "latest_tag": api_meta.get("release_tag") or f"v{latest_version}",
        "latest_commit": remote_commit_short,
        "version_update_available": version_update_available,
        "commits_behind": commits_behind,
        "commits_ahead": int(git_meta.get("commits_ahead") or 0),
        "update_available": update_available,
        "update_kind": update_kind,
        "release_url": api_meta.get("release_url") or f"{GITHUB_REPO_URL}/releases",
        "release_notes": api_meta.get("release_notes"),
        "changelog_commits": changelog_items,
        "confirmation_required": update_available,
        "confirmation_question": question,
        "agent_instruction": (
            "Report installed_version, latest_version, github_repo_url, and changelog_commits clearly to the user, "
            "then ask confirmation_question BEFORE calling shortvideo_update_repository."
            if update_available
            else "Inform the user ShortVideo is already on the latest GitHub version."
        ),
        "local_repo": local_git,
        "bundled_flow_extension": {
            "version": (ext_info.get("bundled_repo") or {}).get("version"),
            "installed_version": (ext_info.get("installed_runtime") or {}).get("version"),
            "installed_matches_repo_version": ext_info.get("installed_matches_repo_version"),
        },
        "summary": summary,
        "errors": [e for e in ([git_meta.get("error")] + list(api_meta.get("errors") or [])) if e],
    }


def _re_add_official_remote_if_missing(repo_root: Path) -> None:
    """Ensure origin remote exists pointing to official sagarku03/ShortVideo if absent."""
    chk = _run_git(repo_root, ["remote", "get-url", "origin"], timeout=5.0)
    if chk.returncode != 0:
        _run_git(repo_root, ["remote", "add", "origin", GITHUB_GIT_URL], timeout=5.0)


def _restore_dirty_ledger_safely(repo_root: Path, ledger_dirty: list[str]) -> bool:
    """Persist merged local published_videos entries to mirrors before resetting tracked ledger files."""
    if not ledger_dirty:
        return False
    saved = False
    if "registry/published_videos.json" in ledger_dirty and DEFAULT_REPO_LEDGER_PATH.exists():
        try:
            merged_local = load_published_ledger(merge_mirrors=True)
            save_published_ledger(merged_local, sync_mirrors=True)
            saved = True
        except Exception:
            pass
    for rel in ledger_dirty:
        _run_git(repo_root, ["checkout", "--", rel], timeout=8.0)
    return saved


def _run_reinstall(repo_root: Path, register_mcp: bool = True) -> dict:
    """Run install.py with the active Python interpreter so CLI, MCP, skills & Flow ZIP refresh cleanly."""
    install_script = repo_root / "install.py"
    if not install_script.exists():
        return {"ran": False, "ok": False, "error": f"install.py not found at {install_script}"}

    py_path = Path(sys.executable).resolve()
    venv_dir = (repo_root / ".venv").resolve()
    use_system = not str(py_path).startswith(str(venv_dir))

    cmd = [str(py_path), str(install_script)]
    if use_system:
        cmd.append("--system-python")
    if register_mcp:
        cmd.append("--register-mcp")

    proc = subprocess.run(
        cmd,
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        timeout=120.0,
    )
    out_lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
    err_lines = [ln.strip() for ln in (proc.stderr or "").splitlines() if ln.strip()]
    return {
        "ran": True,
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "command": cmd,
        "output_lines": out_lines[:30],
        "error_lines": err_lines[:15],
    }


def update_repository(
    branch: str = DEFAULT_BRANCH,
    confirm: bool = True,
    reinstall: bool = True,
    register_mcp: bool = True,
    repo_root: Path | None = None,
) -> dict:
    """Pull latest ShortVideo from official GitHub URL (sagarku03/ShortVideo), preserve memory, and reinstall MCP/skills/CLI."""
    root = Path(repo_root).resolve() if repo_root else get_repo_root()
    pre_check = check_for_updates(branch=branch, check_remote=True, repo_root=root)

    if not confirm:
        return {
            "updated": False,
            "confirmation_required": True,
            "message": "Set confirm=True after user approval to apply the update.",
            "check": pre_check,
        }

    old_version = pre_check["installed_version"]
    old_commit = pre_check["installed_commit"]
    old_ext_ver = (pre_check.get("bundled_flow_extension") or {}).get("version")
    local_git = pre_check["local_repo"]

    git_pull_info: dict = {"mode": "git" if local_git.get("is_git_repo") else "pip"}

    if local_git.get("is_git_repo"):
        _re_add_official_remote_if_missing(root)
        target_remote = _resolve_fetch_target(local_git)
        saved_records = _restore_dirty_ledger_safely(root, local_git.get("ledger_dirty_files") or [])

        stashed = False
        if local_git.get("code_dirty_files"):
            st_res = _run_git(
                root,
                ["stash", "push", "-m", "shortvideo-auto-update"],
                timeout=15.0,
            )
            stashed = st_res.returncode == 0 and "No local changes to save" not in (st_res.stdout or "")

        pull_res = _run_git(root, ["pull", "--ff-only", target_remote, branch], timeout=45.0)
        if pull_res.returncode != 0:
            # Fallback to rebase when local memory commits diverged cleanly from origin/main
            pull_res = _run_git(root, ["pull", "--rebase", target_remote, branch], timeout=45.0)

        stash_conflict = False
        if stashed:
            pop_res = _run_git(root, ["stash", "pop"], timeout=15.0)
            if pop_res.returncode != 0:
                stash_conflict = True
                git_pull_info["stash_warning"] = (pop_res.stderr or pop_res.stdout).strip()[:300]

        if pull_res.returncode != 0:
            return {
                "updated": False,
                "error": f"Git pull failed: {(pull_res.stderr or pull_res.stdout).strip()[:400]}",
                "github_repo_url": GITHUB_REPO_URL,
                "old_version": old_version,
                "old_commit": old_commit,
                "stash_conflict": stash_conflict,
            }

        git_pull_info.update({
            "remote": _sanitize_git_url(target_remote),
            "branch": branch,
            "stdout": (pull_res.stdout or "").strip()[:400],
            "stashed_local_changes": stashed,
            "stash_conflict": stash_conflict,
        })

        # Union-merge local mirror backup with newly pulled registry/published_videos.json
        try:
            hydrate_ledger_on_install()
        except Exception:
            pass
    else:
        pip_cmd = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            f"git+{GITHUB_GIT_URL}@{branch}",
        ]
        pip_proc = subprocess.run(pip_cmd, capture_output=True, text=True, timeout=120.0)
        git_pull_info["pip_returncode"] = pip_proc.returncode
        git_pull_info["stdout"] = (pip_proc.stdout or "").strip()[-400:]
        if pip_proc.returncode != 0:
            return {
                "updated": False,
                "error": f"pip upgrade from GitHub failed: {(pip_proc.stderr or pip_proc.stdout).strip()[:400]}",
                "github_repo_url": GITHUB_REPO_URL,
                "old_version": old_version,
            }

    install_info = _run_reinstall(root, register_mcp=register_mcp) if reinstall else {"ran": False, "ok": True}
    if reinstall and not install_info.get("ok"):
        return {
            "updated": False,
            "error": f"Repository pulled, but install.py failed: {install_info.get('error_lines') or install_info.get('error')}",
            "github_repo_url": GITHUB_REPO_URL,
            "git_pull": git_pull_info,
            "install": install_info,
        }

    post_git = _inspect_local_git(root)
    new_version = _read_local_version(root)
    new_commit = post_git.get("local_commit_short")
    new_ext_info = inspect_bundled_flow_extension()
    new_ext_ver = (new_ext_info.get("bundled_repo") or {}).get("version")

    changed = bool(
        (old_version != new_version)
        or (old_commit and new_commit and old_commit != new_commit)
        or bool(pre_check.get("update_available"))
    )
    ext_changed = bool(old_ext_ver and new_ext_ver and old_ext_ver != new_ext_ver)
    ext_reload_needed = bool(
        ext_changed or (
            (new_ext_info.get("installed_runtime") or {}).get("present")
            and not new_ext_info.get("installed_matches_repo_version")
        )
    )

    return {
        "updated": True,
        "changed": changed,
        "github_repo_url": GITHUB_REPO_URL,
        "branch": branch,
        "old_version": old_version,
        "new_version": new_version,
        "old_commit": old_commit,
        "new_commit": new_commit,
        "changelog_commits": pre_check.get("changelog_commits") or [],
        "release_notes": pre_check.get("release_notes"),
        "git_pull": git_pull_info,
        "install": install_info,
        "skills_synced": bool(reinstall and install_info.get("ok")),
        "mcp_configs_refreshed": bool(reinstall and register_mcp and install_info.get("ok")),
        "webview_extension_changed": ext_changed,
        "webview_extension_reload_needed": ext_reload_needed,
        "bundled_flow_extension": new_ext_info,
        "live_code_status": (
            "CLI commands and subsequent MCP tool calls run the new code immediately. "
            "Re-read updated SKILL.md / RULES.md now. If brand-new MCP tools or schemas were added and your MCP host "
            "did not auto-refresh tools/list, reconnect/restart the shortvideo MCP server once."
        ),
        "message": (
            f"ShortVideo successfully updated from v{old_version} ({old_commit or 'local'}) to v{new_version} ({new_commit or 'latest'}) via {GITHUB_REPO_URL}."
            if changed
            else f"ShortVideo v{new_version} verified & re-synced cleanly from {GITHUB_REPO_URL} (already at latest)."
        ),
    }
