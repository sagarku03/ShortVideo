"""Real-Time Multi-Source Deep Web Research & Consensus Verification Engine (50+ Sources).

Provides live, date-anchored, multi-engine web research without requiring paid API keys:
- Harvests live sources across Google News RSS (live 7d/30d/current-year freshness windows across IN/US/HI),
  Wikipedia Search + Full Extracts (EN/HI) + Cited Primary Reference Links (extlinks),
  Wikidata structured entities, OpenAlex (with reconstructed abstracts), Crossref, arXiv,
  PubMed E-utilities (with abstracts), Hacker News Algolia, and polite non-burst DuckDuckGo web search.
- Actually fetches and reads full HTML article/page bodies + publish timestamps (<meta>, JSON-LD, <time>, pubDate)
  in parallel across independent domains so facts are never blindly copied from 1 unverified source.
- Performs cross-domain numeric/date consensus verification, freshness/staleness detection against today's
  exact runtime clock, and merges optional agent-native web research sources (Antigravity search_web / Claude WebSearch / Gemini CLI).
"""

from __future__ import annotations

import email.utils
import hashlib
import html
import ipaddress
import json
import math
import os
import re
import socket
import sqlite3
import ssl
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

_MAX_URL_LEN = 4096
_BLOCKED_SCHEMES = frozenset({"file", "ftp", "gopher", "data", "javascript", "vbscript", "smb", "sftp", "jar"})
_BLOCKED_HOSTS = frozenset({
    "localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback",
    "metadata.google.internal", "169.254.169.254", "0.0.0.0", "0",
})
_DNS_REBIND_SUFFIXES = (".localhost", ".nip.io", ".sslip.io", ".xip.io", ".nip.name", ".1u.ms")
_CACHE_DIR = Path(os.environ.get("SHORTVIDEO_CACHE_DIR", str(Path.home() / ".config" / "shortvideo" / "cache")))
_CACHE_DB = _CACHE_DIR / "research_cache.db"
_RESEARCH_CACHE_TTL = int(os.environ.get("SHORTVIDEO_RESEARCH_CACHE_TTL", "3600") or "3600")
_DOSSIER_CACHE_DIR = _CACHE_DIR / "dossiers"
_DOSSIER_CACHE_TTL = int(os.environ.get("SHORTVIDEO_DOSSIER_CACHE_TTL", "14400") or "14400")
_MAX_CACHE_ROWS = 2000

_BROWSER_UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)
_BOT_HEADERS = {
    "User-Agent": "SochWhatIfDeepResearch/2.0 (+https://github.com/sagarku03/ShortVideo)",
    "Accept": "application/json, application/xml, text/xml, text/html;q=0.9",
}
_WEB_HEADERS = {
    "User-Agent": _BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8,hi;q=0.7",
}

_SSL_CTX = ssl.create_default_context()

_HINGLISH_SEARCH_MAP = {
    "insaan": "human",
    "insaanon": "humans",
    "log": "people",
    "zinda": "lifespan live",
    "umr": "lifespan age",
    "saal": "years",
    "din": "days",
    "ghante": "hours",
    "prithvi": "Earth",
    "dharti": "Earth",
    "duniya": "world Earth",
    "chand": "Moon",
    "suraj": "Sun",
    "samundar": "ocean",
    "paani": "water",
    "hawa": "air atmosphere",
    "nadiyan": "rivers",
    "ganga": "Ganges river",
    "bijli": "electricity power grid",
    "sona": "gold",
    "namak": "salt",
    "neend": "sleep",
    "ped": "trees",
    "jungle": "forest",
    "registan": "desert",
    "barf": "ice glacier",
    "madhumakkhiyan": "honey bees",
    "madhumakkhi": "honey bee",
    "gaadi": "vehicles cars",
    "shehar": "cities",
    "bharat": "India",
    "itihaas": "history",
    "shabd": "words",
    "ret": "sand",
    "gayab": "disappear vanish",
    "band": "shutdown outage stop",
    "ulta": "reverse",
    "pighal": "melt",
    "sookh": "dry up",
    "keemat": "price",
    "daam": "rate price",
    "bhaav": "rate price",
    "petrol": "petrol fuel price",
    "diesel": "diesel fuel price",
    "mehngai": "inflation",
    "sarkar": "government",
    "rupaye": "rupees INR",
}

_HINGLISH_STOPWORDS = {
    "agar", "kya", "ho", "hota", "hoti", "hoga", "hogi", "honge", "jaye", "jayein",
    "toh", "mein", "me", "se", "ka", "ki", "ke", "ko", "par", "aur", "ya", "ek", "sab",
    "saara", "saari", "saare", "poori", "poora", "bilkul", "sirf", "bhi", "hi",
    "kal", "aaj", "raat", "subah", "tak", "liye", "rahe", "rahein", "lage", "lagein",
    "sake", "sakte", "mile", "milega", "bachega", "dikhega", "badlega", "chale",
    "chalne", "aap", "aapka", "aapke", "ghar", "hamare", "kabhi", "hamesha",
    "reh", "jeene", "bhar", "kitna", "kitne", "kaisa", "kaisi", "kaun", "kaunsa",
    "what", "if", "the", "for", "and", "with", "from", "into", "happens", "would",
}

_TIME_SENSITIVE_RE = re.compile(
    r"\b(?:today|latest|current|currently|now|price|rate|cost|tariff|tax|gdp|inflation|stock|share|"
    r"nifty|sensex|crypto|bitcoin|gold price|silver price|fuel|petrol|diesel|lpg|repo rate|"
    r"election|government|law|policy|ban|rank|ranking|population|market|economy|"
    r"202[4-9]|abhi|aaj|is saal|naya|budget|upi|npci|rbi|ai model|launch|record|"
    r"keemat|daam|bhaav|mehngai)\b",
    re.I,
)

# Counterfactual / hypothetical markers: sentences with these frame imaginary outcomes rather than real-world baseline facts
_HYPOTHETICAL_CLAUSE_RE = re.compile(
    r"\b(?:what if|imagine|suppose|agar\b|maan lo|socho agar|ho jaye|band ho jaye|gayab ho jaye|"
    r"khatam ho jaye|ban jaye|rahe toh|udne lage|udne lagega|doob jayega|jam jayega|"
    r"kya hoga|hogi|honge|milne lage|mil jaye|na aaye|na hota|na hoti)\b",
    re.I,
)
_REAL_ASSERTION_VERB_RE = re.compile(
    r"\b(?:is|are|was|were|has|have|had|launch(?:ed)?|started|began|landed|born|died|contains?|consists?|"
    r"hai|hain|hota hai|hoti hai|hote hain|tha|thi|the|hua|hui|hue|shuru hua|utre|utara|"
    r"chalta hai|chalate hain|banta hai|aata hai|aati hai|milta hai|milti hai|rehta hai)\b",
    re.I,
)

_TIER1_DOMAIN_SUFFIXES = (".gov", ".edu", ".gov.in", ".nic.in", ".ac.in", ".ac.uk", ".gov.uk", ".edu.au")
_TIER1_DOMAINS = {
    "nasa.gov", "science.nasa.gov", "earthobservatory.nasa.gov", "noaa.gov", "climate.nasa.gov",
    "who.int", "worldbank.org", "data.worldbank.org", "imf.org", "un.org", "unesco.org",
    "rbi.org.in", "npci.org.in", "isro.gov.in", "pib.gov.in", "mospi.gov.in", "niti.gov.in",
    "nature.com", "science.org", "sciencemag.org", "pnas.org", "cell.com", "thelancet.com",
    "nejm.org", "nih.gov", "ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov", "pubmed.ncbi.nlm.nih.gov",
    "arxiv.org", "openalex.org", "crossref.org", "doi.org", "en.wikipedia.org", "hi.wikipedia.org",
    "wikidata.org", "britannica.com", "usgs.gov", "epa.gov", "eia.gov", "iea.org", "ipcc.ch",
    "oecd.org", "bis.org", "cdc.gov", "esa.int", "cern.ch", "mit.edu", "stanford.edu", "harvard.edu",
}
_TIER2_DOMAINS = {
    "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "bloomberg.com", "ft.com", "economist.com",
    "scientificamerican.com", "nationalgeographic.com", "newscientist.com", "livescience.com",
    "space.com", "phys.org", "sciencedaily.com", "sciencealert.com", "smithsonianmag.com",
    "quantamagazine.org", "theconversation.com", "ourworldindata.org", "statista.com",
    "thehindu.com", "indianexpress.com", "timesofindia.indiatimes.com", "economictimes.indiatimes.com",
    "livemint.com", "moneycontrol.com", "business-standard.com", "hindustantimes.com",
    "ndtv.com", "theprint.in", "scroll.in", "techcrunch.com", "arstechnica.com", "wired.com",
    "npr.org", "pbs.org", "aljazeera.com", "dw.com", "cnbc.com", "forbes.com", "wsj.com", "nytimes.com",
    "businesstoday.in", "thehindubusinessline.com", "bhimupi.org.in", "jagranjosh.com", "pib.gov.in",
}

_EXTLINK_SKIP_DOMAINS = {
    "web.archive.org", "archive.org", "archive.today", "archive.is", "webcitation.org",
    "wikidata.org", "wikimedia.org", "commons.wikimedia.org", "tools.wmflabs.org",
    "twitter.com", "x.com", "facebook.com", "instagram.com", "youtube.com", "youtu.be",
    "books.google.com", "worldcat.org", "issn.org", "viaf.org",
}

