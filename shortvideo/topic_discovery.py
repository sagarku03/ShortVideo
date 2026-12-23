"""Autonomous What-If Topic Discovery & Viral Scoring Engine (@SochWhatIf).

Combines live public signals (Google Trends RSS, YouTube Autocomplete, Wikimedia Pageviews),
high-TAM Evergreen What-If angles, niche Outlier patterns, past-project deduplication, and a
5-pillar scientific scorer (Curiosity Gap, STEPPS Arousal/DM Shares, TAM, Velocity/Shelf-Life,
and @SochWhatIf Niche + YPP Ad-Safety) — zero paid external APIs required.
"""

import json
import os
import random
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .hook_retention_scoring import (
    CONCRETE_RE,
    CURIOSITY_RE,
    STAKE_RE,
    YOU_RE,
    _extract_tokens,
    lint_packaging,
    rank_outliers,
    score_hooks,
    score_single_hook,
)
from .published_history import (
    _is_temp_path,
    check_topic_duplicate,
    generate_canonical_key,
    load_published_ledger,
    load_suggested_history,
    record_suggested_topics,
)
from .analytics_memory import load_channel_memory
from .topic_bank import CURATED_WHATIF_BANK, TOPIC_CATEGORIES
from .web_research import _parse_date_any, validate_public_url

_HTTP_HEADERS = {"User-Agent": "SochWhatIfStudio/1.2 (+https://github.com/sagarku03/ShortVideo)"}

# Strictly banned by NICHE_LOCK (psychology/moralizing), YPP Sensitive Events (gore/tragedy/hate),
# or partisan political brawls / celebrity gossip / sports live scores.
_DISALLOWED_TOPIC_RE = re.compile(
    r"\b(?:dopamine|self[- ]help|morning routine|mindset hack|psychology trick|attract girls|"
    r"crush|sigma|motivational|astrology|horoscope|rashifal|kundli|vastu|"
    r"murder|suicide|rape|gore|genocide|porn|nsfw|terrorism|communal riot|"
    r"share price|ipo gmp|lottery|exam result|men's basketball|womens basketball|live score|"
    r"song|lyrics|dj\s+remix|ringtone|whatsapp\s+status|full\s+movie|trailer|teaser|web\s+series|bhojpuri|"
    r"bigg boss|box office|divorce|wedding|netanyahu|trump|biden|modi|rahul gandhi|"
    r"parliament|election|poll|vote|minister|tariff|bilateral|ceasefire|airstrike|hostage)\b",
    re.I,
)

_TRAGIC_SENSITIVE_RE = re.compile(
    r"\b(?:kill|kills|killed|killing|dead|dies|died|death|deaths|dead bodies|massacre|"
    r"fatal|casualties|injured|injury|trapped|plane crash|terror attack|assassination|murdered|shooting|shot)\b",
    re.I,
)

_TAM_HIGH_WORDS = {
    "oxygen", "hawa", "paani", "water", "samundar", "ocean", "sona", "gold", "rupee", "paisa",
    "money", "upi", "internet", "wifi", "phone", "mobile", "bijli", "electricity", "suraj", "sun",
    "chand", "moon", "prithvi", "earth", "gravity", "petrol", "oil", "train", "flight", "shehar",
    "city", "india", "bharat", "delhi", "mumbai", "taj", "kohinoor", "titanic", "sleep", "neend",
    "plastic", "coffee", "salt", "namak", "trees", "ped", "ai", "robots", "satellite", "gps",
}

_AROUSAL_SHARE_WORDS = {
    "gayab", "vanish", "band", "stop", "freeze", "crash", "collapse", "flood", "doob", "explode",
    "free", "unlimited", "double", "10x", "100x", "illegal", "ban", "secret", "locked", "tabah",
    "shock", "ulta", "reverse", "zero", "last", "aakhiri", "khatam", "udega", "andhera", "alert",
}

_INDIA_EVERYDAY_RELATABLE_WORDS = {
    "chai", "petrol", "diesel", "upi", "train", "metro", "exam", "coaching", "school", "office",
    "bijli", "paani", "traffic", "cricket", "sabzi", "doodh", "ration", "pankha", "mobile", "wifi",
    "roti", "aata", "chawal", "auto", "rickshaw", "rent", "salary", "padosi", "kirana",
}

_OVERDONE_GENERIC_SCIFI_RE = re.compile(
    r"\b(?:gravity\s+(?:(?:switch(?:es|ed|ing)?|turns?|turned|goes)\s+off|band|gayab|off|disappears?)|"
    r"earth\s+stops?\s+spinning|(?:moon|chand|sun|suraj|humans?)\s+(?:achanak\s+)?(?:disappears?|vanishes?|gayab\s+ho\s+jay))\b",
    re.I,
)

_UNGROUNDED_MAGIC_RE = re.compile(
    r"\b(?:achanak\s+ek\s+raat\s+mein\s+gayab|ek\s+pal\s+mein\s+gayab|bina\s+kisi\s+wajah\s+gayab)\b",
    re.I,
)

_PLAUSIBLE_TRIGGER_WORDS = {
    "asteroid", "takra", "solar", "storm", "cyber", "hack", "server", "outage", "strike",
    "niyam", "law", "rule", "policy", "tax", "tariff", "mausam", "climate", "drought",
    "flood", "ai", "gene", "medical", "satellite", "gps", "battery", "faisla", "machine",
    "factory", "fuel", "dam", "network", "system", "research", "invention", "discovery",
}

