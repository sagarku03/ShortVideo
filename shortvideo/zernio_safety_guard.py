"""ShortVideo Zernio publishing safety guard, IST staggered wave scheduler & private publish ledger."""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .zernio_security import DEFAULT_VAULT_DIR

_IST = timezone(timedelta(hours=5, minutes=30))
_DEFAULT_WIN_START = "08:30"
_DEFAULT_WIN_END = "22:00"
_YT_RECOMMENDED_MIN_SPACING_MIN = 240
_SENSITIVE_RE = re.compile(
    r"\b(suicide|self[\s-]?harm|porn|nude|xxx|terrorist|bomb\s*making|kill\s*yourself|child\s*abuse)\b",
    re.IGNORECASE,
)


def _get_config_dir(vault_dir: Path | str | None = None) -> Path:
    if vault_dir is not None:
        return Path(vault_dir).expanduser().resolve()
    env_dir = os.environ.get("SHORTVIDEO_VAULT_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return DEFAULT_VAULT_DIR.resolve()


def _parse_hhmm_to_min(hhmm: str, fallback_min: int = 480) -> int:
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(hhmm or "").strip())
    if not m:
        return fallback_min
    return max(0, min(1439, int(m.group(1)) * 60 + int(m.group(2))))


def _minutes_to_hhmm(total_min: int) -> str:
    clamped = max(0, min(1439, round(total_min)))
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def _nudge_off_round_tick(minute: int) -> int:
    if (minute % 15) != 0:
        return minute
    shift = random.choice((-1, 1)) * random.randint(1, 4)
    return minute + shift


def generate_human_daily_slots_ist(
    *,
    target_count: int = 3,
    min_gap_minutes: int = 240,
    window_start_ist: str = _DEFAULT_WIN_START,
    window_end_ist: str = _DEFAULT_WIN_END,
) -> list[str]:
    """Generate randomized, non-uniform IST slots inside window while respecting min_gap_minutes."""
    count = max(1, min(25, int(target_count or 3)))
    min_gap = max(15, min(360, int(min_gap_minutes or 240)))
    start_min = _parse_hhmm_to_min(window_start_ist, 510) + 4
    end_min = max(start_min + min_gap, _parse_hhmm_to_min(window_end_ist, 1320) - 4)
    span = end_min - start_min

    # Guarantee 1 Morning + 1 Afternoon + 1 Evening Prime wave when publishing 3 Shorts/Reels/day
    if count == 1:
        morning_count, afternoon_count, evening_count = 0, 1, 0
    elif count == 2:
        morning_count, afternoon_count, evening_count = 1, 0, 1
    elif count == 3:
        morning_count, afternoon_count, evening_count = 1, 1, 1
    else:
        evening_count = max(1, round(count * 0.45))
        afternoon_count = max(1, round(count * 0.3))
        morning_count = max(0, count - evening_count - afternoon_count)

    # Evenly partitioned wave windows with >=min_gap headroom for every slot
    m_end = start_min + round(span * 0.32)
    a_start = max(start_min + round(span * 0.34), (start_min + min_gap) if morning_count else start_min)
    a_end = start_min + round(span * 0.66)
    e_start = max(start_min + round(span * 0.68), a_start + (min_gap if afternoon_count else 0))

    waves = [
        {"name": "morning", "start": start_min, "end": max(start_min + 20, m_end), "slots": morning_count},
        {"name": "afternoon", "start": a_start, "end": max(a_start + 20, a_end), "slots": afternoon_count},
        {"name": "evening_prime", "start": e_start, "end": max(e_start + 20, end_min), "slots": evening_count},
    ]

    total_target = sum(w["slots"] for w in waves)
    generated: list[dict[str, Any]] = []
    for w in waves:
        if w["slots"] <= 0:
            continue
        w_span = max(20, w["end"] - w["start"])
        step = w_span / float(w["slots"])
        for i in range(w["slots"]):
            rem_after = total_target - len(generated) - 1
            max_allowed = end_min - rem_after * min_gap if min_gap * total_target <= span else end_min
            min_allowed = (generated[-1]["minute"] + min_gap) if generated else start_min
            center = w["start"] + step * (i + 0.5)
            jitter_span = max(4, min(25, int(step * 0.28)))
            cand = _nudge_off_round_tick(round(center + random.randint(-jitter_span, jitter_span)))
            cand = max(min_allowed, min(max(min_allowed, max_allowed), cand))
            if cand <= end_min:
                generated.append({"minute": cand, "hhmm": _minutes_to_hhmm(cand)})

    guard = 0
    while len(generated) < count and guard < 240:
        guard += 1
        cand = _nudge_off_round_tick(start_min + random.randint(0, max(1, span)))
        if start_min <= cand <= end_min and all(abs(g["minute"] - cand) >= min_gap for g in generated):
            generated.append({"minute": cand, "hhmm": _minutes_to_hhmm(cand)})
            generated.sort(key=lambda g: g["minute"])

    generated.sort(key=lambda g: g["minute"])
    return [g["hhmm"] for g in generated[:count]]


