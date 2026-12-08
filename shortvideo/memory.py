"""Closed-loop analytics memory: persists retention & outlier learnings to auto-tune future topics & hooks."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_MEMORY_PATH = Path.home() / ".config" / "shortvideo" / "channel_memory.json"


def load_channel_memory(memory_path: Path | None = None) -> dict:
    """Load persisted retention & outlier learnings (boosted formulas, niche winners, warning patterns)."""
    p = Path(memory_path) if memory_path else DEFAULT_MEMORY_PATH
    if p.exists():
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
    p = Path(memory_path) if memory_path else DEFAULT_MEMORY_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
    if retention_report.get("hook_leak"):
        drops["hook_leak"] = int(drops.get("hook_leak", 0)) + 1
    if retention_report.get("cliffs"):
        drops["mid_cliffs"] = int(drops.get("mid_cliffs", 0)) + len(retention_report["cliffs"])
    if retention_report.get("slide"):
        drops["late_slide"] = int(drops.get("late_slide", 0)) + 1

    end_pct = retention_report.get("end_pct")
    if end_pct is not None:
        prev = mem.get("avg_retention_pct")
        mem["avg_retention_pct"] = round(float(end_pct) if prev is None else (float(prev) * 0.7 + float(end_pct) * 0.3), 1)

    _save_channel_memory(mem, memory_path)
    return mem