# Domain adapters converting clean live trend subjects into Ad-Safe Hinglish Branching-Timeline What-If scenarios
_DOMAIN_ADAPTERS = [
    {
        "category": "economy",
        "match": r"\b(?:gold|silver|sona|bitcoin|crypto|rupee|dollar|rbi|bank|banking|upi|tax|nifty|sensex|petrol|diesel|fuel|inflation|rent|emi)\b",
        "templates_hinglish": [
            "Agar Naye Global Faisle Se {entity} Ki Keemat Aaj Raat 3 Guna Badh Jaye, Toh Ghar Se Bazaar Tak Aage Kya Hoga?",
            "Agar Kal Subah Sarkar {entity} Par Naya Niyam Laga De, Toh Hamari Daily Zindagi Kaise Badlegi?",
            "Agar Technical Crash Ki Wajah Se {entity} 7 Din Freeze Rahe, Toh Sabse Pehle Kya Asar Dikhega?",
        ],
        "title_tpls": [
            "Agar {short_entity} 3x Badhe Toh?",
            "Agar {short_entity} Niyam Badle?",
            "Agar {short_entity} 7 Din Ruke?",
        ],
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "Niyam Badal Jaye? 💰",
        "worlds": [
            "World 1: Middle-Class Indian Living Room & Local Market Counter (warm daylight)",
            "World 2: Bank Counter & Household Budget Fallout (amber-blue contrast)",
        ],
    },
    {
        "category": "technology",
        "match": r"\b(?:ai|chatgpt|gemini|openai|google|apple|iphone|android|5g|6g|internet|server|outage|whatsapp|instagram|meta|youtube|cyber|hacker|drone|chip|semiconductor|tesla|starlink|robot|robots|quantum|battery)\b",
        "templates_hinglish": [
            "Agar Ek Bade Cyber Attack Ya Server Crash Se {entity} 7 Din Ruk Jaye, Toh Aage Zindagi Kaise Chalegi?",
            "Agar Aane Wale Saal Mein {entity} Har Ghar Mein 10x Tez Aur Sasta Ho Jaye, Toh Aage Kya Badlega?",
            "Agar Kal Se {entity} Ka Naya AI Update Sabka Kaam Badal De, Toh Agle Mahine Kya Hoga?",
        ],
        "title_tpls": [
            "Agar {short_entity} Crash Ho Toh?",
            "Agar {short_entity} 10x Tez Ho?",
            "Agar {short_entity} Badal Jaye?",
        ],
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "System Badal Jaye? ⚡",
        "worlds": [
            "World 1: Bustling Indian Metro Commute With Frozen Phone Screens (warm morning)",
            "World 2: Darkened Server Corridor & Analog Paper Backup Desk (stark red glow)",
        ],
    },
    {
        "category": "science_space",
        "match": r"\b(?:isro|nasa|moon|chand|sun|solar|eclipse|grahan|asteroid|comet|mars|space|satellite|rocket|spacex|black hole|aurora|gaganyaan|chandrayaan|gravity|universe)\b",
        "templates_hinglish": [
            "Agar {entity} Ke Orbit Ya Raste Mein Real Badlav Aa Jaye, Toh Agle 48 Ghante Prithvi Par Kya Hoga?",
            "Agar Kal Subah {entity} Ka Asar Satellites Aur Tides Par Padne Lage, Toh Duniya Mein Pehle Kya Badlega?",
            "Agar {entity} Ki Wajah Se Bharat Ke Mausam Aur Raat-Din Badlein, Toh Aage Zindagi Kaisi Hogi?",
        ],
        "title_tpls": [
            "Agar {short_entity} Rasta Badle?",
            "Agar {short_entity} Orbit Badle?",
            "Agar {short_entity} Asar Dikhe?",
        ],
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "Takra Jaye Toh? 🚀",
        "worlds": [
            "World 1: Rooftop Night-Sky Observation Deck In India (deep indigo & glowing horizon)",
            "World 2: Global Tide & Space Control Room Map (stark radar cyan + orange)",
        ],
    },
    {
        "category": "earth_nature",
        "match": r"\b(?:rain|monsoon|heatwave|flood|earthquake|cyclone|glacier|ocean|river|ganga|yamuna|air|aqi|pollution|climate|volcano|himalaya|forest|wildlife)\b",
        "templates_hinglish": [
            "Agar Badalte Mausam Ki Wajah Se {entity} Apna Pattern Badal Le, Toh Hamare Shehron Mein Aage Kya Hoga?",
            "Agar Kal Se {entity} Poore Bharat Mein 3 Guna Zyada Tez Ho Jaye Toh Aage Zindagi Kaise Chalegi?",
            "Agar Sookhe Ya Badlav Se {entity} 30 Din Tham Jaye, Toh Prakriti Aur Ghar Par Kya Asar Padega?",
        ],
        "title_tpls": [
            "Agar {short_entity} Pattern Badle?",
            "Agar {short_entity} 3x Badhe?",
            "Agar {short_entity} 30 Din Ruke?",
        ],
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "Pattern Badal Jaye? 🌍",
        "worlds": [
            "World 1: Everyday Indian City Street & Riverfront Embankment (dramatic sky)",
            "World 2: Satellite Coastal Relief Map & Weather Radar Perspective (storm blue)",
        ],
    },
    {
        "category": "human_body",
        "match": r"\b(?:sleep|neend|brain|heart|dna|longevity|blood|vaccine|virus|sleepy|oxygen|nutrition|muscle|eye|vision|memory)\b",
        "templates_hinglish": [
            "Agar Future Medical Science Se Insaan Mein {entity} Badal Jaye, Toh Roz Ki Zindagi Aage Kaisi Hogi?",
            "Agar Naye Gene Update Se Har Insaan Mein {entity} Ka Asar 2 Guna Tez Ho Jaye Toh Kya Badlega?",
        ],
        "title_tpls": [
            "Agar {short_entity} Badal Jaye?",
            "Agar {short_entity} 2x Tez Ho?",
        ],
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "2x Badal Jaye Toh? 🧠",
        "worlds": [
            "World 1: Relatable Indian Morning Living Room Comic Scene (warm sunlight)",
            "World 2: Clean Microscopic Human Biology Cutaway Illustration (crisp cyan)",
        ],
    },
    {
        "category": "society_paradox",
        "match": r"\b(?:canal|strait|hormuz|suez|passport|visa|border|port|shipping|metro|train|flight|airport|highway|traffic|school|exam|workweek)\b",
        "templates_hinglish": [
            "Agar Kisi Bade Strike Ya Naye Law Se {entity} 30 Din Ruk Jaye, Toh Aapki Daily Life Mein Aage Kya Hoga?",
            "Agar Kal Se {entity} Poore Desh Mein Naye Niyam Se Bilkul Free Ho Jaye Toh Kya Badlega?",
        ],
        "title_tpls": [
            "Agar {short_entity} 30 Din Ruke?",
            "Agar {short_entity} Free Ho Jaye?",
        ],
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "Niyam Badal Jaye? ⚠️",
        "worlds": [
            "World 1: Busy Indian Metro / Airport Gate Or Maritime Route (vivid daylight)",
            "World 2: Local Market Price Board & Empty Station Platform (amber twilight)",
        ],
    },
    {
        "category": "history",
        "match": r"\b(?:taj mahal|harappa|mughal empire|british empire|titanic|library of alexandria|ashoka|roman empire|ancient monument|indus valley|independence|partition|divided|separated|world war)\b",
        "templates_hinglish": [
            "Agar Itihaas Mein {entity} Ka Woh Ek Faisla Alag Hua Hota, Toh Aaj 2026 Ka Bharat Aur Duniya Kaisi Hoti?",
        ],
        "title_tpls": ["Agar {short_entity} Itihaas Badalta?"],
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "Alag Hua Hota Toh? 🏛️",
        "worlds": [
            "World 1: Dramatic Historical Turning-Point Hall (warm parchment contrast)",
            "World 2: Alternate Present-Day 2026 City Skyline (crisp cool slate)",
        ],
    },
]

EVERGREEN_WHATIF_BANK = CURATED_WHATIF_BANK


def _parse_traffic_min(raw: str) -> int:
    """Parse Google Trends traffic tokens like '50K+', '5M+', or '200,000+' into minimum integer volume."""
    cleaned = re.sub(r"\s+", "", (raw or "").upper()).rstrip("+")
    if not cleaned:
        return 0
    mult = 1
    if cleaned.endswith("M"):
        mult = 1_000_000
        cleaned = cleaned[:-1]
    elif cleaned.endswith("K"):
        mult = 1_000
        cleaned = cleaned[:-1]
    try:
        return int(float(cleaned.replace(",", "")) * mult)
    except ValueError:
        digits = re.sub(r"[^0-9]", "", cleaned)
        return int(digits) if digits else 0


