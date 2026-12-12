"""Audience Comment Miner: extracts Part-2 demand, curiosity questions, and debate objections into What-If topics."""

import csv
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

_QUESTION_RE = re.compile(
    r"(\?|\b(what if|why|how|when|where|which|who|could|would|can|"
    r"kya ho agar|kya hoga|kyun|kyu|kaise|kab|kahan|batao|samjhao|matlab)\b)",
    re.I,
)
_PART2_RE = re.compile(
    r"\b(part\s*2|part\s*two|part\s*ii|next\s*part|agla\s*part|second\s*part|"
    r"part\s*3|aur\s*banao|is\s*pe\s*banao|ispar\s*video|make\s*a\s*video\s*on|"
    r"cover\s*this|sequel|follow\s*up)\b",
    re.I,
)
_OBJECTION_RE = re.compile(
    r"\b(wrong|false|fake|actually|misleading|cap|myth|not true|impossible|"
    r"galat|jhoot|nahi hota|aisa nahi|source|proof)\b",
    re.I,
)
_STOPWORDS = {
    "what", "when", "where", "which", "would", "could", "should", "there", "their",
    "about", "video", "shorts", "short", "part", "make", "please", "bhai", "bro",
    "this", "that", "with", "from", "have", "will", "your", "agar", "kya", "hoga",
    "kyun", "kaise", "banao", "plz", "sir", "just", "like", "very",
}


