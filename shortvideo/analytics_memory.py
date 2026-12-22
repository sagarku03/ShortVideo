"""Closed-loop analytics memory: persists retention & outlier learnings to auto-tune future topics & hooks."""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

_IST = timezone(timedelta(hours=5, minutes=30))

DEFAULT_MEMORY_PATH = Path.home() / ".config" / "shortvideo" / "channel_memory.json"
DEFAULT_SWIPE_PATH = Path.home() / ".config" / "shortvideo" / "swipe_bank.json"
REPO_MEMORY_DIR = Path(__file__).resolve().parent.parent / "memory"
REPO_ANALYTICS_PATH = REPO_MEMORY_DIR / "analytics_learning.json"
REPO_SWIPE_PATH = REPO_MEMORY_DIR / "swipe_bank.json"


def _default_memory_path() -> Path:
    cfg_dir = os.environ.get("SHORTVIDEO_CONFIG_DIR")
    return (Path(cfg_dir) / "channel_memory.json") if cfg_dir else DEFAULT_MEMORY_PATH


def _default_swipe_path() -> Path:
    cfg_dir = os.environ.get("SHORTVIDEO_CONFIG_DIR")
    return (Path(cfg_dir) / "swipe_bank.json") if cfg_dir else DEFAULT_SWIPE_PATH


def _allow_repo_mirror() -> bool:
    return not os.environ.get("SHORTVIDEO_CONFIG_DIR") and os.environ.get("SHORTVIDEO_DISABLE_REPO_MIRROR") != "1"


def _load_json_with_repo_fallback(primary: Path, repo_mirror: Path) -> dict | None:
    for cand in (primary, repo_mirror):
        if cand.exists():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
    return None


def _sync_repo_mirror(data: dict, repo_mirror: Path) -> None:
    try:
        repo_mirror.parent.mkdir(parents=True, exist_ok=True)
        tmp = repo_mirror.with_suffix(repo_mirror.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(repo_mirror)
    except Exception:
        pass


def load_outlier_swipe_bank(swipe_path: Path | None = None) -> dict:
    """Load persisted high-multiple competitor outlier swipe file (local with GitHub memory mirror fallback)."""
    p = Path(swipe_path) if swipe_path else _default_swipe_path()
    if swipe_path is None:
        loaded = _load_json_with_repo_fallback(p, REPO_SWIPE_PATH) if _allow_repo_mirror() else (
            json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        )
        if isinstance(loaded, dict):
            return loaded
    elif p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"updated_at": None, "count": 0, "items": []}


