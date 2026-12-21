"""Hermes-inspired GitHub-backed persistent memory & closed-loop self-learning for ShortVideo.

Stores bounded curated memory (CREATOR_PROFILE.md / CHANNEL_MEMORY.md), living strategy
(CONTENT_STRATEGY.md), per-video logs (videos_journal.jsonl), and reusable lessons
(lessons_ledger.jsonl) inside ``memory/`` so every new chat remembers past work across mobile resets.
All memory commits use ``chore(memory): ... [skip ci]`` and ``memory/**`` is ignored by auto-version.yml.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .zernio_security import redact_secrets

DEFAULT_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MEMORY_DIR = DEFAULT_REPO_ROOT / "memory"

ENTRY_DELIMITER = "\n§\n"
CHAR_LIMITS = {
    "profile": 1500,
    "channel": 3500,
    "strategy": 6000,
}
_TARGET_FILES = {
    "profile": "CREATOR_PROFILE.md",
    "channel": "CHANNEL_MEMORY.md",
    "strategy": "CONTENT_STRATEGY.md",
}

# Hermes _DO_NOT_CAPTURE_BLOCK guard: prevent transient failures & negative self-locks entering memory.
_TRANSIENT_POISON_RE = re.compile(
    r"\b(command not found|missing binary|not installed|network timeout|connection reset|"
    r"tool (?:is )?broken|does not work|cannot use .+ tool|rate limit hit once|temporary 5\d\d)\b",
    re.I,
)
_SECRET_LEAK_RE = re.compile(
    r"(sk_[A-Za-z0-9_-]{12,}|whsec_[A-Za-z0-9+/=_-]{16,}|ghp_[A-Za-z0-9]{20,}|"
    r"AIza[A-Za-z0-9_-]{25,}|EAA[A-Za-z0-9]{25,}|Bearer\s+[A-Za-z0-9._-]{20,})"
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _resolve_mem_dir(memory_dir: Path | str | None = None) -> Path:
    return Path(memory_dir) if memory_dir else DEFAULT_MEMORY_DIR


def _scrub_text(text: str) -> str:
    cleaned = str(redact_secrets(text or ""))
    return _SECRET_LEAK_RE.sub("[REDACTED_SECRET]", cleaned)


def _scrub_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return _scrub_text(obj)
    if isinstance(obj, list):
        return [_scrub_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _scrub_obj(v) for k, v in obj.items()}
    return obj


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _read_entries(path: Path) -> list[str]:
    if not path.exists():
        return []
    raw = path.read_text(encoding="utf-8", errors="ignore").strip()
    if not raw:
        return []
    return [p.strip() for p in re.split(r"\r?\n§\r?\n", raw) if p.strip()]


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        ln = line.strip()
        if not ln:
            continue
        try:
            item = json.loads(ln)
            if isinstance(item, dict):
                rows.append(item)
        except Exception:
            continue
    return rows


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    payload = "".join(json.dumps(_scrub_obj(r), ensure_ascii=False) + "\n" for r in rows)
    _atomic_write(path, payload)


def load_repo_memory(memory_dir: Path | str | None = None, recent_videos: int = 10) -> dict:
    """Load bounded Hermes-style repository memory snapshot + recent per-video journal & lessons."""
    mdir = _resolve_mem_dir(memory_dir)
    profile_entries = _read_entries(mdir / _TARGET_FILES["profile"])
    channel_entries = _read_entries(mdir / _TARGET_FILES["channel"])
    strategy_path = mdir / _TARGET_FILES["strategy"]
    strategy_text = strategy_path.read_text(encoding="utf-8", errors="ignore").strip() if strategy_path.exists() else ""
    videos = _read_jsonl(mdir / "videos_journal.jsonl")
    lessons = _read_jsonl(mdir / "lessons_ledger.jsonl")

    return {
        "memory_dir": str(mdir),
        "creator_profile": {
            "chars": len(ENTRY_DELIMITER.join(profile_entries)),
            "limit": CHAR_LIMITS["profile"],
            "entries": profile_entries,
        },
        "channel_memory": {
            "chars": len(ENTRY_DELIMITER.join(channel_entries)),
            "limit": CHAR_LIMITS["channel"],
            "entries": channel_entries,
        },
        "content_strategy": strategy_text,
        "videos_total": len(videos),
        "recent_videos": videos[-max(1, int(recent_videos)):],
        "lessons_total": len(lessons),
        "active_lessons": [x for x in lessons if x.get("status", "active") == "active"],
    }


def upsert_memory_note(
    *,
    target: str = "channel",
    action: str = "add",
    content: str = "",
    old_text: str = "",
    memory_dir: Path | str | None = None,
) -> dict:
    """Bounded, secret-scrubbed, duplicate-safe CRUD for CREATOR_PROFILE.md or CHANNEL_MEMORY.md."""
    tgt = str(target or "channel").strip().lower()
    if tgt not in ("profile", "channel", "strategy"):
        raise ValueError("target must be 'profile', 'channel', or 'strategy'.")
    mdir = _resolve_mem_dir(memory_dir)
    path = mdir / _TARGET_FILES[tgt]

    if tgt == "strategy":
        clean_body = _scrub_text(content).strip()
        if not clean_body:
            raise ValueError("content is required for strategy update.")
        if len(clean_body) > CHAR_LIMITS["strategy"]:
            raise ValueError(f"Strategy exceeds {CHAR_LIMITS['strategy']} char budget ({len(clean_body)}).")
        if path.exists():
            _atomic_write(path.with_suffix(".md.bak"), path.read_text(encoding="utf-8", errors="ignore"))
        _atomic_write(path, clean_body + "\n")
        return {"saved": True, "target": tgt, "chars": len(clean_body), "limit": CHAR_LIMITS["strategy"]}

    act = str(action or "add").strip().lower()
    entries = _read_entries(path)
    limit = CHAR_LIMITS[tgt]

    # Hermes drift guard: refuse rewrite if an existing free-form block exceeds total limit.
    if any(len(e) > limit for e in entries):
        bak = path.with_suffix(".md.bak")
        if path.exists():
            _atomic_write(bak, path.read_text(encoding="utf-8", errors="ignore"))
        raise RuntimeError(f"Drift guard: {path.name} holds an oversized entry; snapshot saved to {bak.name}.")

    clean_new = _scrub_text(content).strip()
    if act in ("add", "patch") and not clean_new:
        raise ValueError(f"content is required for action='{act}'.")
    if act in ("add", "patch") and _TRANSIENT_POISON_RE.search(clean_new):
        raise ValueError("Blocked transient failure / negative tool constraint from permanent memory.")

    if act == "add":
        if any(e.lower() == clean_new.lower() for e in entries):
            return {"saved": False, "deduplicated": True, "target": tgt, "entry_count": len(entries)}
        candidate = entries + [clean_new]
    elif act == "remove":
        needle = _scrub_text(old_text).strip().lower()
        if not needle:
            raise ValueError("old_text is required for action='remove'.")
        matches = [i for i, e in enumerate(entries) if needle in e.lower()]
        if len(matches) != 1:
            raise ValueError(f"Expected 1 unique match for remove, found {len(matches)}.")
        candidate = [e for i, e in enumerate(entries) if i != matches[0]]
    elif act == "patch":
        needle = _scrub_text(old_text).strip().lower()
        if not needle:
            raise ValueError("old_text is required for action='patch' (read-before-write).")
        matches = [i for i, e in enumerate(entries) if needle in e.lower()]
        if len(matches) != 1:
            raise ValueError(f"Expected 1 unique match for patch, found {len(matches)}.")
        candidate = list(entries)
        candidate[matches[0]] = clean_new
    else:
        raise ValueError(f"Unsupported action '{act}'. Use add, patch, or remove.")

    joined = ENTRY_DELIMITER.join(candidate)
    if len(joined) > limit:
        raise ValueError(
            f"Memory budget exceeded for {path.name}: {len(joined)}/{limit} chars. "
            "Patch or remove older entries before adding new ones."
        )

    if path.exists():
        _atomic_write(path.with_suffix(".md.bak"), path.read_text(encoding="utf-8", errors="ignore"))
    _atomic_write(path, (joined + "\n") if joined else "")
    return {"saved": True, "target": tgt, "action": act, "chars": len(joined), "limit": limit, "entry_count": len(candidate)}


def append_or_update_lesson(
    *,
    rule_id: str,
    domain: str,
    rule: str,
    why: str,
    fix: str,
    status: str = "active",
    memory_dir: Path | str | None = None,
) -> dict:
    """In-place deduplicated procedural lesson ledger (Hermes _LESSON_LAYER_BLOCK + _DO_NOT_CAPTURE_BLOCK)."""
    rid = re.sub(r"[^a-z0-9_-]+", "-", str(rule_id or "").strip().lower()).strip("-")
    if len(rid) < 3:
        raise ValueError("rule_id must contain at least 3 alphanumeric characters.")
    clean_rule = _scrub_text(rule).strip()
    clean_why = _scrub_text(why).strip()
    clean_fix = _scrub_text(fix).strip()
    if not clean_rule or not clean_why:
        raise ValueError("Both 'rule' and 'why' are required for durable lessons.")
    if _TRANSIENT_POISON_RE.search(f"{clean_rule} {clean_why}"):
        raise ValueError("Blocked transient environment failure / negative constraint from lessons ledger.")

    mdir = _resolve_mem_dir(memory_dir)
    path = mdir / "lessons_ledger.jsonl"
    rows = _read_jsonl(path)

    updated = False
    target_row: dict[str, Any] | None = None
    for row in rows:
        if row.get("rule_id") == rid:
            row.update({
                "domain": str(domain or row.get("domain") or "general").strip().lower(),
                "rule": clean_rule,
                "why": clean_why,
                "fix": clean_fix or row.get("fix", ""),
                "status": str(status or "active").strip().lower(),
                "updated_at": _now_iso(),
                "hits": int(row.get("hits") or 1) + 1,
            })
            updated = True
            target_row = row
            break

    if not updated:
        target_row = {
            "rule_id": rid,
            "domain": str(domain or "general").strip().lower(),
            "rule": clean_rule,
            "why": clean_why,
            "fix": clean_fix,
            "status": str(status or "active").strip().lower(),
            "updated_at": _now_iso(),
            "hits": 1,
        }
        rows.append(target_row)

    _write_jsonl(path, rows)
    return {"saved": True, "updated_existing": updated, "lesson": target_row, "total_lessons": len(rows)}


def record_video_journal(entry: dict, memory_dir: Path | str | None = None) -> dict:
    """Append or update an video performance & learning entry (deduped by canonical_key)."""
    if not isinstance(entry, dict) or not str(entry.get("canonical_key") or entry.get("topic") or "").strip():
        raise ValueError("Video journal entry requires 'canonical_key' or 'topic'.")
    ck = str(entry.get("canonical_key") or "").strip()
    if not ck:
        ck = re.sub(r"[^a-z0-9]+", "_", str(entry["topic"]).lower()).strip("_")[:48]

    mdir = _resolve_mem_dir(memory_dir)
    path = mdir / "videos_journal.jsonl"
    rows = _read_jsonl(path)
    clean_entry = _scrub_obj(dict(entry))
    clean_entry["canonical_key"] = ck
    clean_entry["recorded_at"] = clean_entry.get("recorded_at") or _now_iso()

    updated = False
    for idx, cur in enumerate(rows):
        if cur.get("canonical_key") == ck:
            merged = dict(cur)
            merged.update(clean_entry)
            rows[idx] = merged
            clean_entry = merged
            updated = True
            break
    if not updated:
        rows.append(clean_entry)

    _write_jsonl(path, rows)
    return {"saved": True, "updated_existing": updated, "video": clean_entry, "total_videos": len(rows)}


def search_memory_history(query: str, limit: int = 10, memory_dir: Path | str | None = None) -> dict:
    """Keyword recall across CREATOR_PROFILE, CHANNEL_MEMORY, CONTENT_STRATEGY, videos & lessons."""
    q_tokens = [t for t in re.findall(r"[a-z0-9]+", str(query or "").lower()) if len(t) >= 2]
    snap = load_repo_memory(memory_dir=memory_dir, recent_videos=500)
    hits: list[dict] = []

    def _score_text(txt: str) -> int:
        low = txt.lower()
        return sum(1 for t in q_tokens if t in low) if q_tokens else 1

    for src_name, items in (
        ("CREATOR_PROFILE.md", snap["creator_profile"]["entries"]),
        ("CHANNEL_MEMORY.md", snap["channel_memory"]["entries"]),
    ):
        for txt in items:
            sc = _score_text(txt)
            if sc > 0:
                hits.append({"source": src_name, "score": sc, "text": txt})

    for row in snap["active_lessons"]:
        blob = json.dumps(row, ensure_ascii=False)
        sc = _score_text(blob)
        if sc > 0:
            hits.append({"source": "lessons_ledger.jsonl", "score": sc, "text": row})

    for ep in snap["recent_videos"]:
        blob = json.dumps(ep, ensure_ascii=False)
        sc = _score_text(blob)
        if sc > 0:
            hits.append({"source": "videos_journal.jsonl", "score": sc, "text": ep})

    hits.sort(key=lambda x: -x["score"])
    return {"query": query, "count": len(hits[:limit]), "hits": hits[:limit]}


def _run_git(repo_dir: Path, args: list[str], timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(["git", "-C", str(repo_dir), *args], capture_output=True, text=True, timeout=timeout, env=env)


def sync_memory_with_git(
    *,
    action: str = "status",
    message: str = "",
    repo_dir: Path | str | None = None,
    remote: str = "origin",
    branch: str = "main",
) -> dict:
    """Safely pull or commit+push ONLY memory/** & registry/** with '[skip ci]' (zero VERSION bump)."""
    rdir = Path(repo_dir) if repo_dir else DEFAULT_REPO_ROOT
    act = str(action or "status").strip().lower()
    if not (rdir / ".git").exists():
        return {"ok": False, "reason": "not_a_git_repo", "repo_dir": str(rdir)}

    if act == "status":
        st = _run_git(rdir, ["status", "--short", "--", "memory", "registry"])
        return {
            "ok": st.returncode == 0,
            "action": "status",
            "dirty_memory_files": [ln.strip() for ln in st.stdout.splitlines() if ln.strip()],
        }

    if act == "pull":
        res = _run_git(rdir, ["pull", "--rebase", "--autostash", remote, branch])
        return {
            "ok": res.returncode == 0,
            "action": "pull",
            "stdout": res.stdout.strip(),
            "stderr": res.stderr.strip(),
        }

    if act == "push":
        st = _run_git(rdir, ["status", "--short", "--", "memory", "registry"])
        dirty = [ln.strip() for ln in st.stdout.splitlines() if ln.strip()]
        if not dirty:
            return {"ok": True, "action": "push", "committed": False, "pushed": False, "reason": "nothing_to_commit"}

        add_paths = [p for p in ("memory", "registry") if (rdir / p).exists()]
        add_res = _run_git(rdir, ["add", "--", *add_paths])
        if add_res.returncode != 0:
            return {"ok": False, "action": "push", "error": add_res.stderr.strip()}

        diff_res = _run_git(rdir, ["diff", "--cached", "--", *add_paths])
        if _SECRET_LEAK_RE.search(diff_res.stdout):
            _run_git(rdir, ["reset", "HEAD", "--", *add_paths])
            raise RuntimeError("[MEMORY_SECRET_GUARD] Blocked commit: detected credential pattern in staged memory diff!")

        raw_msg = str(message or "update channel memory & video learnings").strip()
        if not raw_msg.startswith("chore(memory):"):
            raw_msg = f"chore(memory): {raw_msg}"
        if "[skip ci]" not in raw_msg:
            raw_msg = f"{raw_msg} [skip ci]"

        commit_res = _run_git(rdir, ["commit", "-m", raw_msg])
        if commit_res.returncode != 0:
            return {"ok": False, "action": "push", "error": (commit_res.stderr or commit_res.stdout).strip()}

        push_res = _run_git(rdir, ["push", remote, branch])
        if push_res.returncode != 0:
            ls_res = _run_git(rdir, ["ls-remote", "--heads", remote, branch])
            if ls_res.returncode == 0 and ls_res.stdout.strip():
                rebase_res = _run_git(rdir, ["pull", "--rebase", "--autostash", remote, branch])
                if rebase_res.returncode == 0:
                    push_res = _run_git(rdir, ["push", remote, branch])
        sha_res = _run_git(rdir, ["rev-parse", "--short", "HEAD"])
        return {
            "ok": push_res.returncode == 0,
            "action": "push",
            "committed": True,
            "pushed": push_res.returncode == 0,
            "commit_sha": sha_res.stdout.strip() if sha_res.returncode == 0 else None,
            "commit_message": raw_msg,
            "stdout": push_res.stdout.strip(),
            "stderr": push_res.stderr.strip(),
        }

    raise ValueError(f"Unsupported sync_memory_with_git action: '{act}'. Use status, pull, or push.")


def reflect_and_persist_memory(
    *,
    video: dict | None = None,
    lesson: dict | None = None,
    memory_note: dict | None = None,
    strategy_text: str = "",
    push_git: bool = False,
    commit_message: str = "",
    memory_dir: Path | str | None = None,
    repo_dir: Path | str | None = None,
) -> dict:
    """Single closed-loop post-publish/post-analytics reflection hook (optionally auto-pushes [skip ci])."""
    out: dict[str, Any] = {"ok": True, "actions": []}
    if isinstance(video, dict) and video:
        out["video"] = record_video_journal(video, memory_dir=memory_dir)
        out["actions"].append("video_recorded")
    if isinstance(lesson, dict) and lesson:
        out["lesson"] = append_or_update_lesson(
            rule_id=lesson.get("rule_id", ""),
            domain=lesson.get("domain", "general"),
            rule=lesson.get("rule", ""),
            why=lesson.get("why", ""),
            fix=lesson.get("fix", ""),
            status=lesson.get("status", "active"),
            memory_dir=memory_dir,
        )
        out["actions"].append("lesson_upserted")
    if isinstance(memory_note, dict) and memory_note:
        out["memory_note"] = upsert_memory_note(
            target=memory_note.get("target", "channel"),
            action=memory_note.get("action", "add"),
            content=memory_note.get("content", ""),
            old_text=memory_note.get("old_text", ""),
            memory_dir=memory_dir,
        )
        out["actions"].append("memory_note_updated")
    if strategy_text and str(strategy_text).strip():
        out["strategy"] = upsert_memory_note(target="strategy", content=strategy_text, memory_dir=memory_dir)
        out["actions"].append("strategy_updated")
    if push_git:
        out["git_sync"] = sync_memory_with_git(
            action="push",
            message=commit_message or "reflect video & analytics learnings",
            repo_dir=repo_dir,
        )
        out["ok"] = bool(out["git_sync"].get("ok"))
        out["actions"].append("git_pushed" if out["ok"] else "git_push_failed")
    return out