_NUMBER_UNIT_RE = re.compile(
    r"(?:"
    r"(?:₹|rs\.?|inr|\$|usd|eur|€)\s*\d+(?:[.,]\d+)?(?:\s*(?:crore|lakh|million|billion|trillion))?"
    r"|"
    r"\b\d+(?:[.,]\d+)?\s*(?:%|percent|km/h|km|m/s|meter|metre|sec|seconds?|min|minutes?|"
    r"hours?|ghante|days?|din|years?|saal|crore|lakh|million|billion|trillion|kg|tons?|"
    r"degrees?|°c|°f|inr|rs\.?|usd|log|people|times|x|guna)\b"
    r")",
    re.I,
)
_YEAR_RE = re.compile(r"\b(1[4-9]\d{2}|20[0-3]\d)\b")


def _extract_domain(url: str) -> str:
    try:
        host = urllib.parse.urlparse(url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def classify_domain_authority(url_or_domain: str) -> str:
    dom = _extract_domain(url_or_domain) if "://" in url_or_domain else url_or_domain.lower().strip()
    if dom.startswith("www."):
        dom = dom[4:]
    if not dom:
        return "TIER_3_GENERAL"
    if dom in _TIER1_DOMAINS or any(dom.endswith(s) for s in _TIER1_DOMAIN_SUFFIXES) or any(
        dom.endswith("." + d) for d in _TIER1_DOMAINS
    ):
        return "TIER_1_PRIMARY"
    if dom in _TIER2_DOMAINS or any(dom.endswith("." + d) for d in _TIER2_DOMAINS):
        return "TIER_2_REPUTABLE"
    return "TIER_3_GENERAL"


def _parse_date_any(raw: str | None) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt is not None:
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        pass
    iso_cand = re.sub(r"Z$", "+00:00", s)
    m_iso = re.search(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:[+-]\d{2}:?\d{2})?)?", iso_cand)
    if m_iso:
        frag = m_iso.group(0).replace(" ", "T")
        try:
            dt = datetime.fromisoformat(frag)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    m_ymd = re.search(r"\b(20\d{2}|19\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", s)
    if m_ymd:
        try:
            return datetime(int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3)), tzinfo=timezone.utc)
        except Exception:
            pass
    return None


def _compute_freshness(pub_dt: datetime | None, now_utc: datetime) -> dict:
    if pub_dt is None:
        return {"published_date": None, "age_days": None, "freshness_tier": "UNDATED"}
    delta_days = max(0, int((now_utc - pub_dt.astimezone(timezone.utc)).total_seconds() // 86400))
    if delta_days <= 7:
        tier = "LIVE_TODAY_7D"
    elif delta_days <= 30:
        tier = "RECENT_30D"
    elif delta_days <= 180:
        tier = "CURRENT_180D"
    elif delta_days <= 365:
        tier = "CURRENT_YEAR"
    else:
        tier = "HISTORICAL_OLDER"
    return {
        "published_date": pub_dt.astimezone(timezone.utc).strftime("%Y-%m-%d"),
        "age_days": delta_days,
        "freshness_tier": tier,
    }


def _normalize_obfuscated_ipv4(host: str) -> str | None:
    """Normalize octal, hex, decimal-int, or short-form IPv4 hostnames before SSRF checks."""
    cleaned = host.strip("[]")
    if cleaned.isdigit():
        try:
            val = int(cleaned, 8) if len(cleaned) > 1 and cleaned.startswith("0") and all(c in "01234567" for c in cleaned) else int(cleaned)
            if 0 <= val <= 0xFFFFFFFF:
                return f"{(val >> 24) & 0xFF}.{(val >> 16) & 0xFF}.{(val >> 8) & 0xFF}.{val & 0xFF}"
        except (ValueError, OverflowError):
            return None
        return None
    parts = cleaned.split(".")
    if not (1 <= len(parts) <= 4):
        return None
    try:
        vals: list[int] = []
        for p in parts:
            if not p:
                return None
            if len(p) > 1 and p.startswith("0") and all(c in "01234567" for c in p):
                vals.append(int(p, 8))
            elif p.lower().startswith("0x"):
                vals.append(int(p, 0))
            else:
                vals.append(int(p))
        if len(vals) == 2:
            vals = [vals[0], 0, 0, vals[1]]
        elif len(vals) == 3:
            vals = [vals[0], vals[1], 0, vals[2]]
        if len(vals) != 4 or any(o < 0 or o > 255 for o in vals):
            return None
        return ".".join(str(o) for o in vals)
    except (ValueError, OverflowError):
        return None


def _is_blocked_ip(ip: ipaddress._BaseAddress) -> bool:
    if getattr(ip, "ipv4_mapped", None):
        return _is_blocked_ip(ip.ipv4_mapped)
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or getattr(ip, "is_site_local", False)
    )


def validate_public_url(url: str) -> str:
    """Validate an outbound URL and reject loopback, private-LAN, metadata, or SSRF-bypass forms."""
    raw = (url or "").strip()
    if not raw or len(raw) > _MAX_URL_LEN:
        raise ValueError("Invalid or oversized URL.")
    if any(ch.isspace() or ord(ch) < 32 for ch in raw):
        raise ValueError("URL contains control/whitespace characters.")
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme.lower() in _BLOCKED_SCHEMES or parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    if parsed.username or parsed.password or "\\" in parsed.netloc:
        raise ValueError("URL credentials or backslash authority rejected.")
    host = (parsed.hostname or "").rstrip(".").lower()
    if not host or host in _BLOCKED_HOSTS or any(host.endswith(suf) for suf in _DNS_REBIND_SUFFIXES):
        raise ValueError(f"Blocked internal/rebinding host: {host}")
    norm_v4 = _normalize_obfuscated_ipv4(host)
    if norm_v4:
        ip = ipaddress.ip_address(norm_v4)
        if _is_blocked_ip(ip):
            raise ValueError(f"Blocked internal IPv4 target: {norm_v4}")
        return raw
    parsed_ip = None
    try:
        parsed_ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        parsed_ip = None
    if parsed_ip is not None:
        if _is_blocked_ip(parsed_ip):
            raise ValueError(f"Blocked internal IP target: {host}")
        return raw
    try:
        for info in socket.getaddrinfo(host, None):
            addr = info[4][0].split("%", 1)[0]
            ip = ipaddress.ip_address(addr)
            if _is_blocked_ip(ip):
                raise ValueError(f"Host {host} resolved to private/loopback IP {addr}")
    except socket.gaierror:
        return raw
    return raw


def _cache_get(url: str, ttl: int = _RESEARCH_CACHE_TTL) -> tuple[int, str, str] | None:
    if ttl <= 0:
        return None
    try:
        if not _CACHE_DB.exists():
            return None
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
        with sqlite3.connect(_CACHE_DB, timeout=1.5) as conn:
            row = conn.execute(
                "SELECT status, body, final_url, fetched_at FROM http_cache WHERE key = ?",
                (key,),
            ).fetchone()
            if row and (time.time() - float(row[3])) <= ttl:
                return int(row[0]), str(row[1]), str(row[2])
    except Exception:
        return None
    return None


def _cache_set(url: str, status: int, body: str, final_url: str) -> None:
    if _RESEARCH_CACHE_TTL <= 0 or status != 200 or not body:
        return
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
        now_ts = time.time()
        with sqlite3.connect(_CACHE_DB, timeout=1.5) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS http_cache ("
                "key TEXT PRIMARY KEY, url TEXT, status INTEGER, body TEXT, final_url TEXT, fetched_at REAL)"
            )
            conn.execute(
                "INSERT OR REPLACE INTO http_cache (key, url, status, body, final_url, fetched_at) VALUES (?, ?, ?, ?, ?, ?)",
                (key, url[:512], int(status), body[:350_000], final_url[:512], now_ts),
            )
            conn.execute(
                "DELETE FROM http_cache WHERE key IN ("
                "SELECT key FROM http_cache ORDER BY fetched_at DESC LIMIT -1 OFFSET ?)",
                (_MAX_CACHE_ROWS,),
            )
            conn.commit()
    except Exception:
        pass


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SAFE_OPENER = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=_SSL_CTX),
    urllib.request.HTTPHandler(),
    _SafeRedirectHandler(),
)


def _http_get_with_status(
    url: str,
    timeout: float = 5.5,
    headers: dict | None = None,
    use_cache: bool = True,
    max_retries: int = 1,
) -> tuple[int, str, str]:
    try:
        safe_url = validate_public_url(url)
    except ValueError:
        return 0, "", url
    if use_cache:
        cached = _cache_get(safe_url)
        if cached is not None:
            return cached
    req = urllib.request.Request(safe_url, headers=headers or _WEB_HEADERS)
    for attempt in range(max(1, max_retries + 1)):
        try:
            with _SAFE_OPENER.open(req, timeout=timeout) as resp:
                status = int(getattr(resp, "status", 200))
                final_url = resp.geturl()
                validate_public_url(final_url)
                raw_bytes = resp.read(350_000)
                charset = resp.headers.get_content_charset() or "utf-8"
                body = raw_bytes.decode(charset, errors="replace")
                if use_cache and status == 200 and body:
                    _cache_set(safe_url, status, body, final_url)
                return status, body, final_url
        except Exception:
            if attempt < max_retries:
                time.sleep(0.45 * (2 ** attempt))
                continue
            return 0, "", safe_url
    return 0, "", safe_url


def _http_get(url: str, timeout: float = 5.5, headers: dict | None = None) -> tuple[str, str]:
    _, body, final_url = _http_get_with_status(url, timeout=timeout, headers=headers)
    return body, final_url


