"""Source-verified Platform Policy Knowledge Base for ShortVideo (YouTube, Instagram, Facebook, Zernio).

Strict ingestion gate: ONLY entries citing allowed primary official domains with a valid ISO verification
timestamp can be persisted into ``knowledge/policies/policy_registry.json``. Unverified blogs are rejected.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

DEFAULT_KB_DIR = Path(__file__).resolve().parent.parent / "knowledge" / "policies"

_ALLOWED_PRIMARY_DOMAINS = (
    "support.google.com",
    "developers.google.com",
    "blog.youtube",
    "youtube.com",
    "help.instagram.com",
    "transparency.meta.com",
    "developers.facebook.com",
    "creators.facebook.com",
    "about.fb.com",
    "business.facebook.com",
    "docs.zernio.com",
    "zernio.com",
    "c2pa.org",
    "iptc.org",
    "github.com",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        cleaned = str(ts).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _is_primary_official_url(url: str, allowed_domains: list[str] | tuple[str, ...] = _ALLOWED_PRIMARY_DOMAINS) -> bool:
    u = urlparse(str(url or "").strip())
    if u.scheme.lower() != "https":
        return False
    host = (u.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return any(host == d or host.endswith("." + d) for d in allowed_domains)


def load_policy_registry(kb_dir: Path | str | None = None) -> dict:
    base = Path(kb_dir) if kb_dir else DEFAULT_KB_DIR
    reg_file = base / "policy_registry.json"
    if not reg_file.exists():
        return {
            "schema_version": 1,
            "last_updated_utc": None,
            "allowed_primary_domains": list(_ALLOWED_PRIMARY_DOMAINS),
            "entries": [],
        }
    return json.loads(reg_file.read_text(encoding="utf-8"))


def validate_policy_entry(entry: dict, allowed_domains: list[str] | tuple[str, ...] = _ALLOWED_PRIMARY_DOMAINS) -> dict:
    """Reject unverified, non-HTTPS, or non-primary-domain policy entries before they pollute the repo KB."""
    errors: list[str] = []
    if not isinstance(entry, dict):
        return {"valid": False, "errors": ["Policy entry must be a dict."]}
    for req_key in ("id", "platform", "topic", "title", "summary", "primary_official_url", "last_verified_utc"):
        if not str(entry.get(req_key) or "").strip():
            errors.append(f"Missing required field: '{req_key}'.")

    eid = str(entry.get("id") or "").strip()
    if eid and not re.match(r"^[a-z0-9_.-]{3,80}$", eid):
        errors.append("Field 'id' must be lowercase snake/dot/hyphen (3-80 chars).")

    tier = str(entry.get("source_tier") or "official_primary").strip()
    if tier != "official_primary":
        errors.append(f"Only source_tier='official_primary' allowed (got '{tier}').")

    url = str(entry.get("primary_official_url") or "").strip()
    if url and not _is_primary_official_url(url, allowed_domains):
        errors.append(
            f"Blocked unverified/non-primary source URL '{url}'. "
            "Must be HTTPS on an official primary documentation domain."
        )

    dt = _parse_iso(entry.get("last_verified_utc"))
    if entry.get("last_verified_utc") and dt is None:
        errors.append("Invalid ISO timestamp in 'last_verified_utc'.")

    return {"valid": not errors, "errors": errors}


def upsert_policy_entry(entry: dict, kb_dir: Path | str | None = None) -> dict:
    """Validate and add/update an official policy entry in policy_registry.json."""
    base = Path(kb_dir) if kb_dir else DEFAULT_KB_DIR
    reg = load_policy_registry(base)
    allowed = tuple(reg.get("allowed_primary_domains") or _ALLOWED_PRIMARY_DOMAINS)
    check = validate_policy_entry(entry, allowed_domains=allowed)
    if not check["valid"]:
        raise ValueError(f"[POLICY_KB_GATE] Refused unverified policy entry: {'; '.join(check['errors'])}")

    clean = {
        "id": str(entry["id"]).strip(),
        "platform": str(entry["platform"]).strip().lower(),
        "topic": str(entry["topic"]).strip().lower(),
        "title": str(entry["title"]).strip(),
        "summary": str(entry["summary"]).strip(),
        "primary_official_url": str(entry["primary_official_url"]).strip(),
        "source_tier": "official_primary",
        "last_verified_utc": str(entry["last_verified_utc"]).strip(),
        "applies_to_sochwhatif": str(entry.get("applies_to_sochwhatif") or "").strip(),
    }

    entries = [e for e in (reg.get("entries") or []) if isinstance(e, dict)]
    replaced = False
    for idx, cur in enumerate(entries):
        if cur.get("id") == clean["id"]:
            entries[idx] = clean
            replaced = True
            break
    if not replaced:
        entries.append(clean)

    reg["entries"] = entries
    reg["last_updated_utc"] = _now_iso()
    base.mkdir(parents=True, exist_ok=True)
    (base / "policy_registry.json").write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"saved": True, "replaced": replaced, "entry": clean, "total_entries": len(entries)}


def read_policy_kb(
    *,
    platform: str = "",
    topic: str = "",
    max_age_days: int = 30,
    include_docs: bool = False,
    kb_dir: Path | str | None = None,
) -> dict:
    """Return verified platform policy rules, staleness alerts, and optional markdown policy docs."""
    base = Path(kb_dir) if kb_dir else DEFAULT_KB_DIR
    reg = load_policy_registry(base)
    plat_f = str(platform or "").strip().lower()
    topic_f = str(topic or "").strip().lower()
    now = datetime.now(timezone.utc)

    filtered: list[dict] = []
    stale_ids: list[str] = []
    for e in reg.get("entries") or []:
        if not isinstance(e, dict):
            continue
        if plat_f and str(e.get("platform") or "").lower() != plat_f:
            continue
        if topic_f and topic_f not in str(e.get("topic") or "").lower() and topic_f not in str(e.get("title") or "").lower():
            continue
        dt = _parse_iso(e.get("last_verified_utc"))
        age_days = round((now - dt).total_seconds() / 86400.0, 1) if dt else None
        is_stale = (age_days is None) or (age_days > max(1, int(max_age_days)))
        if is_stale:
            stale_ids.append(str(e.get("id") or "?"))
        filtered.append({**e, "age_days": age_days, "is_stale": is_stale})

    out: dict[str, Any] = {
        "kb_dir": str(base),
        "last_updated_utc": reg.get("last_updated_utc"),
        "count": len(filtered),
        "stale_count": len(stale_ids),
        "stale_ids": stale_ids,
        "refresh_recommended": bool(stale_ids),
        "entries": filtered,
        "doc_files": sorted(p.name for p in base.glob("*.md")) if base.exists() else [],
    }
    if include_docs and base.exists():
        docs: dict[str, str] = {}
        for p in sorted(base.glob("*.md")):
            if plat_f and plat_f not in p.name.lower() and not (plat_f == "meta" and ("instagram" in p.name or "facebook" in p.name)):
                continue
            docs[p.name] = p.read_text(encoding="utf-8", errors="ignore")
        out["docs"] = docs
    return out


def verify_policy_sources(
    *,
    platform: str = "",
    timeout_sec: float = 8.0,
    kb_dir: Path | str | None = None,
    url_checker: Callable[[str, float], dict] | None = None,
) -> dict:
    """Ping official primary policy URLs to detect moved/dead/bot-gated rules without mutating the KB."""
    kb = read_policy_kb(platform=platform, kb_dir=kb_dir)
    ctx = ssl.create_default_context()

    def _default_check(url: str, timeout: float) -> dict:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/125.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return {"ok": 200 <= resp.getcode() < 400, "status": resp.getcode(), "final_url": resp.geturl()}
        except urllib.error.HTTPError as exc:
            # 400/403 on Meta Help pages often indicates automated bot-gating rather than a deleted policy.
            bot_gated = exc.code in (400, 403, 429) and any(
                d in url for d in ("help.instagram.com", "transparency.meta.com", "developers.facebook.com")
            )
            return {
                "ok": bot_gated,
                "status": exc.code,
                "final_url": exc.geturl() or url,
                "note": "bot_gated_official_domain" if bot_gated else f"http_{exc.code}",
            }
        except Exception as exc:
            return {"ok": False, "status": 0, "final_url": url, "note": str(exc)[:80]}

    checker = url_checker or _default_check
    results: list[dict] = []
    ok_count = 0
    for e in kb["entries"]:
        chk = checker(e["primary_official_url"], float(timeout_sec))
        if chk.get("ok"):
            ok_count += 1
        results.append({
            "id": e["id"],
            "platform": e["platform"],
            "url": e["primary_official_url"],
            "status": chk.get("status"),
            "ok": bool(chk.get("ok")),
            "final_url": chk.get("final_url"),
            **({"note": chk["note"]} if chk.get("note") else {}),
        })
    return {
        "checked_at_utc": _now_iso(),
        "total_checked": len(results),
        "ok_count": ok_count,
        "failed_count": len(results) - ok_count,
        "results": results,
    }
