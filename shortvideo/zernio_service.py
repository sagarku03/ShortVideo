"""Complete Zernio v2/v1 service for ShortVideo: accounts, queues, multi-platform publishing, analytics, inbox & automations."""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .zernio_client import upload_local_media, wait_for_job, zernio_request
from .zernio_safety_guard import evaluate_publish_safety, get_guard_config, record_publish_attempt
from .zernio_security import mask_secret, redact_secrets, resolve_zernio_credentials, save_secure_credentials


def _require_account_id(explicit_account_id: str | None = None, platform: str = "instagram") -> str:
    creds = resolve_zernio_credentials()
    acct_map = creds.get("defaultAccounts") or {}
    resolved = explicit_account_id or acct_map.get(str(platform or "instagram").lower()) or creds.get("defaultAccountId")
    if not resolved:
        raise ValueError(
            "Missing Zernio accountId. Pass account_id or save default_account_id via zernio_auth_security "
            "(get it from zernio_accounts_and_queues list_accounts)."
        )
    return str(resolved).strip()


def _require_profile_id(explicit_profile_id: str | None = None) -> str:
    creds = resolve_zernio_credentials()
    resolved = explicit_profile_id or creds.get("defaultProfileId")
    if not resolved:
        raise ValueError(
            "Missing Zernio profileId. Pass profile_id or save default_profile_id via zernio_auth_security "
            "(get it from zernio_accounts_and_queues list_profiles)."
        )
    return str(resolved).strip()


# =========================================================================
# 1. Profiles, Connected Accounts & Queue Scheduler (v2)
# =========================================================================


def list_profiles() -> dict:
    return zernio_request(version="v2", method="GET", path="/profiles")["data"]


def create_profile(*, name: str, description: str = "", color: str = "") -> dict:
    if not name:
        raise ValueError("Profile name is required.")
    body: dict[str, Any] = {"name": name}
    if description:
        body["description"] = description
    if color:
        body["color"] = color
    return zernio_request(version="v2", method="POST", path="/profiles", body=body)["data"]


def list_accounts(*, platform: str = "", profile_id: str = "", status: str = "", limit: int = 50, cursor: str = "") -> dict:
    return zernio_request(
        version="v2",
        method="GET",
        path="/accounts",
        query={
            "platform": platform,
            "profileId": profile_id,
            "status": status,
            "limit": limit,
            "cursor": cursor,
            "include": "permissions",
        },
    )["data"]


def get_account_capabilities(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id)
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/capabilities")["data"]


def get_account_health(*, account_id: str = "", live_check: bool = False) -> dict:
    if not account_id:
        return zernio_request(version="v2", method="GET", path="/account-health")["data"]
    aid = _require_account_id(account_id)
    if live_check:
        return zernio_request(version="v2", method="POST", path=f"/accounts/{quote(aid, safe='')}/health-checks", body={})["data"]
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/health")["data"]


def get_publishing_limits(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id)
    enc = quote(aid, safe="")

    def _safe_get(sub: str) -> Any:
        try:
            return zernio_request(version="v2", method="GET", path=f"/accounts/{enc}/{sub}")["data"]
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_lim = pool.submit(_safe_get, "publishing-limits")
        f_use = pool.submit(_safe_get, "daily-post-usage")
        return {"accountId": aid, "platformLimits": f_lim.result(), "dailyPostUsage": f_use.result()}


def search_instagram_audio(*, account_id: str | None = None, query: str = "", audio_type: str = "music") -> dict:
    aid = _require_account_id(account_id)
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/sounds",
        query={"q": query, "audioType": audio_type},
    )["data"]


def list_instagram_stories(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id)
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/stories")["data"]


def list_queues(*, profile_id: str | None = None) -> dict:
    pid = _require_profile_id(profile_id)
    return zernio_request(version="v2", method="GET", path=f"/profiles/{quote(pid, safe='')}/queues")["data"]


def create_queue(
    *,
    profile_id: str | None = None,
    name: str,
    timezone: str = "Asia/Kolkata",
    slots: list[dict] | None = None,
) -> dict:
    pid = _require_profile_id(profile_id)
    if not name or not isinstance(slots, list) or len(slots) == 0:
        raise ValueError("name and non-empty slots ([{ dayOfWeek, time }]) are required for create_queue.")
    return zernio_request(
        version="v2",
        method="POST",
        path=f"/profiles/{quote(pid, safe='')}/queues",
        body={"name": name, "timezone": timezone, "slots": slots},
    )["data"]


def get_next_queue_slot(*, profile_id: str | None = None, queue_id: str) -> dict:
    pid = _require_profile_id(profile_id)
    qid = str(queue_id or "").strip()
    if not qid:
        raise ValueError("queue_id is required.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/profiles/{quote(pid, safe='')}/queues/{quote(qid, safe='')}/slots/next",
    )["data"]


def setup_daily_queue(
    *,
    profile_id: str | None = None,
    name: str = "sochwhatif-daily",
    timezone: str = "Asia/Kolkata",
    slot_times: list[str] | None = None,
) -> dict:
    cfg = get_guard_config()
    raw_times = slot_times if (isinstance(slot_times, list) and len(slot_times) > 0) else cfg["dailySlotsIst"]
    times = [str(t).strip() for t in raw_times if str(t).strip()]
    slots = [{"dayOfWeek": dow, "time": t} for dow in range(7) for t in times]
    created = create_queue(profile_id=profile_id, name=name, timezone=timezone, slots=slots)
    return {
        "success": True,
        "queueName": name,
        "timezone": timezone,
        "slotsPerDay": len(times),
        "weeklySlotsCount": len(slots),
        "slotTimes": times,
        "queue": created,
    }


def search_instagram_hashtag(*, account_id: str | None = None, hashtag: str = "", limit: int = 20) -> dict:
    aid = _require_account_id(account_id)
    clean_tag = str(hashtag or "").lstrip("#").strip()
    if not clean_tag:
        raise ValueError("hashtag is required for search_hashtag.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/hashtags/{quote(clean_tag, safe='')}",
        query={"limit": limit},
    )["data"]