def _translate_hinglish_to_search(text: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9\u0900-\u097F]+(?:[-'][A-Za-z0-9]+)?", text.lower())
    out = []
    seen = set()
    for t in tokens:
        if t in _HINGLISH_STOPWORDS or len(t) <= 1:
            continue
        mapped = _HINGLISH_SEARCH_MAP.get(t, t)
        for part in mapped.split():
            if part not in seen:
                seen.add(part)
                out.append(part)
    return " ".join(out[:9]).strip() or text.strip()[:80]


def is_time_sensitive_topic(text: str) -> bool:
    return bool(_TIME_SENSITIVE_RE.search(text or ""))


def _build_research_queries(
    topic: str,
    focus_claims: list[str] | None = None,
    now_utc: datetime | None = None,
) -> dict:
    now = now_utc or datetime.now(timezone.utc)
    yr = now.year
    clean_en = _translate_hinglish_to_search(topic)
    core_words = clean_en.split()
    short_core = " ".join(core_words[:5]).strip() or clean_en

    ddg_queries = [
        short_core,
        f"{short_core} {yr} facts statistics",
        f"{short_core} science mechanism impact",
        f"{short_core} India economy data {yr}",
    ]
    claim_queries: list[str] = []
    for cl in (focus_claims or [])[:2]:
        cl_en = _translate_hinglish_to_search(cl)
        cl_short = " ".join(cl_en.split()[:6]).strip()
        if cl_short and cl_short not in ddg_queries and cl_short not in claim_queries:
            claim_queries.append(cl_short)
    merged_ddg = [ddg_queries[0]] + claim_queries + ddg_queries[1:]

    news_queries = [
        (f"{short_core} when:7d", "en-IN", "IN", "IN:en"),
        (f"{short_core} when:30d", "en-IN", "IN", "IN:en"),
        (f"{short_core} {yr}", "en-US", "US", "US:en"),
        (f"{short_core}", "en-IN", "IN", "IN:en"),
        (f"{short_core}", "hi", "IN", "IN:hi"),
    ]
    return {
        "core_en_query": clean_en,
        "short_core_query": short_core,
        "ddg_queries": merged_ddg[:4],
        "quorum_queries": merged_ddg[:6],
        "news_queries": news_queries,
        "academic_query": short_core,
    }


def _search_mojeek_html(query: str, limit: int = 10, timeout: float = 6.0) -> list[dict]:
    """Keyless Mojeek HTML fallback search engine."""
    url = "https://www.mojeek.com/search?" + urllib.parse.urlencode({"q": query})
    status, raw, _ = _http_get_with_status(url, timeout=timeout, headers=_WEB_HEADERS)
    if status != 200 or not raw:
        return []
    out = []
    for block in re.findall(r'<li[^>]*>(.*?)</li>', raw, re.S):
        if 'class="title"' not in block and "<h2" not in block:
            continue
        href_m = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S | re.I)
        if not href_m:
            continue
        real_url = html.unescape(href_m.group(1)).strip()
        if not real_url.startswith(("http://", "https://")):
            continue
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", href_m.group(2)))).strip()
        snip_m = re.search(r'<p[^>]*class="s"[^>]*>(.*?)</p>', block, re.S | re.I)
        snippet = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", snip_m.group(1)))).strip() if snip_m else ""
        if title:
            out.append({
                "source_type": "web_search",
                "engine": "mojeek",
                "query": query,
                "url": real_url,
                "domain": _extract_domain(real_url),
                "authority_tier": classify_domain_authority(real_url),
                "title": title,
                "snippet": snippet,
            })
        if len(out) >= limit:
            break
    return out


def _search_brave_html(query: str, limit: int = 10, timeout: float = 6.0) -> list[dict]:
    """Keyless Brave HTML search fallback engine."""
    url = "https://search.brave.com/search?" + urllib.parse.urlencode({"q": query, "source": "web"})
    status, raw, _ = _http_get_with_status(url, timeout=timeout, headers=_WEB_HEADERS)
    if status != 200 or not raw:
        return []
    out = []
    for href, body in re.findall(r'data-type="web"[^>]*>.*?<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</div>\s*</div>', raw, re.S):
        real_url = html.unescape(href).strip()
        if "brave.com" in real_url:
            continue
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()
        if len(txt) < 12:
            continue
        title = txt[:140]
        out.append({
            "source_type": "web_search",
            "engine": "brave",
            "query": query,
            "url": real_url,
            "domain": _extract_domain(real_url),
            "authority_tier": classify_domain_authority(real_url),
            "title": title,
            "snippet": txt[:380],
        })
        if len(out) >= limit:
            break
    return out


def _search_yahoo_html(query: str, limit: int = 10, timeout: float = 6.0) -> list[dict]:
    """Keyless Yahoo web search fallback engine."""
    url = "https://search.yahoo.com/search?" + urllib.parse.urlencode({"p": query})
    status, raw, _ = _http_get_with_status(url, timeout=timeout, headers=_WEB_HEADERS)
    if status != 200 or not raw:
        return []
    out = []
    for href, title_html in re.findall(r'<a[^>]+class="[^"]*d-ib[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', raw, re.S):
        real_url = html.unescape(href).strip()
        if "/RU=" in real_url:
            m_ru = re.search(r"/RU=([^/]+)/R[KS]=", real_url)
            if m_ru:
                real_url = urllib.parse.unquote(m_ru.group(1))
        if not real_url.startswith(("http://", "https://")) or "yahoo.com" in _extract_domain(real_url):
            continue
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", title_html))).strip()
        if title:
            out.append({
                "source_type": "web_search",
                "engine": "yahoo",
                "query": query,
                "url": real_url,
                "domain": _extract_domain(real_url),
                "authority_tier": classify_domain_authority(real_url),
                "title": title,
                "snippet": "",
            })
        if len(out) >= limit:
            break
    return out


def _search_web_quorum(queries: list[str], limit_per_q: int = 10, timeout: float = 6.0) -> list[dict]:
    """Run DuckDuckGo + automatic keyless failover quorum (Mojeek / Brave / Yahoo) if DDG throttles."""
    ddg_rows = _search_duckduckgo_polite(queries[:2], limit_per_q=limit_per_q, timeout=timeout)
    if len(ddg_rows) >= 8:
        return ddg_rows
    alt_q = queries[0] if queries else ""
    sec_q = queries[2] if len(queries) > 2 else alt_q
    extra: list[dict] = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [
            ex.submit(_search_mojeek_html, alt_q, limit_per_q, timeout),
            ex.submit(_search_brave_html, alt_q, limit_per_q, timeout),
            ex.submit(_search_yahoo_html, sec_q, limit_per_q, timeout),
        ]
        for fut in as_completed(futs):
            try:
                extra.extend(fut.result() or [])
            except Exception:
                pass
    return ddg_rows + extra


def _search_duckduckgo_polite(queries: list[str], limit_per_q: int = 12, timeout: float = 6.0) -> list[dict]:
    """Run polite sequential DuckDuckGo HTML searches, backing off cleanly on HTTP 202."""
    out = []
    for idx, query in enumerate(queries[:2]):
        if idx > 0:
            time.sleep(0.7)
        url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
        status, raw, _ = _http_get_with_status(url, timeout=timeout, headers=_WEB_HEADERS)
        if status != 200 or not raw:
            break
        blocks = re.findall(
            r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<div[^>]*class="result\b|$)',
            raw,
            re.S,
        )
        for href, title_html, tail in blocks[:limit_per_q]:
            real_url = html.unescape(href).strip()
            if real_url.startswith("//"):
                real_url = "https:" + real_url
            if "duckduckgo.com/l/" in real_url:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(real_url).query)
                if qs.get("uddg"):
                    real_url = qs["uddg"][0]
            if not real_url.startswith(("http://", "https://")):
                continue
            title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", title_html))).strip()
            snip_m = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', tail, re.S) or re.search(
                r'class="result__snippet"[^>]*>(.*?)</div>', tail, re.S
            )
            snippet = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", snip_m.group(1)))).strip() if snip_m else ""
            if title and real_url:
                out.append({
                    "source_type": "web_search",
                    "query": query,
                    "url": real_url,
                    "domain": _extract_domain(real_url),
                    "authority_tier": classify_domain_authority(real_url),
                    "title": title,
                    "snippet": snippet,
                })
    return out


def _search_google_news_rss(
    query: str,
    hl: str = "en-IN",
    gl: str = "IN",
    ceid: str = "IN:en",
    limit: int = 20,
    timeout: float = 6.0,
    now_utc: datetime | None = None,
) -> list[dict]:
    now = now_utc or datetime.now(timezone.utc)
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({
        "q": query,
        "hl": hl,
        "gl": gl,
        "ceid": ceid,
    })
    raw, _ = _http_get(url, timeout=timeout, headers=_WEB_HEADERS)
    if not raw:
        return []
    out = []
    try:
        root = ET.fromstring(raw)
        for item in root.findall("./channel/item"):
            title = re.sub(r"\s+", " ", (item.findtext("title") or "")).strip()
            link = (item.findtext("link") or "").strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            desc_raw = item.findtext("description") or ""
            desc_clean = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", desc_raw))).strip()
            src_el = item.find("source")
            pub_name = (src_el.text or "").strip() if src_el is not None else ""
            pub_url = (src_el.attrib.get("url") or "").strip() if src_el is not None else ""
            pub_dt = _parse_date_any(pub_raw)
            fresh = _compute_freshness(pub_dt, now)
            dom = _extract_domain(pub_url) or _extract_domain(link) or pub_name.lower().replace(" ", "")
            auth = classify_domain_authority(pub_url or dom)
            if title and link:
                out.append({
                    "source_type": "google_news_rss",
                    "query": query,
                    "url": link,
                    "publisher": pub_name,
                    "domain": dom,
                    "authority_tier": auth,
                    "title": title,
                    "snippet": desc_clean[:500] or title,
                    "full_text": f"{title}. {desc_clean}".strip(),
                    "full_text_read": False,
                    **fresh,
                })
            if len(out) >= limit:
                break
    except Exception:
        return []
    return out