def _fetch_url(url: str, timeout: float = 4.0) -> str | None:
    try:
        safe = validate_public_url(url)
    except ValueError:
        return None
    req = urllib.request.Request(safe, headers=_HTTP_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return None


def fetch_google_trends_rss(geo: str = "IN", limit: int = 12, timeout: float = 4.0) -> list[dict]:
    """Fetch live daily trending topics from public Google Trends RSS without API keys."""
    url = f"https://trends.google.com/trending/rss?geo={urllib.parse.quote(geo.upper())}"
    raw = _fetch_url(url, timeout=timeout)
    if not raw:
        return []
    out = []
    try:
        root = ET.fromstring(raw)
        ns = {"ht": "https://trends.google.com/trending/rss"}
        for rank, item in enumerate(root.findall("./channel/item"), start=1):
            title = re.sub(r"\s+", " ", (item.findtext("title") or "")).strip()
            traffic_el = item.find("ht:approx_traffic", ns)
            news_el = item.find("ht:news_item/ht:news_item_title", ns)
            pub_raw = (item.findtext("pubDate") or "").strip()
            pub_dt = _parse_date_any(pub_raw) if pub_raw else None
            traffic_raw = (traffic_el.text or "").strip() if traffic_el is not None else ""
            traffic_num = _parse_traffic_min(traffic_raw)
            headline = re.sub(r"\s+", " ", (news_el.text or "")).strip() if news_el is not None else ""
            if title:
                out.append({
                    "source": f"google_trends_{geo.upper()}",
                    "rank": rank,
                    "query": title,
                    "traffic_raw": traffic_raw,
                    "traffic_num": traffic_num,
                    "started_at": pub_dt.isoformat() if pub_dt else None,
                    "context": headline,
                })
            if len(out) >= limit:
                break
    except Exception:
        return []
    return out


def fetch_wikimedia_spikes(project: str = "en.wikipedia", limit: int = 15, timeout: float = 4.0) -> list[dict]:
    """Fetch top daily Wikipedia articles via public Wikimedia REST API to catch attention spikes."""
    skip_prefixes = ("Main_Page", "Special:", "Wikipedia:", "Portal:", "File:", "Help:", "Category:", "मुखपृष्ठ")
    for days_ago in (1, 2):
        dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
        url = (
            f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{project}/all-access/"
            f"{dt:%Y/%m/%d}"
        )
        raw = _fetch_url(url, timeout=timeout)
        if not raw:
            continue
        try:
            data = json.loads(raw)
            articles = data["items"][0]["articles"]
            out = []
            for row in articles:
                art = str(row.get("article", "")).strip()
                if not art or any(art.startswith(p) for p in skip_prefixes):
                    continue
                out.append({
                    "source": f"wikimedia_{project}",
                    "query": art.replace("_", " "),
                    "views": int(row.get("views", 0)),
                    "rank": int(row.get("rank", 999)),
                })
                if len(out) >= limit:
                    break
            if out:
                return out
        except Exception:
            continue
    return []


def fetch_autocomplete_whatif(
    queries: list[str] | None = None,
    timeout: float = 4.0,
    rng: random.Random | None = None,
) -> list[dict]:
    """Fetch real-time YouTube search suggestions for rising What-If phrasing with rotating seed variety."""
    base_seeds = ["agar duniya ", "kya hota agar ", "what if earth ", "what if india "]
    rotating_pool = [
        "what if humans ", "what if space ", "what if future ", "what if money ",
        "what if animals ", "what if ai ", "agar bharat ", "agar insaan ",
        "what if ocean ", "what if sun ", "agar sab ", "kya hoga agar ",
    ]
    if queries:
        seeds = list(queries)[:8]
    else:
        local_rng = rng or random.Random()
        picked = local_rng.sample(rotating_pool, k=min(4, len(rotating_pool)))
        seeds = base_seeds + picked

    seen = set()
    out = []
    for q in seeds[:8]:
        url = (
            "https://suggestqueries.google.com/complete/search?"
            + urllib.parse.urlencode({"client": "firefox", "ds": "yt", "q": q})
        )
        raw = _fetch_url(url, timeout=timeout)
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
            suggestions = parsed[1] if isinstance(parsed, list) and len(parsed) > 1 else []
            for s in suggestions:
                text = str(s).strip()
                if text and text.lower() not in seen:
                    seen.add(text.lower())
                    out.append({"source": "youtube_autocomplete", "seed": q.strip(), "query": text})
        except Exception:
            continue
    return out


def fetch_google_news_top_stories(
    geo: str = "IN",
    limit: int = 15,
    timeout: float = 5.0,
) -> list[dict]:
    """Fetch real-time top breaking headlines from Google News RSS as fresh Today-dated trend seeds."""
    g = geo.upper()
    params = {"hl": "en-IN", "gl": "IN", "ceid": "IN:en"} if g == "IN" else {"hl": "en-US", "gl": g, "ceid": f"{g}:en"}
    url = "https://news.google.com/rss?" + urllib.parse.urlencode(params)
    raw = _fetch_url(url, timeout=timeout)
    if not raw:
        return []
    out: list[dict] = []
    try:
        root = ET.fromstring(raw)
        for item in root.findall("./channel/item"):
            title = re.sub(r"\s+-\s+[^-]+$", "", (item.findtext("title") or "").strip()).strip()
            pub = (item.findtext("pubDate") or "").strip()
            if not title or len(title) < 10 or not _is_safe_whatif_entity(title):
                continue
            out.append({
                "source": f"google_news_top_{g}",
                "query": title[:110],
                "context": f"live_news {pub}",
                "published_date": pub,
                "traffic_num": 30000,
            })
            if len(out) >= limit:
                break
    except Exception:
        return []
    return out


def fetch_hackernews_curiosity(limit: int = 10, timeout: float = 4.5) -> list[dict]:
    """Fetch fresh science/tech front-page topics via Hacker News Algolia API (no key needed)."""
    url = "https://hn.algolia.com/api/v1/search_by_date?" + urllib.parse.urlencode({
        "tags": "front_page",
        "hitsPerPage": max(1, min(15, limit)),
    })
    raw = _fetch_url(url, timeout=timeout)
    if not raw:
        return []
    out: list[dict] = []
    try:
        for h in json.loads(raw).get("hits") or []:
            t = str(h.get("title") or "").strip()
            if t and len(t) >= 10 and _is_safe_whatif_entity(t):
                out.append({
                    "source": "hackernews_frontpage",
                    "query": t[:110],
                    "context": f"hn_points_{h.get('points', 0)}",
                    "traffic_num": max(10000, int(h.get("points", 0) or 0) * 100),
                })
    except Exception:
        return []
    return out


def fetch_reddit_curiosity(
    subreddits: list[str] | None = None,
    limit_per_sub: int = 4,
    timeout: float = 4.0,
) -> list[dict]:
    """Fetch science/history/curiosity RSS headlines from safe Reddit feeds (with graceful fallback on rate limits)."""
    subs = subreddits or ["todayilearned", "explainlikeimfive", "Damnthatsinteresting", "science", "history"]
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    seen = set()
    out: list[dict] = []
    for sub in subs[:4]:
        url = f"https://www.reddit.com/r/{sub}/hot/.rss?limit={max(1, min(10, limit_per_sub))}"
        raw = _fetch_url(url, timeout=timeout)
        if not raw:
            break
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        entries = root.findall("atom:entry", ns) or root.findall(".//entry") or root.findall(".//item")
        taken = 0
        for entry in entries:
            t_el = entry.find("atom:title", ns)
            if t_el is None:
                t_el = entry.find("title")
            raw_title = re.sub(r"^(?:TIL(?:\s+that)?|ELI5:?)\s*", "", str(t_el.text if t_el is not None and t_el.text else ""), flags=re.I).strip()
            if not raw_title or len(raw_title) < 12 or not _is_safe_whatif_entity(raw_title):
                continue
            low = raw_title.lower()
            if low in seen:
                continue
            seen.add(low)
            out.append({
                "source": f"reddit_{sub}",
                "query": raw_title[:110],
                "context": f"r/{sub}",
                "traffic_num": 15000,
            })
            taken += 1
            if taken >= limit_per_sub:
                break
    return out


def _clean_short_entity(raw_entity: str, max_len: int = 18) -> str:
    words = [w for w in re.split(r"\s+", raw_entity.strip()) if w]
    out = ""
    for w in words:
        cand = f"{out} {w}".strip()
        if len(cand) <= max_len:
            out = cand
        else:
            break
    return out or raw_entity[:max_len].strip()


def _is_safe_whatif_entity(text: str) -> bool:
    if not text or len(text.strip()) < 3:
        return False
    if _DISALLOWED_TOPIC_RE.search(text) or _TRAGIC_SENSITIVE_RE.search(text):
        return False
    return True


def _strip_whatif_prefix(raw_q: str) -> str:
    return re.sub(
        r"^(?:what\s+if\s+|kya\s+hota\s+agar\s+|kya\s+ho\s+agar\s+|agar\s+)",
        "",
        raw_q.strip(),
        flags=re.I,
    ).strip()


def _extract_clean_trend_subject(raw_q: str, match_pattern: str | None = None) -> str:
    """Extract a crisp 1-3 word subject noun phrase from a live news/trend headline."""
    txt = re.sub(r"\s+", " ", str(raw_q or "").strip())
    txt = re.sub(r"^(?:live!?\s*|breaking:?\s*|exclusive:?\s*|watch:?\s*|read:?\s*|today'?s\s+)", "", txt, flags=re.I).strip()
    txt = re.sub(r"^after\s+\d+\s+\w+[,\s]+", "", txt, flags=re.I).strip()
    noise_words = {
        "says", "warns", "reports", "claims", "rises", "falls", "jumps", "forecast", "fears",
        "after", "over", "amid", "for", "and", "the", "with", "from", "to", "in", "on",
        "as", "at", "an", "a", "of", "by", "is", "are", "was", "were", "its", "their", "could",
    }
    all_words = [w.strip(".,?!'\"()[]{}:;") for w in txt.split() if w.strip(".,?!'\"()[]{}:;")]
    if not all_words:
        return ""
    if match_pattern:
        rx = re.compile(match_pattern, re.I)
        for i, w in enumerate(all_words):
            if rx.search(w):
                start = max(0, i - 1)
                end = min(len(all_words), i + 2)
                cand_slice = [x for x in all_words[start:end] if x.lower() not in noise_words]
                while cand_slice and cand_slice[0].lower() in noise_words:
                    cand_slice.pop(0)
                while cand_slice and cand_slice[-1].lower() in noise_words:
                    cand_slice.pop()
                if cand_slice:
                    return " ".join(cand_slice[:2])
    txt = re.split(r"\s*(?::|\||—|–|\s+-\s+|'s\s+(?:plan|remark|warning|deal))\s*", txt, maxsplit=1)[0].strip()
    words = [w.strip(".,?!'\"()[]{}") for w in txt.split() if w.strip(".,?!'\"()[]{}") and w.lower() not in noise_words]
    return " ".join(words[:2]) if words else ""


def _detect_region_bucket(item: dict, combined_text: str) -> str:
    src = str(item.get("source") or "").lower()
    seed = str(item.get("seed") or "").lower()
    if (
        src.endswith("_in")
        or "_in_" in src
        or "hi.wikipedia" in src
        or "india" in seed
        or "agar " in seed
        or "kya " in seed
        or re.search(r"\b(?:india|bharat|indian|upi|rbi|mumbai|delhi|isro|himalaya|ganga|rupee)\b", combined_text, re.I)
    ):
        return "india_trending"
    return "global_trending"


def _trend_to_whatif_candidate(item: dict, frame_offset: int = 0) -> dict | None:
    """Convert a live trending topic/spike into an Ad-Safe News-Pegged Evergreen What-If scenario."""
    raw_q = str(item.get("query", "")).strip()
    ctx = str(item.get("context", "")).strip()
    combined = f"{raw_q} {ctx}".strip()
    if not _is_safe_whatif_entity(combined):
        return None

    from .video_renderer import _smart_title_case
    is_whatif_query = bool(re.search(r"\b(?:what if|kya hota agar|kya ho agar|agar )\b", raw_q, re.I))
    core_ent = _strip_whatif_prefix(raw_q) if is_whatif_query else raw_q
    if not core_ent or len(core_ent) < 3:
        core_ent = raw_q
    # Skip autocomplete noise / truncated "part N" / status fragments
    if str(item.get("source", "")).startswith("youtube_autocomplete"):
        if len(core_ent.split()) < 3 or re.search(r"\bpart\s*\d+\b", raw_q, re.I):
            return None

    matched_adapter = None
    for ad in _DOMAIN_ADAPTERS:
        # Match strictly on the actual headline/query text (never pubDate timestamps like "Sun, 14 Dec")
        if re.search(ad["match"], raw_q, re.I):
            matched_adapter = ad
            break

    if matched_adapter is None and not is_whatif_query:
        return None

    clean_subject = core_ent if is_whatif_query else _extract_clean_trend_subject(core_ent, matched_adapter["match"] if matched_adapter else None)
    if not clean_subject or len(clean_subject) < 3:
        return None
    if matched_adapter and not is_whatif_query and not re.search(matched_adapter["match"], clean_subject, re.I):
        return None
    # Skip overly noisy/truncated multi-clause non-whatif headlines
    if not is_whatif_query and len(clean_subject.split()) > 5:
        clean_subject = " ".join(clean_subject.split()[:3])

    short_ent = _clean_short_entity(clean_subject, max_len=16)
    title_ent = _smart_title_case(short_ent)
    region_bucket = _detect_region_bucket(item, combined)

    if matched_adapter and not is_whatif_query:
        tpl_list = matched_adapter.get("templates_hinglish") or [matched_adapter.get("template_hinglish", "Agar {entity} Badal Jaye Toh Kya Hoga?")]
        title_list = matched_adapter.get("title_tpls") or [matched_adapter.get("title_tpl", "Agar {short_entity} Badal Jaye?")]
        pick_idx = (abs(hash(clean_subject.lower())) + int(frame_offset)) % len(tpl_list)
        # Avoid upside-down phrasing when the trend keyword itself already means a disruption ("outage/crash/ban")
        if re.search(r"\b(?:outage|blackout|down|crash|ban|delay|cancelled)\b", clean_subject, re.I):
            pick_idx = 0
            topic_text = f"Agar Kal Se Bada {clean_subject} Poore Shehar Mein 7 Din Chal Jaye, Toh Kya Hoga?"
            title = f"Agar {short_ent} 7 Din Chale?"[:40].strip()
        else:
            t_pick_idx = pick_idx % len(title_list)
            topic_text = tpl_list[pick_idx].format(entity=clean_subject)
            title = title_list[t_pick_idx].format(short_entity=short_ent)[:40].strip()
        line1 = _smart_title_case(matched_adapter["line1"].format(UPPER_ENTITY=title_ent)[:22].strip())
        line2 = matched_adapter["line2"]
        cat = matched_adapter["category"]
        worlds = matched_adapter["worlds"]
        hooks = [
            topic_text,
            f"Aaj {clean_subject} har jagah trend ho raha hai — par agar kal yeh 10x palat jaye toh aapka kya hoga?",
            f"Sab {short_ent} ki baat kar rahe hain — lekin agar yeh kal se 7 din ruk jaye toh pehla asar kya dikhega?",
        ]
    else:
        clean_q = _smart_title_case(raw_q.rstrip("?"))
        topic_text = f"{clean_q}?"
        title = _smart_title_case(short_ent if len(raw_q) > 40 else clean_q)[:40].strip()
        if not title.endswith("?"):
            title = (title[:38] + "?").strip()
        line1 = "Agar Aisa Sach"
        line2 = f"Mein {title_ent[:13]} Ho? ⚡"
        cat = matched_adapter["category"] if matched_adapter else "science_space"
        worlds = matched_adapter["worlds"] if matched_adapter else [
            f"World 1: Everyday Scene Impacted By '{clean_subject}' (bright crisp comic daylight)",
            f"World 2: Macro Systemic Fallout Map & Skyline After '{short_ent}' Shift (dramatic dusk contrast)",
        ]
        hooks = [
            f"{topic_text} Pehle 10 second mein hi duniya kaise badlegi?",
            f"Agar kal sach mein {clean_subject.lower()} ho jaye, toh aapke shehar mein pehle kya badlega?",
        ]

    return {
        "topic": topic_text,
        "category": cat,
        "bank_bucket": region_bucket,
        "region_bucket": region_bucket,
        "lane": "TREND_HYBRID",
        "title": title,
        "line1": line1,
        "line2": line2,
        "hooks": hooks,
        "worlds": worlds,
        "source_signal": item.get("source", "live_trend"),
        "source_query": raw_q,
        "source_traffic": item.get("traffic_num") or item.get("views") or 0,
        "tam_score": 84,
        "novelty_angle": f"Live-signal counterfactual inspired by '{clean_subject}' ({region_bucket}).",
    }


def _scan_past_projects(projects_dir: Path | None = None) -> dict:
    """Scan prior project directories + persistent published-video ledger to block repeated topics."""
    search_roots: list[Path] = []
    if projects_dir:
        search_roots.append(Path(projects_dir))
    else:
        for cand in (Path.cwd(), Path.cwd() / "output", Path.cwd() / "projects", Path.cwd().parent / "output"):
            if cand.exists() and cand not in search_roots:
                search_roots.append(cand)

    past_items = []
    seen_files = set()
    for root in search_roots:
        if not root.exists():
            continue
        for fname in ("project.json", "continuity_plan.json", "plan.json"):
            for p in list(root.glob(f"*_project/{fname}")) + list(root.glob(f"*_v*/{fname}")) + list(root.glob(f"*/{fname}")) + list(root.glob(fname)):
                rp = str(p.resolve())
                if rp in seen_files:
                    continue
                seen_files.add(rp)
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    continue
                from .social_seo import _extract_title_lines_text

                texts = [
                    str(data.get("title", "")),
                    str(data.get("topic", "")),
                    _extract_title_lines_text(data),
                ]
                joined = " ".join(t for t in texts if t).strip()
                if joined:
                    toks = set(_extract_tokens(joined))
                    past_items.append({"path": rp, "summary": joined[:140], "tokens": toks})

    ledger = load_published_ledger()
    ledger_videos = [
        v for v in (ledger.get("videos") or [])
        if str(v.get("status", "published")) in ("published", "rendered")
    ]
    return {
        "past_count": len(past_items) + len(ledger_videos),
        "project_files_count": len(past_items),
        "ledger_count": len(ledger_videos),
        "ledger_videos": ledger_videos,
        "items": past_items,
    }


_PROJECT_GENERIC_TOKENS = {
    "what", "whatif", "agar", "kya", "hoga", "hota", "bina", "duniya", "bharat", "india",
    "earth", "world", "band", "gayab", "jaye", "jayein", "saara", "poori", "pehle", "baad",
    "subah", "kal", "aaj", "din", "saal", "time", "days", "year", "years", "second", "seconds",
    "mile", "nahi", "kabhi", "free", "zero", "badal", "badlega", "sabko", "shehar", "ghar",
}


def _past_overlap_ratio(candidate_text: str, past_history: dict, title: str = "") -> tuple[float, str | None]:
    # 1. Cross-lingual Hinglish/English semantic duplicate guard against persistent published ledger
    dup = check_topic_duplicate(candidate_text, title=title)
    best_r = float(dup.get("similarity", 0.0)) if (dup.get("is_duplicate") or dup.get("is_partial_overlap")) else 0.0
    best_match = None
    if dup.get("matched_video") and best_r > 0.0:
        mv = dup["matched_video"]
        plats = ",".join(mv.get("platforms") or []) or mv.get("status", "tracked")
        best_match = f"[{mv.get('status')} | {plats}] {mv.get('title') or mv.get('topic')}"

    # 2. Local project directory overlap check (distinctive subject tokens only, avoid generic word collisions)
    c_toks = {t for t in _extract_tokens(f"{candidate_text} {title}") if len(t) >= 4 and t not in _PROJECT_GENERIC_TOKENS}
    if c_toks and past_history.get("items"):
        for it in past_history["items"]:
            p_toks = {t for t in it["tokens"] if len(t) >= 4 and t not in _PROJECT_GENERIC_TOKENS}
            if not p_toks:
                continue
            shared = c_toks & p_toks
            if len(shared) < 2:
                continue
            jaccard = len(shared) / max(1, len(c_toks | p_toks))
            min_ratio = len(shared) / max(1, min(len(c_toks), len(p_toks)))
            ratio = jaccard if min_ratio < 0.65 else min_ratio
            if ratio > best_r:
                best_r, best_match = ratio, it["summary"]
    return round(best_r, 3), best_match


def score_topic_candidate(
    candidate: dict,
    past_history: dict | None = None,
    channel_memory: dict | None = None,
    suggested_history: dict | None = None,
) -> dict:
    """Calibrated 5-pillar topic scorer (0-100) avoiding false score inflation across candidate lists."""
    topic = str(candidate.get("topic", "")).strip()
    hooks = [h for h in (candidate.get("hooks") or [topic]) if h and h.strip()]
    title = str(candidate.get("title") or topic[:40]).strip()
    line1 = str(candidate.get("line1") or "Agar Aisa").strip()
    line2 = str(candidate.get("line2") or "Hua Toh Kya Hoga?").strip()
    header_full = f"{line1} {line2}".strip()

    best_hook_res = score_hooks(hooks, mode="shorts")["winner"] if hooks else score_single_hook(topic, mode="shorts")
    pkg = lint_packaging(title, header_text=header_full)
    toks = _extract_tokens(f"{topic} {' '.join(hooks)}")

    # 1. Counterfactual Curiosity & Info Gap (Loewenstein + Roese) — calibrated curve (avoid 100 saturation)
    c_hits = min(3, len(CURIOSITY_RE.findall(f"{topic} {hooks[0]}")))
    n_nums = min(2, len(CONCRETE_RE.findall(f"{topic} {hooks[0]}")))
    curiosity_score = min(95, max(28, round(best_hook_res["verdict"] * 0.56 + 22 + c_hits * 7 + n_nums * 6)))

    # 2. STEPPS Arousal + Mosseri DM Sends-per-Reach Shareability
    arousal_hits = min(3, sum(1 for t in set(toks) if t in _AROUSAL_SHARE_WORDS))
    you_hits = min(2, len(YOU_RE.findall(f"{topic} {' '.join(hooks)}")))
    stake_hits = min(2, len(STAKE_RE.findall(f"{topic} {' '.join(hooks)}")))
    share_score = min(94, max(30, 38 + arousal_hits * 11 + you_hits * 9 + stake_hits * 8))

    # 3. Total Addressable Market (Paddy Galloway TAM) + India Everyday Relatability boost
    tam_hits = min(3, sum(1 for t in set(toks) if t in _TAM_HIGH_WORDS))
    everyday_hits = min(2, sum(1 for t in set(toks) if t in _INDIA_EVERYDAY_RELATABLE_WORDS))
    base_tam = int(candidate.get("tam_score", 68))
    tam_score = min(96, max(32, round(base_tam * 0.78 + tam_hits * 7 + everyday_hits * 3)))

    # 4. Trend Velocity + Evergreen Shelf-Life
    lane = str(candidate.get("lane", "EVERGREEN"))
    traffic = int(candidate.get("source_traffic", 0) or 0)
    if lane == "TREND_HYBRID":
        velocity_score = min(95, 76 + (12 if traffic >= 50000 else (8 if traffic >= 10000 else 4)))
    elif lane == "AUDIENCE_DEMAND":
        sig_strength = float(candidate.get("signal_strength", 10.0) or 10.0)
        velocity_score = min(95, 80 + (12 if sig_strength >= 50.0 else (7 if sig_strength >= 15.0 else 3)))
    elif lane == "OUTLIER":
        velocity_score = 86
    else:
        # Differentiate timeless evergreen shelf-life slightly by novelty angle richness
        has_micro_angle = bool(candidate.get("novelty_angle")) and len(str(candidate.get("novelty_angle", ""))) >= 35
        velocity_score = 80 if has_micro_angle else 68

    # 5. @SochWhatIf Niche Lock + Anti-Cannibalization + YPP Ad Safety
    safety_score = 92
    issues = []
    if _OVERDONE_GENERIC_SCIFI_RE.search(f"{topic} {' '.join(hooks)}") and everyday_hits == 0:
        velocity_score = max(48, velocity_score - 10)
        issues.append("Overdone generic sci-fi trope — anchor to a fresh Indian daily-life twist or plausible physical trigger.")
    if _UNGROUNDED_MAGIC_RE.search(f"{topic} {' '.join(hooks)}") and not any(t in _PLAUSIBLE_TRIGGER_WORDS for t in toks):
        velocity_score = max(44, velocity_score - 14)
        issues.append("Ungrounded 'magic vanish' premise — explain HOW this could happen (e.g., asteroid impact, cyber failure, new law) so ages 15-50 trust it.")
    if not _is_safe_whatif_entity(f"{topic} {title}"):
        safety_score = 10
        issues.append("Violates @SochWhatIf Niche Lock or YPP Sensitive Events safety.")
    if pkg["score"] < 85:
        safety_score -= max(6, round((85 - pkg["score"]) * 0.45))
        for p_iss in pkg.get("issues", []):
            issues.append(p_iss["message"] if isinstance(p_iss, dict) else str(p_iss))

    overlap_ratio, overlap_summary = _past_overlap_ratio(topic, past_history or {}, title=title)
    if overlap_ratio >= 0.45:
        safety_score -= 48
        issues.append(f"DUPLICATE_PUBLISHED ({overlap_ratio:.0%}): {overlap_summary}")
    elif overlap_ratio >= 0.28:
        safety_score -= 16
        issues.append(f"Partial overlap with prior channel video ({overlap_ratio:.0%}): {overlap_summary}")

    safety_score = max(0, min(96, safety_score))

    dims = {
        "CURIOSITY_GAP": curiosity_score,
        "STEPPS_SHAREABILITY": share_score,
        "TAM_RELATABILITY": tam_score,
        "VELOCITY_SHELF_LIFE": velocity_score,
        "NICHE_AD_SAFETY": safety_score,
    }
    vals = list(dims.values())
    mem_boost = 0
    if channel_memory:
        b_formulas = channel_memory.get("boosted_formulas") or {}
        b_kws = channel_memory.get("boosted_keywords") or {}
        if best_hook_res.get("formula") in b_formulas:
            mem_boost += 2
        if any(t in b_kws for t in toks):
            mem_boost += 2
    viral_score = min(96, round(0.65 * (sum(vals) / len(vals)) + 0.35 * min(vals)) + mem_boost)
    if not _is_safe_whatif_entity(f"{topic} {title}"):
        viral_score = min(viral_score, 20)

    tier = "S_TIER" if viral_score >= 85 else ("A_TIER" if viral_score >= 74 else ("B_TIER" if viral_score >= 60 else "WEAK"))

    ckey = candidate.get("canonical_key") or generate_canonical_key(f"{topic} {title}")
    is_recent = bool(suggested_history and ckey in suggested_history)

    plausibility_ok = not _UNGROUNDED_MAGIC_RE.search(f"{topic} {' '.join(hooks)}")
    return {
        "canonical_key": ckey,
        "topic": topic,
        "category": candidate.get("category", "science_space"),
        "bank_bucket": candidate.get("bank_bucket") or candidate.get("category", "science_space"),
        "region_bucket": candidate.get("region_bucket"),
        "lane": lane,
        "title": title,
        "line1": line1,
        "line2": line2,
        "hooks": hooks,
        "plausibility_grounded": plausibility_ok,
        "winner_hook": best_hook_res,
        "packaging_lint": pkg,
        "worlds": candidate.get("worlds", []),
        "novelty_angle": candidate.get("novelty_angle", ""),
        "source_signal": candidate.get("source_signal", "evergreen_bank"),
        "past_overlap_ratio": overlap_ratio,
        "is_duplicate_published": overlap_ratio >= 0.45,
        "recently_suggested": is_recent,
        "duplicate_match_summary": overlap_summary,
        "dimensions": dims,
        "viral_score": viral_score,
        "tier": tier,
        "issues": list(dict.fromkeys(issues)),
    }


def _evaluate_explicit_user_topic(raw_topic: str, past_history: dict) -> dict:
    """Package and honestly score an explicit topic provided by the user without replacing it."""
    clean = raw_topic.strip()
    converted = _trend_to_whatif_candidate({"source": "user_topic", "query": clean, "traffic_num": 0})
    if converted:
        converted["lane"] = "USER_TOPIC"
        converted["source_signal"] = "user_prompt"
        converted["novelty_angle"] = f"User-selected premise evaluated for hook strength, TAM, and YPP safety."
        return score_topic_candidate(converted, past_history=past_history)

    from .video_renderer import _smart_title_case
    short_t = _clean_short_entity(clean, max_len=36)
    title = (short_t + "?") if (len(short_t) < 39 and not short_t.endswith(("?", "!", "."))) else short_t[:40]
    mixed_w = _smart_title_case(_clean_short_entity(clean, max_len=16).upper())
    cand = {
        "topic": clean if clean.endswith(("?", "!")) else f"{clean}?",
        "category": "science_space",
        "lane": "USER_TOPIC",
        "title": title,
        "line1": "Agar Aisa Hua",
        "line2": f"{mixed_w}?" if mixed_w else "Toh Kya Hoga?",
        "hooks": [clean],
        "worlds": [
            f"World 1: Immediate Everyday Reality Of '{short_t}' (bright crisp comic scene)",
            f"World 2: Second-Order Global Domino Fallout After '{short_t}' (dramatic contrast lighting)",
        ],
        "source_signal": "user_prompt",
        "tam_score": 76,
        "novelty_angle": "User-chosen premise evaluated cleanly for hook/packaging/safety.",
    }
    return score_topic_candidate(cand, past_history=past_history)


def _mmr_select_diverse(
    scored: list[dict],
    limit_n: int,
    mode: str,
    variety_rng: random.Random | None = None,
    exclude_recent: bool = True,
) -> list[dict]:
    """Select top-N topics using MMR + cross-chat suggestion cooldown & session variety rotation."""
    if not scored:
        return []

    rng = variety_rng or random.Random()
    fresh = [r for r in scored if not (exclude_recent and r.get("recently_suggested"))]
    stale = [r for r in scored if r.get("recently_suggested")] if exclude_recent else []

    def _pick_mmr(pool: list[dict], need_n: int, preselected: list[dict]) -> list[dict]:
        selected: list[dict] = list(preselected)
        jitter_map = {id(r): rng.uniform(0.0, 5.5) for r in pool}
        remaining = sorted(
            pool,
            key=lambda r: (-(r["viral_score"] + jitter_map[id(r)]), -r["dimensions"]["TAM_RELATABILITY"]),
        )

        if mode in ("auto", "categorized") and len(selected) == 0 and need_n >= 3:
            for lane_pref in ("TREND_HYBRID", "OUTLIER", "EVERGREEN"):
                idx = next((i for i, r in enumerate(remaining) if r["lane"] == lane_pref and r["viral_score"] >= 58), None)
                if idx is not None and len(selected) < need_n:
                    selected.append(remaining.pop(idx))

        while remaining and len(selected) < need_n:
            if not selected:
                selected.append(remaining.pop(0))
                continue
            best_idx = 0
            best_mmr = -1e9
            for i, cand in enumerate(remaining):
                c_toks = {t for t in _extract_tokens(f"{cand['topic']} {cand['title']}") if len(t) >= 4}
                max_sim = 0.0
                same_cat_pen = 0.0
                for prev in selected:
                    p_toks = {t for t in _extract_tokens(f"{prev['topic']} {prev['title']}") if len(t) >= 4}
                    if c_toks and p_toks:
                        sim = len(c_toks & p_toks) / max(1, len(c_toks | p_toks))
                        max_sim = max(max_sim, sim)
                    if prev.get("category") == cand.get("category"):
                        same_cat_pen += 2.8
                eff_score = cand["viral_score"] + jitter_map[id(cand)]
                mmr = (0.72 * eff_score) - (0.28 * (max_sim * 100.0)) - min(12.0, same_cat_pen)
                if mmr > best_mmr:
                    best_mmr = mmr
                    best_idx = i
            selected.append(remaining.pop(best_idx))
        return selected

    picked = _pick_mmr(fresh, limit_n, [])
    if len(picked) < limit_n and stale:
        picked = _pick_mmr(stale, limit_n, picked)

    picked.sort(key=lambda r: (1 if r.get("recently_suggested") else 0, -r["viral_score"], -r["dimensions"]["TAM_RELATABILITY"]))
    return picked[:limit_n]


def _compact_topic_entry(r: dict) -> dict:
    """Return a clean, token-efficient category entry preserving full creative/hook packaging."""
    return {
        "canonical_key": r["canonical_key"],
        "topic": r["topic"],
        "title": r["title"],
        "line1": r["line1"],
        "line2": r["line2"],
        "category": r["category"],
        "lane": r["lane"],
        "viral_score": r["viral_score"],
        "tier": r["tier"],
        "source_signal": r["source_signal"],
        "recently_suggested": bool(r.get("recently_suggested")),
        "novelty_angle": r.get("novelty_angle", ""),
        "hooks": (r.get("hooks") or [])[:2],
        "worlds": (r.get("worlds") or [])[:2],
    }


def _build_categorized_suggestions(
    scored: list[dict],
    per_category: int = 10,
    requested_categories: list[str] | None = None,
    variety_rng: random.Random | None = None,
    exclude_recent: bool = True,
) -> dict[str, dict]:
    """Assemble 10 unseen, non-overlapping topics per What-If niche category cleanly."""
    rng = variety_rng or random.Random()
    jitter = {id(r): rng.uniform(0.0, 5.5) for r in scored}
    used_keys: set[str] = set()
    used_titles: set[str] = set()

    req_set = {c.strip().lower() for c in requested_categories} if requested_categories else None
    out: dict[str, dict] = {}

    def _matches_cat(r: dict, cid: str) -> bool:
        if cid == "india_trending":
            return r.get("region_bucket") == "india_trending" or r.get("bank_bucket") == "india_trending"
        if cid == "global_trending":
            return r.get("region_bucket") == "global_trending" or r.get("bank_bucket") == "global_trending"
        if cid == "evergreen_classics":
            return r.get("bank_bucket") == "evergreen_classics"
        return r.get("category") == cid

    def _rank_key(r: dict, cid: str) -> tuple:
        rec_pen = 1 if (exclude_recent and r.get("recently_suggested")) else 0
        # Put genuine live signals ahead of static backups inside India/Global Trending
        live_bonus = 0 if (cid in ("india_trending", "global_trending") and r.get("lane") == "TREND_HYBRID") else 1
        return (rec_pen, live_bonus, -(r["viral_score"] + jitter[id(r)]), -r["dimensions"]["TAM_RELATABILITY"])

    for cat_meta in TOPIC_CATEGORIES:
        cid = cat_meta["id"]
        if req_set and cid not in req_set:
            continue

        pool = [r for r in scored if _matches_cat(r, cid)]
        pool.sort(key=lambda r: _rank_key(r, cid))

        chosen: list[dict] = []
        for cand in pool:
            ck = cand["canonical_key"]
            tl = cand["title"].lower()
            if ck in used_keys or tl in used_titles:
                continue
            used_keys.add(ck)
            used_titles.add(tl)
            chosen.append(_compact_topic_entry(cand))
            if len(chosen) >= per_category:
                break

        out[cid] = {
            "label": cat_meta["label"],
            "count": len(chosen),
            "topics": chosen,
        }

    return out


def discover_topics(
    mode: str = "auto",
    geo: str = "IN",
    count: int = 5,
    per_category: int | None = None,
    categories: list[str] | None = None,
    exclude_recently_suggested: bool = True,
    record_suggestions: bool | None = None,
    variety_seed: str | int | None = None,
    projects_dir: Path | None = None,
    outliers_path: Path | None = None,
    comments_path: Path | None = None,
    include_live_trends: bool = True,
    seed_trends: list[dict] | None = None,
    seed_keywords: list[str] | None = None,
    topic: str | None = None,
    run_deep_research: bool = True,
    min_sources: int = 50,
    agent_sources: list[dict] | None = None,
) -> dict:
    """Autonomously discover, filter, categorize, rotate unseen ideas across chats, and deeply research What-If topics."""
    from .web_research import deep_research_topic

    seed_val = variety_seed if variety_seed is not None else os.urandom(8).hex()
    rng = random.Random(str(seed_val))
    frame_offset = rng.randint(0, 17)

    past_history = _scan_past_projects(projects_dir)
    channel_mem = load_channel_memory()
    suggested_map = load_suggested_history(cooldown_hours=72) if exclude_recently_suggested else {}
    blocked_summary = [
        f"{v.get('title') or v.get('topic')} [{v.get('status')}]"
        for v in (past_history.get("ledger_videos") or [])[:25]
    ]

    if topic and topic.strip():
        evaluated = _evaluate_explicit_user_topic(topic, past_history)
        dup_warn = None
        if evaluated.get("is_duplicate_published"):
            dup_warn = (
                f"WARNING: Topic overlaps already tracked video ({evaluated.get('duplicate_match_summary')}). "
                "Confirm a fresh sequel/Part-2 angle or pick a new topic before rendering."
            )
        research_summary = None
        if include_live_trends and run_deep_research:
            dossier = deep_research_topic(
                topic=topic.strip(),
                min_sources=min_sources,
                agent_sources=agent_sources,
                geo=geo,
            )
            research_summary = {
                "research_date": dossier["research_date"],
                "is_time_sensitive_topic": dossier["is_time_sensitive_topic"],
                "sources_checked_count": dossier["sources_checked_count"],
                "passed_min_sources": dossier["passed_min_sources"],
                "unique_domains_count": dossier["unique_domains_count"],
                "full_text_sources_read": dossier["full_text_sources_read"],
                "authority_breakdown": dossier["authority_breakdown"],
                "freshness_breakdown": dossier["freshness_breakdown"],
                "consensus_facts": dossier["consensus_facts"][:12],
                "consensus_years": dossier["consensus_years"][:8],
                "stale_warnings": dossier["stale_warnings"],
                "top_sources": dossier["sources"][:15],
            }
        return {
            "mode": "user_provided",
            "geo": geo.upper(),
            "past_projects_scanned": past_history["past_count"],
            "published_ledger_count": past_history["ledger_count"],
            "already_published_warning": dup_warn,
            "blocked_published_topics": blocked_summary,
            "candidate_pool_size": 1,
            "recommended_lane": evaluated["lane"],
            "selected_topic": evaluated,
            "candidates": [evaluated],
            "lane_distribution": {"USER_TOPIC": 1},
            "deep_research": research_summary,
            "live_signals_summary": {
                "deep_research_executed": bool(research_summary),
                "sources_checked_count": (research_summary or {}).get("sources_checked_count", 0),
                "research_date": (research_summary or {}).get("research_date"),
            },
            "next_step_autopilot": [
                "1. If already_published_warning is set, alert user or pivot to an untouched sequel angle before scripting.",
                "2. Write crisp 38-46s (flex 28-55s / ~115-145w, MAX 2 stats, 7-yr Bolchal Hindi, direct 'Aap' POV with zero character names, A-vs-B loop) script grounded strictly in deep_research.consensus_facts + native search_web -> loop shortvideo_fact_check_narration_script (50+ sources) until APPROVED_FINAL.",
                "3. Synthesize Hindi Rohan (sonic-3.6) voice -> plan -> Nano Banana 2.1 Flow -> validate -> render (auto-saves topic + full script to GitHub memory).",
            ],
        }

    candidates: list[dict] = []
    live_signals: dict = {"google_trends": [], "google_news": [], "wikimedia": [], "autocomplete": [], "hackernews": [], "reddit": [], "outliers": [], "comments": []}

    is_cat_mode = mode == "categorized" or (per_category is not None and int(per_category) > 0)
    want_trends = mode in ("auto", "categorized", "trending")
    want_evergreen = mode in ("auto", "categorized", "evergreen")
    want_outliers = mode in ("auto", "categorized", "outliers") or bool(outliers_path)
    want_comments = mode in ("auto", "categorized", "comments") or bool(comments_path)

    outlier_rows = []
    if want_outliers and outliers_path and Path(outliers_path).exists():
        try:
            out_res = rank_outliers(Path(outliers_path), min_multiple=1.5)
            outlier_rows.extend(out_res.get("outliers", [])[:5])
        except Exception:
            pass

    if want_trends:
        trend_items: list[dict] = list(seed_trends or [])
        if include_live_trends and not seed_trends:
            def _fetch_yt_outliers():
                if not (want_outliers and not outlier_rows):
                    return []
                try:
                    from .analytics_memory import load_outlier_swipe_bank
                    from .youtube_ytdlp import search_youtube_ytdlp

                    found = []
                    yt_hits = search_youtube_ytdlp("kya ho agar what if hindi", limit=8, shorts_only=True, timeout=7.0)
                    for h in (yt_hits or [])[:4]:
                        if h.get("views", 0) >= 50000:
                            found.append({
                                "title": h["title"],
                                "channel": h["channel"],
                                "multiple": round(max(1.5, h.get("velocity_per_day", 0.0) / 5000.0), 1),
                            })
                    for b in (load_outlier_swipe_bank().get("items") or [])[:3]:
                        found.append(b)
                    return found
                except Exception:
                    return []

            with ThreadPoolExecutor(max_workers=9) as pool:
                fut_in_tr = pool.submit(fetch_google_trends_rss, geo, 15, 4.0)
                fut_us_tr = pool.submit(fetch_google_trends_rss, "US", 12, 4.0) if geo.upper() != "US" else None
                fut_gb_tr = pool.submit(fetch_google_trends_rss, "GB", 8, 4.0)
                fut_in_news = pool.submit(fetch_google_news_top_stories, geo, 18, 4.5)
                fut_us_news = pool.submit(fetch_google_news_top_stories, "US", 15, 4.5) if geo.upper() != "US" else None
                fut_wiki_en = pool.submit(fetch_wikimedia_spikes, "en.wikipedia", 15, 4.0)
                fut_wiki_hi = pool.submit(fetch_wikimedia_spikes, "hi.wikipedia", 12, 4.0)
                fut_ac = pool.submit(fetch_autocomplete_whatif, seed_keywords, 4.0, rng)
                fut_hn = pool.submit(fetch_hackernews_curiosity, 12, 4.0)
                fut_red = pool.submit(fetch_reddit_curiosity, None, 3, 4.0)
                fut_yt_out = pool.submit(_fetch_yt_outliers)

                in_trends = fut_in_tr.result()
                global_trends = (fut_us_tr.result() if fut_us_tr else []) + fut_gb_tr.result()
                gnews_in = fut_in_news.result()
                gnews_us = fut_us_news.result() if fut_us_news else []
                wiki_en = fut_wiki_en.result()
                wiki_hi = fut_wiki_hi.result()
                ac_queries = fut_ac.result()
                hn_top = fut_hn.result()
                reddit_curiosity = fut_red.result()
                if not outlier_rows:
                    outlier_rows.extend(fut_yt_out.result())

            live_signals["google_trends"] = in_trends + global_trends
            live_signals["google_news"] = gnews_in + gnews_us
            live_signals["wikimedia"] = wiki_en + wiki_hi
            live_signals["autocomplete"] = ac_queries
            live_signals["hackernews"] = hn_top
            live_signals["reddit"] = reddit_curiosity
            trend_items.extend(
                in_trends + global_trends + gnews_in + gnews_us + wiki_en + wiki_hi + ac_queries + hn_top + reddit_curiosity
            )
        else:
            live_signals["google_trends"] = trend_items

        for item in trend_items:
            converted = _trend_to_whatif_candidate(item, frame_offset=frame_offset)
            if converted:
                candidates.append(converted)

    if want_outliers and outlier_rows:
        live_signals["outliers"] = outlier_rows[:5]
        for row in outlier_rows[:5]:
            t_raw = str(row.get("title", "")).strip()
            if t_raw and _is_safe_whatif_entity(t_raw):
                candidates.append({
                    "topic": f"Naya Angle on Outlier ({row.get('multiple', 2.0)}x): {t_raw}",
                    "category": "history" if re.search(r"\b1[6-9]\d{2}\b", t_raw) else "science_space",
                    "bank_bucket": "india_trending" if re.search(r"\b(?:india|bharat|hindi|kya|agar)\b", t_raw, re.I) else "global_trending",
                    "lane": "OUTLIER",
                    "title": t_raw[:40],
                    "line1": "Viral Outlier",
                    "line2": f"{row.get('multiple', 2.0)}x Demand ⚡",
                    "hooks": [t_raw],
                    "worlds": [
                        f"World 1: Fresh Counterfactual Take On '{t_raw[:40]}' (clean comic daylight)",
                        "World 2: Second-Order Fallout Scale Contrast (dramatic dusk blue)",
                    ],
                    "source_signal": f"outlier_{row.get('channel', 'niche')}",
                    "tam_score": 88,
                    "novelty_angle": f"Outlier replication ({row.get('multiple', 2.0)}x median) with fresh independent script & visuals.",
                })

    if want_comments and comments_path and Path(comments_path).exists():
        try:
            from shortvideo.comment_miner import mine_comments

            mined = mine_comments(comments_path=Path(comments_path), top_n=6)
            live_signals["comments"] = mined.get("follow_up_topics", [])
            for item in mined.get("follow_up_topics", []):
                if _is_safe_whatif_entity(item.get("topic", "")):
                    candidates.append(item)
        except Exception:
            pass

    if want_evergreen or not candidates:
        for row in CURATED_WHATIF_BANK:
            item = dict(row)
            item["lane"] = "EVERGREEN"
            item["source_signal"] = f"curated_{row.get('bank_bucket', row.get('category', 'evergreen'))}"
            candidates.append(item)

    # Deduplicate candidate keys/titles, hard-block already published/rendered videos, and score survivors
    dedup_seen = set()
    scored = []
    filtered_duplicates = []
    for c in candidates:
        title_k = c["title"].lower()
        ck_preview = c.get("canonical_key") or generate_canonical_key(f"{c['topic']} {c['title']}")
        if title_k in dedup_seen or ck_preview in dedup_seen:
            continue
        dedup_seen.add(title_k)
        dedup_seen.add(ck_preview)
        ignore_cooldown = (
            (outliers_path is not None and c.get("lane") == "OUTLIER")
            or (comments_path is not None and c.get("lane") == "AUDIENCE_DEMAND")
            or (bool(seed_trends) and c.get("lane") == "TREND_HYBRID")
        )
        res = score_topic_candidate(
            c,
            past_history=past_history,
            channel_memory=channel_mem,
            suggested_history=None if ignore_cooldown else suggested_map,
        )
        if res.get("is_duplicate_published"):
            filtered_duplicates.append({"title": res["title"], "match": res.get("duplicate_match_summary")})
            continue
        if res["viral_score"] > 25:
            scored.append(res)

    scored.sort(key=lambda r: (1 if r.get("recently_suggested") else 0, -r["viral_score"], -r["dimensions"]["TAM_RELATABILITY"]))

    categorized_topics = None
    total_categorized = 0
    if is_cat_mode or int(count) >= 25:
        resolved_per_cat = max(1, min(15, int(per_category or 10)))
        categorized_topics = _build_categorized_suggestions(
            scored,
            per_category=resolved_per_cat,
            requested_categories=categories,
            variety_rng=rng,
            exclude_recent=exclude_recently_suggested,
        )
        total_categorized = sum(block["count"] for block in categorized_topics.values())
        limit_n = max(1, min(100, int(count) if int(count) != 5 else 10))
    else:
        limit_n = max(1, min(100, int(count)))

    top_n = _mmr_select_diverse(
        scored,
        limit_n,
        mode,
        variety_rng=rng,
        exclude_recent=exclude_recently_suggested,
    )
    winner = top_n[0] if top_n else None

    lane_counts = {"TREND_HYBRID": 0, "EVERGREEN": 0, "OUTLIER": 0, "AUDIENCE_DEMAND": 0}
    for r in top_n:
        lane_counts[r["lane"]] = lane_counts.get(r["lane"], 0) + 1

    # Record returned suggestions so fresh chats rotate out previously suggested ideas automatically
    # (Skip test runs: offline unit tests, explicit seed_trends, or temp projects_dir)
    should_record_suggestions = (
        record_suggestions
        if record_suggestions is not None
        else (include_live_trends and not seed_trends and not _is_temp_path(projects_dir))
    )
    suggestions_recorded_count = 0
    if should_record_suggestions:
        to_record: list[dict] = list(top_n)
        if categorized_topics:
            for block in categorized_topics.values():
                to_record.extend(block.get("topics") or [])
        if to_record:
            record_suggested_topics(to_record)
            suggestions_recorded_count = len({t["canonical_key"] for t in to_record if t.get("canonical_key")})

    winner_research = None
    if winner and include_live_trends and run_deep_research and not is_cat_mode and int(count) <= 8:
        dossier = deep_research_topic(
            topic=winner["topic"],
            min_sources=min_sources,
            agent_sources=agent_sources,
            geo=geo,
        )
        winner_research = {
            "research_date": dossier["research_date"],
            "is_time_sensitive_topic": dossier["is_time_sensitive_topic"],
            "sources_checked_count": dossier["sources_checked_count"],
            "passed_min_sources": dossier["passed_min_sources"],
            "unique_domains_count": dossier["unique_domains_count"],
            "full_text_sources_read": dossier["full_text_sources_read"],
            "authority_breakdown": dossier["authority_breakdown"],
            "freshness_breakdown": dossier["freshness_breakdown"],
            "consensus_facts": dossier["consensus_facts"][:12],
            "consensus_years": dossier["consensus_years"][:8],
            "stale_warnings": dossier["stale_warnings"],
            "top_sources": dossier["sources"][:15],
        }

    out_payload = {
        "mode": mode,
        "geo": geo.upper(),
        "variety_seed": str(seed_val),
        "past_projects_scanned": past_history["past_count"],
        "published_ledger_count": past_history["ledger_count"],
        "recently_suggested_cooldown_count": len(suggested_map),
        "suggestions_recorded_count": suggestions_recorded_count,
        "filtered_duplicate_count": len(filtered_duplicates),
        "filtered_duplicates": filtered_duplicates[:15],
        "blocked_published_topics": blocked_summary,
        "candidate_pool_size": len(scored),
        "recommended_lane": winner["lane"] if winner else "EVERGREEN",
        "selected_topic": winner,
        "selected_topic_research": winner_research,
        "candidates": top_n,
        "lane_distribution": lane_counts,
        "live_signals_summary": {
            "google_trends_count": len(live_signals["google_trends"]),
            "google_news_count": len(live_signals["google_news"]),
            "wikimedia_count": len(live_signals["wikimedia"]),
            "autocomplete_count": len(live_signals["autocomplete"]),
            "hackernews_count": len(live_signals["hackernews"]),
            "reddit_count": len(live_signals["reddit"]),
            "outliers_count": len(live_signals["outliers"]),
            "audience_comments_count": len(live_signals["comments"]),
            "winner_sources_checked": (winner_research or {}).get("sources_checked_count", 0),
            "research_date": (winner_research or {}).get("research_date"),
            "sample_live_trends": [x.get("query") for x in (live_signals["google_news"] + live_signals["google_trends"])[:8]],
        },
        "next_step_autopilot": [
            "1. Validate selected_topic hooks + title via shortvideo_score_opening_hooks and shortvideo_check_title_and_hook_fit.",
            "2. Run native web search tool + check selected_topic_research.consensus_facts, write 38-46s (flex 28-55s / ~115-145w, MAX 2 stats, 7-yr Bolchal Hindi, direct 'Aap' POV with zero character names, A-vs-B loop) script & loop shortvideo_fact_check_narration_script (50+ sources) until APPROVED_FINAL.",
            "3. Synthesize Hindi Rohan (sonic-3.6) narration -> plan_storyboard -> Nano Banana 2.1 Flow -> validate -> render MP4 to Download/ShortVideos/ (auto-saves topic + full script to GitHub ledger automatically).",
            "4. When user confirms upload to Instagram/YouTube/Facebook, call shortvideo_mark_video_published to upgrade status -> published across all 3 platforms.",
        ],
    }
    if categorized_topics is not None:
        out_payload["categories_order"] = list(categorized_topics.keys())
        out_payload["total_categorized_suggestions"] = total_categorized
        out_payload["categorized_topics"] = categorized_topics
    return out_payload