def lookup_profile(*, account_id: str | None = None, username: str = "", url: str = "") -> dict:
    aid = _require_account_id(account_id)
    if not username and not url:
        raise ValueError("username or url is required for lookup_profile.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/profile-lookups",
        query={"username": str(username or "").lstrip("@"), "url": url},
    )["data"]


def list_collaboration_invites(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id)
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/collaboration-invites")["data"]


def respond_collaboration_invite(*, account_id: str | None = None, media_id: str, accept: bool = True) -> dict:
    aid = _require_account_id(account_id)
    if not media_id:
        raise ValueError("media_id is required for respond_collab.")
    return zernio_request(
        version="v2",
        method="POST",
        path=f"/accounts/{quote(aid, safe='')}/collaboration-invites/{quote(str(media_id), safe='')}/responses",
        body={"accept": bool(accept)},
    )["data"]


def get_messaging_profile(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id)
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/messaging-profile")["data"]


def update_messaging_profile(
    *,
    account_id: str | None = None,
    ice_breakers: list[dict] | None = None,
    persistent_menu: list[dict] | None = None,
) -> dict:
    aid = _require_account_id(account_id)
    body: dict[str, Any] = {}
    if ice_breakers is not None:
        body["iceBreakers"] = ice_breakers
    if persistent_menu is not None:
        body["persistentMenu"] = persistent_menu
    return zernio_request(
        version="v2",
        method="PATCH",
        path=f"/accounts/{quote(aid, safe='')}/messaging-profile",
        body=body,
    )["data"]


def list_account_external_posts(*, account_id: str | None = None, limit: int = 25, cursor: str = "") -> dict:
    aid = _require_account_id(account_id)
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/posts",
        query={"limit": limit, "cursor": cursor},
    )["data"]


# =========================================================================
# 2. Media Preparation, Publishing & Post Lifecycle (v2)
# =========================================================================


def prepare_media(*, url: str, target: str = "instagram", wait: bool = True) -> dict:
    if not url:
        raise ValueError("Public media url is required.")
    res = zernio_request(
        version="v2",
        method="POST",
        path="/media/preparations",
        body={"url": url, "target": target},
    )
    if wait and res["status"] == 202 and (res.get("location") or (res.get("data") or {}).get("id")):
        return wait_for_job(str(res.get("location") or res["data"]["id"]))
    return res["data"]


def validate_media_url(*, url: str) -> dict:
    if not url:
        raise ValueError("Media url is required.")
    return zernio_request(version="v2", method="POST", path="/media/validations", body={"url": url})["data"]


def _build_instagram_platform_options(opts: dict | None = None) -> dict:
    opts = dict(opts or {})
    out: dict[str, Any] = {}
    ct_raw = opts.get("contentType")
    if ct_raw is not None and str(ct_raw).strip() != "":
        ct = str(ct_raw).strip().lower()
        if ct in ("story", "stories"):
            out["contentType"] = "story"
        elif ct not in ("reel", "reels", "feed", "post", "carousel", "image", "video"):
            raise ValueError(
                f'Invalid instagram_options.contentType "{ct_raw}". Only "story" is accepted (omit for Reel/Feed).'
            )
    if "shareToFeed" in opts and opts["shareToFeed"] is not None:
        out["shareToFeed"] = bool(opts["shareToFeed"])
    if isinstance(opts.get("collaborators"), list) and opts["collaborators"]:
        out["collaborators"] = list(opts["collaborators"])[:3]
    if isinstance(opts.get("userTags"), list) and opts["userTags"]:
        out["userTags"] = list(opts["userTags"])
    if opts.get("trialGraduation"):
        out["trialParams"] = {"graduationStrategy": opts["trialGraduation"]}
    elif isinstance(opts.get("trialParams"), dict):
        out["trialParams"] = opts["trialParams"]
    if opts.get("thumbOffset") is not None:
        out["thumbOffset"] = float(opts["thumbOffset"])
    for key in ("instagramThumbnail", "audioName", "audioConfiguration", "locationId", "firstComment", "poll"):
        if opts.get(key):
            out[key] = opts[key]
    for bool_key in ("muteAudio", "isAiGenerated", "isPaidPartnership", "commentsEnabled"):
        if bool_key in opts and opts[bool_key] is not None:
            out[bool_key] = bool(opts[bool_key])
    if isinstance(opts.get("brandedContentSponsors"), list) and opts["brandedContentSponsors"]:
        out["brandedContentSponsors"] = list(opts["brandedContentSponsors"])[:2]
    return out


def _infer_media_type(target: str | Path) -> str:
    return "video" if re.search(r"\.(?:mp4|mov|mkv|webm)(?:[?#]|$)", str(target or ""), re.I) else "image"


def list_posts(
    *,
    account_id: str = "",
    profile_id: str = "",
    status: str = "",
    platform: str = "",
    limit: int = 25,
    cursor: str = "",
) -> dict:
    return zernio_request(
        version="v2",
        method="GET",
        path="/posts",
        query={
            "accountId": account_id,
            "profileId": profile_id,
            "status": status,
            "platform": platform,
            "limit": limit,
            "cursor": cursor,
        },
    )["data"]