def _extract_html_article(raw_html: str, url: str, now_utc: datetime) -> dict:
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.S | re.I)
    page_title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", title_m.group(1)))).strip() if title_m else ""

    date_candidates: list[str] = []
    for pat in (
        r'<meta[^>]+(?:property|name)=["\'](?:article:published_time|article:modified_time|og:updated_time|pubdate|publishdate|date|DC\.date\.issued|parsely-pub-date)["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:article:published_time|article:modified_time|pubdate|date)["\']',
        r'"dateModified"\s*:\s*"([^"]+)"',
        r'"datePublished"\s*:\s*"([^"]+)"',
        r'<time[^>]+datetime=["\']([^"\']+)["\']',
    ):
        for m in re.findall(pat, raw_html[:65000], re.I):
            if m:
                date_candidates.append(m)
    pub_dt = None
    for cand in date_candidates:
        pub_dt = _parse_date_any(cand)
        if pub_dt is not None:
            break
    fresh = _compute_freshness(pub_dt, now_utc)

    stripped = re.sub(r"<(script|style|noscript|svg|nav|footer|aside|form|header)[^>]*>.*?</\1>", " ", raw_html, flags=re.S | re.I)
    # Remove noisy comment/cookie/promo containers before paragraph harvesting
    stripped = re.sub(
        r'<div[^>]+(?:class|id)=["\'][^"\']*(?:cookie|newsletter|sidebar|related-posts|promo|comment|share-bar)[^"\']*["\'][^>]*>.*?</div>',
        " ",
        stripped,
        flags=re.S | re.I,
    )
    paras = re.findall(r"<(?:p|li|h2|h3|blockquote|figcaption)[^>]*>(.*?)</(?:p|li|h2|h3|blockquote|figcaption)>", stripped, flags=re.S | re.I)
    clean_chunks = []
    seen_lines: set[str] = set()
    total_len = 0
    for p in paras:
        anchor_chars = sum(len(m) for m in re.findall(r"<a\b[^>]*>(.*?)</a>", p, flags=re.S | re.I))
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip()
        if len(txt) < 28:
            continue
        # High link-density paragraphs are usually navigation menus or link farms
        if anchor_chars > 0 and (anchor_chars / max(1, len(txt))) > 0.68:
            continue
        low = txt.lower()
        if low in seen_lines:
            continue
        if any(noise in low for noise in ("accept cookies", "privacy policy", "sign up for", "subscribe to", "javascript is disabled", "enable javascript", "all rights reserved", "read also:")):
            continue
        seen_lines.add(low)
        clean_chunks.append(txt)
        total_len += len(txt)
        if total_len >= 5000:
            break
    body_text = "\n".join(clean_chunks)
    if len(body_text) < 200:
        fallback = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", stripped))).strip()
        body_text = fallback[:3500]

    return {
        "page_title": page_title[:220],
        "body_text": body_text[:4800],
        "full_text_read": len(body_text) >= 180 and "cloudflare" not in page_title.lower(),
        **fresh,
    }


def _fetch_and_extract_page(item: dict, timeout: float = 5.5, now_utc: datetime | None = None) -> dict:
    now = now_utc or datetime.now(timezone.utc)
    url = item["url"]
    status, raw, final_url = _http_get_with_status(url, timeout=timeout, headers=_WEB_HEADERS)
    if status != 200 or not raw:
        return {
            **item,
            "full_text": item.get("snippet", ""),
            "full_text_read": False,
            "published_date": item.get("published_date"),
            "age_days": item.get("age_days"),
            "freshness_tier": item.get("freshness_tier", "UNDATED"),
        }
    parsed = _extract_html_article(raw, final_url, now)
    dom = _extract_domain(final_url) or item.get("domain", "")
    title = parsed["page_title"] or item.get("title", "")
    body = parsed["body_text"] or item.get("snippet", "")
    return {
        **item,
        "url": final_url,
        "domain": dom,
        "authority_tier": classify_domain_authority(final_url),
        "title": title,
        "full_text": body,
        "excerpt": body[:500],
        "full_text_read": parsed["full_text_read"],
        "published_date": parsed["published_date"] or item.get("published_date"),
        "age_days": parsed["age_days"] if parsed["age_days"] is not None else item.get("age_days"),
        "freshness_tier": parsed["freshness_tier"] if parsed["published_date"] else item.get("freshness_tier", "UNDATED"),
    }


def _search_wikipedia_full_and_citations(
    query: str,
    host: str = "en.wikipedia.org",
    limit: int = 5,
    timeout: float = 6.0,
    now_utc: datetime | None = None,
) -> tuple[list[dict], list[dict]]:
    """Fetch Wikipedia full extracts + external primary citation links (extlinks) using compliant bot headers."""
    now = now_utc or datetime.now(timezone.utc)
    s_url = f"https://{host}/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "list": "search",
        "srsearch": query,
        "srlimit": max(1, min(8, limit)),
        "format": "json",
    })
    raw_s, _ = _http_get(s_url, timeout=timeout, headers=_BOT_HEADERS)
    if not raw_s:
        return [], []
    try:
        hits = json.loads(raw_s).get("query", {}).get("search") or []
    except Exception:
        return [], []
    titles = [h.get("title") for h in hits if h.get("title")]
    if not titles:
        return [], []

    e_url = f"https://{host}/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "prop": "extracts|info|extlinks",
        "inprop": "url",
        "ellimit": 40,
        "explaintext": 1,
        "exchars": 5500,
        "titles": "|".join(titles[:limit]),
        "format": "json",
        "formatversion": 2,
        "redirects": 1,
    })
    raw_e, _ = _http_get(e_url, timeout=timeout, headers=_BOT_HEADERS)
    if not raw_e:
        return [], []

    wiki_docs: list[dict] = []
    ext_links: list[dict] = []
    seen_ext = set()
    try:
        pages = json.loads(raw_e).get("query", {}).get("pages") or []
        for p in pages:
            title = str(p.get("title", "")).strip()
            extract = str(p.get("extract", "")).strip()
            touched = _parse_date_any(p.get("touched"))
            fresh = _compute_freshness(touched, now)
            full_url = p.get("fullurl") or f"https://{host}/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
            if title and extract:
                wiki_docs.append({
                    "source_type": "wikipedia_full",
                    "query": query,
                    "url": full_url,
                    "domain": host,
                    "authority_tier": "TIER_1_PRIMARY",
                    "title": title,
                    "snippet": extract[:500],
                    "excerpt": extract[:500],
                    "full_text": extract[:5500],
                    "full_text_read": True,
                    **fresh,
                })
            for ex in p.get("extlinks") or []:
                eu = str(ex.get("url") or "").strip()
                if not eu.startswith(("http://", "https://")) or eu in seen_ext:
                    continue
                dom = _extract_domain(eu)
                if not dom or dom in _EXTLINK_SKIP_DOMAINS or any(dom.endswith("." + sk) for sk in _EXTLINK_SKIP_DOMAINS):
                    continue
                seen_ext.add(eu)
                ext_links.append({
                    "source_type": "wikipedia_citation",
                    "query": query,
                    "url": eu,
                    "domain": dom,
                    "authority_tier": classify_domain_authority(eu),
                    "title": f"Cited Reference ({dom}) for {title}",
                    "snippet": f"External reference cited on Wikipedia article '{title}'",
                })
    except Exception:
        return [], []
    return wiki_docs, ext_links


def _search_wikidata_facts(query: str, limit: int = 3, timeout: float = 5.5, now_utc: datetime | None = None) -> list[dict]:
    now = now_utc or datetime.now(timezone.utc)
    u = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbsearchentities",
        "search": query,
        "language": "en",
        "format": "json",
        "limit": limit,
    })
    raw, _ = _http_get(u, timeout=timeout, headers=_BOT_HEADERS)
    if not raw:
        return []
    out = []
    try:
        for h in json.loads(raw).get("search") or []:
            qid = h.get("id")
            label = h.get("label") or ""
            desc = h.get("description") or ""
            if qid and label:
                out.append({
                    "source_type": "wikidata_entity",
                    "query": query,
                    "url": f"https://www.wikidata.org/wiki/{qid}",
                    "domain": "wikidata.org",
                    "authority_tier": "TIER_1_PRIMARY",
                    "title": f"{label} ({qid})",
                    "snippet": f"{label}: {desc}".strip(),
                    "full_text": f"{label} ({qid}): {desc}".strip(),
                    "full_text_read": False,
                    "published_date": None,
                    "age_days": None,
                    "freshness_tier": "UNDATED",
                })
    except Exception:
        return []
    return out


def _reconstruct_openalex_abstract(inv: dict | None) -> str:
    if not isinstance(inv, dict) or not inv:
        return ""
    pos_words: list[tuple[int, str]] = []
    for word, positions in inv.items():
        if isinstance(positions, list):
            for pos in positions:
                pos_words.append((int(pos), word))
    pos_words.sort(key=lambda x: x[0])
    return " ".join(w for _, w in pos_words)