def fetch_youtube_comments(
    video_id: str,
    api_key: str | None = None,
    max_results: int = 50,
    timeout: float = 8.0,
) -> list[dict]:
    """Fetch top-level comments via YouTube Data API v3, falling back cleanly to zero-key yt-dlp."""
    from .youtube_ytdlp import extract_youtube_video_id, fetch_youtube_comments_ytdlp

    vid = extract_youtube_video_id(video_id) or video_id.strip()
    key = api_key or os.environ.get("YOUTUBE_API_KEY")
    if not key:
        return fetch_youtube_comments_ytdlp(vid, max_comments=max_results, timeout=max(30.0, timeout))

    qs = urllib.parse.urlencode({
        "part": "snippet",
        "videoId": vid,
        "maxResults": max(1, min(100, int(max_results))),
        "order": "relevance",
        "textFormat": "plainText",
        "key": key,
    })
    url = f"https://www.googleapis.com/youtube/v3/commentThreads?{qs}"
    req = urllib.request.Request(url, headers={"User-Agent": "ShortVideoMCP/1.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        from .youtube_ytdlp import fetch_youtube_comments_ytdlp

        return fetch_youtube_comments_ytdlp(video_id, max_comments=max_results, timeout=max(30.0, timeout))

    rows = []
    for item in data.get("items", []):
        top = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
        txt = str(top.get("textDisplay", "")).strip()
        if txt:
            rows.append({
                "text": txt,
                "likes": int(top.get("likeCount", 0) or 0),
                "replies": int(item.get("snippet", {}).get("totalReplyCount", 0) or 0),
            })
    return rows


def load_comments_input(
    comments: list | None = None,
    comments_path: Path | None = None,
    video_id: str | None = None,
    api_key: str | None = None,
    max_results: int = 50,
) -> list[dict]:
    """Normalize comments from inline list, .json/.csv/.txt file, or YouTube Data API video_id."""
    rows: list[dict] = []

    def _norm(entry) -> dict | None:
        if isinstance(entry, str):
            t = entry.strip()
            return {"text": t, "likes": 1, "replies": 0} if t else None
        if isinstance(entry, dict):
            t = str(entry.get("text") or entry.get("comment") or entry.get("body") or "").strip()
            if not t:
                return None
            return {
                "text": t,
                "likes": max(0, int(entry.get("likes", entry.get("likeCount", 0)) or 0)),
                "replies": max(0, int(entry.get("replies", entry.get("replyCount", 0)) or 0)),
            }
        return None

    for item in comments or []:
        n = _norm(item)
        if n:
            rows.append(n)

    if comments_path and Path(comments_path).exists():
        p = Path(comments_path)
        suf = p.suffix.lower()
        if suf == ".json":
            raw = json.loads(p.read_text(encoding="utf-8"))
            items = raw.get("comments", raw) if isinstance(raw, dict) else raw
            for item in items:
                n = _norm(item)
                if n:
                    rows.append(n)
        elif suf == ".csv":
            with p.open("r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    n = _norm(row)
                    if n:
                        rows.append(n)
        else:
            for line in p.read_text(encoding="utf-8").splitlines():
                n = _norm(line)
                if n:
                    rows.append(n)

    if video_id and video_id.strip():
        rows.extend(fetch_youtube_comments(video_id, api_key=api_key, max_results=max_results))

    return rows


def _content_tokens(text: str) -> list[str]:
    """Extract lowercase content tokens for comment theme clustering."""
    return [w for w in re.findall(r"[a-zA-Z0-9\u0900-\u097F]{3,}", text.lower()) if w not in _STOPWORDS]


def _classify_comment(text: str) -> str | None:
    """Classify actionable comment intent into PART2, QUESTION, or OBJECTION."""
    if _PART2_RE.search(text):
        return "PART2"
    if _OBJECTION_RE.search(text):
        return "OBJECTION"
    if _QUESTION_RE.search(text):
        return "QUESTION"
    return None


def _comment_to_topic_candidate(cluster: dict) -> dict:
    """Convert a high-demand comment cluster into a discover_topics-compatible What-If candidate."""
    lead = cluster["lead_comment"].strip()
    intent = cluster["intent"]
    short_seed = re.sub(r"\s+", " ", lead).strip(" ?!.")[:55]

    if intent == "OBJECTION":
        topic_str = f"Reality Check: {short_seed} — Sach Ya Myth?"
        line1 = "Sabse Bada Myth"
        line2 = "Asli Sach Kya Hai ⚡"
        hook = f"Bahut log kehte hain '{short_seed[:36]}' — par asli science kya kehti hai?"
    elif intent == "PART2":
        topic_str = f"Part 2 Follow-Up: {short_seed}"
        line1 = "Aapne Pucha Tha"
        line2 = "Part 2 Ka Sach 🔥"
        hook = f"Aap sabne pucha '{short_seed[:38]}' — toh dekho uska agla sabse khatarnak step!"
    else:
        topic_str = f"Kya Ho Agar: {short_seed}?"
        line1 = "Aapka Sawal Hai"
        line2 = "Toh Kya Hoga? 🤯"
        hook = f"Agar sach mein {short_seed[:42]} ho jaye, toh pehle 10 second mein kya badlega?"

    return {
        "topic": topic_str,
        "category": "science_space",
        "lane": "AUDIENCE_DEMAND",
        "title": short_seed[:40] or "Viewer What-If Demand",
        "line1": line1,
        "line2": line2,
        "hooks": [hook],
        "worlds": [
            f"World 1: Audience Question Setup On '{short_seed[:32]}' (clean comic daylight)",
            "World 2: Unfiltered Scientific / Historical Reveal (dramatic dusk contrast)",
        ],
        "source_signal": f"comment_miner_{intent.lower()}",
        "source_comment": lead,
        "signal_strength": cluster["demand_score"],
        "cluster_size": cluster["count"],
        "tam_score": min(94, 72 + min(18, cluster["count"] * 4)),
        "novelty_angle": f"Mined directly from {cluster['count']} viewer {intent.lower()} comment(s) with {cluster['total_likes']} likes.",
    }


def mine_comments(
    comments: list | None = None,
    comments_path: Path | None = None,
    video_id: str | None = None,
    api_key: str | None = None,
    max_results: int = 50,
    top_n: int = 10,
) -> dict:
    """Harvest viewer questions, Part-2 requests, and objections into ranked follow-up What-If topics."""
    rows = load_comments_input(
        comments=comments,
        comments_path=comments_path,
        video_id=video_id,
        api_key=api_key,
        max_results=max_results,
    )
    if not rows:
        raise ValueError("No comments provided (pass comments list, comments_path, or video_id).")

    buckets = {"QUESTION": [], "PART2": [], "OBJECTION": []}
    clusters: list[dict] = []

    for row in rows:
        txt = row["text"]
        intent = _classify_comment(txt)
        if not intent:
            continue
        engagement = 1.0 + row["likes"] * 1.5 + row["replies"] * 3.0
        item = {"text": txt, "likes": row["likes"], "replies": row["replies"], "intent": intent, "engagement": round(engagement, 1)}
        buckets[intent].append(item)

        toks = set(_content_tokens(txt))
        merged = False
        for cl in clusters:
            if cl["intent"] != intent or not toks or not cl["tokens"]:
                continue
            overlap = len(toks & cl["tokens"]) / max(1, min(len(toks), len(cl["tokens"])))
            if overlap >= 0.45:
                cl["items"].append(item)
                cl["tokens"] |= toks
                cl["count"] += 1
                cl["total_likes"] += row["likes"]
                cl["total_replies"] += row["replies"]
                cl["demand_score"] += engagement
                if engagement > cl["lead_engagement"]:
                    cl["lead_engagement"] = engagement
                    cl["lead_comment"] = txt
                merged = True
                break
        if not merged:
            clusters.append({
                "intent": intent,
                "lead_comment": txt,
                "lead_engagement": engagement,
                "tokens": set(toks),
                "items": [item],
                "count": 1,
                "total_likes": row["likes"],
                "total_replies": row["replies"],
                "demand_score": engagement,
            })

    # Rank clusters by engagement + repeat requests (multi-viewer consensus multiplier)
    for cl in clusters:
        cl["demand_score"] = round(cl["demand_score"] * (1.0 + 0.25 * (cl["count"] - 1)), 1)
    clusters.sort(key=lambda c: (-c["demand_score"], -c["count"]))

    selected = clusters[: max(1, min(25, int(top_n)))]
    follow_up_candidates = [_comment_to_topic_candidate(cl) for cl in selected]

    return {
        "total_comments_scanned": len(rows),
        "actionable_comments": sum(len(v) for v in buckets.values()),
        "breakdown": {
            "questions": len(buckets["QUESTION"]),
            "part2_requests": len(buckets["PART2"]),
            "objections": len(buckets["OBJECTION"]),
        },
        "top_clusters": [
            {
                "intent": cl["intent"],
                "lead_comment": cl["lead_comment"],
                "count": cl["count"],
                "total_likes": cl["total_likes"],
                "total_replies": cl["total_replies"],
                "demand_score": cl["demand_score"],
            }
            for cl in selected
        ],
        "follow_up_topics": follow_up_candidates,
    }