def publish_or_schedule_post(
    *,
    account_id: str | None = None,
    profile_id: str | None = None,
    platform: str = "instagram",
    additional_platforms: list[dict] | None = None,
    content: str = "",
    title: str = "",
    hashtags: list[str] | None = None,
    tags: list[str] | None = None,
    media_path: str | Path | None = None,
    media_paths: list[str | Path] | None = None,
    media_url: str | None = None,
    media_urls: list[str] | None = None,
    media_items: list[dict] | None = None,
    cover_path: str | Path | None = None,
    cover_url: str | None = None,
    alt_text: str = "",
    subtitles: list[dict] | None = None,
    publish_now: bool = False,
    scheduled_for: str | None = None,
    timezone: str = "Asia/Kolkata",
    queued_from_profile: str | None = None,
    queue_id: str | None = None,
    is_draft: bool = False,
    requires_approval: bool = False,
    validate_only: bool = False,
    wait_for_completion: bool = True,
    auto_space_schedule: bool = False,
    bypass_safety_guard: bool = False,
    song_name: str | None = None,
    is_trial: bool = False,
    instagram_options: dict | None = None,
) -> dict:
    """Publish, schedule, draft, or validate media across Instagram, YouTube & Facebook via Zernio v2."""
    local_files = [str(p) for p in ([media_path] if media_path else []) + list(media_paths or []) if p]
    remote_urls = [str(u) for u in ([media_url] if media_url else []) + list(media_urls or []) if u]

    # Fail-fast before uploading heavy media files
    platformless_draft = bool(is_draft and profile_id and not account_id)
    primary_account_id = None if platformless_draft else _require_account_id(account_id, platform=platform)
    ig_in = dict(instagram_options or {})
    if is_trial and not ig_in.get("trialGraduation") and not ig_in.get("trialParams"):
        ig_in["trialGraduation"] = "SS_PERFORMANCE"
    pre_ig_opts = _build_instagram_platform_options(ig_in) if (not platformless_draft and platform == "instagram") else {}

    for lf in local_files:
        lp = Path(lf)
        if not lp.exists() or not lp.is_file() or lp.stat().st_size <= 0:
            raise FileNotFoundError(f"Local media file missing or empty: {lf}")
    if cover_path:
        cp = Path(cover_path)
        if not cp.exists() or not cp.is_file() or cp.stat().st_size <= 0:
            raise FileNotFoundError(f"Local cover image missing or empty: {cover_path}")

    effective_scheduled = scheduled_for
    effective_publish_now = bool(publish_now)
    safety_report = None

    if not is_draft and not validate_only:
        ext_isos: list[str] = []
        if auto_space_schedule or effective_scheduled or effective_publish_now or (not queued_from_profile and not queue_id):
            try:
                sched_res = list_posts(
                    account_id=str(account_id or ""),
                    profile_id=str(profile_id or ""),
                    status="scheduled",
                    limit=50,
                )
                items = sched_res.get("posts") or sched_res.get("data") or []
                if isinstance(items, list):
                    ext_isos = [str(p["scheduledFor"]) for p in items if isinstance(p, dict) and p.get("scheduledFor")]
            except Exception:
                ext_isos = []

        wants_immediate = bool(not effective_scheduled and not queued_from_profile and not queue_id and not requires_approval)
        safety_report = evaluate_publish_safety(
            media_path=local_files[0] if local_files else None,
            media_url=remote_urls[0] if remote_urls else None,
            content=content,
            scheduled_for=effective_scheduled,
            publish_now=effective_publish_now or wants_immediate,
            external_scheduled_isos=ext_isos,
            bypass_safety_guard=bypass_safety_guard,
        )

        if not safety_report["allowed"]:
            if auto_space_schedule and safety_report.get("code") == "burst_spacing_guard" and safety_report.get("nextSafeSlotIso"):
                effective_scheduled = safety_report["nextSafeSlotIso"]
                effective_publish_now = False
                safety_report = evaluate_publish_safety(
                    media_path=local_files[0] if local_files else None,
                    media_url=remote_urls[0] if remote_urls else None,
                    content=content,
                    scheduled_for=effective_scheduled,
                    publish_now=False,
                    external_scheduled_isos=ext_isos,
                    bypass_safety_guard=bypass_safety_guard,
                )
            if not safety_report["allowed"]:
                next_note = (
                    f" Next safe slot: {safety_report['nextSafeSlotIso']}"
                    if safety_report.get("nextSafeSlotIso") and "Next safe slot" not in str(safety_report.get("reason", ""))
                    else ""
                )
                raise RuntimeError(f"[SAFETY_GUARD:{safety_report.get('code')}] {safety_report.get('reason')}{next_note}")

    resolved_media: list[dict] = []
    for idx, lf in enumerate(local_files):
        up = upload_local_media(file_path=lf)
        m_item: dict[str, Any] = {
            "type": _infer_media_type(up["url"]),
            "url": up["url"],
            "filename": up["filename"],
            "mimeType": up["contentType"],
            "size": up["sizeBytes"],
        }
        if alt_text and m_item["type"] == "image":
            m_item["altText"] = str(alt_text)[:1000]
        if idx == 0 and subtitles and m_item["type"] == "video":
            m_item["subtitles"] = list(subtitles)
        resolved_media.append(m_item)

    for u in remote_urls:
        m_item = {"type": _infer_media_type(u), "url": u}
        if alt_text and m_item["type"] == "image":
            m_item["altText"] = str(alt_text)[:1000]
        resolved_media.append(m_item)
    if media_items:
        resolved_media.extend(media_items)

    resolved_cover_url = cover_url or pre_ig_opts.get("instagramThumbnail")
    if not resolved_cover_url and cover_path:
        resolved_cover_url = upload_local_media(file_path=cover_path)["url"]

    ig_opts = dict(pre_ig_opts)
    if resolved_cover_url:
        ig_opts["instagramThumbnail"] = resolved_cover_url

    destinations: list[dict] = []
    if not platformless_draft:
        primary_dest: dict[str, Any] = {"platform": platform, "accountId": primary_account_id}
        if platform == "instagram" and ig_opts:
            primary_dest["platformOptions"] = ig_opts
        elif resolved_cover_url and platform in ("facebook", "youtube"):
            primary_dest["platformOptions"] = {"thumbnailUrl": resolved_cover_url}
        destinations.append(primary_dest)
        for extra in (additional_platforms or []):
            if isinstance(extra, dict):
                destinations.append(dict(extra))

    payload: dict[str, Any] = {}
    if content:
        payload["content"] = content
    if title:
        payload["title"] = title
    if resolved_media:
        payload["mediaItems"] = resolved_media
    if destinations:
        payload["platforms"] = destinations
    if hashtags:
        payload["hashtags"] = list(hashtags)
    if tags:
        payload["tags"] = list(tags)
    if not destinations and profile_id:
        payload["profileId"] = profile_id
    if timezone:
        payload["timezone"] = timezone

    if is_draft:
        payload["isDraft"] = True
    elif requires_approval:
        payload["requiresApproval"] = True
        if effective_scheduled:
            payload["scheduledFor"] = effective_scheduled
    elif queued_from_profile or queue_id:
        payload["queuedFromProfile"] = queued_from_profile or _require_profile_id(profile_id)
        if queue_id:
            payload["queueId"] = queue_id
    elif effective_scheduled:
        payload["scheduledFor"] = effective_scheduled
    else:
        payload["publishNow"] = bool(effective_publish_now or not is_draft)

    if validate_only:
        res_data = zernio_request(version="v2", method="POST", path="/posts/validations", body=payload)["data"]
        return {"validated": True, "payloadPreview": redact_secrets(payload), "result": res_data}

    create_res = zernio_request(version="v2", method="POST", path="/posts", body=payload)
    create_data = create_res.get("data") or {}
    job_result = None
    final_post = create_data
    post_obj = create_data.get("post") if isinstance(create_data.get("post"), dict) else {}
    post_id = create_data.get("id") or post_obj.get("id")

    if wait_for_completion and create_res["status"] == 202 and (create_res.get("location") or post_id):
        job_target = str(create_res.get("location") or f"job_post_{post_id}")
        job_result = wait_for_job(job_target)
        if post_id:
            final_post = zernio_request(version="v2", method="GET", path=f"/posts/{quote(str(post_id), safe='')}")["data"]

    recorded_status = "draft" if is_draft else ("scheduled" if (effective_scheduled or queued_from_profile or queue_id) else "published")
    active_platforms = [str(d.get("platform")) for d in destinations if d.get("platform")] or [platform]
    ledger_entry = None
    if not is_draft and not validate_only:
        ledger_entry = record_publish_attempt(
            post_id=(final_post.get("id") or post_id),
            status=recorded_status,
            target_time_iso=effective_scheduled or final_post.get("scheduledFor"),
            media_hash=safety_report.get("mediaHash") if safety_report else None,
            caption_hash=safety_report.get("captionHash") if safety_report else None,
            media_path=local_files[0] if local_files else None,
            song_name=song_name,
            is_trial=bool(is_trial or ig_opts.get("trialParams")),
            platform=platform,
            platforms=active_platforms,
        )

    return redact_secrets({
        "success": True,
        "provider": "zernio-v2",
        "statusCode": create_res["status"],
        "postId": final_post.get("id") or post_id,
        "status": final_post.get("status") or create_data.get("status"),
        "scheduledFor": final_post.get("scheduledFor") or effective_scheduled,
        "platforms": final_post.get("platforms") or create_data.get("platforms") or [],
        "warnings": final_post.get("warnings") or create_data.get("warnings") or [],
        "mediaUploadedCount": len(local_files) + (1 if cover_path else 0),
        "safetyGuard": (
            {
                "allowed": safety_report["allowed"],
                "code": safety_report["code"],
                "dailyUsed": safety_report.get("dailyUsed"),
                "dailyLimit": safety_report.get("dailyLimit"),
                "nextSafeSlotIso": safety_report.get("nextSafeSlotIso"),
            }
            if safety_report
            else None
        ),
        "ledgerEntry": ledger_entry,
        "jobResult": job_result,
    })


