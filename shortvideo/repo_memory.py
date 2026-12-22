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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .zernio_security import redact_secrets

DEFAULT_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MEMORY_DIR = DEFAULT_REPO_ROOT / "memory"
_IST = timezone(timedelta(hours=5, minutes=30))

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


def now_ist_iso() -> str:
    """Return current Asia/Kolkata (+05:30) timestamp in ISO-8601 seconds resolution."""
    return datetime.now(_IST).replace(microsecond=0).isoformat()


def _parse_iso_dt(ts: str | None) -> datetime | None:
    raw = str(ts or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def to_ist_iso(ts: str | None) -> str | None:
    """Convert an ISO timestamp string to Asia/Kolkata (+05:30) ISO format."""
    dt = _parse_iso_dt(ts)
    if dt is None:
        return None
    return dt.astimezone(_IST).replace(microsecond=0).isoformat()


def allow_live_repo_memory(memory_dir: Path | str | None = None) -> bool:
    """Guard default repo memory against isolated/mock test env writes unless memory_dir is explicit."""
    if memory_dir is not None:
        return True
    return not (
        os.environ.get("SHORTVIDEO_DISABLE_REPO_MIRROR") == "1"
        or os.environ.get("SHORTVIDEO_VAULT_DIR")
        or os.environ.get("SHORTVIDEO_CONFIG_DIR")
        or os.environ.get("ZERNIO_TEST_ORIGIN")
    )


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
    snapshots = _read_jsonl(mdir / "analytics_snapshots.jsonl")
    seo_changes = _read_jsonl(mdir / "seo_changes.jsonl")
    fix_eval = evaluate_repo_fix_need(memory_dir=mdir)

    return {
        "memory_dir": str(mdir),
        "loaded_at_ist": now_ist_iso(),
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
        "analytics_snapshots_total": len(snapshots),
        "recent_analytics_snapshots": snapshots[-max(5, int(recent_videos)):],
        "seo_changes_total": len(seo_changes),
        "recent_seo_changes": seo_changes[-max(5, int(recent_videos)):],
        "repo_fix_evaluation": fix_eval,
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
    fix_needed = int(target_row.get("hits") or 1) >= 2 and target_row.get("status", "active") == "active"
    return {
        "saved": True,
        "updated_existing": updated,
        "lesson": target_row,
        "total_lessons": len(rows),
        "repo_fix_recommended": fix_needed,
        "ask_owner_prompt": (
            f"Lesson '{rid}' {target_row['hits']}x baar repeat hui hai ({clean_rule}). "
            "Owner se poochhein: Kya main ShortVideo repository mein iska code/pipeline fix apply kar doon?"
            if fix_needed
            else None
        ),
    }


def record_video_journal(entry: dict, memory_dir: Path | str | None = None) -> dict:
    """Append or update an video performance & learning entry (deduped by canonical_key) with IST timestamps."""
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
    clean_entry["recorded_at_ist"] = clean_entry.get("recorded_at_ist") or to_ist_iso(clean_entry["recorded_at"]) or now_ist_iso()
    if clean_entry.get("published_at") and not clean_entry.get("published_at_ist"):
        pub_ist = to_ist_iso(str(clean_entry["published_at"]))
        if pub_ist:
            clean_entry["published_at_ist"] = pub_ist
    if clean_entry.get("rendered_at") and not clean_entry.get("rendered_at_ist"):
        ren_ist = to_ist_iso(str(clean_entry["rendered_at"]))
        if ren_ist:
            clean_entry["rendered_at_ist"] = ren_ist

    updated = False
    for idx, cur in enumerate(rows):
        if cur.get("canonical_key") == ck:
            merged = dict(cur)
            for list_key in ("title_history", "seo_edit_history"):
                if isinstance(cur.get(list_key), list) and isinstance(clean_entry.get(list_key), list):
                    clean_entry[list_key] = list(cur[list_key]) + [
                        x for x in clean_entry[list_key] if x not in cur[list_key]
                    ]
            if isinstance(cur.get("platform_ids"), dict) and isinstance(clean_entry.get("platform_ids"), dict):
                clean_entry["platform_ids"] = {**cur["platform_ids"], **clean_entry["platform_ids"]}
            if isinstance(cur.get("platform_urls"), dict) and isinstance(clean_entry.get("platform_urls"), dict):
                clean_entry["platform_urls"] = {**cur["platform_urls"], **clean_entry["platform_urls"]}
            merged.update(clean_entry)
            rows[idx] = merged
            clean_entry = merged
            updated = True
            break
    if not updated:
        rows.append(clean_entry)

    _write_jsonl(path, rows)
    return {"saved": True, "updated_existing": updated, "video": clean_entry, "total_videos": len(rows)}


_METRIC_NUMERIC_KEYS = (
    "views",
    "likes",
    "comments",
    "shares",
    "saves",
    "reach",
    "impressions",
    "clicks",
    "avg_watch_time_sec",
    "retention_end_pct",
)


def _extract_numeric_metrics(raw: dict | None) -> dict[str, float | int]:
    if not isinstance(raw, dict):
        return {}
    nested = raw.get("metrics") if isinstance(raw.get("metrics"), dict) else raw
    aliases = {
        "views": ("views", "videoViews", "plays", "viewCount"),
        "likes": ("likes", "likeCount"),
        "comments": ("comments", "commentCount"),
        "shares": ("shares", "shareCount"),
        "saves": ("saves", "saved", "saveCount"),
        "reach": ("reach", "uniqueReach"),
        "impressions": ("impressions",),
        "clicks": ("clicks", "linkClicks"),
        "avg_watch_time_sec": ("avg_watch_time_sec", "avgWatchTimeSec", "avgWatchTime", "averageViewDuration"),
        "retention_end_pct": ("retention_end_pct", "end_pct", "retentionEndPct"),
    }
    out: dict[str, float | int] = {}
    for canonical, cands in aliases.items():
        for src in (nested, raw):
            found = False
            for k in cands:
                if k in src and src[k] is not None and not isinstance(src[k], (bool, dict, list)):
                    try:
                        val = float(src[k])
                    except Exception:
                        continue
                    out[canonical] = int(round(val)) if canonical not in ("avg_watch_time_sec", "retention_end_pct") and val.is_integer() else round(val, 3)
                    found = True
                    break
            if found:
                break
    return out


def _resolve_video_identity(
    *,
    canonical_key: str = "",
    post_id: str = "",
    platform_post_id: str = "",
    title: str = "",
    memory_dir: Path | str | None = None,
) -> dict[str, Any]:
    mdir = _resolve_mem_dir(memory_dir)
    videos = _read_jsonl(mdir / "videos_journal.jsonl")
    # Also scan published_videos.json when operating on repo default memory dir
    if memory_dir is None:
        reg_path = DEFAULT_REPO_ROOT / "registry" / "published_videos.json"
        if reg_path.exists():
            try:
                reg = json.loads(reg_path.read_text(encoding="utf-8"))
                seen = {v.get("canonical_key") for v in videos if v.get("canonical_key")}
                for rv in reg.get("videos") or []:
                    if isinstance(rv, dict) and rv.get("canonical_key") not in seen:
                        videos.append(rv)
            except Exception:
                pass

    ck_clean = str(canonical_key or "").strip()
    pid_clean = str(post_id or "").strip()
    ppid_clean = str(platform_post_id or "").strip()
    title_low = str(title or "").strip().lower()

    matched: dict | None = None
    for v in videos:
        if ck_clean and v.get("canonical_key") == ck_clean:
            matched = v
            break
        pids = v.get("platform_ids") or {}
        purls = v.get("platform_urls") or {}
        if ppid_clean and (
            ppid_clean in {str(val) for val in pids.values() if val}
            or any(ppid_clean in str(u) for u in purls.values() if u)
        ):
            matched = v
            break
        if pid_clean and (pid_clean == str(v.get("zernio_post_id") or "") or pid_clean in str(v.get("notes") or "")):
            matched = v
            break
    if matched is None and title_low and len(title_low) >= 6:
        for v in videos:
            vt = str(v.get("title_yt") or v.get("title") or "").lower()
            if vt and (title_low[:24] in vt or vt[:24] in title_low):
                matched = v
                break

    if matched:
        pub_at = matched.get("published_at") or matched.get("rendered_at")
        return {
            "canonical_key": matched.get("canonical_key") or ck_clean,
            "title": str(title or matched.get("title_yt") or matched.get("title") or matched.get("topic") or "").strip(),
            "published_at": pub_at,
            "published_at_ist": to_ist_iso(pub_at) if pub_at else None,
        }
    return {
        "canonical_key": ck_clean or (f"post_{ppid_clean or pid_clean}" if (ppid_clean or pid_clean) else ""),
        "title": str(title or "").strip(),
        "published_at": None,
        "published_at_ist": None,
    }


def _snapshot_matches_target(
    row: dict,
    *,
    canonical_key: str = "",
    post_id: str = "",
    platform_post_id: str = "",
    platform: str = "",
) -> bool:
    row_pl = str(row.get("platform") or "").lower()
    if platform and row_pl and row_pl != str(platform).lower():
        return False
    if platform_post_id and str(row.get("platform_post_id") or "") == str(platform_post_id):
        return True
    if post_id and str(row.get("post_id") or "") == str(post_id):
        return True
    if canonical_key and str(row.get("canonical_key") or "") == str(canonical_key):
        return True
    return False


def record_seo_change(
    *,
    canonical_key: str = "",
    platform: str = "youtube",
    post_id: str = "",
    video_id: str = "",
    before: dict | None = None,
    after: dict | None = None,
    baseline_metrics: dict | None = None,
    reason: str = "",
    changed_at_utc: str | None = None,
    memory_dir: Path | str | None = None,
) -> dict:
    """Record a timestamped (IST + UTC) SEO/metadata Before-vs-After diff + baseline metrics."""
    mdir = _resolve_mem_dir(memory_dir)
    ident = _resolve_video_identity(
        canonical_key=canonical_key,
        post_id=post_id,
        platform_post_id=video_id,
        title=str((after or {}).get("title") or (before or {}).get("title") or ""),
        memory_dir=memory_dir,
    )
    now_utc = changed_at_utc or _now_iso()
    now_ist = to_ist_iso(now_utc) or now_ist_iso()
    b_clean = _scrub_obj(dict(before or {}))
    a_clean = _scrub_obj(dict(after or {}))
    base_m = _extract_numeric_metrics(baseline_metrics)
    changed_fields = [k for k in a_clean if b_clean.get(k) != a_clean.get(k)]

    entry = {
        "changed_at": now_utc,
        "changed_at_ist": now_ist,
        "canonical_key": ident["canonical_key"],
        "title": ident["title"],
        "platform": str(platform or "youtube").strip().lower(),
        "post_id": str(post_id or "").strip(),
        "video_id": str(video_id or "").strip(),
        "changed_fields": changed_fields,
        "before": b_clean,
        "after": a_clean,
        "baseline_metrics": base_m,
        "reason": _scrub_text(reason).strip(),
    }
    seo_path = mdir / "seo_changes.jsonl"
    rows = _read_jsonl(seo_path)
    rows.append(entry)
    _write_jsonl(seo_path, rows)

    if ident["canonical_key"]:
        hist_item = {
            "changed_at_ist": now_ist,
            "platform": entry["platform"],
            "changed_fields": changed_fields,
            "before_title": b_clean.get("title"),
            "after_title": a_clean.get("title"),
            "baseline_views": base_m.get("views"),
        }
        j_patch: dict[str, Any] = {
            "canonical_key": ident["canonical_key"],
            "last_seo_edit_ist": now_ist,
            "seo_edit_history": [hist_item],
        }
        if b_clean.get("title"):
            j_patch["title_history"] = [{"title": b_clean["title"], "replaced_at_ist": now_ist}]
        if a_clean.get("title"):
            j_patch["title_yt"] = str(a_clean["title"])[:100]
        record_video_journal(j_patch, memory_dir=memory_dir)

    return {"saved": True, "seo_change": entry, "total_seo_changes": len(rows)}


def record_analytics_snapshot(
    *,
    canonical_key: str = "",
    platform: str = "youtube",
    post_id: str = "",
    platform_post_id: str = "",
    title: str = "",
    action: str = "post_metrics",
    metrics: dict | None = None,
    checked_at_utc: str | None = None,
    memory_dir: Path | str | None = None,
) -> dict:
    """Append an IST-timestamped video analytics snapshot, compute delta vs previous check & post-SEO lift."""
    mdir = _resolve_mem_dir(memory_dir)
    plat = str(platform or "youtube").strip().lower()
    ident = _resolve_video_identity(
        canonical_key=canonical_key,
        post_id=post_id,
        platform_post_id=platform_post_id,
        title=title,
        memory_dir=memory_dir,
    )
    now_utc = checked_at_utc or _now_iso()
    now_dt = _parse_iso_dt(now_utc) or datetime.now(timezone.utc)
    now_ist = now_dt.astimezone(_IST).replace(microsecond=0).isoformat()
    norm_m = _extract_numeric_metrics(metrics)

    hours_since_pub: float | None = None
    pub_dt = _parse_iso_dt(ident.get("published_at"))
    if pub_dt is not None:
        hours_since_pub = round(max(0.0, (now_dt - pub_dt).total_seconds() / 3600.0), 2)

    snap_path = mdir / "analytics_snapshots.jsonl"
    snaps = _read_jsonl(snap_path)
    prev = next(
        (
            r for r in reversed(snaps)
            if _snapshot_matches_target(
                r,
                canonical_key=ident["canonical_key"],
                post_id=post_id,
                platform_post_id=platform_post_id,
                platform=plat,
            )
        ),
        None,
    )

    elapsed_hours: float | None = None
    delta: dict[str, float | int] = {}
    views_growth_pct: float | None = None
    if prev is not None:
        prev_dt = _parse_iso_dt(prev.get("checked_at"))
        if prev_dt is not None:
            elapsed_hours = round(max(0.0, (now_dt - prev_dt).total_seconds() / 3600.0), 2)
        prev_m = prev.get("metrics") or {}
        for k in _METRIC_NUMERIC_KEYS:
            if k in norm_m and k in prev_m:
                diff = float(norm_m[k]) - float(prev_m[k])
                delta[k] = int(round(diff)) if isinstance(norm_m[k], int) and isinstance(prev_m[k], int) else round(diff, 3)
        if "views" in prev_m and float(prev_m["views"]) > 0 and "views" in delta:
            views_growth_pct = round((float(delta["views"]) / float(prev_m["views"])) * 100.0, 2)

    # Check if an SEO edit occurred earlier on this video/platform to measure 8-12h lift automatically
    seo_rows = _read_jsonl(mdir / "seo_changes.jsonl")
    matching_seo = [
        s for s in seo_rows
        if str(s.get("platform") or "").lower() == plat
        and (
            (ident["canonical_key"] and s.get("canonical_key") == ident["canonical_key"])
            or (platform_post_id and s.get("video_id") == platform_post_id)
            or (post_id and s.get("post_id") == post_id)
        )
    ]
    seo_impact: dict[str, Any] | None = None
    if matching_seo and "views" in norm_m:
        latest_seo = matching_seo[-1]
        seo_dt = _parse_iso_dt(latest_seo.get("changed_at"))
        if seo_dt is not None and now_dt >= seo_dt:
            hrs_after = round((now_dt - seo_dt).total_seconds() / 3600.0, 2)
            base_views = (latest_seo.get("baseline_metrics") or {}).get("views")
            gain = None
            lift_pct = None
            verdict = "TOO_EARLY"
            if base_views is not None:
                gain = round(float(norm_m["views"]) - float(base_views), 2)
                if float(base_views) > 0:
                    lift_pct = round((gain / float(base_views)) * 100.0, 2)
                if hrs_after >= 3.0:
                    if (lift_pct is not None and lift_pct >= 25.0) or gain >= 200:
                        verdict = "IMPROVED"
                    elif lift_pct is not None and lift_pct >= 5.0:
                        verdict = "EARLY_LIFT"
                    else:
                        verdict = "FLAT"
            seo_impact = {
                "seo_changed_at_ist": latest_seo.get("changed_at_ist"),
                "hours_since_seo_edit": hrs_after,
                "changed_fields": latest_seo.get("changed_fields") or [],
                "views_before_seo_edit": base_views,
                "views_now": norm_m.get("views"),
                "views_gain_since_seo_edit": gain,
                "views_lift_pct_since_seo_edit": lift_pct,
                "verdict": verdict,
            }

    entry = {
        "checked_at": now_utc,
        "checked_at_ist": now_ist,
        "canonical_key": ident["canonical_key"],
        "title": ident["title"],
        "platform": plat,
        "post_id": str(post_id or "").strip(),
        "platform_post_id": str(platform_post_id or "").strip(),
        "action": str(action or "post_metrics"),
        "published_at_ist": ident.get("published_at_ist"),
        "hours_since_publish": hours_since_pub,
        "metrics": norm_m,
        "previous_checked_at_ist": prev.get("checked_at_ist") if prev else None,
        "elapsed_hours": elapsed_hours,
        "delta_vs_previous": delta,
        "views_growth_pct": views_growth_pct,
        "seo_impact": seo_impact,
    }
    snaps.append(entry)
    _write_jsonl(snap_path, snaps)

    # Auto-learn from post-SEO 6h+ outcome so future chats know what worked or failed
    if seo_impact and float(seo_impact.get("hours_since_seo_edit") or 0.0) >= 6.0 and seo_impact["verdict"] in ("FLAT", "IMPROVED"):
        try:
            ck_slug = re.sub(r"[^a-z0-9]+", "-", str(ident["canonical_key"] or plat).lower()).strip("-")[:24]
            if seo_impact["verdict"] == "FLAT":
                append_or_update_lesson(
                    rule_id=f"seo-flat-{ck_slug}",
                    domain="seo_learning",
                    rule=f"Metadata/SEO tweak on '{ident['title'] or ck_slug}' yielded flat {seo_impact.get('views_lift_pct_since_seo_edit')}% lift after {seo_impact['hours_since_seo_edit']}h — problem is likely in video retention/hook/LRA rather than title alone.",
                    why=f"Verified at {now_ist}: baseline {seo_impact.get('views_before_seo_edit')} -> {norm_m.get('views')} views post-SEO ({', '.join(seo_impact.get('changed_fields') or [])}).",
                    fix="Inspect Scene-1 hook, 12-25s drop-off, and audio LRA before expecting metadata alone to rescue distribution.",
                    memory_dir=memory_dir,
                )
            else:
                append_or_update_lesson(
                    rule_id=f"seo-win-{ck_slug}",
                    domain="seo_learning",
                    rule=f"SEO update ({', '.join(seo_impact.get('changed_fields') or ['title'])}) lifted '{ident['title'] or ck_slug}' by +{seo_impact.get('views_gain_since_seo_edit')} views ({seo_impact.get('views_lift_pct_since_seo_edit')}%) within {seo_impact['hours_since_seo_edit']}h.",
                    why=f"Measured post-SEO delta at {now_ist} IST.",
                    fix="Keep this keyword-first, subject-preserving metadata structure.",
                    memory_dir=memory_dir,
                )
        except Exception:
            pass

    if ident["canonical_key"]:
        record_video_journal(
            {
                "canonical_key": ident["canonical_key"],
                "last_analytics_ist": now_ist,
                "latest_metrics": norm_m,
            },
            memory_dir=memory_dir,
        )

    fix_eval = evaluate_repo_fix_need(memory_dir=memory_dir)
    return {
        "saved": True,
        "snapshot": entry,
        "total_snapshots": len(snaps),
        **fix_eval,
    }


def evaluate_repo_fix_need(memory_dir: Path | str | None = None) -> dict[str, Any]:
    """Detect repeated mistakes, flat post-SEO results, or recurring drop-offs needing owner repo-fix approval."""
    mdir = _resolve_mem_dir(memory_dir)
    lessons = [x for x in _read_jsonl(mdir / "lessons_ledger.jsonl") if x.get("status", "active") == "active"]
    snaps = _read_jsonl(mdir / "analytics_snapshots.jsonl")

    alerts: list[dict[str, Any]] = []
    for lsn in lessons:
        if int(lsn.get("hits") or 1) >= 2:
            alerts.append({
                "type": "repeated_lesson_mistake",
                "rule_id": lsn.get("rule_id"),
                "hits": int(lsn.get("hits") or 1),
                "reason": lsn.get("rule"),
                "suggested_fix": lsn.get("fix"),
            })

    # Inspect latest snapshot per video for flat SEO or recurring weak retention / stall
    latest_by_vid: dict[str, dict] = {}
    for s in snaps:
        k = f"{s.get('canonical_key') or s.get('platform_post_id') or s.get('post_id')}:{s.get('platform')}"
        latest_by_vid[k] = s

    low_ret_vids: list[str] = []
    stalled_vids: list[str] = []
    for s in latest_by_vid.values():
        si = s.get("seo_impact") or {}
        if si.get("verdict") == "FLAT" and float(si.get("hours_since_seo_edit") or 0.0) >= 6.0:
            alerts.append({
                "type": "seo_edit_no_lift",
                "video": s.get("canonical_key") or s.get("platform_post_id"),
                "platform": s.get("platform"),
                "hours_since_seo_edit": si.get("hours_since_seo_edit"),
                "reason": f"Post-SEO lift stayed flat ({si.get('views_lift_pct_since_seo_edit')}%) after {si.get('hours_since_seo_edit')}h; hook/audio/pacing audit recommended.",
            })
        m = s.get("metrics") or {}
        ret_end = m.get("retention_end_pct")
        if ret_end is not None and float(ret_end) < 50.0:
            low_ret_vids.append(str(s.get("canonical_key") or s.get("platform_post_id")))
        hrs_pub = s.get("hours_since_publish")
        views_v = m.get("views")
        if hrs_pub is not None and float(hrs_pub) >= 8.0 and views_v is not None and float(views_v) < 200:
            stalled_vids.append(str(s.get("canonical_key") or s.get("platform_post_id")))

    if len(low_ret_vids) >= 2:
        alerts.append({
            "type": "recurring_low_retention",
            "videos": low_ret_vids[-5:],
            "reason": f"{len(low_ret_vids)} videos showed end retention < 50%.",
        })
    if len(stalled_vids) >= 2:
        alerts.append({
            "type": "recurring_early_stall",
            "videos": stalled_vids[-5:],
            "reason": f"{len(stalled_vids)} videos stalled under 200 views >= 8h after publish.",
        })

    recommended = len(alerts) > 0
    ask_prompt = None
    if recommended:
        summary = "; ".join(str(a.get("reason") or a.get("type")) for a in alerts[:3])
        ask_prompt = (
            f"Memory pattern alert ({len(alerts)} signal): {summary}. "
            "Owner se zaroor poochhein: Kya main ShortVideo repository ko fix kar doon taaki yeh galti aage na ho?"
        )

    return {
        "repo_fix_recommended": recommended,
        "alert_count": len(alerts),
        "alerts": alerts[:10],
        "ask_owner_prompt": ask_prompt,
    }


def get_video_memory_timeline(
    *,
    query: str = "",
    canonical_key: str = "",
    post_id: str = "",
    platform_post_id: str = "",
    limit: int = 20,
    memory_dir: Path | str | None = None,
) -> dict:
    """Return full IST timeline (journal + SEO before/after edits + analytics check deltas + repo fix alerts)."""
    mdir = _resolve_mem_dir(memory_dir)
    ident = _resolve_video_identity(
        canonical_key=canonical_key,
        post_id=post_id,
        platform_post_id=platform_post_id,
        title=query,
        memory_dir=memory_dir,
    )
    ck = ident.get("canonical_key") or ""
    q_low = str(query or "").strip().lower()

    videos = _read_jsonl(mdir / "videos_journal.jsonl")
    snaps = _read_jsonl(mdir / "analytics_snapshots.jsonl")
    seos = _read_jsonl(mdir / "seo_changes.jsonl")

    def _match(row: dict) -> bool:
        if ck and row.get("canonical_key") == ck:
            return True
        if platform_post_id and (
            str(row.get("platform_post_id") or "") == str(platform_post_id)
            or str(row.get("video_id") or "") == str(platform_post_id)
        ):
            return True
        if post_id and str(row.get("post_id") or "") == str(post_id):
            return True
        if q_low and q_low in json.dumps(row, ensure_ascii=False).lower():
            return True
        return not (ck or platform_post_id or post_id or q_low)

    matched_vid = next((v for v in videos if _match(v)), None)
    matched_snaps = [s for s in snaps if _match(s)][-max(1, int(limit)):]
    matched_seos = [s for s in seos if _match(s)][-max(1, int(limit)):]
    return {
        "canonical_key": ck or None,
        "video": matched_vid,
        "seo_changes_count": len(matched_seos),
        "seo_changes": matched_seos,
        "analytics_snapshots_count": len(matched_snaps),
        "analytics_snapshots": matched_snaps,
        "repo_fix_evaluation": evaluate_repo_fix_need(memory_dir=memory_dir),
    }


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
