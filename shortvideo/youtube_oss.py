"""Zero-API-key YouTube research, transcripts, public channel RSS & comments engine via yt-dlp."""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_VTT_TS_RE = re.compile(
    r"^(?:\d{2,}:)?\d{2}:\d{2}\.\d{3}[ \t]+-->[ \t]+(?:\d{2,}:)?\d{2}:\d{2}\.\d{3}"
)
_TAG_RE = re.compile(r"<[^>]+>")


class YouTubeOSSError(RuntimeError):
    """Structured error for yt-dlp / YouTube fetch failures (not_found, rate_limited, blocked)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def extract_youtube_video_id(target: str) -> str:
    """Extract a canonical 11-character YouTube video ID from URL, Shorts link, or bare ID."""
    t = str(target or "").strip()
    if _VIDEO_ID_RE.match(t):
        return t
    parsed = urllib.parse.urlparse(t if "://" in t else f"https://{t}")
    host = (parsed.netloc or "").lower()
    if not any(h in host for h in ("youtube.com", "youtu.be")):
        raise YouTubeOSSError("bad_input", f"Not a YouTube URL or video ID: {target}")
    if "youtu.be" in host:
        cand = parsed.path.strip("/").split("/")[0]
        if _VIDEO_ID_RE.match(cand):
            return cand
    qs = urllib.parse.parse_qs(parsed.query)
    if "v" in qs and _VIDEO_ID_RE.match(qs["v"][0]):
        return qs["v"][0]
    for prefix in ("/shorts/", "/embed/", "/live/"):
        if prefix in parsed.path:
            cand = parsed.path.split(prefix, 1)[1].split("/")[0]
            if _VIDEO_ID_RE.match(cand):
                return cand
    raise YouTubeOSSError("bad_input", f"Could not extract 11-char video ID from: {target}")


def ytdlp_base_args(*extra: str) -> list[str]:
    """Build resilient yt-dlp command argv with Termux TLS & JS runtime flags."""
    exe = shutil.which("yt-dlp")
    cmd = [exe] if exe else [sys.executable, "-m", "yt_dlp"]
    cmd.append("--no-warnings")
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        cmd.extend(["--compat-options", "no-certifi"])
    if shutil.which("deno") is None and shutil.which("node"):
        cmd.extend(["--js-runtimes", "node"])
    cmd.extend(extra)
    return cmd


def _run_ytdlp(args: list[str], timeout: float = 35.0, cwd: Path | None = None) -> str:
    proc = subprocess.run(
        ytdlp_base_args(*args),
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(cwd) if cwd else None,
    )
    if proc.returncode == 0:
        return proc.stdout
    err = (proc.stderr or proc.stdout or "").lower()
    if any(k in err for k in ("video unavailable", "private video", "removed", "does not exist")):
        raise YouTubeOSSError("not_found", proc.stderr.strip() or "Video unavailable")
    if "sign in to confirm" in err or "not a bot" in err:
        raise YouTubeOSSError("blocked", "YouTube requested verification challenge.")
    if "429" in err or "too many requests" in err:
        raise YouTubeOSSError("rate_limited", "YouTube rate-limited request (HTTP 429).")
    raise YouTubeOSSError("ytdlp_error", (proc.stderr or proc.stdout or "yt-dlp failed")[:300])


def vtt_to_clean_text(vtt: str) -> str:
    """Strip WebVTT timestamps/tags and collapse rolling duplicate caption lines."""
    lines: list[str] = []
    for raw in str(vtt or "").splitlines():
        s = raw.strip()
        if not s or s == "WEBVTT" or s.startswith(("Kind:", "Language:", "NOTE", "STYLE", "REGION")):
            continue
        if s.isdigit() or _VTT_TS_RE.match(s):
            continue
        clean = html.unescape(_TAG_RE.sub("", s)).strip()
        if clean and (not lines or clean != lines[-1]):
            lines.append(clean)
    return " ".join(lines)


def _iso_yyyymmdd(val: str | None) -> str:
    s = str(val or "").strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return ""


def search_youtube_ytdlp(
    query: str,
    limit: int = 12,
    shorts_only: bool = False,
    timeout: float = 30.0,
) -> list[dict]:
    """Search YouTube via yt-dlp without an API key, returning views, channel, and velocity."""
    n = max(1, min(30, int(limit)))
    q = f"{query} #shorts" if shorts_only and "#shorts" not in query.lower() else query
    raw = _run_ytdlp(
        ["-J", "--flat-playlist", f"ytsearch{n}:{q}"],
        timeout=timeout,
    )
    data = json.loads(raw or "{}")
    now = datetime.now(timezone.utc)
    rows: list[dict] = []
    for entry in data.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        vid = str(entry.get("id") or "").strip()
        title = str(entry.get("title") or "").strip()
        if not vid or not title:
            continue
        dur = float(entry.get("duration") or 0.0)
        if shorts_only and dur > 90:
            continue
        views = int(entry.get("view_count") or 0)
        up_iso = _iso_yyyymmdd(entry.get("upload_date"))
        age_days = 14.0
        if up_iso:
            try:
                dt = datetime.fromisoformat(up_iso).replace(tzinfo=timezone.utc)
                age_days = max(1.0, (now - dt).total_seconds() / 86400.0)
            except Exception:
                pass
        rows.append({
            "video_id": vid,
            "title": title,
            "channel": str(entry.get("channel") or entry.get("uploader") or "?"),
            "channel_id": str(entry.get("channel_id") or ""),
            "views": views,
            "duration": dur,
            "upload_date": up_iso,
            "velocity_per_day": round(views / age_days, 1) if views else 0.0,
            "url": f"https://www.youtube.com/watch?v={vid}",
        })
    rows.sort(key=lambda r: (-r["views"], -r["velocity_per_day"]))
    return rows[:n]


def resolve_channel_id(channel_or_handle: str, timeout: float = 20.0) -> str:
    """Resolve a YouTube @handle or channel URL into its canonical UC... channel ID."""
    val = str(channel_or_handle or "").strip()
    if val.startswith("UC") and len(val) >= 20:
        return val
    url = val if "://" in val else f"https://www.youtube.com/{val.lstrip('/')}/videos"
    out = _run_ytdlp(["-I", "1", "--flat-playlist", "--print", "%(channel_id)s", url], timeout=timeout)
    cid = out.strip().splitlines()[0].strip() if out.strip() else ""
    if not cid.startswith("UC"):
        raise YouTubeOSSError("not_found", f"Could not resolve UC channel_id for: {channel_or_handle}")
    return cid


def fetch_channel_rss(channel_id_or_handle: str, limit: int = 15, timeout: float = 10.0) -> list[dict]:
    """Fetch a channel's latest public uploads from YouTube Atom RSS with zero API key."""
    cid = resolve_channel_id(channel_id_or_handle)
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={urllib.parse.quote(cid)}"
    req = urllib.request.Request(rss_url, headers={"User-Agent": "ShortVideoStudio/1.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }
    rows: list[dict] = []
    for entry in root.findall("atom:entry", ns)[: max(1, min(15, int(limit)))]:
        vid_el = entry.find("yt:videoId", ns)
        title_el = entry.find("atom:title", ns)
        pub_el = entry.find("atom:published", ns)
        stat_el = entry.find(".//media:statistics", ns)
        vid = (vid_el.text or "").strip() if vid_el is not None else ""
        if not vid:
            continue
        rows.append({
            "video_id": vid,
            "title": (title_el.text or "").strip() if title_el is not None else "",
            "published": (pub_el.text or "").strip() if pub_el is not None else "",
            "views": int(stat_el.attrib.get("views", 0)) if stat_el is not None else 0,
            "channel_id": cid,
            "url": f"https://www.youtube.com/watch?v={vid}",
        })
    return rows


def fetch_youtube_transcript_oss(
    target: str,
    languages: tuple[str, ...] = ("hi", "en"),
    timeout: float = 30.0,
) -> dict:
    """Fetch clean video transcript without an API key via youtube_transcript_api or yt-dlp VTT."""
    vid = extract_youtube_video_id(target)
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore

        fetched = YouTubeTranscriptApi().fetch(vid, languages=list(languages))
        text = " ".join(str(getattr(seg, "text", "") or seg.get("text", "")).strip() for seg in fetched).strip()
        if text:
            return {"video_id": vid, "source": "youtube_transcript_api", "text": text}
    except Exception:
        pass

    with tempfile.TemporaryDirectory(prefix="yt_subs_") as td:
        tmp = Path(td)
        langs = ",".join(f"{l}.*" for l in languages)
        _run_ytdlp(
            [
                "--skip-download",
                "--write-subs",
                "--write-auto-subs",
                "--sub-langs",
                langs,
                "--sub-format",
                "vtt",
                "-o",
                "%(id)s.%(ext)s",
                f"https://www.youtube.com/watch?v={vid}",
            ],
            timeout=timeout,
            cwd=tmp,
        )
        vtts = sorted(tmp.glob("*.vtt"))
        if not vtts:
            raise YouTubeOSSError("not_found", f"No subtitles available for {vid}")
        return {"video_id": vid, "source": "yt_dlp_vtt", "text": vtt_to_clean_text(vtts[0].read_text(encoding="utf-8", errors="replace"))}


def fetch_youtube_comments_ytdlp(
    target: str,
    max_comments: int = 50,
    timeout: float = 35.0,
) -> list[dict]:
    """Fetch top YouTube comments cleanly via yt-dlp when no YOUTUBE_API_KEY is available."""
    vid = extract_youtube_video_id(target)
    cap = max(5, min(100, int(max_comments)))
    raw = _run_ytdlp(
        [
            "--skip-download",
            "--write-comments",
            "--extractor-args",
            f"youtube:max_comments={cap},all,30,10",
            "-J",
            f"https://www.youtube.com/watch?v={vid}",
        ],
        timeout=timeout,
    )
    data = json.loads(raw or "{}")
    rows: list[dict] = []
    for c in (data.get("comments") or [])[:cap]:
        if not isinstance(c, dict):
            continue
        txt = str(c.get("text") or "").strip()
        if not txt:
            continue
        rows.append({
            "text": txt,
            "likes": max(0, int(c.get("like_count") or 0)),
            "replies": 0,
        })
    return rows