def publish_episode_via_zernio(
    *,
    episode_dir: str | Path | None = None,
    publish_pack_path: str | Path | None = None,
    project_path: str | Path | None = None,
    video_path: str | Path | None = None,
    cover_path: str | Path | None = None,
    srt_path: str | Path | None = None,
    platforms: list[str] | None = None,
    account_ids: dict[str, str] | None = None,
    profile_id: str | None = None,
    publish_now: bool = False,
    scheduled_for: str | None = None,
    timezone: str = "Asia/Kolkata",
    auto_space_schedule: bool = True,
    bypass_safety_guard: bool = False,
    is_draft: bool = False,
    is_trial: bool = False,
    upload_subtitles: bool = True,
    mark_published_in_ledger: bool = True,
    sync_git: bool = False,
    validate_only: bool = False,
) -> dict:
    """1-shot ShortVideo episode publisher: reads _publish_pack.json/project.json, uploads MP4+Cover+SRT & posts across IG/YT/FB."""
    ep_dir = Path(episode_dir).expanduser().resolve() if episode_dir else None
    proj_file = Path(project_path).expanduser().resolve() if project_path else (ep_dir / "project.json" if ep_dir else None)

    cfg: dict = {}
    if proj_file and proj_file.exists():
        cfg = json.loads(proj_file.read_text(encoding="utf-8"))

    pack: dict = {}
    pack_cand = Path(publish_pack_path).expanduser().resolve() if publish_pack_path else None
    if pack_cand is None and video_path:
        vp = Path(video_path).expanduser().resolve()
        cand = vp.with_name(f"{vp.stem}_publish_pack.json")
        if cand.exists():
            pack_cand = cand
    if pack_cand is None and cfg.get("output_path"):
        vp = Path(cfg["output_path"])
        cand = vp.with_name(f"{vp.stem}_publish_pack.json")
        if cand.exists():
            pack_cand = cand
    if pack_cand is None and ep_dir and ep_dir.exists():
        packs = sorted(ep_dir.glob("*_publish_pack.json"))
        if packs:
            pack_cand = packs[0]
    if pack_cand and pack_cand.exists():
        pack = json.loads(pack_cand.read_text(encoding="utf-8"))

    resolved_video = video_path or pack.get("video_path") or cfg.get("output_path")
    if not resolved_video and ep_dir and ep_dir.exists():
        mp4s = sorted(ep_dir.glob("*.mp4"))
        if mp4s:
            resolved_video = str(mp4s[0])
    if not resolved_video or not Path(resolved_video).exists():
        raise FileNotFoundError(f"Rendered MP4 video not found for Zernio publish: {resolved_video}")

    resolved_cover = cover_path or pack.get("cover_path")
    if not resolved_cover:
        vp = Path(resolved_video)
        cand_cov = vp.with_name(f"{vp.stem}_cover.png")
        if cand_cov.exists():
            resolved_cover = str(cand_cov)

    resolved_srt = srt_path or pack.get("srt_path")
    if not resolved_srt:
        vp = Path(resolved_video)
        cand_srt = vp.with_suffix(".srt")
        if cand_srt.exists():
            resolved_srt = str(cand_srt)

    if not pack and cfg:
        from .social_seo import build_multiplatform_seo_pack

        pack = build_multiplatform_seo_pack(
            cfg,
            Path(resolved_video),
            srt_path=Path(resolved_srt) if resolved_srt else None,
            cover_path=Path(resolved_cover) if resolved_cover else None,
        )

    target_plats = [str(p).strip().lower() for p in (platforms or ["instagram"]) if str(p).strip()]
    creds = resolve_zernio_credentials()
    acct_map = dict(creds.get("defaultAccounts") or {})
    if account_ids:
        for k, v in account_ids.items():
            if v:
                acct_map[str(k).strip().lower()] = str(v).strip()

    missing_plats = [p for p in target_plats if not (acct_map.get(p) or (p == "instagram" and creds.get("defaultAccountId")))]
    if missing_plats:
        try:
            acct_list_res = list_accounts(limit=50)
            acct_items = acct_list_res.get("accounts") or acct_list_res.get("data") or []
            if isinstance(acct_items, list):
                for a in acct_items:
                    if not isinstance(a, dict):
                        continue
                    pl = str(a.get("platform") or "").strip().lower()
                    aid = str(a.get("id") or a.get("_id") or "").strip()
                    if pl and aid and not acct_map.get(pl):
                        acct_map[pl] = aid
        except Exception:
            pass

    yt_pack = pack.get("youtube_shorts") or {}
    ig_pack = pack.get("instagram_reels") or {}
    fb_pack = pack.get("facebook_reels") or {}
    ig_caption = str(ig_pack.get("caption") or pack.get("description") or cfg.get("topic") or "").strip()
    yt_title = str(yt_pack.get("title") or pack.get("recommended_title") or cfg.get("topic") or "").strip()[:100]
    yt_desc = str(yt_pack.get("description") or pack.get("description") or ig_caption).strip()
    fb_title = str(fb_pack.get("title") or yt_title).strip()[:100]
    fb_desc = str(fb_pack.get("description") or fb_pack.get("caption") or ig_caption).strip()
    pinned_comment = str(yt_pack.get("pinned_comment") or pack.get("pinned_debate_comment") or "").strip()
    yt_tags = [str(t) for t in (yt_pack.get("tags") or pack.get("tags") or []) if t]

    subtitles_payload: list[dict] = []
    if upload_subtitles and resolved_srt and Path(resolved_srt).exists() and not validate_only:
        try:
            srt_up = upload_local_media(file_path=resolved_srt, content_type="application/x-subrip")
            if srt_up.get("url"):
                subtitles_payload.append({"url": srt_up["url"], "language": "hi"})
        except Exception:
            subtitles_payload = []

    primary_plat = target_plats[0]
    primary_acc = acct_map.get(primary_plat) or (creds.get("defaultAccountId") if primary_plat == "instagram" else None)
    if not primary_acc and not (is_draft and profile_id):
        primary_acc = _require_account_id(None, platform=primary_plat)

    if primary_plat == "instagram":
        primary_content = ig_caption
        primary_title = ""
        ig_opts = {"shareToFeed": True, **({"firstComment": pinned_comment} if pinned_comment else {})}
    elif primary_plat == "youtube":
        primary_content = yt_desc
        primary_title = yt_title
        ig_opts = {}
    else:
        primary_content = fb_desc
        primary_title = fb_title
        ig_opts = {}

    extra_platforms: list[dict] = []
    for extra_pl in target_plats[1:]:
        acc_id = acct_map.get(extra_pl)
        if not acc_id:
            raise ValueError(
                f"No connected Zernio accountId found for platform '{extra_pl}'. "
                "Save it via zernio_auth_security(default_accounts={...}) or pass account_ids."
            )
        if extra_pl == "instagram":
            extra_platforms.append({
                "platform": "instagram",
                "accountId": acc_id,
                "customContent": ig_caption,
                "platformOptions": {"shareToFeed": True, **({"firstComment": pinned_comment} if pinned_comment else {})},
            })
        elif extra_pl == "youtube":
            extra_platforms.append({
                "platform": "youtube",
                "accountId": acc_id,
                "customContent": yt_desc,
                "platformOptions": {
                    "title": yt_title,
                    **({"tags": yt_tags[:14]} if yt_tags else {}),
                },
            })
        elif extra_pl == "facebook":
            extra_platforms.append({
                "platform": "facebook",
                "accountId": acc_id,
                "customContent": fb_desc,
                "platformOptions": {"title": fb_title},
            })

    pub_res = publish_or_schedule_post(
        account_id=primary_acc,
        profile_id=profile_id,
        platform=primary_plat,
        additional_platforms=extra_platforms,
        content=primary_content,
        title=primary_title,
        tags=yt_tags[:14] if primary_plat == "youtube" else [],
        media_path=resolved_video,
        cover_path=resolved_cover,
        subtitles=subtitles_payload,
        publish_now=publish_now,
        scheduled_for=scheduled_for,
        timezone=timezone,
        is_draft=is_draft,
        validate_only=validate_only,
        auto_space_schedule=auto_space_schedule,
        bypass_safety_guard=bypass_safety_guard,
        is_trial=is_trial,
        instagram_options=ig_opts,
    )

    if mark_published_in_ledger and not is_draft and not validate_only and pub_res.get("success"):
        try:
            from .published_history import mark_video_published

            urls_found: dict[str, str] = {}
            for p_entry in pub_res.get("platforms") or []:
                if isinstance(p_entry, dict):
                    pl_n = str(p_entry.get("platform") or "").lower()
                    u_val = p_entry.get("platformPostUrl") or p_entry.get("url")
                    if pl_n in ("instagram", "youtube", "facebook") and u_val:
                        urls_found[pl_n] = str(u_val)
            ledger_upd = mark_video_published(
                topic=cfg.get("topic"),
                title=yt_title or pack.get("recommended_title"),
                canonical_key=cfg.get("canonical_key"),
                config_path=proj_file if (proj_file and proj_file.exists()) else None,
                platforms=target_plats,
                platform_urls=urls_found or None,
                notes=f"Auto-published via Zernio postId={pub_res.get('postId')}",
                sync_git=sync_git,
            )
            pub_res["published_history_updated"] = bool(ledger_upd.get("status") == "published")
        except Exception as exc:
            pub_res["published_history_warning"] = str(exc)

    pub_res["episode_video"] = str(resolved_video)
    pub_res["episode_cover"] = str(resolved_cover) if resolved_cover else None
    pub_res["episode_publish_pack"] = str(pack_cand) if pack_cand else None
    return pub_res