DEFAULT_GUARD_CONFIG: dict[str, Any] = {
    "handle": "@SochWhatIf",
    "timezone": "Asia/Kolkata",
    "dailyTarget": 3,
    "minGapMinutes": 240,
    "windowStartIst": _DEFAULT_WIN_START,
    "windowEndIst": _DEFAULT_WIN_END,
    "humanRandomScheduling": True,
    "duplicateWindowDays": 14,
    "trialAfterPostIndex": 4,
    "maxTrialReelsPerDay": 3,
}


def _ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _read_json_private(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def _write_json_private(path: Path, data: Any) -> None:
    _ensure_private_dir(path.parent)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _parse_iso_dt(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not value:
        return None
    txt = str(value).strip()
    if txt.endswith("Z"):
        txt = txt[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(txt)
        return dt if dt.tzinfo else dt.replace(tzinfo=_IST)
    except ValueError:
        return None


def get_ist_date_key(dt_input: datetime | str | None = None) -> str:
    """Return YYYY-MM-DD in Asia/Kolkata (+05:30)."""
    dt = _parse_iso_dt(dt_input) or datetime.now(timezone.utc)
    return dt.astimezone(_IST).strftime("%Y-%m-%d")


def build_ist_slot_iso(date_ymd: str, hhmm: str) -> str:
    """Build ISO 8601 +05:30 timestamp for a YYYY-MM-DD and HH:MM pair."""
    h, m = 9, 0
    parts = str(hhmm or "09:00").split(":")
    try:
        h = max(0, min(23, int(parts[0])))
        m = max(0, min(59, int(parts[1])))
    except (IndexError, ValueError):
        pass
    return f"{date_ymd}T{h:02d}:{m:02d}:00+05:30"


def get_guard_config(vault_dir: Path | str | None = None) -> dict:
    """Load persisted ShortVideo Zernio safety-guard config merged with ShortVideo defaults."""
    cdir = _get_config_dir(vault_dir)
    stored = _read_json_private(cdir / "zernio_profile.json", {})
    if not isinstance(stored, dict):
        stored = {}
    cfg = {**DEFAULT_GUARD_CONFIG, **stored}
    has_custom = isinstance(stored.get("dailySlotsIst"), list) and len(stored["dailySlotsIst"]) > 0
    if has_custom:
        cfg["dailySlotsIst"] = list(stored["dailySlotsIst"])
    else:
        cfg["dailySlotsIst"] = generate_human_daily_slots_ist(
            target_count=int(cfg["dailyTarget"]),
            min_gap_minutes=int(cfg["minGapMinutes"]),
            window_start_ist=str(cfg["windowStartIst"]),
            window_end_ist=str(cfg["windowEndIst"]),
        )
    return cfg


def update_guard_config(patch: dict | None = None, *, vault_dir: Path | str | None = None) -> dict:
    """Persist custom daily limits, gap minutes, or IST schedule window for ShortVideo Zernio."""
    patch = patch or {}
    cdir = _get_config_dir(vault_dir)
    cur = get_guard_config(vault_dir)
    next_target = (
        max(1, min(25, int(patch["dailyTarget"])))
        if patch.get("dailyTarget") is not None
        else int(cur["dailyTarget"])
    )
    next_gap = (
        max(15, min(360, int(patch["minGapMinutes"])))
        if patch.get("minGapMinutes") is not None
        else int(cur["minGapMinutes"])
    )
    next_start = str(patch.get("windowStartIst") or cur["windowStartIst"]).strip()
    next_end = str(patch.get("windowEndIst") or cur["windowEndIst"]).strip()
    next_human = bool(patch["humanRandomScheduling"]) if "humanRandomScheduling" in patch else bool(cur["humanRandomScheduling"])

    updated = {
        **cur,
        **({"handle": str(patch["handle"]).strip()} if patch.get("handle") else {}),
        **({"timezone": str(patch["timezone"]).strip()} if patch.get("timezone") else {}),
        "dailyTarget": next_target,
        "minGapMinutes": next_gap,
        "windowStartIst": next_start,
        "windowEndIst": next_end,
        "humanRandomScheduling": next_human,
        **({"duplicateWindowDays": max(1, min(90, int(patch["duplicateWindowDays"])))} if patch.get("duplicateWindowDays") is not None else {}),
        **({"trialAfterPostIndex": max(0, min(25, int(patch["trialAfterPostIndex"])))} if patch.get("trialAfterPostIndex") is not None else {}),
        **({"maxTrialReelsPerDay": max(0, min(10, int(patch["maxTrialReelsPerDay"])))} if patch.get("maxTrialReelsPerDay") is not None else {}),
        "updatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    if isinstance(patch.get("dailySlotsIst"), list) and patch["dailySlotsIst"]:
        updated["dailySlotsIst"] = [str(s).strip() for s in patch["dailySlotsIst"] if str(s).strip()]
    elif next_human and any(k in patch for k in ("dailyTarget", "minGapMinutes", "windowStartIst", "windowEndIst", "humanRandomScheduling")):
        updated["dailySlotsIst"] = []

    _write_json_private(cdir / "zernio_profile.json", updated)
    return get_guard_config(vault_dir)


def _load_ledger(vault_dir: Path | str | None = None) -> list[dict]:
    cdir = _get_config_dir(vault_dir)
    data = _read_json_private(cdir / "zernio_publish_ledger.json", {"entries": []})
    entries = data.get("entries") if isinstance(data, dict) else []
    return list(entries) if isinstance(entries, list) else []


def _save_ledger(entries: list[dict], vault_dir: Path | str | None = None) -> None:
    cdir = _get_config_dir(vault_dir)
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    pruned = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        dt = _parse_iso_dt(e.get("targetTimeIso") or e.get("createdAt"))
        if dt is not None and dt >= cutoff:
            pruned.append(e)
    _write_json_private(cdir / "zernio_publish_ledger.json", {"entries": pruned})


def compute_content_fingerprints(
    *,
    media_path: str | Path | None = None,
    media_url: str | None = None,
    content: str = "",
) -> dict[str, str | None]:
    """Compute constant-time head+tail media fingerprint and normalized caption hash."""
    norm_cap = re.sub(r"\s+", " ", str(content or "").lower()).strip()
    cap_hash = hashlib.sha256(norm_cap.encode("utf-8")).hexdigest()[:16] if norm_cap else None

    media_hash = None
    if media_path and Path(media_path).exists():
        p = Path(media_path)
        size = p.stat().st_size
        with open(p, "rb") as fh:
            if size > 131072:
                head = fh.read(65536)
                fh.seek(-65536, os.SEEK_END)
                tail = fh.read(65536)
                sample = head + tail
            else:
                sample = fh.read()
        h = hashlib.sha256()
        h.update(f"{size}:".encode("ascii"))
        h.update(sample)
        media_hash = h.hexdigest()[:16]
    elif media_url:
        media_hash = hashlib.sha256(str(media_url).strip().encode("utf-8")).hexdigest()[:16]

    return {"captionHash": cap_hash, "mediaHash": media_hash}


def record_publish_attempt(
    *,
    post_id: str | None = None,
    status: str = "scheduled",
    target_time_iso: str | None = None,
    media_hash: str | None = None,
    caption_hash: str | None = None,
    media_path: str | None = None,
    song_name: str | None = None,
    is_trial: bool = False,
    platform: str = "instagram",
    platforms: list[str] | None = None,
    vault_dir: Path | str | None = None,
) -> dict:
    """Append a publish/schedule entry to the private Zernio safety ledger."""
    t_iso = target_time_iso or datetime.now(_IST).replace(microsecond=0).isoformat()
    entry = {
        "postId": post_id,
        "status": status,
        "platform": platform,
        "platforms": platforms or [platform],
        "targetTimeIso": t_iso,
        "dateIst": get_ist_date_key(t_iso),
        "mediaHash": media_hash,
        "captionHash": caption_hash,
        "mediaPath": str(media_path) if media_path else None,
        "songName": song_name,
        "isTrial": bool(is_trial),
        "createdAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    entries = _load_ledger(vault_dir)
    entries.append(entry)
    _save_ledger(entries, vault_dir)
    return entry


def get_ledger_stats_today(date_ist: str | None = None, *, vault_dir: Path | str | None = None) -> dict:
    """Summarize today's active Zernio quota usage."""
    cfg = get_guard_config(vault_dir)
    d_key = date_ist or get_ist_date_key()
    today_entries = [
        e for e in _load_ledger(vault_dir)
        if e.get("dateIst") == d_key and e.get("status") not in ("cancelled", "failed")
    ]
    return {
        "dateIst": d_key,
        "usedToday": len(today_entries),
        "dailyTarget": cfg["dailyTarget"],
        "remainingToday": max(0, int(cfg["dailyTarget"]) - len(today_entries)),
        "entries": today_entries,
    }


def _merge_distinct_timestamps_ms(ledger_ms: list[int], external_ms: list[int]) -> list[int]:
    merged = list(ledger_ms)
    for ext in external_ms:
        if not any(abs(lm - ext) < 120_000 for lm in merged):
            merged.append(ext)
    return merged


def compute_daily_slots_plan(
    *,
    external_scheduled_isos: list[str] | None = None,
    daily_target: int | None = None,
    min_gap_minutes: int | None = None,
    desired_count: int | None = None,
    now_dt: datetime | None = None,
    vault_dir: Path | str | None = None,
) -> dict:
    """Compute available IST slots for today & tomorrow respecting min_gap_minutes & existing queue."""
    cfg = get_guard_config(vault_dir)
    target = int(daily_target if daily_target is not None else cfg["dailyTarget"])
    min_gap = max(15, int(min_gap_minutes if min_gap_minutes is not None else cfg["minGapMinutes"]))
    gap_ms = min_gap * 60_000
    slots = list(cfg["dailySlotsIst"][: max(target, len(cfg["dailySlotsIst"]))])

    ledger = [e for e in _load_ledger(vault_dir) if e.get("status") not in ("cancelled", "failed")]

    def _to_ms(dt_val: Any) -> int | None:
        dt = _parse_iso_dt(dt_val)
        return int(dt.timestamp() * 1000) if dt else None

    l_ms = [m for m in (_to_ms(e.get("targetTimeIso")) for e in ledger) if m is not None]
    e_ms = [m for m in (_to_ms(iso) for iso in (external_scheduled_isos or [])) if m is not None]
    occupied_ms = _merge_distinct_timestamps_ms(l_ms, e_ms)

    now = now_dt or datetime.now(timezone.utc)
    today_ymd = get_ist_date_key(now)
    tomorrow_ymd = get_ist_date_key(now + timedelta(days=1))
    min_lead_ms = int(now.timestamp() * 1000) + 10 * 60_000

    def _is_free(slot_ms: int, extra: list[int] | None = None) -> bool:
        return all(abs(slot_ms - occ) >= gap_ms for occ in occupied_ms) and all(
            abs(slot_ms - occ) >= gap_ms for occ in (extra or [])
        )

    today_used = sum(1 for ms in occupied_ms if get_ist_date_key(datetime.fromtimestamp(ms / 1000.0, timezone.utc)) == today_ymd)
    trial_today = sum(1 for e in ledger if e.get("dateIst") == today_ymd and e.get("isTrial"))
    rem_today = max(0, target - today_used)

    win_start_min = _parse_hhmm_to_min(cfg["windowStartIst"], 480) + 4
    win_end_min = _parse_hhmm_to_min(cfg["windowEndIst"], 1320) - 4
    end_win_ms = _to_ms(build_ist_slot_iso(today_ymd, _minutes_to_hhmm(win_end_min))) or min_lead_ms

    avail_today: list[str] = []
    for hhmm in slots:
        iso = build_ist_slot_iso(today_ymd, hhmm)
        ms = _to_ms(iso)
        if ms is not None and min_lead_ms <= ms <= end_win_ms and _is_free(ms):
            avail_today.append(iso)

    if len(avail_today) < rem_today and min_lead_ms <= end_win_ms:
        cur_ms = min_lead_ms
        while len(avail_today) < rem_today and cur_ms <= end_win_ms:
            placed_ms = [m for m in (_to_ms(x) for x in avail_today) if m is not None]
            if _is_free(cur_ms, placed_ms):
                ist_dt = datetime.fromtimestamp(cur_ms / 1000.0, tz=_IST)
                cur_m = ist_dt.hour * 60 + ist_dt.minute
                nudged = min(win_end_min, max(win_start_min, _nudge_off_round_tick(cur_m)))
                iso = build_ist_slot_iso(today_ymd, _minutes_to_hhmm(nudged))
                iso_ms = _to_ms(iso)
                if iso_ms is not None and min_lead_ms <= iso_ms <= end_win_ms and _is_free(iso_ms, placed_ms):
                    avail_today.append(iso)
                    cur_ms = iso_ms + gap_ms + random.randint(4, 18) * 60_000
                    continue
            cur_ms += random.randint(5, 13) * 60_000

    avail_today.sort(key=lambda x: _to_ms(x) or 0)
    wanted = max(0, min(rem_today, int(desired_count))) if desired_count is not None else rem_today
    selected_today = avail_today[:wanted] if wanted > 0 else avail_today[:rem_today]

    tomorrow_raw = (
        generate_human_daily_slots_ist(
            target_count=target,
            min_gap_minutes=min_gap,
            window_start_ist=cfg["windowStartIst"],
            window_end_ist=cfg["windowEndIst"],
        )
        if cfg.get("humanRandomScheduling", True)
        else slots
    )
    tomorrow_slots = [
        build_ist_slot_iso(tomorrow_ymd, hhmm)
        for hhmm in tomorrow_raw[:target]
        if _is_free(_to_ms(build_ist_slot_iso(tomorrow_ymd, hhmm)) or 0)
    ]

    return {
        "dateIst": today_ymd,
        "dailyTarget": target,
        "minGapMinutes": min_gap,
        "windowIst": f"{cfg['windowStartIst']}-{cfg['windowEndIst']}",
        "humanRandomScheduling": bool(cfg.get("humanRandomScheduling", True)),
        "usedToday": today_used,
        "trialUsedToday": trial_today,
        "maxTrialReelsPerDay": cfg["maxTrialReelsPerDay"],
        "remainingToday": rem_today,
        "availableSlotsToday": selected_today,
        "tomorrowSlots": tomorrow_slots,
    }


def evaluate_publish_safety(
    *,
    media_path: str | Path | None = None,
    media_url: str | None = None,
    content: str = "",
    scheduled_for: str | None = None,
    publish_now: bool = False,
    external_scheduled_isos: list[str] | None = None,
    bypass_safety_guard: bool = False,
    now_dt: datetime | None = None,
    vault_dir: Path | str | None = None,
) -> dict:
    """Enforce sensitive filter, 14-day duplicate protection, daily cap & burst spacing."""
    cfg = get_guard_config(vault_dir)
    fps = compute_content_fingerprints(media_path=media_path, media_url=media_url, content=content)
    cap_hash, media_hash = fps["captionHash"], fps["mediaHash"]

    if _SENSITIVE_RE.search(str(content or "")):
        return {
            "allowed": False,
            "code": "sensitive_content_blocked",
            "reason": "Caption contains policy-risky/banned keywords.",
            "captionHash": cap_hash,
            "mediaHash": media_hash,
        }

    now = now_dt or datetime.now(timezone.utc)
    target_dt = _parse_iso_dt(scheduled_for) or now
    target_ms = int(target_dt.timestamp() * 1000)
    date_ist = get_ist_date_key(target_dt)

    entries = [e for e in _load_ledger(vault_dir) if e.get("status") not in ("cancelled", "failed")]
    dup_cutoff = now - timedelta(days=int(cfg["duplicateWindowDays"]))

    if not bypass_safety_guard:
        if media_hash:
            for e in entries:
                cdt = _parse_iso_dt(e.get("createdAt"))
                if e.get("mediaHash") == media_hash and cdt and cdt >= dup_cutoff:
                    return {
                        "allowed": False,
                        "code": "duplicate_media_guard",
                        "reason": (
                            f"Identical media was already posted/scheduled on {e.get('dateIst')}. "
                            f"Space reposts >= {cfg['duplicateWindowDays']} days apart."
                        ),
                        "captionHash": cap_hash,
                        "mediaHash": media_hash,
                    }
        if cap_hash:
            for e in entries:
                cdt = _parse_iso_dt(e.get("createdAt"))
                if e.get("captionHash") == cap_hash and cdt and cdt >= dup_cutoff:
                    return {
                        "allowed": False,
                        "code": "duplicate_caption_guard",
                        "reason": (
                            f"Identical caption was already used on {e.get('dateIst')}. "
                            "Change hook/summary before posting."
                        ),
                        "captionHash": cap_hash,
                        "mediaHash": media_hash,
                    }

    def _to_ms(v: Any) -> int | None:
        dt = _parse_iso_dt(v)
        return int(dt.timestamp() * 1000) if dt else None

    day_ledger_ms = [m for m in (_to_ms(e.get("targetTimeIso")) for e in entries if e.get("dateIst") == date_ist) if m is not None]
    day_ext_ms = [
        m
        for m in (_to_ms(iso) for iso in (external_scheduled_isos or []))
        if m is not None and get_ist_date_key(datetime.fromtimestamp(m / 1000.0, timezone.utc)) == date_ist
    ]
    all_day_ms = _merge_distinct_timestamps_ms(day_ledger_ms, day_ext_ms)

    # Also evaluate rolling-24h window so cross-midnight bursts (e.g., 22:34 IST + 09:11 + 14:58 + 21:19) get caught
    all_ledger_ms = [m for m in (_to_ms(e.get("targetTimeIso")) for e in entries) if m is not None]
    all_ext_ms = [m for m in (_to_ms(iso) for iso in (external_scheduled_isos or [])) if m is not None]
    all_recent_ms = [
        m for m in _merge_distinct_timestamps_ms(all_ledger_ms, all_ext_ms)
        if abs(target_ms - m) <= 86_400_000
    ]
    rolling_24h_count = sum(1 for m in all_recent_ms if m <= target_ms)

    daily_used = len(all_day_ms)
    trial_today = sum(1 for e in entries if e.get("dateIst") == date_ist and e.get("isTrial"))
    plan = compute_daily_slots_plan(
        external_scheduled_isos=external_scheduled_isos,
        now_dt=now,
        vault_dir=vault_dir,
    )
    next_slot = (plan["availableSlotsToday"] or plan["tomorrowSlots"] or [None])[0]

    if not bypass_safety_guard and daily_used >= int(cfg["dailyTarget"]):
        return {
            "allowed": False,
            "code": "daily_cap_reached",
            "reason": f"Safe daily limit reached ({daily_used}/{cfg['dailyTarget']} on {date_ist}). Next safe slot: {next_slot}",
            "dailyUsed": daily_used,
            "dailyLimit": cfg["dailyTarget"],
            "rolling24hCount": rolling_24h_count,
            "nextSafeSlotIso": next_slot,
            "captionHash": cap_hash,
            "mediaHash": media_hash,
        }

    gap_ms = int(cfg["minGapMinutes"]) * 60_000
    too_close = (not bypass_safety_guard) and any(abs(target_ms - ms) < gap_ms for ms in all_recent_ms)
    target_ist = target_dt.astimezone(_IST)
    target_min_ist = target_ist.hour * 60 + target_ist.minute
    warnings: list[dict[str, str]] = []
    if target_min_ist < (8 * 60 + 30):
        warnings.append({
            "code": "yt_dead_window_before_0830_ist",
            "message": (
                f"Target time {target_ist.strftime('%H:%M IST')} falls in the <08:30 IST YouTube Shorts low-velocity zone; "
                "prefer >=08:30 IST (YT peak: 11:30-14:00 IST, IG peak: 18:30-20:30 IST)."
            ),
        })
    elif target_min_ist >= (21 * 60 + 15):
        warnings.append({
            "code": "yt_overnight_low_velocity",
            "message": (
                f"Target time {target_ist.strftime('%H:%M IST')} enters late-night low-velocity YouTube testing; "
                "prefer scheduling tomorrow 11:30-14:00 IST (YT peak) or 18:30-20:30 IST (IG peak)."
            ),
        })
    yt_gap_ms = _YT_RECOMMENDED_MIN_SPACING_MIN * 60_000
    if any(abs(target_ms - ms) < yt_gap_ms for ms in all_recent_ms):
        warnings.append({
            "code": "yt_same_day_spacing_under_4h",
            "message": (
                f"Another post is within {_YT_RECOMMENDED_MIN_SPACING_MIN} minutes (across day boundary); "
                "YouTube Shorts performs best with >=4h spacing."
            ),
        })
    if rolling_24h_count >= 2:
        warnings.append({
            "code": "rolling24h_cannibalization_risk",
            "message": (
                f"{rolling_24h_count} prior upload(s) in the last 24h (this is #{rolling_24h_count + 1}); "
                "3+ Shorts inside rolling 24h risks YouTube seed-pool cannibalization & diluted IG Sends-per-Reach. "
                "For <1k subs or post-stall cooldown, prefer 1 Short/day (24h gap) in 11:30-14:00 or 18:30-20:30 IST with notifySubscribers=false."
            ),
        })

    return {
        "allowed": not too_close,
        "code": "burst_spacing_guard" if too_close else "ok",
        "reason": (
            f"Another post is within {cfg['minGapMinutes']} minutes of {target_dt.isoformat()}. "
            f"Use nextSafeSlotIso ({next_slot}) to avoid spam bursts."
            if too_close
            else "Passed all safety checks"
        ),
        "tooClose": too_close,
        "dailyUsed": daily_used,
        "dailyLimit": cfg["dailyTarget"],
        "rolling24hCount": rolling_24h_count,
        "targetIst": target_ist.strftime("%Y-%m-%d %H:%M IST"),
        "recommendedMinYtSpacingMinutes": _YT_RECOMMENDED_MIN_SPACING_MIN,
        "recommendedPeakWindowsIst": {"youtube": "11:30-14:00 IST", "instagram": "18:30-20:30 IST"},
        "warnings": warnings,
        "recommendedIsTrial": (
            int(cfg["maxTrialReelsPerDay"]) > 0
            and trial_today < int(cfg["maxTrialReelsPerDay"])
            and int(cfg["trialAfterPostIndex"]) > 0
            and (daily_used + 1) > int(cfg["trialAfterPostIndex"])
        ),
        "nextSafeSlotIso": next_slot,
        "captionHash": cap_hash,
        "mediaHash": media_hash,
    }