def _search_openalex_deep(query: str, limit: int = 10, timeout: float = 6.0, now_utc: datetime | None = None) -> list[dict]:
    now = now_utc or datetime.now(timezone.utc)
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode({
        "search": query,
        "per-page": max(1, min(15, limit)),
        "sort": "relevance_score:desc",
    })
    raw, _ = _http_get(url, timeout=timeout, headers=_BOT_HEADERS)
    if not raw:
        return []
    out = []
    try:
        for w in json.loads(raw).get("results") or []:
            title = str(w.get("title") or "").strip()
            pub_date = w.get("publication_date") or (f"{w.get('publication_year')}-01-01" if w.get("publication_year") else None)
            fresh = _compute_freshness(_parse_date_any(pub_date), now)
            abstract = _reconstruct_openalex_abstract(w.get("abstract_inverted_index"))
            doi_url = w.get("doi") or w.get("id") or ""
            if title:
                txt = f"{title}. {abstract}".strip()
                out.append({
                    "source_type": "openalex_paper",
                    "query": query,
                    "url": doi_url,
                    "domain": _extract_domain(doi_url) or "openalex.org",
                    "authority_tier": "TIER_1_PRIMARY",
                    "title": title,
                    "cited_by_count": w.get("cited_by_count", 0),
                    "snippet": (abstract or title)[:500],
                    "excerpt": (abstract or title)[:500],
                    "full_text": txt[:4000],
                    "full_text_read": bool(abstract),
                    **fresh,
                })
    except Exception:
        return []
    return out


def _search_crossref_deep(query: str, limit: int = 8, timeout: float = 6.0, now_utc: datetime | None = None) -> list[dict]:
    now = now_utc or datetime.now(timezone.utc)
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode({
        "query": query,
        "rows": max(1, min(12, limit)),
        "sort": "relevance",
    })
    raw, _ = _http_get(url, timeout=timeout, headers=_BOT_HEADERS)
    if not raw:
        return []
    out = []
    try:
        for it in json.loads(raw).get("message", {}).get("items") or []:
            titles = it.get("title") or []
            title = str(titles[0]).strip() if titles else ""
            if not title:
                continue
            abst = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(it.get("abstract") or "")))).strip()
            parts = ((it.get("published") or it.get("published-online") or it.get("created") or {}).get("date-parts") or [[]])[0]
            pub_str = None
            if len(parts) >= 3:
                pub_str = f"{parts[0]:04d}-{parts[1]:02d}-{parts[2]:02d}"
            elif len(parts) == 2:
                pub_str = f"{parts[0]:04d}-{parts[1]:02d}-01"
            elif len(parts) == 1:
                pub_str = f"{parts[0]:04d}-01-01"
            fresh = _compute_freshness(_parse_date_any(pub_str), now)
            u = it.get("URL") or ""
            txt = f"{title}. {abst}".strip()
            out.append({
                "source_type": "crossref_paper",
                "query": query,
                "url": u,
                "domain": _extract_domain(u) or "crossref.org",
                "authority_tier": "TIER_1_PRIMARY",
                "title": title,
                "snippet": (abst or title)[:500],
                "excerpt": (abst or title)[:500],
                "full_text": txt[:3500],
                "full_text_read": bool(abst),
                **fresh,
            })
    except Exception:
        return []
    return out


def _search_arxiv_deep(query: str, limit: int = 6, timeout: float = 6.0, now_utc: datetime | None = None) -> list[dict]:
    now = now_utc or datetime.now(timezone.utc)
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": max(1, min(10, limit)),
    })
    raw, _ = _http_get(url, timeout=timeout, headers=_BOT_HEADERS)
    if not raw:
        return []
    out = []
    try:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(raw)
        for entry in root.findall("atom:entry", ns):
            title = re.sub(r"\s+", " ", (entry.findtext("atom:title", namespaces=ns) or "")).strip()
            summary = re.sub(r"\s+", " ", (entry.findtext("atom:summary", namespaces=ns) or "")).strip()
            link = (entry.findtext("atom:id", namespaces=ns) or "").strip()
            pub = (entry.findtext("atom:updated", namespaces=ns) or entry.findtext("atom:published", namespaces=ns) or "").strip()
            fresh = _compute_freshness(_parse_date_any(pub), now)
            if title and link:
                out.append({
                    "source_type": "arxiv_preprint",
                    "query": query,
                    "url": link,
                    "domain": "arxiv.org",
                    "authority_tier": "TIER_1_PRIMARY",
                    "title": title,
                    "snippet": summary[:500],
                    "excerpt": summary[:500],
                    "full_text": f"{title}. {summary}"[:4000],
                    "full_text_read": bool(summary),
                    **fresh,
                })
    except Exception:
        return []
    return out


def _search_pubmed_deep(query: str, limit: int = 6, timeout: float = 6.0, now_utc: datetime | None = None) -> list[dict]:
    now = now_utc or datetime.now(timezone.utc)
    es_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode({
        "db": "pubmed",
        "term": query,
        "retmax": max(1, min(10, limit)),
        "retmode": "json",
    })
    raw_es, _ = _http_get(es_url, timeout=timeout, headers=_BOT_HEADERS)
    if not raw_es:
        return []
    try:
        pm_ids = json.loads(raw_es).get("esearchresult", {}).get("idlist") or []
    except Exception:
        return []
    if not pm_ids:
        return []

    ef_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + urllib.parse.urlencode({
        "db": "pubmed",
        "id": ",".join(pm_ids[:limit]),
        "retmode": "xml",
    })
    raw_ef, _ = _http_get(ef_url, timeout=timeout, headers=_BOT_HEADERS)
    if not raw_ef:
        return []
    out = []
    try:
        root = ET.fromstring(raw_ef)
        for art in root.findall(".//PubmedArticle"):
            pmid = (art.findtext(".//MedlineCitation/PMID") or "").strip()
            title = "".join(art.find(".//ArticleTitle").itertext()).strip() if art.find(".//ArticleTitle") is not None else ""
            abst_parts = ["".join(el.itertext()).strip() for el in art.findall(".//AbstractText")]
            abst = " ".join(p for p in abst_parts if p)
            yr = art.findtext(".//Journal/JournalIssue/PubDate/Year") or art.findtext(".//PubMedPubDate/Year")
            mo = (art.findtext(".//Journal/JournalIssue/PubDate/Month") or "01").strip()
            mo_map = {"jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05", "jun": "06", "jul": "07", "aug": "08", "sep": "09", "oct": "10", "nov": "11", "dec": "12"}
            mo_num = mo_map.get(mo[:3].lower(), mo.zfill(2) if mo.isdigit() else "01")
            pub_dt = _parse_date_any(f"{yr}-{mo_num}-01") if yr and yr.isdigit() else None
            fresh = _compute_freshness(pub_dt, now)
            if title and pmid:
                out.append({
                    "source_type": "pubmed_article",
                    "query": query,
                    "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    "domain": "pubmed.ncbi.nlm.nih.gov",
                    "authority_tier": "TIER_1_PRIMARY",
                    "title": title,
                    "snippet": (abst or title)[:500],
                    "excerpt": (abst or title)[:500],
                    "full_text": f"{title}. {abst}".strip()[:4000],
                    "full_text_read": bool(abst),
                    **fresh,
                })
    except Exception:
        return []
    return out


def _search_hn_algolia(query: str, limit: int = 8, timeout: float = 5.0, now_utc: datetime | None = None) -> list[dict]:
    now = now_utc or datetime.now(timezone.utc)
    url = "https://hn.algolia.com/api/v1/search_by_date?" + urllib.parse.urlencode({
        "query": query,
        "tags": "story",
        "hitsPerPage": max(1, min(12, limit)),
    })
    raw, _ = _http_get(url, timeout=timeout, headers=_WEB_HEADERS)
    if not raw:
        return []
    out = []
    try:
        for h in json.loads(raw).get("hits") or []:
            title = str(h.get("title") or "").strip()
            u = str(h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}").strip()
            fresh = _compute_freshness(_parse_date_any(h.get("created_at")), now)
            if title:
                out.append({
                    "source_type": "hackernews_discussion",
                    "query": query,
                    "url": u,
                    "domain": _extract_domain(u) or "news.ycombinator.com",
                    "authority_tier": classify_domain_authority(u),
                    "title": title,
                    "snippet": title,
                    "full_text": title,
                    "full_text_read": False,
                    **fresh,
                })
    except Exception:
        return []
    return out


def _normalize_agent_sources(agent_sources: list[dict] | None, now_utc: datetime) -> list[dict]:
    if not agent_sources:
        return []
    out = []
    for src in agent_sources:
        if not isinstance(src, dict):
            continue
        url = str(src.get("url") or "").strip()
        title = str(src.get("title") or "").strip()
        text = str(src.get("full_text") or src.get("snippet") or src.get("excerpt") or "").strip()
        if not (url or title or text):
            continue
        pub_dt = _parse_date_any(src.get("published_date") or src.get("date"))
        fresh = _compute_freshness(pub_dt, now_utc)
        dom = str(src.get("domain") or _extract_domain(url) or "agent_web_search").strip()
        out.append({
            "source_type": "agent_native_web_search",
            "query": str(src.get("query") or "agent_web_search"),
            "url": url or f"agent://{dom}/{len(out)+1}",
            "domain": dom,
            "authority_tier": classify_domain_authority(url or dom),
            "title": title or text[:90],
            "snippet": text[:500],
            "excerpt": text[:500],
            "full_text": text[:5000],
            "full_text_read": len(text) >= 140,
            **fresh,
        })
    return out


_WIRE_STRIP_RE = re.compile(
    r"(?:\s*[-|–—]\s*(?:reuters|pti|ani|afp|ap|ians|ndtv|hindu|indian express|times of india|mint|bbc|cnbc|moneycontrol).*$|\b(?:pti|ani|reuters|afp|ians|ap news)\b)",
    re.I,
)


def _wire_story_signature(title: str) -> str:
    """Normalize headline into a wire-story cluster ID to collapse syndicated news copies."""
    cleaned = _WIRE_STRIP_RE.sub("", title or "").lower()
    toks = [t for t in re.findall(r"[a-z0-9]{3,}", cleaned) if t not in _HINGLISH_STOPWORDS][:8]
    if len(toks) < 3:
        return ""
    return hashlib.sha1(" ".join(toks).encode("utf-8")).hexdigest()[:12]