def get_post(*, post_id: str) -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    return zernio_request(version="v2", method="GET", path=f"/posts/{quote(str(post_id), safe='')}")["data"]


def get_post_poll(*, post_id: str) -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    return zernio_request(version="v2", method="GET", path=f"/posts/{quote(str(post_id), safe='')}/poll")["data"]


def update_post_comment_settings(*, post_id: str, enabled: bool = True) -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    return zernio_request(
        version="v2",
        method="PATCH",
        path=f"/posts/{quote(str(post_id), safe='')}/comment-settings",
        body={"enabled": bool(enabled)},
    )["data"]


def retry_post(*, post_id: str, wait: bool = True) -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    res = zernio_request(version="v2", method="POST", path=f"/posts/{quote(str(post_id), safe='')}/retries", body={})
    if wait and res["status"] == 202 and res.get("location"):
        return wait_for_job(res["location"])
    return res["data"]


def delete_or_unpublish_post(*, post_id: str, platform: str = "") -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    if platform:
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/posts/{quote(str(post_id), safe='')}/platform-deletions",
            body={"platform": platform},
        )["data"]
    return zernio_request(version="v2", method="DELETE", path=f"/posts/{quote(str(post_id), safe='')}")["data"]


def update_post(
    *,
    post_id: str,
    content: str | None = None,
    title: str | None = None,
    scheduled_for: str | None = None,
    timezone: str | None = None,
    hashtags: list[str] | None = None,
    is_draft: bool | None = None,
) -> dict:
    if not post_id:
        raise ValueError("post_id is required for update_post.")
    body: dict[str, Any] = {}
    if content:
        body["content"] = content
    if title:
        body["title"] = title
    if scheduled_for:
        body["scheduledFor"] = scheduled_for
    if timezone:
        body["timezone"] = timezone
    if hashtags:
        body["hashtags"] = list(hashtags)
    if is_draft is not None:
        body["isDraft"] = bool(is_draft)
    return zernio_request(version="v2", method="PATCH", path=f"/posts/{quote(str(post_id), safe='')}", body=body)["data"]