def save_outlier_swipe_bank(
    outlier_report: dict,
    min_multiple: float = 2.5,
    swipe_path: Path | None = None,
) -> dict:
    """Persist outlier hooks beating their own channel baseline (>= min_multiple) to swipe_bank.json."""
    bank = load_outlier_swipe_bank(swipe_path)
    existing = {str(x.get("title", "")).strip().lower(): x for x in bank.get("items", []) if isinstance(x, dict)}
    for row in outlier_report.get("outliers") or []:
        mult = float(row.get("multiple") or 0.0)
        title = str(row.get("title") or "").strip()
        if not title or mult < min_multiple:
            continue
        existing[title.lower()] = {
            "channel": str(row.get("channel") or "?"),
            "title": title,
            "views": int(row.get("views") or 0),
            "channel_median": int(row.get("channel_median") or 0),
            "multiple": mult,
            "formula": str(row.get("formula") or "Unclassified"),
            "url": str(row.get("url") or ""),
            "saved_at": datetime.now(timezone.utc).isoformat(),
        }
    items = sorted(existing.values(), key=lambda x: (-float(x.get("multiple", 0.0)), -int(x.get("views", 0))))[:100]
    bank = {"updated_at": datetime.now(timezone.utc).isoformat(), "count": len(items), "items": items}
    p = Path(swipe_path) if swipe_path else _default_swipe_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(bank, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if swipe_path is None and _allow_repo_mirror():
        _sync_repo_mirror(bank, REPO_SWIPE_PATH)
    return bank


def record_post_metrics(metrics_report: dict, memory_path: Path | None = None) -> dict:
    """Persist cross-platform IG/YT/FB engagement rates & content-pillar performance into channel_memory.json."""
    mem = load_channel_memory(memory_path)
    plat_stats = mem.setdefault("platform_metrics", {})
    for plat, vals in (metrics_report.get("by_platform") or {}).items():
        if not isinstance(vals, dict):
            continue
        new_n = max(0, int(vals.get("posts", 0)))
        prev = plat_stats.get(plat) or {}
        old_n = max(0, int(prev.get("posts", 0)))
        tot_n = old_n + new_n
        def _blend(key_old: str, key_new: str) -> float:
            nv = float(vals.get(key_new, 0.0))
            if tot_n <= 0 or old_n <= 0:
                return round(nv, 3)
            ov = float(prev.get(key_old, nv))
            return round(((ov * old_n) + (nv * new_n)) / tot_n, 3)
        plat_stats[plat] = {
            "posts": tot_n if tot_n > 0 else new_n,
            "avg_engagement_rate_pct": _blend("avg_engagement_rate_pct", "engagement_rate_pct"),
            "avg_save_rate_pct": _blend("avg_save_rate_pct", "save_rate_pct"),
            "avg_share_rate_pct": _blend("avg_share_rate_pct", "share_rate_pct"),
            "avg_ctr_pct": _blend("avg_ctr_pct", "ctr_pct"),
        }
    pillar_stats = mem.setdefault("pillar_performance", {})
    for pillar, vals in (metrics_report.get("by_pillar") or {}).items():
        if isinstance(vals, dict) and pillar:
            new_n = max(0, int(vals.get("posts", 0)))
            prev = pillar_stats.get(pillar) or {}
            old_n = max(0, int(prev.get("posts", 0)))
            tot_n = old_n + new_n
            nv = float(vals.get("engagement_rate_pct", 0.0))
            avg_eng = nv if (tot_n <= 0 or old_n <= 0) else ((float(prev.get("avg_engagement_rate_pct", nv)) * old_n + nv * new_n) / tot_n)
            pillar_stats[pillar] = {
                "posts": tot_n if tot_n > 0 else new_n,
                "avg_engagement_rate_pct": round(avg_eng, 3),
            }
    _save_channel_memory(mem, memory_path)
    return mem


def load_channel_memory(memory_path: Path | None = None) -> dict:
    """Load persisted retention & outlier learnings (local cache with GitHub memory mirror fallback)."""
    p = Path(memory_path) if memory_path else _default_memory_path()
    if memory_path is None:
        loaded = _load_json_with_repo_fallback(p, REPO_ANALYTICS_PATH) if _allow_repo_mirror() else (
            json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        )
        if isinstance(loaded, dict):
            return loaded
    elif p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {
        "updated_at": None,
        "retention_runs": 0,
        "outlier_runs": 0,
        "boosted_formulas": {},
        "boosted_keywords": {},
        "recurring_dropoffs": {},
        "avg_retention_pct": None,
    }


def _save_channel_memory(data: dict, memory_path: Path | None = None) -> Path:
    p = Path(memory_path) if memory_path else _default_memory_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    data["updated_at"] = now_utc.isoformat()
    data["updated_at_ist"] = now_utc.astimezone(_IST).replace(microsecond=0).isoformat()
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if memory_path is None and _allow_repo_mirror():
        _sync_repo_mirror(data, REPO_ANALYTICS_PATH)
    return p


def record_outlier_learning(outlier_report: dict, memory_path: Path | None = None) -> dict:
    """Persist winning hook formulas and high-multiple topic keywords discovered by rank_outliers."""
    mem = load_channel_memory(memory_path)
    mem["outlier_runs"] = int(mem.get("outlier_runs", 0)) + 1

    formulas = mem.setdefault("boosted_formulas", {})
    for f_name, count in (outlier_report.get("top_formulas") or {}).items():
        if f_name and f_name != "Unclassified":
            formulas[f_name] = int(formulas.get(f_name, 0)) + int(count)

    kw_map = mem.setdefault("boosted_keywords", {})
    for row in (outlier_report.get("outliers") or [])[:10]:
        mult = float(row.get("multiple", 1.0))
        for tok in re.findall(r"[a-z0-9\u0900-\u097f]{4,}", str(row.get("title", "")).lower()):
            if tok in {"what", "when", "with", "this", "that", "from", "lose", "their", "video"}:
                continue
            kw_map[tok] = round(float(kw_map.get(tok, 0.0)) + min(3.0, mult * 0.5), 2)

    _save_channel_memory(mem, memory_path)
    return mem


def record_retention_learning(retention_report: dict, memory_path: Path | None = None) -> dict:
    """Persist Shorts/Video retention cliffs and average completion rate for downstream script tuning."""
    mem = load_channel_memory(memory_path)
    mem["retention_runs"] = int(mem.get("retention_runs", 0)) + 1

    drops = mem.setdefault("recurring_dropoffs", {})
    hook_leak_val = retention_report.get("hook_leak_pct", retention_report.get("hook_leak"))
    hook_verdict = str(retention_report.get("hook_verdict") or "").lower()
    if (hook_leak_val is not None and float(hook_leak_val) >= 25.0) or hook_verdict in ("leaking", "severe"):
        drops["hook_leak"] = int(drops.get("hook_leak", 0)) + 1
    if retention_report.get("cliffs"):
        drops["mid_cliffs"] = int(drops.get("mid_cliffs", 0)) + len(retention_report["cliffs"])
    slide_val = retention_report.get("slide_per_point", retention_report.get("slide"))
    if slide_val is not None and float(slide_val) > 0.5:
        drops["late_slide"] = int(drops.get("late_slide", 0)) + 1

    end_pct = retention_report.get("end_pct")
    if end_pct is not None:
        prev = mem.get("avg_retention_pct")
        mem["avg_retention_pct"] = round(float(end_pct) if prev is None else (float(prev) * 0.7 + float(end_pct) * 0.3), 1)

    _save_channel_memory(mem, memory_path)
    hook_leaks = int(drops.get("hook_leak") or 0)
    mid_cliffs = int(drops.get("mid_cliffs") or 0)
    repo_fix_needed = hook_leaks >= 2 or mid_cliffs >= 3
    if memory_path is None and _allow_repo_mirror() and hook_leaks >= 2:
        try:
            from .repo_memory import append_or_update_lesson

            append_or_update_lesson(
                rule_id="recurring-hook-leak-guard",
                domain="retention_analytics",
                rule="Keep 0-1.3s Scene 1 on an expressive human face + punchy <=2.5s spoken trigger when recurring hook drops appear.",
                why=f"Retention analytics logged {drops['hook_leak']} recurring early hook drop-off runs.",
                fix="Verified Scene 1 hook_closeup_reaction lock in storyboard_planner.py.",
            )
        except Exception:
            pass
    if repo_fix_needed:
        mem["repo_fix_recommended"] = True
        mem["ask_owner_prompt"] = (
            f"Retention analytics mein recurring drop-offs mile hain (hook_leak={hook_leaks}, mid_cliffs={mid_cliffs}). "
            "Owner se poochhein: Kya main ShortVideo repository fix kar doon?"
        )
    return mem