def _bm25_score_docs(query_tokens: set[str], docs: list[dict], k1: float = 1.5, b: float = 0.75) -> list[tuple[float, dict]]:
    """Rank evidence documents for a claim using pure-Python Okapi BM25 + authority boost."""
    if not docs or not query_tokens:
        return [(0.0, d) for d in docs]
    tokenized: list[list[str]] = []
    df: Counter = Counter()
    for d in docs:
        txt = f"{d.get('title', '')} {d.get('text', '')}".lower()
        toks = re.findall(r"[a-z0-9]{2,}", txt)
        tokenized.append(toks)
        for q in set(toks) & query_tokens:
            df[q] += 1
    n_docs = len(docs)
    avg_dl = max(1.0, sum(len(t) for t in tokenized) / max(1, n_docs))
    scored: list[tuple[float, dict]] = []
    for d, toks in zip(docs, tokenized):
        tf = Counter(toks)
        dl = len(toks) or 1
        score = 0.0
        for q in query_tokens:
            if tf[q] == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[q] + 0.5) / (df[q] + 0.5))
            num = tf[q] * (k1 + 1.0)
            den = tf[q] + k1 * (1.0 - b + b * (dl / avg_dl))
            score += idf * (num / den)
        if score > 0:
            if d.get("authority_tier") == "TIER_1_PRIMARY":
                score *= 1.25
            elif d.get("authority_tier") == "TIER_2_REPUTABLE":
                score *= 1.1
        scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    return scored


def _extract_factual_claims_and_consensus(sources: list[dict], topic: str, now_utc: datetime) -> dict:
    """Extract quantitative/dated facts across sources and cross-check independent origin & domain consensus."""
    topic_toks = {
        t for t in re.findall(r"[a-z0-9]{3,}", _translate_hinglish_to_search(topic).lower())
        if t not in {"today", "latest", "2024", "2025", "2026", "2027", "impact", "facts", "data"}
    }
    fact_clusters: dict[str, list[dict]] = defaultdict(list)
    year_domain_map: dict[str, set[str]] = defaultdict(set)
    stale_time_sensitive_warnings: list[str] = []

    for idx, src in enumerate(sources):
        txt = f"{src.get('title', '')}. {src.get('full_text', '') or src.get('snippet', '')}"
        dom = src.get("domain") or src.get("url") or "unknown"
        origin_id = src.get("origin_cluster_id") or f"dom:{dom}:{idx if dom == 'unknown' else ''}"
        auth = src.get("authority_tier", "TIER_3_GENERAL")
        pub_date = src.get("published_date")
        age_days = src.get("age_days")

        sentences = re.split(r"(?<=[.!?])\s+|\n+", txt)
        for sent in sentences[:50]:
            s_clean = sent.strip()
            if len(s_clean) < 20 or len(s_clean) > 320:
                continue
            s_low = s_clean.lower()
            if topic_toks and not any(t in s_low for t in topic_toks):
                continue
            nums = _NUMBER_UNIT_RE.findall(s_clean)
            yrs = _YEAR_RE.findall(s_clean)
            for y in yrs:
                year_domain_map[y].add(dom)
            for n in nums[:3]:
                key = re.sub(r"\s+", "", n.lower()).strip()
                fact_clusters[key].append({
                    "metric": n.strip(),
                    "sentence": s_clean,
                    "domain": dom,
                    "origin_cluster": origin_id,
                    "authority_tier": auth,
                    "published_date": pub_date,
                    "age_days": age_days,
                    "url": src.get("url", ""),
                })

    consensus_facts = []
    single_source_claims = []
    for _, hits in fact_clusters.items():
        uniq_domains = list(dict.fromkeys(h["domain"] for h in hits if h["domain"]))
        uniq_origins = list(dict.fromkeys(h["origin_cluster"] for h in hits if h.get("origin_cluster")))
        indep_count = len(uniq_origins) if uniq_origins else len(uniq_domains)
        tier1_or_2 = any(h["authority_tier"] in ("TIER_1_PRIMARY", "TIER_2_REPUTABLE") for h in hits)
        hits_sorted = sorted(
            hits,
            key=lambda h: (
                0 if h["authority_tier"] == "TIER_1_PRIMARY" else (1 if h["authority_tier"] == "TIER_2_REPUTABLE" else 2),
                h["age_days"] if h["age_days"] is not None else 99999,
            ),
        )
        rep = hits_sorted[0]
        entry = {
            "metric": rep["metric"],
            "supporting_domains_count": len(uniq_domains),
            "independent_origins_count": indep_count,
            "supporting_domains": uniq_domains[:6],
            "authority_tier": rep["authority_tier"],
            "published_date": rep["published_date"],
            "representative_fact": rep["sentence"],
            "sample_url": rep["url"],
        }
        if indep_count >= 2 or rep["authority_tier"] == "TIER_1_PRIMARY":
            consensus_facts.append(entry)
        elif not tier1_or_2:
            single_source_claims.append(entry)

    consensus_facts.sort(
        key=lambda x: (
            -x["independent_origins_count"],
            -x["supporting_domains_count"],
            0 if x["authority_tier"] == "TIER_1_PRIMARY" else 1,
        )
    )
    top_years = sorted(
        ((y, len(doms), sorted(doms)[:5]) for y, doms in year_domain_map.items()),
        key=lambda x: (-x[1], x[0]),
    )[:12]

    if is_time_sensitive_topic(topic):
        fresh_30 = [s for s in sources if s.get("age_days") is not None and s["age_days"] <= 30]
        if len(fresh_30) < 3:
            stale_time_sensitive_warnings.append(
                f"Time-sensitive topic '{topic}' only found {len(fresh_30)} verified sources from last 30 days as of {now_utc.strftime('%Y-%m-%d')}."
            )

    return {
        "consensus_facts": consensus_facts[:25],
        "single_source_only_count": len(single_source_claims),
        "single_source_warnings": single_source_claims[:8],
        "consensus_years": [{"year": y, "domains_count": c, "domains": ds} for y, c, ds in top_years],
        "stale_warnings": stale_time_sensitive_warnings,
    }


def _collect_evidence_corpus(dossier: dict) -> list[dict]:
    if dossier.get("_evidence_texts"):
        return dossier["_evidence_texts"]
    return [
        {
            "domain": s.get("domain"),
            "authority_tier": s.get("authority_tier"),
            "published_date": s.get("published_date"),
            "age_days": s.get("age_days"),
            "url": s.get("url"),
            "title": s.get("title"),
            "text": f"{s.get('title', '')}. {s.get('excerpt') or s.get('snippet') or s.get('full_text') or ''}",
        }
        for s in (dossier.get("sources") or [])
    ]


def _sentence_supports_metric(sentence_text: str, num_val: str, full_unit_match: str, entity_keywords: set[str]) -> bool:
    """Check whether a source sentence actually pairs the numeric value/unit with the claim's subject."""
    s_low = sentence_text.lower()
    if entity_keywords and not any(k in s_low for k in entity_keywords):
        return False
    clean_num = num_val.replace(",", "")
    n_esc = re.escape(clean_num)
    full_low = full_unit_match.lower()
    # Require unit consistency for percentages and explicit magnitude scales
    if "%" in full_unit_match or "percent" in full_low:
        return bool(re.search(rf"(?<![\d.]){n_esc}(?:\.0+)?\s*(?:%|percent)\b", s_low))
    if any(u in full_low for u in ("crore", "lakh", "million", "billion", "trillion")):
        scale_cands = [re.escape(clean_num)]
        try:
            v = float(clean_num)
            if "crore" in full_low:
                # 1 crore = 10 million = 0.01 billion (e.g. 122 crore <-> 1.22 billion / 1220 million)
                m_val = v * 10.0
                b_val = v / 100.0
                scale_cands.append(re.escape(str(int(m_val)) if m_val.is_integer() else f"{m_val:g}"))
                scale_cands.append(re.escape(f"{b_val:.2f}".rstrip("0").rstrip(".")))
                if b_val >= 1.0:
                    scale_cands.append(re.escape(f"{b_val:.1f}".rstrip("0").rstrip(".")))
            elif "lakh" in full_low:
                # 1 lakh = 100 thousand = 0.1 million (e.g. 10 lakh <-> 1 million / 1000 thousand)
                k_val = v * 100.0
                m_val = v / 10.0
                scale_cands.append(re.escape(str(int(k_val)) if k_val.is_integer() else f"{k_val:g}"))
                scale_cands.append(re.escape(str(int(m_val)) if m_val.is_integer() else f"{m_val:g}"))
            elif "billion" in full_low:
                cr_val = v * 100.0
                scale_cands.append(re.escape(str(int(cr_val)) if cr_val.is_integer() else f"{cr_val:g}"))
            elif "million" in full_low:
                lk_val = v * 10.0
                scale_cands.append(re.escape(str(int(lk_val)) if lk_val.is_integer() else f"{lk_val:g}"))
        except ValueError:
            pass
        num_alt = "|".join(scale_cands)
        return bool(re.search(rf"(?<![\d.])(?:{num_alt})(?:,\d+)*(?:\.\d+)?\s*(?:crore|lakh|million|billion|trillion|cr|mn|bn|thousand|k|m|b)\b", s_low))
    return bool(re.search(rf"(?<![\d.]){n_esc}(?:,\d+)*(?:\.\d+)?\b", s_low))