def update_post_recycling(
    *,
    post_id: str,
    enabled: bool = True,
    interval_days: int = 30,
    max_repeats: int = 3,
    queue_id: str = "",
) -> dict:
    if not post_id:
        raise ValueError("post_id is required for update_recycling.")
    body: dict[str, Any] = {
        "enabled": bool(enabled),
        "intervalDays": int(interval_days or 30),
        "maxRepeats": int(max_repeats or 3),
    }
    if queue_id:
        body["queueId"] = queue_id
    return zernio_request(
        version="v2",
        method="PATCH",
        path=f"/posts/{quote(str(post_id), safe='')}/recycling",
        body=body,
    )["data"]


def stop_post_recycling(*, post_id: str) -> dict:
    if not post_id:
        raise ValueError("post_id is required for stop_recycling.")
    return zernio_request(version="v2", method="DELETE", path=f"/posts/{quote(str(post_id), safe='')}/recycling")["data"]


def review_post(*, post_id: str, decision: str = "approve", note: str = "") -> dict:
    if not post_id:
        raise ValueError("post_id is required for review_post.")
    body: dict[str, Any] = {"decision": decision}
    if note:
        body["note"] = note
    return zernio_request(version="v2", method="POST", path=f"/posts/{quote(str(post_id), safe='')}/reviews", body=body)["data"]


# =========================================================================
# 3. Analytics & Instagram Insights (v2 + v1)
# =========================================================================


