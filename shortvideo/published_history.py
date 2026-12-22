"""Cross-platform persistent published-video ledger & bilingual duplicate guard.

Survives app uninstalls/reinstalls by persisting clean public topic metadata inside
``registry/published_videos.json`` (committed with ``[skip ci]`` so GitHub Releases
only bump on real repo code updates), mirrored locally to ``~/.config/shortvideo/``
and ``/sdcard/Download/ShortVideos/.shortvideo_ledger.json``.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO_LEDGER_PATH = REPO_ROOT / "registry" / "published_videos.json"
DEFAULT_LOCAL_LEDGER_PATH = Path.home() / ".config" / "shortvideo" / "published_videos.json"
DEFAULT_SUGGESTED_PATH = Path.home() / ".config" / "shortvideo" / "suggested_topics.json"
DEFAULT_PLATFORMS = ["instagram", "youtube", "facebook"]
VALID_PLATFORMS = {"instagram", "youtube", "facebook"}

_STOPWORDS = {
    "what", "would", "happen", "happens", "could", "have", "about", "there", "their",
    "which", "when", "where", "with", "from", "into", "this", "that", "your", "will",
    "agar", "kya", "hoga", "hota", "hoti", "hote", "ho", "toh", "to", "mein", "me", "mai",
    "par", "aur", "liye", "ek", "se", "ko", "ka", "ki", "ke", "hi", "bhi",
    "nahi", "na", "hai", "hain", "tha", "the", "aaj", "kal", "sab", "sirf", "poori",
    "puri", "tarah", "kabhi", "bana", "bane", "banta", "banti", "jaye", "jaaye",
    "raha", "rahi", "rahe", "kar", "kare", "karo", "if", "for", "the", "and", "or", "in", "on", "of", "a", "an",
    "क्या", "हो", "अगर", "तो", "में", "पर", "और", "के", "लिए", "एक", "से", "को", "का", "की", "है", "हैं", "नहीं",
}

# Bilingual Hinglish / Devanagari / English concept normalization map so identical ideas
# phrased in Hindi, Hinglish, or English collapse to the same semantic fingerprint.
_CONCEPT_SYNONYMS: dict[str, str] = {
    # Lifespan / humans
    "saal": "year", "sal": "year", "varsh": "year", "years": "year", "year": "year", "साल": "year", "वर्ष": "year",
    "insan": "human", "insaan": "human", "insaanon": "human", "insanon": "human", "manushya": "human",
    "humans": "human", "human": "human", "humanity": "human", "mankind": "human", "people": "human",
    "log": "human", "logon": "human", "aadmi": "human", "इंसान": "human", "मनुष्य": "human",
    "jiyenge": "lifespan", "jiye": "lifespan", "jeena": "lifespan", "jeene": "lifespan",
    "jinda": "lifespan", "zinda": "lifespan", "live": "lifespan", "lived": "lifespan", "living": "lifespan",
    "age": "lifespan", "umr": "lifespan", "umar": "lifespan", "lifespan": "lifespan", "immortal": "lifespan",
    "immortality": "lifespan", "amar": "lifespan", "जिंदा": "lifespan", "उम्र": "lifespan", "जीवित": "lifespan",
    # Vanish / absence / shutdown
    "gayab": "disappear", "gaayab": "disappear", "vanish": "disappear", "vanished": "disappear",
    "disappear": "disappear", "disappears": "disappear", "disappeared": "disappear", "missing": "disappear",
    "absent": "disappear", "khatam": "disappear", "bina": "disappear", "without": "disappear",
    "band": "disappear", "stop": "disappear", "stopped": "disappear", "halted": "disappear",
    "गायब": "disappear", "बिना": "disappear", "बंद": "disappear",
    # Time units
    "sec": "second", "secs": "second", "second": "second", "seconds": "second", "सेकंड": "second",
    "min": "minute", "mins": "minute", "minute": "minute", "minutes": "minute", "मिनट": "minute",
    "ghante": "hour", "ghanta": "hour", "hour": "hour", "hours": "hour", "घंटे": "hour", "घंटा": "hour",
    "din": "day", "dino": "day", "day": "day", "days": "day", "दिन": "day",
    "hafta": "week", "hafte": "week", "week": "week", "weeks": "week", "हफ्ता": "week",
    # Earth / nature / cosmos
    "prithvi": "earth", "dharti": "earth", "duniya": "earth", "world": "earth", "earth": "earth",
    "planet": "earth", "globe": "earth", "पृथ्वी": "earth", "धरती": "earth", "दुनिया": "earth",
    "oxygen": "oxygen", "o2": "oxygen", "ऑक्सीजन": "oxygen", "प्राणवायु": "oxygen",
    "gravity": "gravity", "gurutvakarshan": "gravity", "गुरुत्वाकर्षण": "gravity",
    "chand": "moon", "chaand": "moon", "chandra": "moon", "moon": "moon", "lunar": "moon", "चांद": "moon",
    "suraj": "sun", "surya": "sun", "sun": "sun", "solar": "sun", "सूरज": "sun", "सूर्य": "sun",
    "samundar": "ocean", "samudra": "ocean", "ocean": "ocean", "oceans": "ocean", "sea": "ocean", "समुद्र": "ocean",
    "paani": "water", "pani": "water", "jal": "water", "water": "water", "पानी": "water",
    "nadi": "river", "nadiyan": "river", "river": "river", "rivers": "river", "नदी": "river", "नदियां": "river",
    "barf": "ice", "ice": "ice", "glacier": "ice", "glaciers": "ice", "antarctica": "antarctica", "बर्फ": "ice",
    "hawa": "air", "air": "air", "wind": "air", "atmosphere": "atmosphere", "हवा": "air",
    "aag": "fire", "fire": "fire", "आग": "fire",
    # Tech / economy / history entities
    "tesla": "tesla", "nikola": "nikola", "टेस्ला": "tesla",
    "bijli": "electricity", "electricity": "electricity", "electric": "electricity", "power": "electricity",
    "wireless": "wireless", "muft": "free", "free": "free", "फ्री": "free", "बिजली": "electricity",
    "kohinoor": "kohinoor", "koh-i-noor": "kohinoor", "diamond": "diamond", "heera": "diamond", "कोहिनूर": "kohinoor",
    "bharat": "india", "india": "india", "hindustan": "india", "indian": "india", "भारत": "india",
    "sona": "gold", "gold": "gold", "सोना": "gold",
    "paisa": "money", "paise": "money", "rupaye": "money", "rupee": "money", "money": "money", "currency": "money", "cash": "money", "पैसा": "money",
    "plastic": "plastic", "प्लास्टिक": "plastic",
    "petrol": "oil", "diesel": "oil", "oil": "oil", "fuel": "oil", "पेट्रोल": "oil",
    "cement": "cement", "concrete": "cement", "ret": "sand", "sand": "sand", "सीमेंट": "cement", "रेत": "sand",
    "neend": "sleep", "nind": "sleep", "sleep": "sleep", "sleeping": "sleep", "नींद": "sleep",
    "internet": "internet", "wifi": "internet", "cable": "cable", "cables": "cable", "इंटरनेट": "internet",
    "bees": "bee", "bee": "bee", "madhumakkhi": "bee", "madhumakkhiyan": "bee", "मधुमक्खी": "bee",
    "titanic": "titanic", "apollo": "apollo", "upi": "upi",
    # Spatial proximity & multipliers (bilingual Hinglish / Hindi / English)
    "kareeb": "closer", "karib": "closer", "paas": "closer", "pas": "closer", "near": "closer",
    "closer": "closer", "close": "closer", "करीब": "closer", "पास": "closer",
    "2x": "double", "duguna": "double", "doguna": "double", "guna": "double", "double": "double",
    "twice": "double", "दोगुना": "double",
    # Language, Light, Mobile, Loan/EMI, Job/Work, Snow, Gravity
    "bhasha": "language", "bhashaon": "language", "zabaan": "language", "boli": "language",
    "language": "language", "languages": "language", "tongue": "language", "भाषा": "language",
    "roshni": "light", "ujala": "light", "light": "light", "lights": "light", "bulb": "light",
    "bulbs": "light", "रोशनी": "light", "उजाला": "light",
    "mobile": "mobile", "mobiles": "mobile", "phone": "mobile", "phones": "mobile",
    "smartphone": "mobile", "smartphones": "mobile", "cellphone": "mobile", "मोबाइल": "mobile", "फोन": "mobile",
    "loan": "loan", "loans": "loan", "emi": "loan", "karz": "loan", "karza": "loan", "debt": "loan",
    "debts": "loan", "mortgage": "loan", "लोन": "loan", "कर्ज": "loan",
    "maaf": "waive", "waive": "waive", "waived": "waive", "forgive": "waive", "forgiven": "waive", "माफ": "waive",
    "kaam": "job", "job": "job", "jobs": "job", "work": "job", "naukri": "job", "employment": "job",
    "काम": "job", "नौकरी": "job",
    "snow": "ice", "snowfall": "ice", "baraf": "ice",
}


def get_sdcard_ledger_path() -> Path:
    """Return shared phone storage ledger mirror path if accessible, else user config mirror."""
    sd_dir = Path("/sdcard/Download/ShortVideos")
    try:
        if Path("/sdcard").exists() and os.access(Path("/sdcard"), os.W_OK):
            return sd_dir / ".shortvideo_ledger.json"
    except OSError:
        pass
    return Path.home() / ".config" / "shortvideo" / "published_ledger_mirror.json"


def get_sdcard_suggested_path() -> Path:
    """Return shared phone storage ring-buffer for recently suggested topics across chats."""
    sd_dir = Path("/sdcard/Download/ShortVideos")
    try:
        if Path("/sdcard").exists() and os.access(Path("/sdcard"), os.W_OK):
            return sd_dir / ".shortvideo_suggested.json"
    except OSError:
        pass
    return Path.home() / ".config" / "shortvideo" / "suggested_mirror.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _is_temp_path(path: Path | None) -> bool:
    """Detect OS temporary test paths so unit/smoke tests never pollute real channel memory."""
    if path is None:
        return False
    try:
        rp = str(path.resolve())
    except OSError:
        rp = str(path)
    tmp_root = str(Path(tempfile.gettempdir()).resolve())
    return rp.startswith(tmp_root + os.sep) or rp == tmp_root or "/tmp/" in rp


def _normalize_single_token(tok: str) -> str:
    t = tok.strip().lower()
    if t in _CONCEPT_SYNONYMS:
        return _CONCEPT_SYNONYMS[t]
    if len(t) > 4 and t.endswith("ies"):
        cand = t[:-3] + "y"
        if cand in _CONCEPT_SYNONYMS:
            return _CONCEPT_SYNONYMS[cand]
    if len(t) > 4 and t.endswith("s") and not t.endswith(("ss", "is", "us", "as", "os", "sh", "ch", "es")):
        cand = t[:-1]
        if cand in _CONCEPT_SYNONYMS:
            return _CONCEPT_SYNONYMS[cand]
        return cand
    if len(t) > 5 and t.endswith(("shes", "ches", "sses", "xes")):
        cand = t[:-2]
        return _CONCEPT_SYNONYMS.get(cand, cand)
    return t


def canonicalize_concept_tokens(text: str) -> tuple[set[str], set[str]]:
    """Extract normalized bilingual semantic tokens and explicit numeric anchors from text."""
    raw_tokens = re.findall(r"[a-z0-9\u0900-\u097f]+", str(text or "").lower())
    concepts: set[str] = set()
    numbers: set[str] = set()
    for raw in raw_tokens:
        if raw.isdigit():
            numbers.add(raw)
            concepts.add(raw)
            continue
        if raw in _STOPWORDS:
            continue
        norm = _normalize_single_token(raw)
        if norm in _STOPWORDS:
            continue
        if len(norm) >= 2:
            concepts.add(norm)
    return concepts, numbers


def generate_canonical_key(text: str) -> str:
    """Build a deterministic ASCII snake_case canonical key for a topic/title."""
    concepts, numbers = canonicalize_concept_tokens(text)
    ascii_parts = [t for t in sorted(concepts) if re.fullmatch(r"[a-z0-9]+", t)]
    # Preserve appearance order where possible for readability
    ordered: list[str] = []
    seen = set()
    for raw in re.findall(r"[a-z0-9\u0900-\u097f]+", str(text or "").lower()):
        norm = raw if raw.isdigit() else _normalize_single_token(raw)
        if norm in _STOPWORDS or not re.fullmatch(r"[a-z0-9]+", norm) or norm in seen:
            continue
        seen.add(norm)
        ordered.append(norm)
    slug_parts = ordered[:6] if ordered else ascii_parts[:6]
    if not slug_parts:
        return f"whatif_{uuid.uuid4().hex[:8]}"
    return "_".join(slug_parts)


def _normalize_platforms(platforms: Iterable[str] | str | None, default_all: bool = False) -> list[str]:
    if platforms is None:
        return list(DEFAULT_PLATFORMS) if default_all else []
    if isinstance(platforms, str):
        raw_list = [p.strip().lower() for p in re.split(r"[,;\s]+", platforms) if p.strip()]
    else:
        raw_list = [str(p).strip().lower() for p in platforms if str(p).strip()]
    aliases = {
        "ig": "instagram",
        "insta": "instagram",
        "reels": "instagram",
        "yt": "youtube",
        "shorts": "youtube",
        "fb": "facebook",
        "meta": "facebook",
        "all": "all",
    }
    out: list[str] = []
    for item in raw_list:
        mapped = aliases.get(item, item)
        if mapped == "all":
            for p in DEFAULT_PLATFORMS:
                if p not in out:
                    out.append(p)
        elif mapped in VALID_PLATFORMS and mapped not in out:
            out.append(mapped)
    if not out and default_all:
        return list(DEFAULT_PLATFORMS)
    return out


def _read_json_file(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("videos"), list):
            return data
    except Exception:
        pass
    return None


def _merge_video_records(base: dict, incoming: dict) -> dict:
    """Merge two records for the same canonical_key keeping strongest status & union of platforms/tags."""
    rank = {"archived": 0, "rendered": 1, "published": 2}
    st_base = str(base.get("status", "rendered"))
    st_inc = str(incoming.get("status", "rendered"))
    use_inc = rank.get(st_inc, 0) >= rank.get(st_base, 0)
    winner = dict(incoming) if use_inc else dict(base)
    other = dict(base) if use_inc else dict(incoming)

    merged = dict(other)
    merged.update({k: v for k, v in winner.items() if v not in (None, "", [], {})})
    merged["status"] = st_inc if rank.get(st_inc, 0) >= rank.get(st_base, 0) else st_base

    plats: list[str] = []
    for p in list(base.get("platforms") or []) + list(incoming.get("platforms") or []):
        if p in VALID_PLATFORMS and p not in plats:
            plats.append(p)
    merged["platforms"] = plats

    urls = dict(base.get("platform_urls") or {})
    urls.update({k: v for k, v in (incoming.get("platform_urls") or {}).items() if v})
    if urls:
        merged["platform_urls"] = urls

    tags: list[str] = []
    for t in list(base.get("concept_tags") or []) + list(incoming.get("concept_tags") or []):
        ts = str(t).strip().lower()
        if ts and ts not in tags:
            tags.append(ts)
    merged["concept_tags"] = tags

    aliases: list[str] = []
    for a in list(base.get("aliases") or []) + list(incoming.get("aliases") or []):
        as_ = str(a).strip()
        if as_ and as_ not in aliases:
            aliases.append(as_)
    merged["aliases"] = aliases

    if not merged.get("rendered_at"):
        merged["rendered_at"] = base.get("rendered_at") or incoming.get("rendered_at")
    if merged["status"] == "published" and not merged.get("published_at"):
        merged["published_at"] = base.get("published_at") or incoming.get("published_at") or _now_iso()
    # Preserve longest non-empty script_text cleanly across rendered -> published upgrades
    b_scr = str(base.get("script_text") or "").strip()
    i_scr = str(incoming.get("script_text") or "").strip()
    if len(b_scr) > len(i_scr):
        merged["script_text"] = b_scr
    elif i_scr:
        merged["script_text"] = i_scr
    return merged


def load_published_ledger(ledger_path: Path | None = None, merge_mirrors: bool = True) -> dict:
    """Load merged published/rendered video ledger across repo, local config, and /sdcard backup."""
    primary = Path(ledger_path) if ledger_path else DEFAULT_REPO_LEDGER_PATH
    sources: list[Path] = [primary]
    if merge_mirrors and ledger_path is None:
        for extra in (DEFAULT_LOCAL_LEDGER_PATH, get_sdcard_ledger_path()):
            if extra not in sources:
                sources.append(extra)

    merged_map: dict[str, dict] = {}
    latest_updated: str | None = None
    channel_name = "@SochWhatIf"

    for src in sources:
        data = _read_json_file(src)
        if not data:
            continue
        if data.get("channel"):
            channel_name = str(data["channel"])
        if data.get("updated_at") and (latest_updated is None or str(data["updated_at"]) > latest_updated):
            latest_updated = str(data["updated_at"])
        for raw in data.get("videos") or []:
            if not isinstance(raw, dict):
                continue
            ckey = str(raw.get("canonical_key") or generate_canonical_key(f"{raw.get('topic', '')} {raw.get('title', '')}")).strip()
            if not ckey:
                continue
            rec = dict(raw)
            rec["canonical_key"] = ckey
            if ckey in merged_map:
                merged_map[ckey] = _merge_video_records(merged_map[ckey], rec)
            else:
                merged_map[ckey] = rec

    videos = list(merged_map.values())
    videos.sort(key=lambda r: str(r.get("published_at") or r.get("rendered_at") or ""), reverse=True)
    return {
        "schema_version": 1,
        "channel": channel_name,
        "updated_at": latest_updated,
        "videos": videos,
    }


def save_published_ledger(data: dict, ledger_path: Path | None = None, sync_mirrors: bool = True) -> list[str]:
    """Write normalized ledger JSON to primary path and optionally local + /sdcard mirrors."""
    out_data = {
        "schema_version": int(data.get("schema_version", 1)),
        "channel": str(data.get("channel", "@SochWhatIf")),
        "updated_at": _now_iso(),
        "videos": list(data.get("videos") or []),
    }
    payload = json.dumps(out_data, indent=2, ensure_ascii=False) + "\n"
    written: list[str] = []

    targets = [Path(ledger_path) if ledger_path else DEFAULT_REPO_LEDGER_PATH]
    if sync_mirrors and ledger_path is None:
        for extra in (DEFAULT_LOCAL_LEDGER_PATH, get_sdcard_ledger_path()):
            if extra not in targets:
                targets.append(extra)

    for tgt in targets:
        try:
            tgt.parent.mkdir(parents=True, exist_ok=True)
            tgt.write_text(payload, encoding="utf-8")
            written.append(str(tgt))
        except Exception:
            pass
    return written


def _record_concepts(rec: dict) -> tuple[set[str], set[str]]:
    parts = [
        str(rec.get("canonical_key", "")).replace("_", " "),
        str(rec.get("topic", "")),
        str(rec.get("title", "")),
        " ".join(str(x) for x in (rec.get("concept_tags") or [])),
        " ".join(str(x) for x in (rec.get("aliases") or [])),
    ]
    return canonicalize_concept_tokens(" ".join(parts))


def check_topic_duplicate(
    candidate_text: str,
    title: str = "",
    canonical_key: str = "",
    ledger_path: Path | None = None,
    include_rendered: bool = True,
) -> dict:
    """Run bilingual Hindi/Hinglish/English 3-tier duplicate check against published/rendered videos."""
    ledger = load_published_ledger(ledger_path=ledger_path, merge_mirrors=(ledger_path is None))
    c_full = f"{candidate_text} {title}".strip()
    c_concepts, c_nums = canonicalize_concept_tokens(c_full)
    c_key = canonical_key.strip() or generate_canonical_key(c_full)

    best_sim = 0.0
    best_reason = "NONE"
    best_rec: dict | None = None

    allowed_statuses = {"published", "rendered"} if include_rendered else {"published"}

    for rec in ledger.get("videos") or []:
        st = str(rec.get("status", "published"))
        if st not in allowed_statuses:
            continue
        r_key = str(rec.get("canonical_key", ""))
        r_concepts, r_nums = _record_concepts(rec)

        if c_key and r_key and c_key == r_key:
            best_sim, best_reason, best_rec = 1.0, "EXACT_CANONICAL_KEY", rec
            break

        # Strip generic framing/time modifiers; keep real distinctive subject anchors
        generic_filler = {"whatif", "what", "if", "hoga", "video", "scenario"}
        wrapper_modifiers = generic_filler | {
            "disappear", "stop", "crash", "ban", "fail", "earth", "india", "history", "future",
            "day", "year", "second", "minute", "hour", "week", "today", "tomorrow", "month", "decade",
            "kal", "abhi", "rahe", "rakha", "jaye", "jayein", "poori", "duniya", "hota", "kabhi", "bana",
            "subah", "shaam", "raat", "ghar", "shehar", "desh", "zindagi", "samay", "waqt", "time",
            "free", "band", "gayab", "zero", "badal", "badlega", "invent", "invented", "became", "become",
            "made", "create", "created", "started", "start", "exist", "existed", "never", "takra", "takraye",
            "hit", "hits", "collide", "strike", "2024", "2025", "2026", "2027",
            "log", "people", "world", "globe", "planet", "system", "rate", "value", "price", "mile",
            "milne", "lage", "chale", "ruke", "rukega", "badh", "gir", "pehle", "baad", "sabko", "har", "human",
        }
        c_core = c_concepts - generic_filler
        r_core = r_concepts - generic_filler
        if not c_core or not r_core:
            continue

        c_subjects = {t for t in (c_core - wrapper_modifiers) if not t.isdigit()} or {t for t in c_core if not t.isdigit()}
        r_subjects = {t for t in (r_core - wrapper_modifiers) if not t.isdigit()} or {t for t in r_core if not t.isdigit()}
        shared_subjects = c_subjects & r_subjects
        if not shared_subjects:
            continue

        overlap = c_core & r_core
        min_len = max(1, min(len(c_core), len(r_core)))
        raw_overlap_ratio = len(overlap) / min_len
        subj_union = max(1, len(c_subjects | r_subjects))
        subj_jaccard = len(shared_subjects) / subj_union
        # Require >=2 shared distinctive subjects OR high subject-set Jaccard (prevent 1 common noun false-matching unrelated topics)
        if len(shared_subjects) >= 2:
            overlap_ratio = raw_overlap_ratio
            subj_boost = min(0.92, (len(shared_subjects) / max(1, min(len(c_subjects), len(r_subjects)))) * 0.85)
        elif subj_jaccard >= 0.45:
            overlap_ratio = raw_overlap_ratio
            subj_boost = subj_jaccard * 0.88
        else:
            # Single shared noun inside two different multi-subject topics is weak partial overlap at most
            overlap_ratio = min(0.32, (len(overlap) / max(1, len(c_core | r_core))) * 1.15)
            subj_boost = subj_jaccard * 0.65
        jaccard = len(overlap) / max(1, len(c_core | r_core))

        # Tier 2: Explicit number + core subject fingerprint match (e.g., 500 + human/lifespan, 5 + oxygen, 7 + upi)
        shared_nums = c_nums & r_nums
        entity_num_score = 0.0
        reason = "CONCEPT_OVERLAP"
        if shared_nums and shared_subjects:
            if len(shared_subjects) >= 2 or (subj_jaccard >= 0.45 and len(c_subjects) <= 2):
                entity_num_score = 0.90
                reason = "ENTITY_NUMBER_MATCH"
            else:
                entity_num_score = max(0.35, min(0.60, overlap_ratio))
                reason = "ENTITY_NUMBER_PARTIAL"

        # Normalized string fuzzy comparison
        c_norm_str = " ".join(sorted(c_core))
        r_norm_str = " ".join(sorted(r_core))
        fuzzy = difflib.SequenceMatcher(None, c_norm_str, r_norm_str).ratio()

        sim = round(max(overlap_ratio, subj_boost, entity_num_score, 0.55 * jaccard + 0.45 * fuzzy), 3)
        if sim > best_sim:
            best_sim = sim
            best_reason = reason if entity_num_score >= overlap_ratio else (
                "FUZZY_CONCEPT_MATCH" if fuzzy > overlap_ratio else "CONCEPT_OVERLAP"
            )
            best_rec = rec

    is_dup = best_sim >= 0.45
    is_partial = 0.28 <= best_sim < 0.45
    return {
        "is_duplicate": is_dup,
        "is_partial_overlap": is_partial,
        "similarity": best_sim,
        "match_reason": best_reason if best_rec else "NONE",
        "candidate_canonical_key": c_key,
        "candidate_concepts": sorted(c_concepts),
        "matched_video": (
            {
                "canonical_key": best_rec.get("canonical_key"),
                "title": best_rec.get("title"),
                "topic": best_rec.get("topic"),
                "status": best_rec.get("status"),
                "platforms": best_rec.get("platforms", []),
                "published_at": best_rec.get("published_at"),
                "rendered_at": best_rec.get("rendered_at"),
            }
            if best_rec
            else None
        ),
        "ledger_count": len(ledger.get("videos") or []),
    }


def _extract_title_lines_pair(cfg: dict) -> tuple[str, str]:
    lines = cfg.get("title_lines") or []
    rendered: list[str] = []
    for line in lines[:2]:
        if isinstance(line, list):
            rendered.append("".join(str(seg.get("text", "")) for seg in line if isinstance(seg, dict) and seg.get("type") != "emoji").strip())
        elif isinstance(line, str):
            rendered.append(line.strip())
    l1 = rendered[0] if len(rendered) > 0 else ""
    l2 = rendered[1] if len(rendered) > 1 else ""
    return l1, l2


def _extract_title_from_cfg(cfg: dict) -> str:
    l1, l2 = _extract_title_lines_pair(cfg)
    return " ".join(p for p in (l1, l2) if p).strip()


def _srt_to_plain_text(srt_path: Path) -> str:
    if not srt_path.exists():
        return ""
    try:
        raw = srt_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""
    lines: list[str] = []
    for ln in raw.splitlines():
        s = ln.strip()
        if not s or s.isdigit() or "-->" in s:
            continue
        lines.append(s)
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def _extract_video_details(
    cfg: dict,
    config_path: Path | None = None,
    output_path: Path | None = None,
    script_text: str | None = None,
) -> dict:
    """Gather full video script, header lines, and video specs for persistent GitHub repo memory."""
    ep_dir = config_path.parent if config_path else None
    ep_meta: dict = {}
    if ep_dir and (ep_dir / "video_meta.json").exists():
        try:
            ep_meta = json.loads((ep_dir / "video_meta.json").read_text(encoding="utf-8"))
        except Exception:
            ep_meta = {}

    resolved_script = (script_text or cfg.get("script_text") or "").strip()
    if not resolved_script and ep_dir:
        for cand_name in ("script.txt", "narration.txt"):
            cand_p = ep_dir / cand_name
            if cand_p.exists():
                try:
                    resolved_script = re.sub(r"\s+", " ", cand_p.read_text(encoding="utf-8")).strip()
                except Exception:
                    resolved_script = ""
                if resolved_script:
                    break
    if not resolved_script and cfg.get("phrases"):
        resolved_script = " ".join(
            str(p.get("text", "")).strip() for p in cfg.get("phrases") or [] if isinstance(p, dict)
        ).strip()
    if not resolved_script and output_path:
        srt_cand = Path(output_path).with_suffix(".srt")
        resolved_script = _srt_to_plain_text(srt_cand)

    l1, l2 = _extract_title_lines_pair(cfg)
    l1 = l1 or str(ep_meta.get("line1_text") or "").strip()
    l2 = l2 or str(ep_meta.get("line2_text") or "").strip()

    duration_sec = None
    if cfg.get("phrases"):
        try:
            ends = [float(p["end"]) for p in cfg["phrases"] if isinstance(p, dict) and p.get("end") is not None]
            if ends:
                duration_sec = round(max(ends), 2)
        except Exception:
            pass
    if duration_sec is None and cfg.get("scenes"):
        try:
            ends = [float(s["end"]) for s in cfg["scenes"] if isinstance(s, dict) and s.get("end") is not None]
            if ends:
                duration_sec = round(max(ends), 2)
        except Exception:
            pass

    w = cfg.get("width")
    h = cfg.get("height")
    resolution = f"{w}x{h}" if (w and h) else None
    fps = int(cfg["fps"]) if cfg.get("fps") else None
    word_count = len(re.findall(r"[^\s]+", resolved_script)) if resolved_script else 0

    out_details = {
        "topic_override": str(ep_meta.get("topic") or "").strip(),
        "header_line1": l1,
        "header_line2": l2,
        "script_text": resolved_script,
        "word_count": word_count,
        "duration_sec": duration_sec,
        "resolution": resolution,
        "fps": fps,
        "output_filename": Path(output_path).name if output_path else None,
    }
    return out_details


def record_rendered_video(
    config_path: Path | None = None,
    output_path: Path | None = None,
    topic: str | None = None,
    title: str | None = None,
    canonical_key: str | None = None,
    script_text: str | None = None,
    duration_sec: float | None = None,
    resolution: str | None = None,
    fps: int | None = None,
    sync_git: bool = True,
    ledger_path: Path | None = None,
) -> dict:
    """Record every newly rendered Short/Reel (topic + full script + specs) and sync to GitHub memory automatically."""
    if ledger_path is None and (_is_temp_path(config_path) or _is_temp_path(output_path)):
        return {"recorded": False, "reason": "skipped_temp_test_render"}

    cfg_path_obj = Path(config_path) if config_path else None
    cfg: dict = {}
    if cfg_path_obj and cfg_path_obj.exists():
        try:
            cfg = json.loads(cfg_path_obj.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}

    details = _extract_video_details(cfg, config_path=cfg_path_obj, output_path=output_path, script_text=script_text)
    resolved_title = (title or _extract_title_from_cfg(cfg) or (Path(output_path).stem if output_path else "") or (cfg_path_obj.parent.name if cfg_path_obj else "")).strip()
    phrases_txt = " ".join(str(p.get("text", "")) for p in (cfg.get("phrases") or [])[:4] if isinstance(p, dict)).strip()
    resolved_topic = (topic or cfg.get("topic") or details.get("topic_override") or resolved_title or phrases_txt).strip()
    if not resolved_topic and not resolved_title:
        return {"recorded": False, "reason": "missing_topic_and_title"}

    concepts, _ = canonicalize_concept_tokens(f"{resolved_topic} {resolved_title}")
    ckey = (canonical_key or cfg.get("canonical_key") or generate_canonical_key(f"{resolved_topic} {resolved_title}")).strip()

    # Check if already matched semantically in ledger so we update instead of duplicating entry
    dup = check_topic_duplicate(resolved_topic, title=resolved_title, canonical_key=ckey, ledger_path=ledger_path)
    if dup["is_duplicate"] and dup["matched_video"]:
        ckey = dup["matched_video"]["canonical_key"]

    now = _now_iso()
    try:
        from .repo_memory import to_ist_iso as _to_ist_iso
        now_ist = _to_ist_iso(now)
    except Exception:
        now_ist = None
    new_rec = {
        "canonical_key": ckey,
        "topic": resolved_topic,
        "title": resolved_title or resolved_topic,
        "status": "rendered",
        "platforms": [],
        "concept_tags": sorted(concepts),
        "aliases": [x for x in dict.fromkeys([resolved_title, resolved_topic]) if x],
        "header_line1": details.get("header_line1") or "",
        "header_line2": details.get("header_line2") or "",
        "script_text": details.get("script_text") or "",
        "word_count": details.get("word_count") or 0,
        "duration_sec": round(float(duration_sec), 2) if duration_sec else details.get("duration_sec"),
        "resolution": resolution or details.get("resolution"),
        "fps": int(fps) if fps else details.get("fps"),
        "output_filename": details.get("output_filename"),
        "output_path": str(output_path) if output_path else None,
        "project_dir": str(Path(config_path).parent) if config_path else None,
        "rendered_at": now,
        "rendered_at_ist": now_ist,
    }
    # Strip empty None optional fields cleanly
    new_rec = {k: v for k, v in new_rec.items() if v is not None or k in ("platforms", "concept_tags", "aliases")}

    ledger = load_published_ledger(ledger_path=ledger_path, merge_mirrors=(ledger_path is None))
    videos = ledger["videos"]
    updated = False
    for idx, existing in enumerate(videos):
        if existing.get("canonical_key") == ckey:
            videos[idx] = _merge_video_records(existing, new_rec)
            updated = True
            break
    if not updated:
        videos.insert(0, new_rec)

    # Save to repo registry/published_videos.json + local + /sdcard mirrors AND push to GitHub
    # automatically so every built video (even if user forgets to say "publish") is permanently
    # stored in GitHub memory with its topic, script, and metadata.
    written = save_published_ledger(
        ledger,
        ledger_path=ledger_path,
        sync_mirrors=(ledger_path is None),
    )

    if ledger_path is None:
        try:
            from .repo_memory import allow_live_repo_memory, record_video_journal

            if allow_live_repo_memory():
                record_video_journal({
                    "canonical_key": ckey,
                    "topic": resolved_topic,
                    "title": new_rec.get("title"),
                    "status": "rendered",
                    "duration_sec": new_rec.get("duration_sec"),
                    "resolution": new_rec.get("resolution"),
                    "fps": new_rec.get("fps"),
                    "rendered_at": now,
                    "rendered_at_ist": now_ist,
                })
        except Exception:
            pass

    git_res = None
    if sync_git and ledger_path is None:
        short_name = (new_rec.get("title") or ckey)[:45]
        try:
            from .repo_memory import sync_memory_with_git

            gm = sync_memory_with_git(action="push", message=f"auto-save built video '{short_name}'")
            git_res = {"synced": True, **gm} if gm.get("ok") else sync_ledger_to_github(
                ledger_path=DEFAULT_REPO_LEDGER_PATH,
                commit_message=f"chore(memory): auto-save built video '{short_name}' [skip ci]",
                push=True,
            )
        except Exception:
            git_res = sync_ledger_to_github(
                ledger_path=DEFAULT_REPO_LEDGER_PATH,
                commit_message=f"chore(memory): auto-save built video '{short_name}' [skip ci]",
                push=True,
            )

    return {
        "recorded": True,
        "canonical_key": ckey,
        "status": "rendered",
        "script_saved": bool(new_rec.get("script_text")),
        "word_count": int(new_rec.get("word_count") or 0),
        "written_paths": written,
        "git_sync": git_res,
    }


def sync_ledger_to_github(
    ledger_path: Path | None = None,
    commit_message: str | None = None,
    push: bool = True,
) -> dict:
    """Safely commit and push ONLY registry/published_videos.json with [skip ci] (zero version bump)."""
    target = Path(ledger_path) if ledger_path else DEFAULT_REPO_LEDGER_PATH
    try:
        repo_root = subprocess.run(
            ["git", "-C", str(target.parent), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except Exception as exc:
        return {"synced": False, "pushed": False, "error": f"Not inside git repo: {exc}"}

    rel_path = os.path.relpath(str(target.resolve()), repo_root)
    msg = commit_message or f"chore(memory): sync published video ledger [skip ci]"
    if "[skip ci]" not in msg:
        msg = f"{msg} [skip ci]"

    try:
        subprocess.run(["git", "-C", repo_root, "add", rel_path], check=True, capture_output=True, text=True)
        diff_res = subprocess.run(["git", "-C", repo_root, "diff", "--cached", "--quiet", "--", rel_path])
        committed = False
        commit_sha = None
        if diff_res.returncode != 0:
            subprocess.run(
                ["git", "-C", repo_root, "commit", "-m", msg, "--only", rel_path],
                check=True,
                capture_output=True,
                text=True,
            )
            committed = True
            commit_sha = subprocess.run(
                ["git", "-C", repo_root, "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()

        pushed = False
        push_msg = "No new ledger changes to push." if not committed else "Committed locally."
        if push:
            # Check if ahead of upstream even if no new commit was created this call
            p_res = subprocess.run(["git", "-C", repo_root, "push", "origin", "HEAD"], capture_output=True, text=True, timeout=30)
            if p_res.returncode == 0:
                pushed = True
                push_msg = "Synced & pushed to origin cleanly (no version bump)."
            else:
                push_msg = f"Committed locally; git push deferred: {(p_res.stderr or p_res.stdout).strip()[:200]}"

        return {
            "synced": True,
            "committed": committed,
            "commit_sha": commit_sha,
            "pushed": pushed,
            "message": push_msg,
        }
    except Exception as exc:
        return {"synced": False, "pushed": False, "error": str(exc)}


def mark_video_published(
    topic: str | None = None,
    title: str | None = None,
    canonical_key: str | None = None,
    config_path: Path | None = None,
    platforms: Iterable[str] | str | None = None,
    platform_urls: dict | None = None,
    aliases: list[str] | None = None,
    concept_tags: list[str] | None = None,
    notes: str | None = None,
    sync_git: bool = True,
    ledger_path: Path | None = None,
) -> dict:
    """Mark a video as uploaded/published (defaults to Instagram+YouTube+Facebook) and sync GitHub memory."""
    ledger = load_published_ledger(ledger_path=ledger_path, merge_mirrors=(ledger_path is None))
    videos = ledger["videos"]

    cfg: dict = {}
    if config_path and Path(config_path).exists():
        try:
            cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
        except Exception:
            cfg = {}

    resolved_title = (title or _extract_title_from_cfg(cfg)).strip()
    resolved_topic = (topic or cfg.get("topic") or resolved_title).strip()
    target_key = (canonical_key or cfg.get("canonical_key") or "").strip()

    matched_idx: int | None = None
    if target_key:
        for i, v in enumerate(videos):
            if v.get("canonical_key") == target_key:
                matched_idx = i
                break

    if matched_idx is None and (resolved_topic or resolved_title):
        dup = check_topic_duplicate(resolved_topic or resolved_title, title=resolved_title, canonical_key=target_key, ledger_path=ledger_path)
        if dup["is_duplicate"] and dup["matched_video"]:
            mkey = dup["matched_video"]["canonical_key"]
            for i, v in enumerate(videos):
                if v.get("canonical_key") == mkey:
                    matched_idx = i
                    target_key = mkey
                    break

    # If user just says "maine video publish kar diya" without naming topic, pick latest rendered video!
    if matched_idx is None and not resolved_topic and not resolved_title and not target_key:
        for i, v in enumerate(videos):
            if v.get("status") == "rendered":
                matched_idx = i
                break
        if matched_idx is None and videos:
            matched_idx = 0

    if matched_idx is None and not resolved_topic and not resolved_title:
        raise ValueError("No topic/title provided and no rendered video found in ledger to mark published.")

    now = _now_iso()
    try:
        from .repo_memory import to_ist_iso as _to_ist_iso
        now_ist = _to_ist_iso(now)
    except Exception:
        now_ist = None

    if matched_idx is not None:
        base = dict(videos[matched_idx])
        base_title = resolved_title or str(base.get("title", ""))
        base_topic = resolved_topic or str(base.get("topic", "")) or base_title
        base_key = str(base.get("canonical_key") or target_key)
    else:
        base = {}
        base_title = resolved_title or resolved_topic
        base_topic = resolved_topic or resolved_title
        base_key = target_key or generate_canonical_key(f"{base_topic} {base_title}")

    auto_concepts, _ = canonicalize_concept_tokens(f"{base_topic} {base_title} {' '.join(aliases or [])}")
    if concept_tags:
        auto_concepts.update(str(t).strip().lower() for t in concept_tags if str(t).strip())

    alias_list = [x for x in dict.fromkeys([base_title, base_topic] + list(aliases or [])) if x]
    urls_clean = {k: str(v).strip() for k, v in (platform_urls or {}).items() if k in VALID_PLATFORMS and v}

    details = _extract_video_details(
        cfg,
        config_path=Path(config_path) if config_path else None,
        output_path=Path(cfg.get("output_path")) if cfg.get("output_path") else None,
    )
    norm_platforms = _normalize_platforms(platforms, default_all=True)
    pub_rec = {
        "canonical_key": base_key,
        "topic": base_topic,
        "title": base_title,
        "status": "published",
        "platforms": norm_platforms,
        "concept_tags": sorted(auto_concepts),
        "aliases": alias_list,
        "published_at": now,
        "published_at_ist": now_ist,
    }
    if details.get("header_line1"):
        pub_rec["header_line1"] = details["header_line1"]
    if details.get("header_line2"):
        pub_rec["header_line2"] = details["header_line2"]
    if details.get("script_text"):
        pub_rec["script_text"] = details["script_text"]
        pub_rec["word_count"] = details["word_count"]
    if details.get("duration_sec"):
        pub_rec["duration_sec"] = details["duration_sec"]
    if details.get("resolution"):
        pub_rec["resolution"] = details["resolution"]
    if details.get("fps"):
        pub_rec["fps"] = details["fps"]
    if urls_clean:
        pub_rec["platform_urls"] = urls_clean
    if notes:
        pub_rec["notes"] = notes.strip()
    if config_path:
        pub_rec["project_dir"] = str(Path(config_path).parent)

    merged_rec = _merge_video_records(base, pub_rec) if base else pub_rec
    if matched_idx is not None:
        videos[matched_idx] = merged_rec
    else:
        videos.insert(0, merged_rec)

    written = save_published_ledger(ledger, ledger_path=ledger_path, sync_mirrors=(ledger_path is None))

    # Also update channel_memory.json summary counter & videos_journal.jsonl safely
    if ledger_path is None:
        try:
            from .analytics_memory import load_channel_memory, _save_channel_memory

            mem = load_channel_memory()
            mem["published_videos_count"] = sum(1 for v in videos if v.get("status") == "published")
            mem["last_published_key"] = base_key
            _save_channel_memory(mem)
        except Exception:
            pass
        try:
            from .repo_memory import allow_live_repo_memory, record_video_journal

            if allow_live_repo_memory():
                record_video_journal({
                    "canonical_key": base_key,
                    "topic": base_topic,
                    "title": base_title,
                    "status": "published",
                    "platforms": norm_platforms,
                    "platform_urls": urls_clean or None,
                    "published_at": now,
                    "published_at_ist": now_ist,
                })
        except Exception:
            pass

    git_res = None
    if sync_git and ledger_path is None:
        short_name = (merged_rec.get("title") or base_key)[:45]
        try:
            from .repo_memory import sync_memory_with_git

            gm = sync_memory_with_git(action="push", message=f"mark '{short_name}' published")
            git_res = {"synced": True, **gm} if gm.get("ok") else sync_ledger_to_github(
                ledger_path=DEFAULT_REPO_LEDGER_PATH,
                commit_message=f"chore(memory): mark '{short_name}' published [skip ci]",
                push=True,
            )
        except Exception:
            git_res = sync_ledger_to_github(
                ledger_path=DEFAULT_REPO_LEDGER_PATH,
                commit_message=f"chore(memory): mark '{short_name}' published [skip ci]",
                push=True,
            )

    return {
        "status": "published",
        "record": merged_rec,
        "total_published": sum(1 for v in videos if v.get("status") == "published"),
        "total_tracked": len(videos),
        "written_paths": written,
        "git_sync": git_res,
    }


def list_published_videos(
    status: str = "all",
    include_scripts: bool = True,
    ledger_path: Path | None = None,
) -> dict:
    """Return tracked published/rendered video ledger summary, saved scripts, and counts per platform."""
    ledger = load_published_ledger(ledger_path=ledger_path, merge_mirrors=(ledger_path is None))
    videos = ledger.get("videos") or []
    st_filter = (status or "all").strip().lower()
    if st_filter in ("published", "rendered", "archived"):
        filtered = [v for v in videos if v.get("status") == st_filter]
    else:
        filtered = videos

    if not include_scripts:
        filtered = [{k: val for k, val in v.items() if k != "script_text"} for v in filtered]

    plat_counts = {p: 0 for p in DEFAULT_PLATFORMS}
    for v in videos:
        if v.get("status") == "published":
            for p in v.get("platforms") or []:
                if p in plat_counts:
                    plat_counts[p] += 1

    return {
        "channel": ledger.get("channel", "@SochWhatIf"),
        "updated_at": ledger.get("updated_at"),
        "repo_ledger_path": str(ledger_path or DEFAULT_REPO_LEDGER_PATH),
        "sdcard_mirror_path": str(get_sdcard_ledger_path()),
        "total_tracked": len(videos),
        "published_count": sum(1 for v in videos if v.get("status") == "published"),
        "rendered_pending_count": sum(1 for v in videos if v.get("status") == "rendered"),
        "scripts_saved_count": sum(1 for v in videos if bool(str(v.get("script_text") or "").strip())),
        "platform_counts": plat_counts,
        "videos": filtered,
    }


def load_suggested_history(
    suggested_path: Path | None = None,
    cooldown_hours: int = 72,
) -> dict[str, dict]:
    """Load ring-buffer of recently suggested What-If topics so fresh chats never repeat the same ideas."""
    sources = [Path(suggested_path)] if suggested_path else [DEFAULT_SUGGESTED_PATH, get_sdcard_suggested_path()]
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, int(cooldown_hours)))
    active: dict[str, dict] = {}
    for src in sources:
        if not src.exists():
            continue
        try:
            raw = json.loads(src.read_text(encoding="utf-8"))
        except Exception:
            continue
        for row in raw.get("suggestions") or []:
            if not isinstance(row, dict):
                continue
            ck = str(row.get("canonical_key") or "").strip()
            if not ck:
                continue
            ts_str = str(row.get("suggested_at") or "").strip()
            try:
                ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts < cutoff:
                    continue
            except Exception:
                pass
            prev = active.get(ck)
            if prev is None or str(row.get("suggested_at", "")) > str(prev.get("suggested_at", "")):
                active[ck] = row
    return active


def record_suggested_topics(
    topics: list[dict],
    suggested_path: Path | None = None,
    max_history: int = 240,
) -> list[str]:
    """Persist suggested canonical keys to local + /sdcard ring-buffer to rotate fresh topics across chats."""
    if not topics:
        return []
    targets = [Path(suggested_path)] if suggested_path else [DEFAULT_SUGGESTED_PATH, get_sdcard_suggested_path()]
    existing: dict[str, dict] = {}
    for src in targets:
        if not src.exists():
            continue
        try:
            raw = json.loads(src.read_text(encoding="utf-8"))
            for row in raw.get("suggestions") or []:
                if isinstance(row, dict) and row.get("canonical_key"):
                    ck = str(row["canonical_key"])
                    prev = existing.get(ck)
                    if prev is None or str(row.get("suggested_at", "")) > str(prev.get("suggested_at", "")):
                        existing[ck] = row
        except Exception:
            continue

    now = _now_iso()
    for item in topics:
        if not isinstance(item, dict):
            continue
        ck = str(item.get("canonical_key") or generate_canonical_key(f"{item.get('topic', '')} {item.get('title', '')}")).strip()
        if not ck:
            continue
        existing[ck] = {
            "canonical_key": ck,
            "topic": str(item.get("topic") or "")[:160],
            "category": str(item.get("category") or ""),
            "suggested_at": now,
        }

    ordered = sorted(existing.values(), key=lambda r: str(r.get("suggested_at") or ""), reverse=True)[:max_history]
    payload = json.dumps({"schema_version": 1, "updated_at": now, "suggestions": ordered}, indent=2, ensure_ascii=False) + "\n"
    written: list[str] = []
    for tgt in targets:
        try:
            tgt.parent.mkdir(parents=True, exist_ok=True)
            tgt.write_text(payload, encoding="utf-8")
            written.append(str(tgt))
        except Exception:
            pass
    return written


def hydrate_ledger_on_install() -> dict:
    """Restore/merge repo ledger + /sdcard backup into local memory on fresh install."""
    ledger = load_published_ledger(merge_mirrors=True)
    # Write local & /sdcard mirror (do not dirty repo tracking file unless already unchanged)
    now = _now_iso()
    out_data = {
        "schema_version": 1,
        "channel": ledger.get("channel", "@SochWhatIf"),
        "updated_at": ledger.get("updated_at") or now,
        "videos": ledger.get("videos") or [],
    }
    payload = json.dumps(out_data, indent=2, ensure_ascii=False) + "\n"
    synced_to: list[str] = []
    for tgt in (DEFAULT_LOCAL_LEDGER_PATH, get_sdcard_ledger_path()):
        try:
            tgt.parent.mkdir(parents=True, exist_ok=True)
            tgt.write_text(payload, encoding="utf-8")
            synced_to.append(str(tgt))
        except Exception:
            pass
    try:
        from .analytics_memory import load_channel_memory, _save_channel_memory

        mem = load_channel_memory()
        mem["published_videos_count"] = sum(1 for v in out_data["videos"] if v.get("status") == "published")
        _save_channel_memory(mem)
    except Exception:
        pass
    return {
        "hydrated_count": len(out_data["videos"]),
        "published_count": sum(1 for v in out_data["videos"] if v.get("status") == "published"),
        "synced_paths": synced_to,
    }