def verify_claims_against_sources(
    claims: list[dict],
    dossier: dict,
    topic: str | None = None,
) -> dict:
    """Verify every real-world numeric, percentage, and year claim in a script against fetched multi-source evidence."""
    corpus = _collect_evidence_corpus(dossier)
    time_sensitive = is_time_sensitive_topic(topic or "")
    contradictions: list[dict] = []
    verified_claims: list[dict] = []
    unverified_numeric_claims: list[dict] = []
    stale_claim_warnings: list[str] = []
    claim_verdicts: list[dict] = []

    for cl in claims:
        sent = str(cl.get("claim", "")).strip()
        is_hypothetical = bool(_HYPOTHETICAL_CLAUSE_RE.search(sent)) and not bool(_REAL_ASSERTION_VERB_RE.search(sent))
        has_real_fact_verb = bool(_REAL_ASSERTION_VERB_RE.search(sent)) and not re.search(
            r"\b(?:agar|maan lo|socho)\b.*\b(?:hoga|hogi|honge|ho jaye|ban jayega|udne lagega)\b", sent, re.I
        )

        # Build rich matching keywords: canonical entities + Hinglish-translated words + high-signal acronyms (upi, ai, rbi)
        ent_toks = set()
        for e in cl.get("entities") or []:
            ent_toks.update(t for t in re.findall(r"[a-z0-9]{3,}", _translate_hinglish_to_search(e).lower()))
        raw_acronyms = {w.lower() for w in re.findall(r"\b[A-Z]{2,6}\b", sent) if w.lower() not in {"the", "and", "for", "but"}}
        sent_toks = set(t for t in re.findall(r"[a-z0-9]{3,}", _translate_hinglish_to_search(sent).lower()))
        sent_toks |= raw_acronyms
        core_sent_toks = {t for t in sent_toks if t not in {"mein", "aaj", "bhi", "sab", "par", "sirf", "real", "log", "people", "human"}}
        match_toks = ent_toks | core_sent_toks

        # Score evidence docs by BM25 relevance + exact entity/acronym overlap
        bm25_ranked = _bm25_score_docs(match_toks, corpus)
        matching_docs = []
        for bm25_val, doc in bm25_ranked:
            d_txt = f"{doc.get('title', '')} {doc.get('text', '')}".lower()
            acr_hits = sum(2 for a in raw_acronyms if re.search(rf"\b{re.escape(a)}\b", d_txt))
            tok_hits = sum(1 for t in core_sent_toks if re.search(rf"\b{re.escape(t)}\b", d_txt))
            ent_hits = sum(1 for t in ent_toks if re.search(rf"\b{re.escape(t)}\b", d_txt))
            total_hits = acr_hits + tok_hits + ent_hits
            min_req = 1 if raw_acronyms else (2 if len(match_toks) >= 2 else 1)
            if total_hits >= min_req:
                matching_docs.append((bm25_val + total_hits, doc))
        matching_docs.sort(key=lambda x: (-x[0], 0 if x[1].get("authority_tier") == "TIER_1_PRIMARY" else 1))
        rel_docs = [d for _, d in matching_docs[:50]]

        doc_year_counts: Counter = Counter()
        doc_year_urls: dict[str, list[str]] = defaultdict(list)
        rel_sentences: list[str] = []
        for d in rel_docs:
            dt_txt = f"{d.get('title', '')}. {d.get('text', '')}"
            rel_sentences.extend(re.split(r"(?<=[.!?])\s+|\n+", dt_txt))
            for y in set(_YEAR_RE.findall(dt_txt)):
                weight = 2 if d.get("authority_tier") == "TIER_1_PRIMARY" else 1
                doc_year_counts[y] += weight
                if d.get("url") and len(doc_year_urls[y]) < 3:
                    doc_year_urls[y].append(str(d["url"]))

        # 1. Strict Year Contradiction Check
        claimed_years = [y for y in (cl.get("years") or []) if not (is_hypothetical and not has_real_fact_verb)]
        year_issue = None
        if claimed_years and rel_docs:
            for cy in claimed_years:
                sup_weight = doc_year_counts.get(cy, 0)
                stronger = [(y, c) for y, c in doc_year_counts.most_common(4) if y != cy and c >= 2 and c > sup_weight]
                if sup_weight == 0 and stronger:
                    top_y, top_c = stronger[0]
                    year_issue = {
                        "sentence_index": cl["sentence_index"],
                        "claim": sent,
                        "type": "YEAR_CONTRADICTION",
                        "claimed_value": cy,
                        "evidence_consensus": top_y,
                        "evidence_urls": doc_year_urls.get(top_y, [])[:3],
                        "message": (
                            f"Sentence {cl['sentence_index']} claims year {cy}, but {top_c} authoritative source signals "
                            f"for {sorted(match_toks)[:4]} point to {top_y} ({doc_year_urls.get(top_y, [])[:2]})."
                        ),
                    }
                    contradictions.append(year_issue)

        # 2. Real-World Percentage / Concrete Metric Support Check (sentence-level co-occurrence!)
        pct_or_qty = re.findall(
            r"\b\d+(?:[.,]\d+)?\s*(?:%|(?:percent|crore|lakh|million|billion|trillion)\b)",
            sent,
            re.I,
        )
        low_sent = sent.lower()
        asserts_reality = has_real_fact_verb or any(
            kw in low_sent for kw in ("hota hai", "bhara hai", "chalta hai", "chalate hain", "banati", "launch hua", "duniya ka")
        )
        unverified_hit = False
        if pct_or_qty and asserts_reality and not _HYPOTHETICAL_CLAUSE_RE.search(sent):
            subj_keys = {t for t in (core_sent_toks | raw_acronyms) if len(t) >= 2}
            for full_m in pct_or_qty[:2]:
                num_m = re.match(r"(\d+(?:[.,]\d+)?)", full_m.strip())
                num_val = num_m.group(1) if num_m else full_m.strip()
                confirmed = any(_sentence_supports_metric(rs, num_val, full_m, subj_keys) for rs in rel_sentences)
                if not confirmed:
                    unverified_hit = True
                    sample_urls = [str(d.get("url")) for d in rel_docs[:3] if d.get("url")]
                    unverified_numeric_claims.append({
                        "sentence_index": cl["sentence_index"],
                        "claim": sent,
                        "type": "UNVERIFIED_REAL_METRIC",
                        "claimed_value": full_m.strip(),
                        "evidence_urls": sample_urls,
                        "message": (
                            f"Sentence {cl['sentence_index']} asserts '{full_m.strip()}' for {sorted(subj_keys)[:4]}, "
                            f"but none of {len(rel_docs)} retrieved web sources confirmed '{full_m.strip()}' in context — verify or correct."
                        ),
                    })

        if time_sensitive and asserts_reality and rel_docs:
            dated_rel = [d for d in rel_docs if d.get("age_days") is not None]
            if dated_rel and min(d["age_days"] for d in dated_rel) > 180:
                stale_claim_warnings.append(
                    f"Sentence {cl['sentence_index']} touches time-sensitive fact, but matched docs are >180 days old."
                )

        # 5-tier strict evidence verdict: never mark zero-source factual assertions as confirmed
        indep_origins = len({d.get("origin_cluster_id") or d.get("domain") for d in rel_docs if d.get("domain")})
        if year_issue:
            verdict = "false"
        elif cl.get("has_extreme_absolute"):
            verdict = "misleading"
        elif unverified_hit or (asserts_reality and not rel_docs):
            verdict = "unverifiable"
        elif indep_origins >= 2 or any(d.get("authority_tier") == "TIER_1_PRIMARY" for d in rel_docs):
            verdict = "confirmed"
        else:
            verdict = "plausible" if rel_docs else "unverifiable"

        claim_verdicts.append({
            "sentence_index": cl["sentence_index"],
            "claim": sent,
            "verdict": verdict,
            "matched_sources_count": len(rel_docs),
            "independent_origins_count": indep_origins,
            "is_hypothetical_framing": is_hypothetical and not has_real_fact_verb,
        })

        if not year_issue and verdict in {"confirmed", "plausible"}:
            verified_claims.append({
                "sentence_index": cl["sentence_index"],
                "matched_sources_count": len(rel_docs),
                "verdict": verdict,
            })

    return {
        "contradictions": contradictions,
        "unverified_numeric_claims": unverified_numeric_claims,
        "stale_claim_warnings": stale_claim_warnings,
        "verified_claims_count": len(verified_claims),
        "claim_verdicts": claim_verdicts,
    }