def get_zernio_analytics(
    *,
    action: str = "post_metrics",
    account_id: str = "",
    profile_id: str = "",
    platform: str = "instagram",
    post_id: str = "",
    story_id: str = "",
    from_date: str = "",
    to_date: str = "",
    period: str = "30d",
    granularity: str = "day",
    breakdown: str = "",
) -> dict:
    if action == "post_metrics":
        return zernio_request(
            version="v2", method="GET", path="/metrics/posts",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "postId": post_id, "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "account_metrics":
        return zernio_request(
            version="v2", method="GET", path="/metrics/accounts",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "fromDate": from_date, "toDate": to_date, "granularity": granularity},
        )["data"]
    if action == "ig_insights":
        aid = _require_account_id(account_id)
        return zernio_request(
            version="v2", method="GET", path="/metrics/insights",
            query={"accountId": aid, "platformPostId": post_id, "fromDate": from_date, "toDate": to_date, "breakdown": breakdown},
        )["data"]
    if action == "follower_history":
        aid = _require_account_id(account_id)
        return zernio_request(
            version="v1", method="GET", path="/analytics/instagram/follower-history",
            query={"accountId": aid, "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "demographics":
        aid = _require_account_id(account_id)
        return zernio_request(
            version="v1", method="GET", path="/analytics/instagram/demographics",
            query={"accountId": aid, "breakdown": breakdown or "age"},
        )["data"]
    if action == "story_insights":
        aid = _require_account_id(account_id)
        if not story_id:
            raise ValueError("story_id is required for story_insights.")
        return zernio_request(
            version="v1", method="GET",
            path=f"/accounts/{quote(aid, safe='')}/instagram/stories/{quote(str(story_id), safe='')}/insights",
        )["data"]
    if action == "share_card":
        return zernio_request(
            version="v2", method="GET", path="/metrics/share-card",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "period": period},
        )["data"]
    if action == "inbox_metrics":
        return zernio_request(
            version="v2", method="GET", path="/metrics/inbox",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "best_time":
        return zernio_request(
            version="v1", method="GET", path="/analytics/best-time",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform},
        )["data"]
    if action == "format_breakdown":
        return zernio_request(
            version="v1", method="GET", path="/analytics/format-breakdown",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "content_decay":
        return zernio_request(
            version="v1", method="GET", path="/analytics/content-decay",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "postId": post_id},
        )["data"]
    if action == "daily_metrics":
        return zernio_request(
            version="v1", method="GET", path="/analytics/daily-metrics",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "external_posts":
        return list_account_external_posts(account_id=account_id or None)
    raise ValueError(f"Unsupported analytics action: {action}")


# =========================================================================
# 4. Unified Inbox (Comments & DMs)
# =========================================================================


def handle_zernio_inbox(
    *,
    action: str,
    account_id: str = "",
    profile_id: str = "",
    platform: str = "instagram",
    post_id: str = "",
    comment_id: str = "",
    conversation_id: str = "",
    message: str = "",
    media_urls: list[str] | None = None,
    attachment_url: str = "",
    buttons: list[dict] | None = None,
    quick_replies: list[dict] | None = None,
    sticker: str = "",
    shared_media_id: str = "",
    message_tag: str = "",
    to: str = "",
    to_username: str = "",
    hidden: bool | None = None,
    liked: bool | None = None,
    thread_action: str = "",
    target_app_id: str = "",
    limit: int = 25,
    cursor: str = "",
) -> dict:
    if action == "list_comments":
        path = "/comments" if post_id else "/comments/posts"
        return zernio_request(
            version="v2", method="GET", path=path,
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "postId": post_id, "limit": limit, "cursor": cursor},
        )["data"]
    if action == "create_comment":
        aid = _require_account_id(account_id or None, platform=platform)
        if not post_id or not message:
            raise ValueError("post_id and message are required for create_comment.")
        return zernio_request(
            version="v2", method="POST", path="/comments",
            body={"accountId": aid, "postId": post_id, "message": message},
        )["data"]
    if action == "reply_comment":
        if not comment_id or not message:
            raise ValueError("comment_id and message are required for reply_comment.")
        return zernio_request(
            version="v2", method="POST", path=f"/comments/{quote(str(comment_id), safe='')}/replies",
            body={"message": message},
        )["data"]
    if action == "private_reply":
        if not comment_id or not message:
            raise ValueError("comment_id and message are required for private_reply.")
        body: dict[str, Any] = {"message": message}
        if buttons:
            body["buttons"] = list(buttons)
        if quick_replies:
            body["quickReplies"] = list(quick_replies)
        return zernio_request(
            version="v2", method="POST", path=f"/comments/{quote(str(comment_id), safe='')}/private-replies", body=body,
        )["data"]
    if action == "moderate_comment":
        if not comment_id:
            raise ValueError("comment_id is required for moderate_comment.")
        body = {}
        if hidden is not None:
            body["hidden"] = bool(hidden)
        if liked is not None:
            body["liked"] = bool(liked)
        return zernio_request(
            version="v2", method="PATCH", path=f"/comments/{quote(str(comment_id), safe='')}", body=body,
        )["data"]
    if action == "list_conversations":
        return zernio_request(
            version="v2", method="GET", path="/conversations",
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "limit": limit, "cursor": cursor},
        )["data"]
    if action == "get_messages":
        if not conversation_id:
            raise ValueError("conversation_id is required for get_messages.")
        return zernio_request(
            version="v2", method="GET", path=f"/conversations/{quote(str(conversation_id), safe='')}/messages",
            query={"accountId": account_id or None, "limit": limit, "cursor": cursor},
        )["data"]
    if action == "send_dm":
        body = {"conversationId": conversation_id} if conversation_id else {"accountId": _require_account_id(account_id or None, platform=platform)}
        if to:
            body["to"] = to
        if to_username:
            body["toUsername"] = to_username
        if message:
            body["message"] = message
        if media_urls:
            body["mediaUrls"] = list(media_urls)
        if attachment_url:
            body["attachmentUrl"] = attachment_url
        if buttons:
            body["buttons"] = list(buttons)
        if quick_replies:
            body["quickReplies"] = list(quick_replies)
        if sticker:
            body["sticker"] = sticker
        if shared_media_id:
            body["sharedMediaId"] = shared_media_id
        if message_tag:
            body["messageTag"] = message_tag
        return zernio_request(version="v2", method="POST", path="/messages", body=body)["data"]
    if action == "mark_read":
        if not conversation_id:
            raise ValueError("conversation_id is required.")
        return zernio_request(
            version="v2", method="POST", path=f"/conversations/{quote(str(conversation_id), safe='')}/reads", body={},
        )["data"]
    if action == "thread_control":
        if not conversation_id or not thread_action:
            raise ValueError("conversation_id and thread_action are required.")
        body = {"accountId": _require_account_id(account_id or None, platform=platform), "action": thread_action}
        if target_app_id:
            body["targetAppId"] = target_app_id
        return zernio_request(
            version="v2", method="POST", path=f"/conversations/{quote(str(conversation_id), safe='')}/thread-control", body=body,
        )["data"]
    raise ValueError(f"Unsupported inbox action: {action}")


# =========================================================================
# 5. Comment Automations, Workflows & Webhooks
# =========================================================================