def deep_research_topic(
    topic: str,
    focus_claims: list[str] | None = None,
    min_sources: int = 50,
    max_web_pages: int = 28,
    agent_sources: list[dict] | None = None,
    out_path: Path | str | None = None,
    geo: str = "IN",
) -> dict:
    """Execute real-time 50+ source multi-engine deep web research with full-page reading & consensus cross-checks."""
    now_utc = datetime.now(timezone.utc)
    today_iso = now_utc.strftime("%Y-%m-%d")

    # Fast dossier cache reuse across discover_topics -> research_topic -> fact_check -> prep_video
    dossier_cache_key = hashlib.sha256(
        f"{today_iso}|{geo.upper()}|{topic.strip().lower()}|{min_sources}".encode("utf-8")
    ).hexdigest()[:24]
    dossier_cache_file = _DOSSIER_CACHE_DIR / f"{dossier_cache_key}.json"
    if _DOSSIER_CACHE_TTL > 0 and not focus_claims and not agent_sources and dossier_cache_file.exists():
        try:
            age_s = time.time() - dossier_cache_file.stat().st_mtime
            if 0 <= age_s <= _DOSSIER_CACHE_TTL:
                cached = json.loads(dossier_cache_file.read_text(encoding="utf-8"))
                if int(cached.get("sources_checked_count", 0)) >= int(min_sources):
                    cached["from_dossier_cache"] = True
                    if out_path:
                        p = Path(out_path).resolve()
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_text(json.dumps(cached, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                        cached["saved_dossier_path"] = str(p)
                    return cached
        except Exception:
            pass

    q_plan = _build_research_queries(topic, focus_claims=focus_claims, now_utc=now_utc)
    time_sensitive = is_time_sensitive_topic(topic)

    raw_candidates: list[dict] = _normalize_agent_sources(agent_sources, now_utc)
    engine_counts: Counter = Counter()
    if raw_candidates:
        engine_counts["agent_native_web_search"] = len(raw_candidates)

    wiki_citation_candidates: list[dict] = []

    # Phase 1: Parallel retrieval across reliable multi-domain engines + polite non-burst DDG
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {}
        futs[ex.submit(_search_web_quorum, q_plan["quorum_queries"], 12, 6.0)] = ("web_quorum", None)
        for nq, hl, gl, ceid in q_plan["news_queries"]:
            futs[ex.submit(_search_google_news_rss, nq, hl, gl, ceid, 20, 6.0, now_utc)] = ("gnews", gl)
        futs[ex.submit(_search_wikipedia_full_and_citations, q_plan["short_core_query"], "en.wikipedia.org", 5, 6.0, now_utc)] = ("wiki_en", None)
        futs[ex.submit(_search_wikipedia_full_and_citations, q_plan["short_core_query"], "hi.wikipedia.org", 3, 6.0, now_utc)] = ("wiki_hi", None)
        for cl in (focus_claims or [])[:6]:
            cl_clean = str(cl).strip()
            cl_q = " ".join(_translate_hinglish_to_search(cl_clean).split()[:4]) if len(cl_clean.split()) > 4 else cl_clean
            if cl_q:
                futs[ex.submit(_search_wikipedia_full_and_citations, cl_q, "en.wikipedia.org", 2, 5.5, now_utc)] = ("wiki_claim", None)
                futs[ex.submit(_search_google_news_rss, f"{cl_q} when:365d", "en-IN", "IN", "IN:en", 8, 5.0, now_utc)] = ("gnews", "IN")
        futs[ex.submit(_search_wikidata_facts, q_plan["short_core_query"], 4, 5.5, now_utc)] = ("wikidata", None)
        futs[ex.submit(_search_openalex_deep, q_plan["academic_query"], 10, 6.0, now_utc)] = ("openalex", None)
        futs[ex.submit(_search_crossref_deep, q_plan["academic_query"], 8, 6.0, now_utc)] = ("crossref", None)
        futs[ex.submit(_search_arxiv_deep, q_plan["academic_query"], 6, 6.0, now_utc)] = ("arxiv", None)
        futs[ex.submit(_search_pubmed_deep, q_plan["academic_query"], 6, 6.0, now_utc)] = ("pubmed", None)
        futs[ex.submit(_search_hn_algolia, q_plan["short_core_query"], 8, 5.0, now_utc)] = ("hn", None)

        for fut in as_completed(futs):
            label, _ = futs[fut]
            try:
                res = fut.result()
            except Exception:
                res = []
            if label.startswith("wiki_"):
                docs, cites = res if isinstance(res, tuple) else ([], [])
                engine_counts[label] += len(docs)
                engine_counts["wiki_citations"] += len(cites)
                raw_candidates.extend(docs)
                wiki_citation_candidates.extend(cites)
            else:
                rows = res or []
                engine_counts[label] += len(rows)
                raw_candidates.extend(rows)

    # Combine direct web links (DDG + Wikipedia cited primary links) to read FULL HTML articles
    crawl_pool = [r for r in raw_candidates if r.get("source_type") == "web_search"] + wiki_citation_candidates
    tier_rank = {"TIER_1_PRIMARY": 0, "TIER_2_REPUTABLE": 1, "TIER_3_GENERAL": 2}
    crawl_pool.sort(key=lambda r: (tier_rank.get(r.get("authority_tier", "TIER_3_GENERAL"), 2), 0 if r.get("source_type") == "web_search" else 1))

    web_to_fetch: list[dict] = []
    other_sources: list[dict] = []
    seen_urls: set[str] = set()
    domain_fetch_quota: Counter = Counter()

    for r in crawl_pool:
        u = str(r.get("url") or "").split("#")[0]
        if not u or u in seen_urls:
            continue
        seen_urls.add(u)
        dom = r.get("domain", "")
        if len(web_to_fetch) < max_web_pages and domain_fetch_quota[dom] < 2:
            domain_fetch_quota[dom] += 1
            web_to_fetch.append(r)
        else:
            other_sources.append({**r, "full_text": r.get("snippet", ""), "full_text_read": False})

    for r in raw_candidates:
        if r.get("source_type") == "web_search":
            continue
        u = str(r.get("url") or "").split("#")[0]
        key = u or str(r.get("title") or "").lower()
        if not key or key in seen_urls:
            continue
        seen_urls.add(key)
        other_sources.append(r)

    # Phase 2: Parallel full HTML page crawl + publish-date metadata extraction
    fetched_pages: list[dict] = []
    if web_to_fetch:
        with ThreadPoolExecutor(max_workers=14) as ex:
            page_futs = [ex.submit(_fetch_and_extract_page, item, 5.5, now_utc) for item in web_to_fetch]
            for fut in as_completed(page_futs):
                try:
                    fetched_pages.append(fut.result())
                except Exception:
                    pass

    all_sources = fetched_pages + other_sources
    for src in all_sources:
        if not src.get("origin_cluster_id"):
            sig = _wire_story_signature(str(src.get("title", "")))
            src["origin_cluster_id"] = f"wire:{sig}" if sig else f"dom:{src.get('domain', 'unknown')}"
    all_sources.sort(
        key=lambda s: (
            0 if s.get("full_text_read") else 1,
            tier_rank.get(s.get("authority_tier", "TIER_3_GENERAL"), 2),
            s.get("age_days") if s.get("age_days") is not None else (999 if time_sensitive else 500),
        )
    )

    consensus = _extract_factual_claims_and_consensus(all_sources, topic, now_utc)
    unique_domains = sorted({s.get("domain", "") for s in all_sources if s.get("domain")})
    unique_origins = sorted({s.get("origin_cluster_id", "") for s in all_sources if s.get("origin_cluster_id")})
    full_read_count = sum(1 for s in all_sources if s.get("full_text_read"))
    tier1_count = sum(1 for s in all_sources if s.get("authority_tier") == "TIER_1_PRIMARY")
    tier2_count = sum(1 for s in all_sources if s.get("authority_tier") == "TIER_2_REPUTABLE")
    fresh_7d = sum(1 for s in all_sources if s.get("age_days") is not None and s["age_days"] <= 7)
    fresh_30d = sum(1 for s in all_sources if s.get("age_days") is not None and s["age_days"] <= 30)
    fresh_365d = sum(1 for s in all_sources if s.get("age_days") is not None and s["age_days"] <= 365)

    compact_sources = []
    for idx, s in enumerate(all_sources, start=1):
        txt = str(s.get("full_text") or s.get("snippet") or "")
        compact_sources.append({
            "rank": idx,
            "source_type": s.get("source_type"),
            "authority_tier": s.get("authority_tier"),
            "domain": s.get("domain"),
            "origin_cluster_id": s.get("origin_cluster_id"),
            "publisher": s.get("publisher") or s.get("domain"),
            "title": s.get("title"),
            "url": s.get("url"),
            "published_date": s.get("published_date"),
            "age_days": s.get("age_days"),
            "freshness_tier": s.get("freshness_tier"),
            "full_text_read": bool(s.get("full_text_read")),
            "excerpt": txt[:900] if s.get("full_text_read") else txt[:400],
        })

    passed_min = len(all_sources) >= min_sources
    dossier = {
        "topic": topic,
        "as_of_utc": now_utc.isoformat(),
        "researched_at_utc": now_utc.isoformat(),
        "research_date": today_iso,
        "is_time_sensitive_topic": time_sensitive,
        "min_sources_required": min_sources,
        "sources_checked_count": len(all_sources),
        "passed_min_sources": passed_min,
        "unique_domains_count": len(unique_domains),
        "independent_origins_count": len(unique_origins),
        "full_text_sources_read": full_read_count,
        "agent_native_sources_count": int(engine_counts.get("agent_native_web_search", 0)),
        "authority_breakdown": {
            "tier1_primary": tier1_count,
            "tier2_reputable": tier2_count,
            "tier3_general": max(0, len(all_sources) - tier1_count - tier2_count),
        },
        "freshness_breakdown": {
            "live_7d": fresh_7d,
            "recent_30d": fresh_30d,
            "current_365d": fresh_365d,
        },
        "engine_breakdown": dict(engine_counts),
        "queries_executed": q_plan,
        "consensus_facts": consensus["consensus_facts"],
        "consensus_years": consensus["consensus_years"],
        "single_source_only_count": consensus["single_source_only_count"],
        "single_source_warnings": consensus["single_source_warnings"],
        "stale_warnings": consensus["stale_warnings"],
        "sources": compact_sources,
        "_evidence_texts": [
            {
                "domain": s.get("domain"),
                "origin_cluster_id": s.get("origin_cluster_id"),
                "authority_tier": s.get("authority_tier"),
                "published_date": s.get("published_date"),
                "age_days": s.get("age_days"),
                "url": s.get("url"),
                "title": s.get("title"),
                "text": str(s.get("full_text") or s.get("snippet") or "")[:3200],
            }
            for s in all_sources
        ],
    }

    if _DOSSIER_CACHE_TTL > 0 and not focus_claims and not agent_sources:
        try:
            _DOSSIER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            dossier_cache_file.write_text(json.dumps(dossier, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except Exception:
            pass

    if out_path:
        p = Path(out_path).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(dossier, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        dossier["saved_dossier_path"] = str(p)

    return dossier