def handle_zernio_automations_and_webhooks(
    *,
    action: str,
    account_id: str = "",
    profile_id: str = "",
    automation_id: str = "",
    workflow_id: str = "",
    webhook_id: str = "",
    name: str = "",
    trigger: str = "comment",
    platform_post_id: str = "",
    keywords: list[str] | None = None,
    match_mode: str = "word",
    dm_message: str = "",
    comment_reply: str = "",
    public_reply_policy: str = "after_dm",
    buttons: list[dict] | None = None,
    like_comment: bool = False,
    hide_comment: bool = False,
    repeat_policy: dict | None = None,
    dedupe_same_text_hours: int = 24,
    follow_gate: dict | None = None,
    also_match_in_dms: bool = False,
    is_active: bool = True,
    nodes: list[dict] | None = None,
    edges: list[dict] | None = None,
    webhook_url: str = "",
    webhook_events: list[str] | None = None,
) -> dict:
    if action == "list_comment_automations":
        return zernio_request(
            version="v1", method="GET", path="/comment-automations",
            query={"accountId": account_id, "profileId": profile_id},
        )["data"]
    if action == "create_comment_automation":
        aid = _require_account_id(account_id or None)
        pid = _require_profile_id(profile_id or None)
        if not name or not dm_message:
            raise ValueError("name and dm_message are required for create_comment_automation.")
        body: dict[str, Any] = {
            "profileId": pid,
            "accountId": aid,
            "name": name,
            "trigger": trigger,
            "keywords": list(keywords or []),
            "matchMode": match_mode,
            "dmMessage": dm_message,
            "actions": {"likeComment": bool(like_comment), "hideComment": bool(hide_comment)},
            "repeatPolicy": repeat_policy or {"mode": "once"},
            "dedupeSameTextHours": dedupe_same_text_hours,
            "alsoMatchInDms": bool(also_match_in_dms),
            "isActive": bool(is_active),
        }
        if platform_post_id:
            body["platformPostId"] = platform_post_id
        if comment_reply:
            body["commentReply"] = comment_reply
            body["publicReplyPolicy"] = public_reply_policy
        if buttons:
            body["buttons"] = list(buttons)
        if follow_gate:
            body["audience"] = {"followerStatus": "follower", "whenUnknown": "verify"}
            body["followGate"] = follow_gate
        return zernio_request(version="v1", method="POST", path="/comment-automations", body=body)["data"]
    if action == "toggle_comment_automation":
        if not automation_id:
            raise ValueError("automation_id is required.")
        return zernio_request(
            version="v1", method="PATCH", path=f"/comment-automations/{quote(str(automation_id), safe='')}",
            body={"isActive": bool(is_active)},
        )["data"]
    if action == "list_workflows":
        return zernio_request(
            version="v2", method="GET", path="/automations",
            query={"kind": "workflow", "accountId": account_id, "profileId": profile_id},
        )["data"]
    if action == "create_workflow":
        aid = _require_account_id(account_id or None)
        pid = _require_profile_id(profile_id or None)
        if not name or not nodes or not edges:
            raise ValueError("name, nodes, and edges are required for create_workflow.")
        return zernio_request(
            version="v1", method="POST", path="/workflows",
            body={"profileId": pid, "accountId": aid, "platform": "instagram", "name": name, "nodes": list(nodes), "edges": list(edges)},
        )["data"]
    if action == "activate_workflow":
        if not workflow_id:
            raise ValueError("workflow_id is required.")
        return zernio_request(
            version="v1", method="POST", path=f"/workflows/{quote(str(workflow_id), safe='')}/activate", body={},
        )["data"]
    if action == "activate_automation":
        if not automation_id:
            raise ValueError("automation_id is required for activate_automation.")
        return zernio_request(
            version="v2", method="POST", path=f"/automations/{quote(str(automation_id), safe='')}/activate", body={},
        )["data"]
    if action == "pause_automation":
        if not automation_id:
            raise ValueError("automation_id is required for pause_automation.")
        return zernio_request(
            version="v2", method="POST", path=f"/automations/{quote(str(automation_id), safe='')}/pause", body={},
        )["data"]
    if action == "dry_run_automation":
        if not automation_id:
            raise ValueError("automation_id is required for dry_run_automation.")
        return zernio_request(
            version="v2", method="POST", path=f"/automations/{quote(str(automation_id), safe='')}/dry-runs", body={},
        )["data"]
    if action == "export_collected_contacts":
        return zernio_request(
            version="v2", method="GET", path="/automations/collected-contacts/export",
            query={"accountId": account_id, "profileId": profile_id, "automationId": automation_id},
        )["data"]
    if action == "list_webhooks":
        return zernio_request(version="v2", method="GET", path="/webhooks")["data"]
    if action == "create_webhook":
        if not webhook_url:
            raise ValueError("webhook_url is required.")
        events = list(
            webhook_events
            or ["post.published", "post.failed", "post.partial", "account.disconnected", "comment.received", "message.received"]
        )
        body: dict[str, Any] = {"url": webhook_url, "events": events}
        if name:
            body["name"] = name
        data = zernio_request(version="v2", method="POST", path="/webhooks", body=body)["data"]
        wh_obj = data.get("webhook") if isinstance(data.get("webhook"), dict) else {}
        raw_secret = wh_obj.get("secret") or data.get("secret")
        if raw_secret:
            save_secure_credentials(zernio_webhook_secret=str(raw_secret))
        safe_out = redact_secrets(data)
        return {
            **safe_out,
            "webhookSecretStoredInEncryptedVault": bool(raw_secret),
            "webhookSecretMask": mask_secret(str(raw_secret)) if raw_secret else None,
        }
    if action == "test_webhook":
        if not webhook_id:
            raise ValueError("webhook_id is required.")
        return zernio_request(version="v2", method="POST", path=f"/webhooks/{quote(str(webhook_id), safe='')}/tests", body={})["data"]
    raise ValueError(f"Unsupported automation/webhook action: {action}")
