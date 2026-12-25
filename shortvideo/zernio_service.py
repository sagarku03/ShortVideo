"""Complete Zernio API v2 service for ShortVideo: Instagram & YouTube OAuth, playlists, captions, multi-platform publishing, live video edits, v2 analytics, inbox, mentions & automations."""

from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .zernio_client import upload_local_media, wait_for_job, zernio_request
from .zernio_safety_guard import evaluate_publish_safety, get_guard_config, record_publish_attempt
from .zernio_security import (
    mask_secret,
    redact_secrets,
    resolve_zernio_api_key,
    resolve_zernio_credentials,
    save_secure_credentials,
)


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


def _require_profile_id(explicit_profile_id: str | None = None, platform: str | None = None) -> str:
    creds = resolve_zernio_credentials()
    prof_map = creds.get("defaultProfiles") or {}
    plat_key = str(platform or "").strip().lower()
    resolved = (
        explicit_profile_id
        or (prof_map.get(plat_key) if plat_key else None)
        or creds.get("defaultProfileId")
        or next(iter(prof_map.values()), None)
    )
    if not resolved:
        raise ValueError(
            "Missing Zernio profileId. Pass profile_id or save default_profile_id / default_profiles via zernio_auth_security "
            "(get it from zernio_accounts_and_queues list_profiles or discover_accounts)."
        )
    return str(resolved).strip()


def discover_and_bind_accounts(*, vault_dir: Path | str | None = None) -> dict:
    """Verify Primary + all configured per-platform Zernio API keys and bind IG/YT/FB accounts in the encrypted vault."""
    creds = resolve_zernio_credentials(vault_dir)
    key_entries: list[tuple[str, str]] = []
    seen_keys: set[str] = set()
    if creds.get("apiKey"):
        key_entries.append(("primary", creds["apiKey"]))
        seen_keys.add(creds["apiKey"])
    for plat_name, pk in (creds.get("platformApiKeys") or {}).items():
        if pk and pk not in seen_keys:
            key_entries.append((plat_name, pk))
            seen_keys.add(pk)
    if not key_entries:
        raise ValueError("No Zernio API key configured. Save primary or platform_api_keys first.")

    clean_profiles: list[dict] = []
    seen_prof_ids: set[str] = set()
    acct_map: dict[str, str] = {}
    prof_map: dict[str, str] = {}
    clean_accounts: list[dict] = []
    workspace_reports: list[dict] = []
    primary_auth = None
    primary_usage = None

    for label, tok in key_entries:
        auth_res = verify_auth_and_usage(api_key=tok, vault_dir=vault_dir)
        if label == "primary" or primary_auth is None:
            primary_auth = auth_res.get("auth")
            primary_usage = auth_res.get("usage")
        raw_profiles = zernio_request(version="v2", method="GET", path="/profiles", api_key=tok, vault_dir=vault_dir)["data"]
        raw_accounts = zernio_request(
            version="v2",
            method="GET",
            path="/accounts",
            query={"limit": 100, "include": "permissions"},
            api_key=tok,
            vault_dir=vault_dir,
        )["data"]

        prof_items = raw_profiles if isinstance(raw_profiles, list) else (raw_profiles.get("profiles") or raw_profiles.get("data") or [])
        acct_items = raw_accounts if isinstance(raw_accounts, list) else (raw_accounts.get("accounts") or raw_accounts.get("data") or [])

        ws_accs = 0
        for p in prof_items:
            if not isinstance(p, dict):
                continue
            pid = str(p.get("id") or p.get("_id") or "").strip()
            if pid and pid not in seen_prof_ids:
                seen_prof_ids.add(pid)
                clean_profiles.append({"id": pid, "name": p.get("name") or "", "workspace": label})

        for a in acct_items:
            if not isinstance(a, dict):
                continue
            aid = str(a.get("id") or a.get("_id") or "").strip()
            plat = str(a.get("platform") or "").strip().lower()
            p_raw = a.get("profileId") or a.get("profile")
            apid = str((p_raw.get("id") or p_raw.get("_id")) if isinstance(p_raw, dict) else (p_raw or "")).strip()
            if aid and plat:
                ws_accs += 1
                # Prefer explicit workspace key match (e.g. 'facebook' key owns 'facebook' account)
                should_bind = (plat not in acct_map) or (label == plat)
                if should_bind:
                    acct_map[plat] = aid
                    if apid:
                        prof_map[plat] = apid
                clean_accounts.append({
                    "id": aid,
                    "platform": plat,
                    "workspace": label,
                    "profileId": apid or None,
                    "username": a.get("username") or a.get("displayName") or a.get("name") or None,
                    "status": a.get("status") or ("active" if a.get("isActive", True) else "inactive"),
                })

        workspace_reports.append({
            "workspace": label,
            "keyMask": mask_secret(tok),
            "auth": auth_res.get("auth"),
            "usage": auth_res.get("usage"),
            "accountsFound": ws_accs,
        })

    primary_acc = acct_map.get("instagram") or acct_map.get("youtube") or next(iter(acct_map.values()), None)
    primary_prof = (
        prof_map.get("instagram")
        or prof_map.get("youtube")
        or next(iter(prof_map.values()), None)
        or (clean_profiles[0]["id"] if clean_profiles else None)
    )
    saved = save_secure_credentials(
        zernio_default_account_id=primary_acc,
        zernio_default_profile_id=primary_prof,
        zernio_default_accounts=acct_map or None,
        zernio_default_profiles=prof_map or None,
        vault_dir=vault_dir,
    )
    return redact_secrets({
        "discovered": True,
        "auth": primary_auth,
        "usage": primary_usage,
        "workspaces": workspace_reports,
        "profilesCount": len(clean_profiles),
        "accountsCount": len(clean_accounts),
        "profiles": clean_profiles,
        "accounts": clean_accounts,
        "defaultAccountId": saved.get("defaultAccountId"),
        "defaultProfileId": saved.get("defaultProfileId"),
        "defaultAccounts": saved.get("defaultAccounts"),
        "defaultProfiles": saved.get("defaultProfiles"),
        "platformApiKeyMasks": saved.get("platformApiKeyMasks"),
        "vaultPath": saved.get("vaultPath"),
    })


# =========================================================================
# 1. Profiles, Accounts, OAuth Connections, Playlists & IG Research (v2)
# =========================================================================


def verify_auth_and_usage(
    *,
    platform: str | None = None,
    api_key: str | None = None,
    vault_dir: Path | str | None = None,
) -> dict:
    """Verify API key validity and read workspace usage counters (routes by platform workspace key if set)."""
    auth_info = zernio_request(version="v2", method="GET", path="/auth/verify", platform=platform, api_key=api_key, vault_dir=vault_dir)["data"]
    usage_info = None
    try:
        usage_info = zernio_request(version="v2", method="GET", path="/usage", platform=platform, api_key=api_key, vault_dir=vault_dir)["data"]
    except Exception:
        usage_info = None
    return {"auth": auth_info, "usage": usage_info}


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


def get_profile(*, profile_id: str | None = None) -> dict:
    pid = _require_profile_id(profile_id)
    return zernio_request(version="v2", method="GET", path=f"/profiles/{quote(pid, safe='')}")["data"]


def update_profile(*, profile_id: str | None = None, name: str = "", description: str | None = None, color: str | None = None) -> dict:
    pid = _require_profile_id(profile_id)
    body: dict[str, Any] = {}
    if name:
        body["name"] = name
    if description is not None:
        body["description"] = description
    if color is not None:
        body["color"] = color
    return zernio_request(version="v2", method="PATCH", path=f"/profiles/{quote(pid, safe='')}", body=body)["data"]


def delete_profile(*, profile_id: str) -> dict:
    pid = str(profile_id or "").strip()
    if not pid:
        raise ValueError("profile_id is required for delete_profile.")
    return zernio_request(version="v2", method="DELETE", path=f"/profiles/{quote(pid, safe='')}")["data"]


def list_accounts(*, platform: str = "", profile_id: str = "", status: str = "", limit: int = 50, cursor: str = "") -> dict:
    if platform or profile_id:
        return zernio_request(
            version="v2",
            method="GET",
            path="/accounts",
            platform=platform or None,
            query={
                "platform": platform,
                "profileId": profile_id,
                "status": status,
                "limit": limit,
                "cursor": cursor,
                "include": "permissions",
            },
        )["data"]

    creds = resolve_zernio_credentials()
    keys: list[tuple[str, str]] = []
    seen_k: set[str] = set()
    if creds.get("apiKey"):
        keys.append(("primary", creds["apiKey"]))
        seen_k.add(creds["apiKey"])
    for pl, pk in (creds.get("platformApiKeys") or {}).items():
        if pk and pk not in seen_k:
            keys.append((pl, pk))
            seen_k.add(pk)
    if len(keys) <= 1:
        return zernio_request(
            version="v2",
            method="GET",
            path="/accounts",
            query={"status": status, "limit": limit, "cursor": cursor, "include": "permissions"},
        )["data"]

    merged: list[dict] = []
    seen_ids: set[str] = set()
    for _, tok in keys:
        res = zernio_request(
            version="v2",
            method="GET",
            path="/accounts",
            api_key=tok,
            query={"status": status, "limit": limit, "cursor": cursor, "include": "permissions"},
        )["data"]
        items = res if isinstance(res, list) else (res.get("accounts") or res.get("data") or [])
        for it in items:
            if not isinstance(it, dict):
                continue
            aid = str(it.get("id") or it.get("_id") or "")
            if aid and aid in seen_ids:
                continue
            if aid:
                seen_ids.add(aid)
            merged.append(it)
    return {"accounts": merged}


def get_account(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id)
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}", account_id=aid)["data"]


def update_account(*, account_id: str | None = None, display_name: str = "", username: str = "") -> dict:
    aid = _require_account_id(account_id)
    body: dict[str, Any] = {}
    if display_name:
        body["displayName"] = display_name
    if username:
        body["username"] = username
    return zernio_request(version="v2", method="PATCH", path=f"/accounts/{quote(aid, safe='')}", body=body, account_id=aid)["data"]


def delete_account(*, account_id: str) -> dict:
    aid = str(account_id or "").strip()
    if not aid:
        raise ValueError("account_id is required to disconnect an account.")
    return zernio_request(version="v2", method="DELETE", path=f"/accounts/{quote(aid, safe='')}", account_id=aid)["data"]


def move_account_profile(*, account_id: str, profile_id: str) -> dict:
    aid = _require_account_id(account_id)
    pid = _require_profile_id(profile_id)
    return zernio_request(
        version="v2",
        method="POST",
        path=f"/accounts/{quote(aid, safe='')}/profile-moves",
        body={"profileId": pid},
        account_id=aid,
    )["data"]


def create_connection(
    *,
    platform: str,
    profile_id: str | None = None,
    login_method: str = "",
    force_reauth: bool = False,
    redirect_url: str = "",
    phone_handoff: bool = False,
    reconnect_account_id: str = "",
) -> dict:
    """Start Zernio v2 OAuth/account connection (Instagram instagram_login/facebook_login, YouTube, etc.)."""
    plat = str(platform or "").strip().lower()
    if not plat:
        raise ValueError("platform is required for create_connection (e.g. 'instagram' or 'youtube').")
    pid = _require_profile_id(profile_id, platform=plat)
    body: dict[str, Any] = {"platform": plat, "profileId": pid}
    if plat == "instagram":
        if login_method:
            body["loginMethod"] = login_method
        if force_reauth:
            body["forceReauth"] = True
    if redirect_url:
        body["redirectUrl"] = redirect_url
    if phone_handoff and not redirect_url:
        body["phoneHandoff"] = True
    if reconnect_account_id:
        body["reconnectAccountId"] = reconnect_account_id
    return zernio_request(version="v2", method="POST", path="/connections", body=body)["data"]


def get_connection(*, connection_id: str) -> dict:
    cid = str(connection_id or "").strip()
    if not cid:
        raise ValueError("connection_id is required.")
    return zernio_request(version="v2", method="GET", path=f"/connections/{quote(cid, safe='')}")["data"]


def list_connection_options(*, connection_id: str) -> dict:
    cid = str(connection_id or "").strip()
    if not cid:
        raise ValueError("connection_id is required.")
    return zernio_request(version="v2", method="GET", path=f"/connections/{quote(cid, safe='')}/options")["data"]


def complete_connection(*, connection_id: str, selected_ids: list[str] | None = None) -> dict:
    cid = str(connection_id or "").strip()
    if not cid:
        raise ValueError("connection_id is required.")
    body: dict[str, Any] = {}
    if selected_ids:
        body["selectedIds"] = list(selected_ids)
    return zernio_request(version="v2", method="POST", path=f"/connections/{quote(cid, safe='')}/complete", body=body)["data"]


def list_connection_invites(*, profile_id: str = "", limit: int = 50, cursor: str = "") -> dict:
    return zernio_request(
        version="v2",
        method="GET",
        path="/connections/invites",
        query={"profileId": profile_id, "limit": limit, "cursor": cursor},
    )["data"]


def create_connection_invite(*, platform: str, profile_id: str | None = None, login_method: str = "") -> dict:
    plat = str(platform or "").strip().lower()
    if not plat:
        raise ValueError("platform is required for create_connection_invite.")
    pid = _require_profile_id(profile_id, platform=plat)
    body: dict[str, Any] = {"platform": plat, "profileId": pid}
    if plat == "instagram" and login_method:
        body["loginMethod"] = login_method
    return zernio_request(version="v2", method="POST", path="/connections/invites", body=body)["data"]


def get_account_capabilities(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id)
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/capabilities", account_id=aid)["data"]


def get_account_health(*, account_id: str = "", live_check: bool = False) -> dict:
    if not account_id:
        return zernio_request(version="v2", method="GET", path="/account-health")["data"]
    aid = _require_account_id(account_id)
    if live_check:
        return zernio_request(version="v2", method="POST", path=f"/accounts/{quote(aid, safe='')}/health-checks", body={}, account_id=aid)["data"]
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/health", account_id=aid)["data"]


def get_publishing_limits(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id)
    enc = quote(aid, safe="")

    def _safe_get(sub: str) -> Any:
        try:
            return zernio_request(version="v2", method="GET", path=f"/accounts/{enc}/{sub}", account_id=aid)["data"]
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_lim = pool.submit(_safe_get, "publishing-limits")
        f_use = pool.submit(_safe_get, "daily-post-usage")
        return {"accountId": aid, "platformLimits": f_lim.result(), "dailyPostUsage": f_use.result()}


def list_account_destinations(*, account_id: str | None = None, refresh: bool = False, limit: int = 50, cursor: str = "") -> dict:
    """List YouTube playlists (or FB Pages) for a connected account via GET /v2/accounts/{accountId}/destinations."""
    aid = _require_account_id(account_id, platform="youtube")
    q: dict[str, Any] = {"limit": limit, "cursor": cursor}
    if refresh:
        q["refresh"] = "true"
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/destinations", query=q)["data"]


def create_youtube_playlist(
    *,
    account_id: str | None = None,
    name: str,
    description: str = "",
    privacy: str = "private",
) -> dict:
    """Create a YouTube playlist via POST /v2/accounts/{accountId}/destinations (kind='playlist')."""
    aid = _require_account_id(account_id, platform="youtube")
    if not name or not str(name).strip():
        raise ValueError("Playlist name is required.")
    body: dict[str, Any] = {
        "kind": "playlist",
        "name": str(name).strip()[:150],
        "privacy": privacy if privacy in ("private", "public", "unlisted") else "private",
    }
    if description:
        body["description"] = str(description).strip()[:5000]
    return zernio_request(version="v2", method="POST", path=f"/accounts/{quote(aid, safe='')}/destinations", body=body)["data"]


def set_default_destination(*, account_id: str | None = None, destination_id: str, name: str = "") -> dict:
    """Set default YouTube playlist or FB page via PATCH /v2/accounts/{accountId}/destinations/default."""
    aid = _require_account_id(account_id, platform="youtube")
    if not destination_id:
        raise ValueError("destination_id is required.")
    body: dict[str, Any] = {"id": str(destination_id).strip()}
    if name:
        body["name"] = str(name).strip()
    return zernio_request(version="v2", method="PATCH", path=f"/accounts/{quote(aid, safe='')}/destinations/default", body=body)["data"]


def get_youtube_captions(
    *,
    account_id: str | None = None,
    video_id: str,
    language: str = "",
    fmt: str = "json",
    refresh: bool = False,
) -> dict:
    """Read caption track/transcript of a connected channel's YouTube video via v2."""
    aid = _require_account_id(account_id, platform="youtube")
    vid = str(video_id or "").strip()
    if not vid:
        raise ValueError("video_id is required for get_youtube_captions.")
    q: dict[str, Any] = {"format": fmt if fmt in ("json", "srt") else "json"}
    if language:
        q["language"] = language
    if refresh:
        q["refresh"] = "true"
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/youtube-videos/{quote(vid, safe='')}/captions",
        query=q,
    )["data"]


def search_instagram_audio(*, account_id: str | None = None, query: str = "", audio_type: str = "music") -> dict:
    """Search Instagram catalog audio or trending sounds via GET /v2/accounts/{id}/sounds."""
    aid = _require_account_id(account_id, platform="instagram")
    norm_type = "original_sound" if str(audio_type or "").lower() in ("original", "original_sound") else "music"
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/sounds",
        query={"q": query, "type": norm_type},
    )["data"]


def get_sound_details(*, account_id: str | None = None, sound_id: str) -> dict:
    aid = _require_account_id(account_id, platform="instagram")
    if not sound_id:
        raise ValueError("sound_id is required.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/sounds/{quote(str(sound_id), safe='')}",
    )["data"]


def list_instagram_stories(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id, platform="instagram")
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/stories")["data"]


def list_queues(*, profile_id: str | None = None, platform: str = "") -> dict:
    pid = _require_profile_id(profile_id, platform=platform or None)
    return zernio_request(version="v2", method="GET", path=f"/profiles/{quote(pid, safe='')}/queues")["data"]


def create_queue(
    *,
    profile_id: str | None = None,
    platform: str = "",
    name: str,
    timezone: str = "Asia/Kolkata",
    slots: list[dict] | None = None,
) -> dict:
    pid = _require_profile_id(profile_id, platform=platform or None)
    if not name or not isinstance(slots, list) or len(slots) == 0:
        raise ValueError("name and non-empty slots ([{ dayOfWeek, time }]) are required for create_queue.")
    return zernio_request(
        version="v2",
        method="POST",
        path=f"/profiles/{quote(pid, safe='')}/queues",
        body={"name": name, "timezone": timezone, "slots": slots},
    )["data"]


def update_queue(
    *,
    profile_id: str | None = None,
    platform: str = "",
    queue_id: str,
    name: str = "",
    timezone: str = "",
    slots: list[dict] | None = None,
) -> dict:
    pid = _require_profile_id(profile_id, platform=platform or None)
    qid = str(queue_id or "").strip()
    if not qid:
        raise ValueError("queue_id is required.")
    body: dict[str, Any] = {}
    if name:
        body["name"] = name
    if timezone:
        body["timezone"] = timezone
    if slots is not None:
        body["slots"] = slots
    return zernio_request(version="v2", method="PATCH", path=f"/profiles/{quote(pid, safe='')}/queues/{quote(qid, safe='')}", body=body)["data"]


def delete_queue(*, profile_id: str | None = None, platform: str = "", queue_id: str) -> dict:
    pid = _require_profile_id(profile_id, platform=platform or None)
    qid = str(queue_id or "").strip()
    if not qid:
        raise ValueError("queue_id is required.")
    return zernio_request(version="v2", method="DELETE", path=f"/profiles/{quote(pid, safe='')}/queues/{quote(qid, safe='')}")["data"]


def list_queue_slots(*, profile_id: str | None = None, platform: str = "", queue_id: str, count: int = 10) -> dict:
    pid = _require_profile_id(profile_id, platform=platform or None)
    qid = str(queue_id or "").strip()
    if not qid:
        raise ValueError("queue_id is required.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/profiles/{quote(pid, safe='')}/queues/{quote(qid, safe='')}/slots",
        query={"count": count},
    )["data"]


def get_next_queue_slot(*, profile_id: str | None = None, platform: str = "", queue_id: str) -> dict:
    pid = _require_profile_id(profile_id, platform=platform or None)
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
    platform: str = "",
    name: str = "sochwhatif-daily",
    timezone: str = "Asia/Kolkata",
    slot_times: list[str] | None = None,
) -> dict:
    cfg = get_guard_config()
    raw_times = slot_times if (isinstance(slot_times, list) and len(slot_times) > 0) else cfg["dailySlotsIst"]
    times = [str(t).strip() for t in raw_times if str(t).strip()]
    slots = [{"dayOfWeek": dow, "time": t} for dow in range(7) for t in times]
    created = create_queue(profile_id=profile_id, platform=platform, name=name, timezone=timezone, slots=slots)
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
    aid = _require_account_id(account_id, platform="instagram")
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
    aid = _require_account_id(account_id, platform="instagram")
    if not username and not url:
        raise ValueError("username or url is required for lookup_profile.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/profile-lookups",
        query={"username": str(username or "").lstrip("@"), "url": url},
    )["data"]


def get_account_relationship(*, account_id: str | None = None, user_id: str) -> dict:
    aid = _require_account_id(account_id, platform="instagram")
    if not user_id:
        raise ValueError("user_id is required.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/relationships/{quote(str(user_id), safe='')}",
    )["data"]


def list_collaboration_invites(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id, platform="instagram")
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/collaboration-invites")["data"]


def respond_collaboration_invite(*, account_id: str | None = None, media_id: str, accept: bool = True) -> dict:
    aid = _require_account_id(account_id, platform="instagram")
    if not media_id:
        raise ValueError("media_id is required for respond_collab.")
    return zernio_request(
        version="v2",
        method="POST",
        path=f"/accounts/{quote(aid, safe='')}/collaboration-invites/{quote(str(media_id), safe='')}/responses",
        body={"accept": bool(accept)},
    )["data"]


def list_post_collaborators(*, account_id: str | None = None, post_id: str) -> dict:
    aid = _require_account_id(account_id, platform="instagram")
    if not post_id:
        raise ValueError("post_id is required.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/accounts/{quote(aid, safe='')}/posts/{quote(str(post_id), safe='')}/collaborators",
    )["data"]


def get_messaging_profile(*, account_id: str | None = None) -> dict:
    aid = _require_account_id(account_id, platform="instagram")
    return zernio_request(version="v2", method="GET", path=f"/accounts/{quote(aid, safe='')}/messaging-profile")["data"]


def update_messaging_profile(
    *,
    account_id: str | None = None,
    ice_breakers: list[dict] | None = None,
    persistent_menu: list[dict] | None = None,
) -> dict:
    aid = _require_account_id(account_id, platform="instagram")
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
        path=f"/accounts/{quote(aid, safe='')}/external-posts",
        query={"limit": limit, "cursor": cursor},
    )["data"]


def sync_account_external_posts(*, account_id: str | None = None, post_id: str = "", url: str = "") -> dict:
    aid = _require_account_id(account_id)
    body: dict[str, Any] = {}
    if post_id:
        body["postId"] = post_id
    if url:
        body["url"] = url
    return zernio_request(version="v2", method="POST", path=f"/accounts/{quote(aid, safe='')}/external-posts/syncs", body=body)["data"]


# =========================================================================
# 2. Media Preparation, Publishing, Live Edits & Post Lifecycle (v2)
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
    if isinstance(opts.get("productTags"), list) and opts["productTags"]:
        out["productTags"] = list(opts["productTags"])
    if opts.get("trialGraduation"):
        out["trialParams"] = {"graduationStrategy": opts["trialGraduation"]}
    elif isinstance(opts.get("trialParams"), dict):
        out["trialParams"] = opts["trialParams"]
    if opts.get("thumbOffset") is not None:
        out["thumbOffset"] = int(float(opts["thumbOffset"]))
    # API v2 uses thumbnailUrl (not instagramThumbnail / reelCover)
    thumb = opts.get("thumbnailUrl") or opts.get("instagramThumbnail") or opts.get("reelCover")
    if thumb:
        out["thumbnailUrl"] = str(thumb)
    for key in ("audioName", "audioConfiguration", "locationId", "firstComment", "poll"):
        if opts.get(key):
            out[key] = opts[key]
    for bool_key in ("muteAudio", "isAiGenerated", "isPaidPartnership", "commentsEnabled"):
        if bool_key in opts and opts[bool_key] is not None:
            out[bool_key] = bool(opts[bool_key])
    if isinstance(opts.get("brandedContentSponsors"), list) and opts["brandedContentSponsors"]:
        out["brandedContentSponsors"] = list(opts["brandedContentSponsors"])[:2]
    return out


def _build_youtube_platform_options(opts: dict | None = None) -> dict:
    """Validate & normalize official Zernio v2 YouTubePlatformOptions / YouTubeVideoEditOptions."""
    opts = dict(opts or {})
    out: dict[str, Any] = {}
    if opts.get("title"):
        out["title"] = str(opts["title"]).strip()[:100]
    vis = str(opts.get("visibility") or opts.get("privacyStatus") or "").strip().lower()
    if vis:
        if vis not in ("public", "private", "unlisted"):
            raise ValueError(f'Invalid YouTube visibility "{vis}". Use public, private, or unlisted.')
        out["visibility"] = vis
    for bool_key in ("madeForKids", "containsSyntheticMedia", "notifySubscribers"):
        if bool_key in opts and opts[bool_key] is not None:
            out[bool_key] = bool(opts[bool_key])
    if opts.get("categoryId"):
        out["categoryId"] = str(opts["categoryId"]).strip()
    if opts.get("playlistId"):
        out["playlistId"] = str(opts["playlistId"]).strip()
    if isinstance(opts.get("tags"), list) and opts["tags"]:
        out["tags"] = [str(t).lstrip("#").strip()[:100] for t in opts["tags"] if str(t).strip()]
    thumb = opts.get("thumbnailUrl") or opts.get("thumbnail")
    if thumb:
        out["thumbnailUrl"] = str(thumb)
    if opts.get("firstComment"):
        out["firstComment"] = str(opts["firstComment"])[:10000]
    if opts.get("defaultLanguage"):
        out["defaultLanguage"] = str(opts["defaultLanguage"]).strip()
    if opts.get("defaultAudioLanguage"):
        out["defaultAudioLanguage"] = str(opts["defaultAudioLanguage"]).strip()
    if isinstance(opts.get("localizations"), dict) and opts["localizations"]:
        out["localizations"] = opts["localizations"]
    if isinstance(opts.get("subtitles"), list) and opts["subtitles"]:
        out["subtitles"] = opts["subtitles"]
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
    include: str = "platformOptions",
) -> dict:
    return zernio_request(
        version="v2",
        method="GET",
        path="/posts",
        platform=platform or None,
        account_id=account_id or None,
        query={
            "accountId": account_id,
            "profileId": profile_id,
            "status": status,
            "platform": platform,
            "limit": limit,
            "cursor": cursor,
            "include": include,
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
    youtube_options: dict | None = None,
) -> dict:
    """Publish, schedule, draft, or validate media across Instagram, YouTube & Facebook via Zernio v2."""
    local_files = [str(p) for p in ([media_path] if media_path else []) + list(media_paths or []) if p]
    remote_urls = [str(u) for u in ([media_url] if media_url else []) + list(media_urls or []) if u]

    platformless_draft = bool(is_draft and profile_id and not account_id)
    primary_account_id = None if platformless_draft else _require_account_id(account_id, platform=platform)
    ig_in = dict(instagram_options or {})
    if is_trial and not ig_in.get("trialGraduation") and not ig_in.get("trialParams"):
        ig_in["trialGraduation"] = "SS_PERFORMANCE"
    pre_ig_opts = _build_instagram_platform_options(ig_in) if (not platformless_draft and platform == "instagram") else {}
    if not platformless_draft and platform == "instagram" and "isAiGenerated" not in pre_ig_opts:
        pre_ig_opts["isAiGenerated"] = True
    pre_yt_opts = _build_youtube_platform_options(youtube_options) if (not platformless_draft and platform == "youtube") else {}
    if not platformless_draft and platform == "youtube" and "containsSyntheticMedia" not in pre_yt_opts:
        pre_yt_opts["containsSyntheticMedia"] = True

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

    resolved_cover_url = cover_url or pre_ig_opts.get("thumbnailUrl") or pre_yt_opts.get("thumbnailUrl")
    if not resolved_cover_url and cover_path:
        resolved_cover_url = upload_local_media(file_path=cover_path, platform=platform, account_id=primary_account_id)["url"]

    resolved_media: list[dict] = []
    for idx, lf in enumerate(local_files):
        up = upload_local_media(file_path=lf, platform=platform, account_id=primary_account_id)
        m_item: dict[str, Any] = {
            "type": _infer_media_type(up["url"]),
            "url": up["url"],
            "filename": up["filename"],
            "mimeType": up["contentType"],
            "size": up["sizeBytes"],
        }
        if alt_text and m_item["type"] == "image":
            m_item["altText"] = str(alt_text)[:1000]
        if idx == 0 and m_item["type"] == "video":
            if subtitles:
                m_item["subtitles"] = list(subtitles)
            if resolved_cover_url:
                m_item["thumbnail"] = resolved_cover_url
        resolved_media.append(m_item)

    for idx, u in enumerate(remote_urls):
        m_item = {"type": _infer_media_type(u), "url": u}
        if alt_text and m_item["type"] == "image":
            m_item["altText"] = str(alt_text)[:1000]
        if idx == 0 and m_item["type"] == "video":
            if subtitles:
                m_item["subtitles"] = list(subtitles)
            if resolved_cover_url:
                m_item["thumbnail"] = resolved_cover_url
        resolved_media.append(m_item)
    if media_items:
        resolved_media.extend(media_items)

    ig_opts = dict(pre_ig_opts)
    yt_opts = dict(pre_yt_opts)
    if resolved_cover_url:
        ig_opts.setdefault("thumbnailUrl", resolved_cover_url)
        yt_opts.setdefault("thumbnailUrl", resolved_cover_url)

    destinations: list[dict] = []
    if not platformless_draft:
        primary_dest: dict[str, Any] = {"platform": platform, "accountId": primary_account_id}
        if platform == "instagram" and ig_opts:
            primary_dest["platformOptions"] = ig_opts
        elif platform == "youtube":
            if title and "title" not in yt_opts:
                yt_opts["title"] = str(title)[:100]
            if tags and "tags" not in yt_opts:
                yt_opts["tags"] = list(tags)
            if yt_opts:
                primary_dest["platformOptions"] = yt_opts
        elif resolved_cover_url and platform == "facebook":
            primary_dest["platformOptions"] = {"thumbnailUrl": resolved_cover_url}
        destinations.append(primary_dest)
        for extra in (additional_platforms or []):
            if isinstance(extra, dict):
                ed = dict(extra)
                epl = str(ed.get("platform") or "").lower()
                epo = dict(ed.get("platformOptions") or {})
                if epl == "instagram":
                    if "isAiGenerated" not in epo:
                        epo["isAiGenerated"] = True
                    ed["platformOptions"] = _build_instagram_platform_options(epo)
                elif epl == "youtube":
                    if resolved_cover_url and "thumbnailUrl" not in epo:
                        epo["thumbnailUrl"] = resolved_cover_url
                    if "containsSyntheticMedia" not in epo:
                        epo["containsSyntheticMedia"] = True
                    ed["platformOptions"] = _build_youtube_platform_options(epo)
                destinations.append(ed)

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
        payload["queuedFromProfile"] = queued_from_profile or _require_profile_id(profile_id, platform=platform)
        if queue_id:
            payload["queueId"] = queue_id
    elif effective_scheduled:
        payload["scheduledFor"] = effective_scheduled
    else:
        payload["publishNow"] = bool(effective_publish_now or not is_draft)

    if validate_only:
        res_data = zernio_request(
            version="v2",
            method="POST",
            path="/posts/validations",
            body=payload,
            platform=platform,
            account_id=primary_account_id,
        )["data"]
        return {"validated": True, "payloadPreview": redact_secrets(payload), "result": res_data}

    create_res = zernio_request(
        version="v2",
        method="POST",
        path="/posts",
        body=payload,
        platform=platform,
        account_id=primary_account_id,
    )
    create_data = create_res.get("data") or {}
    job_result = None
    final_post = create_data
    post_obj = create_data.get("post") if isinstance(create_data.get("post"), dict) else {}
    post_id = create_data.get("id") or post_obj.get("id")

    if wait_for_completion and create_res["status"] == 202 and (create_res.get("location") or post_id):
        job_target = str(create_res.get("location") or f"job_post_{post_id}")
        job_result = wait_for_job(job_target, platform=platform, account_id=primary_account_id)
        if post_id:
            final_post = zernio_request(
                version="v2",
                method="GET",
                path=f"/posts/{quote(str(post_id), safe='')}",
                query={"include": "platformOptions"},
                platform=platform,
                account_id=primary_account_id,
            )["data"]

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
                "targetIst": safety_report.get("targetIst"),
                "recommendedMinYtSpacingMinutes": safety_report.get("recommendedMinYtSpacingMinutes"),
                "warnings": safety_report.get("warnings") or [],
            }
            if safety_report
            else None
        ),
        "ledgerEntry": ledger_entry,
        "jobResult": job_result,
    })


def publish_video_via_zernio(
    *,
    video_dir: str | Path | None = None,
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
    upload_subtitles: bool = False,
    auto_first_comment: bool = False,
    mark_published_in_ledger: bool = True,
    sync_git: bool = False,
    validate_only: bool = False,
    instagram_options: dict | None = None,
    youtube_options: dict | None = None,
) -> dict:
    """1-shot ShortVideo video publisher: reads _publish_pack.json/project.json, uploads MP4+Cover+SRT & posts across IG/YT/FB."""
    ep_dir = Path(video_dir).expanduser().resolve() if video_dir else None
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

    merged_ig_opts = {
        "shareToFeed": True,
        "isAiGenerated": True,
        **({"firstComment": pinned_comment} if (auto_first_comment and pinned_comment) else {}),
        **dict(instagram_options or {}),
    }

    merged_yt_opts = {
        "title": yt_title,
        "visibility": "public",
        "madeForKids": False,
        "containsSyntheticMedia": True,
        "notifySubscribers": False,
        "categoryId": "24",
        "defaultLanguage": "hi",
        "defaultAudioLanguage": "hi",
        **({"tags": yt_tags[:14]} if yt_tags else {}),
        **({"firstComment": pinned_comment} if (auto_first_comment and pinned_comment) else {}),
        **dict(youtube_options or {}),
    }

    if not auto_first_comment:
        merged_ig_opts.pop("firstComment", None)
        merged_yt_opts.pop("firstComment", None)

    # YouTube enforces a hard 2 MB cap on custom thumbnails; auto-optimize oversized PNG covers to crisp JPEG.
    upload_cover = resolved_cover
    if resolved_cover and "youtube" in target_plats:
        try:
            cov_p = Path(resolved_cover)
            if cov_p.exists() and cov_p.stat().st_size > 1_900_000:
                import tempfile
                from PIL import Image

                tmp_jpg = Path(tempfile.gettempdir()) / f"{cov_p.stem}_yt_thumb.jpg"
                with Image.open(cov_p) as im:
                    im.convert("RGB").save(tmp_jpg, format="JPEG", quality=90, optimize=True)
                if tmp_jpg.exists() and tmp_jpg.stat().st_size <= 2_000_000:
                    upload_cover = str(tmp_jpg)
        except Exception:
            pass

    # Group target platforms by resolved Zernio API-key workspace so IG+YT (Key 1) and FB (Key 2) publish seamlessly.
    import hashlib

    key_groups: list[tuple[str, str, list[str]]] = []
    seen_group_idx: dict[str, int] = {}
    for pl in target_plats:
        acc_id = acct_map.get(pl) or (creds.get("defaultAccountId") if pl == "instagram" else None)
        ws_key = resolve_zernio_api_key(platform=pl, account_id=acc_id) or ""
        fp = hashlib.sha256(ws_key.encode("utf-8")).hexdigest()[:10] if ws_key else "primary"
        if fp not in seen_group_idx:
            seen_group_idx[fp] = len(key_groups)
            key_groups.append((fp, ws_key, [pl]))
        else:
            key_groups[seen_group_idx[fp]][2].append(pl)

    def _build_batch_args(batch_plats: list[str]) -> tuple[str, str | None, str, str, dict, dict, list[dict]]:
        prim_pl = batch_plats[0]
        prim_acc = acct_map.get(prim_pl) or (creds.get("defaultAccountId") if prim_pl == "instagram" else None)
        if not prim_acc and not (is_draft and profile_id):
            prim_acc = _require_account_id(None, platform=prim_pl)
        if prim_pl == "instagram":
            pc, pt, p_ig, p_yt = ig_caption, "", merged_ig_opts, {}
        elif prim_pl == "youtube":
            pc, pt, p_ig, p_yt = yt_desc, (merged_yt_opts.get("title") or yt_title), {}, merged_yt_opts
        else:
            pc, pt, p_ig, p_yt = fb_desc, fb_title, {}, {}
        extras: list[dict] = []
        for ex_pl in batch_plats[1:]:
            ex_acc = acct_map.get(ex_pl)
            if not ex_acc:
                raise ValueError(
                    f"No connected Zernio accountId found for platform '{ex_pl}'. "
                    "Save it via zernio_auth_security(default_accounts={...}) or pass account_ids."
                )
            if ex_pl == "instagram":
                extras.append({"platform": "instagram", "accountId": ex_acc, "customContent": ig_caption, "platformOptions": merged_ig_opts})
            elif ex_pl == "youtube":
                extras.append({"platform": "youtube", "accountId": ex_acc, "customContent": yt_desc, "platformOptions": merged_yt_opts})
            elif ex_pl == "facebook":
                extras.append({"platform": "facebook", "accountId": ex_acc, "customContent": fb_desc, "platformOptions": {"title": fb_title}})
        return prim_pl, prim_acc, pc, pt, p_ig, p_yt, extras

    batch_results: list[dict] = []
    for b_idx, (fp, _ws_key, b_plats) in enumerate(key_groups):
        prim_pl, prim_acc, pc, pt, p_ig, p_yt, extras = _build_batch_args(b_plats)
        b_res = publish_or_schedule_post(
            account_id=prim_acc,
            profile_id=profile_id if b_idx == 0 else None,
            platform=prim_pl,
            additional_platforms=extras,
            content=pc,
            title=pt,
            tags=yt_tags[:14] if "youtube" in b_plats else [],
            media_path=resolved_video,
            cover_path=upload_cover,
            subtitles=subtitles_payload if b_idx == 0 or "youtube" in b_plats else [],
            publish_now=publish_now,
            scheduled_for=scheduled_for,
            timezone=timezone,
            is_draft=is_draft,
            validate_only=validate_only,
            auto_space_schedule=auto_space_schedule if b_idx == 0 else False,
            # Secondary workspaces post the exact same video to a DIFFERENT platform/account (e.g. Facebook).
            bypass_safety_guard=(bypass_safety_guard or b_idx > 0),
            is_trial=is_trial if prim_pl == "instagram" else False,
            instagram_options=p_ig,
            youtube_options=p_yt,
        )
        b_res["workspaceKeyFp"] = fp
        b_res["batchPlatforms"] = b_plats
        batch_results.append(b_res)

    pub_res = dict(batch_results[0])
    if len(batch_results) > 1:
        merged_platforms: list[dict] = []
        merged_warnings: list[Any] = []
        for br in batch_results:
            merged_platforms.extend(br.get("platforms") or [])
            merged_warnings.extend(br.get("warnings") or [])
        pub_res["success"] = all(bool(br.get("success")) for br in batch_results)
        pub_res["multiWorkspace"] = True
        pub_res["workspaces"] = {
            ",".join(br["batchPlatforms"]): {
                "workspaceKeyFp": br["workspaceKeyFp"],
                "postId": br.get("postId"),
                "status": br.get("status"),
                "platforms": br.get("platforms") or [],
            }
            for br in batch_results
        }
        pub_res["platforms"] = merged_platforms
        pub_res["warnings"] = merged_warnings

    # Do NOT fire an automatic videos.update right after videos.insert (t=0s): calling youtube.videos.update
    # while YouTube is still transcoding 2K MP4 & indexing the Shorts feed resets/throttles initial seeding.
    # Tags are sent inside merged_yt_opts['tags'] + top-level payload['tags']; warn only if missing or 2K public immediate.
    if not is_draft and not validate_only and pub_res.get("success") and "youtube" in target_plats:
        try:
            mp4_bytes = Path(resolved_video).stat().st_size
            if mp4_bytes > 35_000_000 and not scheduled_for and publish_now:
                w_list = list(pub_res.get("warnings") or [])
                w_list.append({
                    "code": "yt_2k_immediate_public_buffer_tip",
                    "message": (
                        "Large 2K MP4 published immediately as public; scheduling >=45m ahead lets YouTube finish "
                        "1440p transcoding and Shorts vertical indexing before public seed testing."
                    ),
                })
                pub_res["warnings"] = w_list
        except Exception:
            pass
        yt_entry = next(
            (
                p_entry for p_entry in (pub_res.get("platforms") or [])
                if isinstance(p_entry, dict) and str(p_entry.get("platform") or "").lower() == "youtube"
            ),
            None,
        )
        yt_po_returned = (yt_entry.get("platformOptions") or {}) if isinstance(yt_entry, dict) else {}
        pub_res["yt_tags_synced"] = bool(yt_po_returned.get("tags") or yt_tags)

    if mark_published_in_ledger and not is_draft and not validate_only and pub_res.get("success"):
        try:
            from .published_history import mark_video_published

            urls_found: dict[str, str] = {}
            ids_found: dict[str, str] = {}
            for p_entry in pub_res.get("platforms") or []:
                if isinstance(p_entry, dict):
                    pl_n = str(p_entry.get("platform") or "").lower()
                    u_val = p_entry.get("platformPostUrl") or p_entry.get("url")
                    id_val = p_entry.get("platformPostId")
                    if pl_n in ("instagram", "youtube", "facebook") and u_val:
                        urls_found[pl_n] = str(u_val)
                    if pl_n in ("instagram", "youtube", "facebook") and id_val:
                        ids_found[pl_n] = str(id_val)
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
            if sync_git:
                try:
                    from .repo_memory import reflect_and_persist_memory

                    mem_res = reflect_and_persist_memory(
                        video={
                            "canonical_key": cfg.get("canonical_key") or "",
                            "topic": cfg.get("topic") or yt_title,
                            "title_yt": yt_title,
                            "category_id": merged_yt_opts.get("categoryId"),
                            "duration_sec": cfg.get("duration"),
                            "platforms": target_plats,
                            "platform_urls": urls_found,
                            "platform_ids": ids_found,
                            "published_at": pub_res.get("scheduledFor"),
                        },
                        push_git=True,
                        commit_message=f"record published video {cfg.get('canonical_key') or yt_title[:40]}",
                    )
                    pub_res["repo_memory_synced"] = bool(mem_res.get("ok"))
                except Exception as mem_exc:
                    pub_res["repo_memory_warning"] = str(mem_exc)
        except Exception as exc:
            pub_res["published_history_warning"] = str(exc)

    pub_res["video_file"] = str(resolved_video)
    pub_res["video_cover"] = str(resolved_cover) if resolved_cover else None
    pub_res["video_publish_pack"] = str(pack_cand) if pack_cand else None
    return pub_res


def get_post(*, post_id: str, include: str = "platformOptions") -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    return zernio_request(
        version="v2",
        method="GET",
        path=f"/posts/{quote(str(post_id), safe='')}",
        query={"include": include},
    )["data"]


def _capture_pre_edit_seo_state(
    *,
    platform: str = "youtube",
    post_id: str = "",
    video_id: str = "",
    account_id: str = "",
    before_metadata: dict | None = None,
    baseline_metrics: dict | None = None,
    memory_dir: Path | str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Best-effort pre-edit snapshot of current metadata + baseline metrics before an SEO edit."""
    from .repo_memory import DEFAULT_REPO_ROOT, _resolve_video_identity, allow_live_repo_memory, load_repo_memory

    before = dict(before_metadata or {})
    metrics = dict(baseline_metrics or {})
    if not allow_live_repo_memory(memory_dir):
        return before, metrics

    ident = _resolve_video_identity(
        post_id=post_id,
        platform_post_id=video_id,
        memory_dir=memory_dir,
    )
    if "title" not in before and ident.get("title"):
        before["title"] = ident["title"]

    # Populate missing title or cached latest_metrics from repo journal / published registry
    if "title" not in before or not metrics:
        try:
            snap = load_repo_memory(memory_dir=memory_dir, recent_videos=200)
            for v in snap.get("recent_videos") or []:
                pids = v.get("platform_ids") or {}
                purls = v.get("platform_urls") or {}
                if (
                    (ident.get("canonical_key") and v.get("canonical_key") == ident["canonical_key"])
                    or (video_id and (pids.get(platform) == video_id or any(video_id in str(u) for u in purls.values() if u)))
                    or (post_id and v.get("zernio_post_id") == post_id)
                ):
                    if "title" not in before and (v.get("title_yt") or v.get("title")):
                        before["title"] = v.get("title_yt") or v.get("title")
                    if not metrics and isinstance(v.get("latest_metrics"), dict):
                        metrics.update(v["latest_metrics"])
                    break
        except Exception:
            pass
    if "title" not in before and memory_dir is None:
        reg_path = DEFAULT_REPO_ROOT / "registry" / "published_videos.json"
        if reg_path.exists():
            try:
                reg = json.loads(reg_path.read_text(encoding="utf-8"))
                for v in reg.get("videos") or []:
                    purls = v.get("platform_urls") or {}
                    if (video_id and any(video_id in str(u) for u in purls.values() if u)) or (
                        ident.get("canonical_key") and v.get("canonical_key") == ident["canonical_key"]
                    ):
                        if v.get("title"):
                            before["title"] = str(v["title"])
                        break
            except Exception:
                pass

    # If live post_id exists and still missing fields, read current post best-effort
    if post_id and ("title" not in before or "content" not in before):
        try:
            cur_post = get_post(post_id=post_id)
            if isinstance(cur_post, dict):
                if cur_post.get("content") and "content" not in before:
                    before["content"] = str(cur_post["content"])[:1000]
                for pl_item in cur_post.get("platforms") or []:
                    if isinstance(pl_item, dict) and str(pl_item.get("platform") or "").lower() == platform:
                        po = pl_item.get("platformOptions") or {}
                        if po.get("title") and "title" not in before:
                            before["title"] = str(po["title"])
                        if po.get("tags") and "tags" not in before:
                            before["tags"] = po["tags"]
        except Exception:
            pass

    if (video_id or post_id) and not metrics:
        try:
            # Zernio /metrics/posts accepts AT MOST ONE of postId, platformPostId, accountId, profileId
            m_res = get_zernio_analytics(
                action="post_metrics",
                platform=platform,
                account_id="",
                post_id=post_id if post_id else "",
                platform_post_id="" if post_id else video_id,
                record_snapshot=False,
            )
            rows = m_res.get("posts") or m_res.get("items") or m_res.get("data") or []
            if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                metrics.update(rows[0])
            elif isinstance(m_res, dict) and any(k in m_res for k in ("views", "likes", "metrics")):
                metrics.update(m_res)
        except Exception:
            pass
    return before, metrics


def _record_live_seo_edit(
    *,
    platform: str,
    post_id: str = "",
    video_id: str = "",
    before: dict[str, Any],
    after: dict[str, Any],
    baseline_metrics: dict[str, Any],
    sync_git: bool = False,
    memory_dir: Path | str | None = None,
) -> dict[str, Any] | None:
    """Persist IST Before-vs-After SEO edit diff into seo_changes.jsonl & videos_journal.jsonl."""
    from .repo_memory import allow_live_repo_memory, record_seo_change, sync_memory_with_git

    if not allow_live_repo_memory(memory_dir):
        return None
    try:
        res = record_seo_change(
            platform=platform,
            post_id=post_id,
            video_id=video_id,
            before=before,
            after=after,
            baseline_metrics=baseline_metrics,
            reason=f"Live {platform} SEO/metadata edit",
            memory_dir=memory_dir,
        )
        if sync_git and memory_dir is None:
            res["git_sync"] = sync_memory_with_git(action="push", message=f"record {platform} SEO edit {video_id or post_id}")
        return res
    except Exception:
        return None


def edit_published_post(
    *,
    post_id: str,
    platform: str = "youtube",
    account_id: str | None = None,
    content: str | None = None,
    youtube_options: dict | None = None,
    thumbnail_url: str | None = None,
    wait: bool = True,
    before_metadata: dict | None = None,
    baseline_metrics: dict | None = None,
    sync_git: bool = False,
    memory_dir: Path | str | None = None,
) -> dict:
    """Edit a live published post (YouTube title/description/tags/playlist/visibility/localizations or FB cover)."""
    if not post_id:
        raise ValueError("post_id is required for edit_published_post.")
    plat = str(platform or "youtube").strip().lower()
    pre_meta, base_m = _capture_pre_edit_seo_state(
        platform=plat,
        post_id=str(post_id),
        account_id=str(account_id or ""),
        before_metadata=before_metadata,
        baseline_metrics=baseline_metrics,
        memory_dir=memory_dir,
    )
    body: dict[str, Any] = {"platform": plat}
    if account_id:
        body["accountId"] = account_id
    if content is not None and content != "":
        body["content"] = content
    if plat == "youtube" and (youtube_options or thumbnail_url):
        y_opts = dict(youtube_options or {})
        if thumbnail_url and "thumbnailUrl" not in y_opts:
            y_opts["thumbnailUrl"] = thumbnail_url
        body["platformOptions"] = _build_youtube_platform_options(y_opts)
    elif thumbnail_url:
        body["platformOptions"] = {"thumbnailUrl": thumbnail_url}
    res = zernio_request(
        version="v2",
        method="POST",
        path=f"/posts/{quote(str(post_id), safe='')}/edits",
        body=body,
        platform=plat,
        account_id=account_id or None,
    )
    if wait and res["status"] == 202 and (res.get("location") or (res.get("data") or {}).get("jobId")):
        out_res = wait_for_job(str(res.get("location") or res["data"]["jobId"]), platform=plat, account_id=account_id or None)
    else:
        out_res = res["data"]

    after_meta: dict[str, Any] = {}
    if content is not None and content != "":
        after_meta["content"] = str(content)[:1000]
    if isinstance(youtube_options, dict):
        for k in ("title", "tags", "visibility", "categoryId", "playlistId", "firstComment"):
            if k in youtube_options and youtube_options[k] is not None:
                after_meta[k] = youtube_options[k]
    if thumbnail_url:
        after_meta["thumbnailUrl"] = thumbnail_url
    seo_mem = _record_live_seo_edit(
        platform=plat,
        post_id=str(post_id),
        before=pre_meta,
        after=after_meta,
        baseline_metrics=base_m,
        sync_git=sync_git,
        memory_dir=memory_dir,
    )
    if isinstance(out_res, dict) and seo_mem is not None:
        out_res["_seo_memory"] = seo_mem
    return out_res


def edit_youtube_video(
    *,
    account_id: str | None = None,
    video_id: str,
    content: str | None = None,
    title: str | None = None,
    tags: list[str] | None = None,
    youtube_options: dict | None = None,
    cover_path: str | Path | None = None,
    srt_path: str | Path | None = None,
    srt_language: str = "hi",
    wait: bool = True,
    sync_git: bool = False,
    before_metadata: dict | None = None,
    baseline_metrics: dict | None = None,
    memory_dir: Path | str | None = None,
) -> dict:
    """Edit any YouTube video on the connected channel (even outside Zernio), incl. metadata & SRT captions."""
    aid = _require_account_id(account_id, platform="youtube")
    vid = str(video_id or "").strip()
    if not vid:
        raise ValueError("video_id is required for edit_youtube_video.")
    pre_meta, base_m = _capture_pre_edit_seo_state(
        platform="youtube",
        video_id=vid,
        account_id=aid,
        before_metadata=before_metadata,
        baseline_metrics=baseline_metrics,
        memory_dir=memory_dir,
    )
    opts = dict(youtube_options or {})
    if title and not opts.get("title"):
        opts["title"] = str(title).strip()
    if isinstance(tags, list) and tags and not opts.get("tags"):
        opts["tags"] = tags
    if cover_path and not opts.get("thumbnailUrl"):
        opts["thumbnailUrl"] = upload_local_media(file_path=cover_path, platform="youtube", account_id=aid)["url"]
    if srt_path and not opts.get("subtitles"):
        up_srt = upload_local_media(file_path=srt_path, content_type="application/x-subrip", platform="youtube", account_id=aid)
        if up_srt.get("url"):
            opts["subtitles"] = [{"url": up_srt["url"], "language": srt_language}]
    body: dict[str, Any] = {}
    if content is not None and content != "":
        body["content"] = content
    built_opts = _build_youtube_platform_options(opts)
    if built_opts:
        body["platformOptions"] = built_opts
    if not body:
        raise ValueError("Provide content and/or youtube_options/cover_path/srt_path for edit_youtube_video.")
    res = zernio_request(
        version="v2",
        method="POST",
        path=f"/accounts/{quote(aid, safe='')}/youtube-videos/{quote(vid, safe='')}/edits",
        body=body,
        platform="youtube",
        account_id=aid,
    )
    if wait and res["status"] == 202 and (res.get("location") or (res.get("data") or {}).get("jobId")):
        edit_out = wait_for_job(str(res.get("location") or res["data"]["jobId"]), platform="youtube", account_id=aid)
    else:
        edit_out = res["data"]

    after_meta: dict[str, Any] = {}
    if content is not None and content != "":
        after_meta["content"] = str(content)[:1000]
    for k in ("title", "tags", "visibility", "categoryId", "playlistId", "firstComment", "thumbnailUrl"):
        if k in opts and opts[k] is not None:
            after_meta[k] = opts[k]
    seo_mem = _record_live_seo_edit(
        platform="youtube",
        video_id=vid,
        before=pre_meta,
        after=after_meta,
        baseline_metrics=base_m,
        sync_git=sync_git,
        memory_dir=memory_dir,
    )
    if isinstance(edit_out, dict) and seo_mem is not None:
        edit_out["_seo_memory"] = seo_mem
    return edit_out


def hide_post(*, post_id: str) -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    return zernio_request(version="v2", method="POST", path=f"/posts/{quote(str(post_id), safe='')}/hide", body={})["data"]


def pin_post(*, post_id: str, platform: str = "facebook", account_id: str = "", pin: bool = True) -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    if pin:
        body: dict[str, Any] = {"platform": platform}
        if account_id:
            body["accountId"] = account_id
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/posts/{quote(str(post_id), safe='')}/pin",
            body=body,
            platform=platform or None,
            account_id=account_id or None,
        )["data"]
    return zernio_request(
        version="v2",
        method="DELETE",
        path=f"/posts/{quote(str(post_id), safe='')}/pin",
        platform=platform or None,
        account_id=account_id or None,
        query={"platform": platform, "accountId": account_id},
    )["data"]


def get_post_logs(*, post_id: str) -> dict:
    if not post_id:
        raise ValueError("post_id is required.")
    return zernio_request(version="v2", method="GET", path=f"/posts/{quote(str(post_id), safe='')}/logs")["data"]


def get_job_status(*, job_id: str) -> dict:
    if not job_id:
        raise ValueError("job_id is required.")
    return zernio_request(version="v2", method="GET", path=f"/jobs/{quote(str(job_id), safe='')}")["data"]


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
            platform=platform,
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
# 3. 100% Native Zernio v2 Analytics (Instagram, YouTube & Cross-Platform)
# =========================================================================


def _persist_zernio_analytics_snapshots(
    *,
    action: str,
    data: Any,
    platform: str = "",
    post_id: str = "",
    platform_post_id: str = "",
    canonical_key: str = "",
    memory_dir: Path | str | None = None,
) -> dict[str, Any] | None:
    """Persist IST timestamped analytics snapshots + deltas when Zernio returns post/insight metrics."""
    from .repo_memory import allow_live_repo_memory, record_analytics_snapshot

    if not allow_live_repo_memory(memory_dir) or not isinstance(data, dict):
        return None
    if action not in ("post_metrics", "external_posts", "ig_insights", "yt_daily_views", "yt_video_retention"):
        return None

    candidates: list[dict[str, Any]] = []
    for list_key in ("posts", "items", "data"):
        val = data.get(list_key)
        if isinstance(val, list):
            for row in val[:30]:
                if isinstance(row, dict):
                    candidates.append(row)
            break
    if not candidates and (post_id or platform_post_id):
        candidates = [data]

    # When post_metrics returns multiple daily cumulative rows for the same (platform, video),
    # keep ONLY the latest date row so snapshots never record fake negative deltas (-221 / +221).
    if action == "post_metrics" and len(candidates) > 1:
        latest_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        for row in candidates:
            r_pl = str(row.get("platform") or platform or "instagram").strip().lower()
            r_id = str(row.get("platformPostId") or row.get("postId") or row.get("id") or post_id or platform_post_id or "").strip()
            k = (r_pl, r_id)
            prev_row = latest_by_key.get(k)
            if prev_row is None:
                latest_by_key[k] = row
                continue
            cur_rank = (str(row.get("date") or ""), float((row.get("metrics") or {}).get("views") or 0))
            prev_rank = (str(prev_row.get("date") or ""), float((prev_row.get("metrics") or {}).get("views") or 0))
            if cur_rank >= prev_rank:
                latest_by_key[k] = row
        candidates = list(latest_by_key.values())[:15]
    else:
        candidates = candidates[:15]

    saved_list: list[dict[str, Any]] = []
    latest_fix_eval: dict[str, Any] | None = None
    for item in candidates:
        row_pid = str(item.get("postId") or item.get("id") or post_id or "").strip()
        row_ppid = str(item.get("platformPostId") or platform_post_id or "").strip()
        row_pl = str(item.get("platform") or platform or ("youtube" if action.startswith("yt_") else "instagram")).strip().lower()
        row_title = str(item.get("title") or item.get("caption") or item.get("content") or "").strip()[:120]
        # Build unified metric payload (including retention tail point if present)
        m_payload = dict(item)
        ret_pts = item.get("retention") or data.get("retention") or item.get("curve") or data.get("curve")
        if isinstance(ret_pts, list) and ret_pts:
            last_pt = ret_pts[-1]
            if isinstance(last_pt, dict):
                raw_ratio = last_pt.get("audienceWatchRatio") or last_pt.get("retentionPct") or last_pt.get("relativePerformance")
                if raw_ratio is not None:
                    try:
                        rv = float(raw_ratio)
                        m_payload["retention_end_pct"] = round(rv * 100.0 if rv <= 1.5 else rv, 2)
                    except Exception:
                        pass
        try:
            snap_res = record_analytics_snapshot(
                canonical_key=canonical_key,
                platform=row_pl,
                post_id=row_pid,
                platform_post_id=row_ppid,
                title=row_title,
                action=action,
                metrics=m_payload,
                memory_dir=memory_dir,
            )
            sn = snap_res["snapshot"]
            saved_list.append({
                "canonical_key": sn.get("canonical_key"),
                "platform": sn.get("platform"),
                "checked_at_ist": sn.get("checked_at_ist"),
                "elapsed_hours": sn.get("elapsed_hours"),
                "delta_vs_previous": sn.get("delta_vs_previous"),
                "views_growth_pct": sn.get("views_growth_pct"),
                "seo_impact": sn.get("seo_impact"),
            })
            latest_fix_eval = {
                "repo_fix_recommended": snap_res.get("repo_fix_recommended"),
                "alerts": snap_res.get("alerts"),
                "ask_owner_prompt": snap_res.get("ask_owner_prompt"),
            }
        except Exception:
            continue

    if not saved_list:
        return None
    return {
        "snapshots_saved": len(saved_list),
        "comparisons": saved_list,
        **(latest_fix_eval or {}),
    }


def get_zernio_analytics(
    *,
    action: str = "post_metrics",
    account_id: str = "",
    profile_id: str = "",
    platform: str = "",
    post_id: str = "",
    platform_post_id: str = "",
    story_id: str = "",
    from_date: str = "",
    to_date: str = "",
    period: str = "30d",
    granularity: str = "day",
    group_by: str = "",
    breakdown: str = "",
    metrics: str = "",
    sort: str = "",
    include: str = "",
    sync_status: str = "",
    origin: str = "",
    entity: str = "posts",
    limit: int = 50,
    cursor: str = "",
    record_snapshot: bool = True,
    canonical_key: str = "",
    memory_dir: Path | str | None = None,
) -> dict:
    """Read Zernio v2 analytics: posts, accounts, live IG/YouTube insights, retention, demographics & catalogs."""
    data = _fetch_zernio_analytics_raw(
        action=action,
        account_id=account_id,
        profile_id=profile_id,
        platform=platform,
        post_id=post_id,
        platform_post_id=platform_post_id,
        story_id=story_id,
        from_date=from_date,
        to_date=to_date,
        period=period,
        granularity=granularity,
        group_by=group_by,
        breakdown=breakdown,
        metrics=metrics,
        sort=sort,
        include=include,
        sync_status=sync_status,
        origin=origin,
        entity=entity,
        limit=limit,
        cursor=cursor,
    )
    if record_snapshot and isinstance(data, dict):
        mem_track = _persist_zernio_analytics_snapshots(
            action=action,
            data=data,
            platform=platform,
            post_id=post_id,
            platform_post_id=platform_post_id,
            canonical_key=canonical_key,
            memory_dir=memory_dir,
        )
        if mem_track is not None:
            data["_memory_tracking"] = mem_track
    return data


def _fetch_zernio_analytics_raw(
    *,
    action: str = "post_metrics",
    account_id: str = "",
    profile_id: str = "",
    platform: str = "",
    post_id: str = "",
    platform_post_id: str = "",
    story_id: str = "",
    from_date: str = "",
    to_date: str = "",
    period: str = "30d",
    granularity: str = "day",
    group_by: str = "",
    breakdown: str = "",
    metrics: str = "",
    sort: str = "",
    include: str = "",
    sync_status: str = "",
    origin: str = "",
    entity: str = "posts",
    limit: int = 50,
    cursor: str = "",
) -> dict:
    if action == "post_metrics":
        effective_granularity = (
            "total"
            if (granularity == "day" and not (post_id or platform_post_id))
            else (granularity if granularity in ("total", "day") else "")
        )
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/posts",
            platform=platform or None,
            account_id=account_id or None,
            query={
                "accountId": account_id,
                "profileId": profile_id,
                "platform": platform if (platform and profile_id and not account_id) else "",
                "postId": post_id,
                "platformPostId": platform_post_id,
                "fromDate": from_date,
                "toDate": to_date,
                "granularity": effective_granularity,
                "groupBy": group_by,
                "metrics": metrics,
                "sort": sort,
                "include": include,
                "syncStatus": sync_status,
                "origin": origin,
                "limit": limit,
                "cursor": cursor,
            },
        )["data"]
    if action == "account_metrics":
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/accounts",
            platform=platform or None,
            account_id=account_id or None,
            query={
                "accountId": account_id,
                "profileId": profile_id,
                "platform": platform or ("instagram" if not account_id else ""),
                "fromDate": from_date,
                "toDate": to_date,
                "granularity": granularity or "day",
                "groupBy": group_by,
                "origin": origin,
                "limit": limit,
                "cursor": cursor,
            },
        )["data"]
    if action in ("follower_history", "daily_metrics"):
        aid = _require_account_id(account_id or None, platform=platform or "instagram") if action == "follower_history" else account_id
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/accounts",
            platform=platform or None,
            account_id=aid or None,
            query={
                "accountId": aid,
                "profileId": profile_id,
                "platform": platform if not aid else "",
                "fromDate": from_date,
                "toDate": to_date,
                "granularity": "day",
                "origin": origin,
                "limit": limit,
                "cursor": cursor,
            },
        )["data"]
    if action == "best_time":
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/posts",
            platform=platform or None,
            account_id=account_id or None,
            query={"accountId": account_id, "profileId": profile_id, "platform": platform if not account_id else "", "groupBy": "dayOfWeek,hour", "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "format_breakdown":
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/posts",
            platform=platform or None,
            account_id=account_id or None,
            query={"accountId": account_id, "profileId": profile_id, "platform": platform if not account_id else "", "groupBy": "format", "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "content_decay":
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/posts",
            platform=platform or None,
            account_id=account_id or None,
            query={"accountId": account_id, "profileId": profile_id, "platform": platform if not account_id else "", "postId": post_id, "groupBy": "postAge", "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action in ("ig_insights", "yt_channel_insights"):
        default_pl = "youtube" if action == "yt_channel_insights" else "instagram"
        aid = _require_account_id(account_id or None, platform=default_pl)
        ins_granularity = (
            "total"
            if (action == "ig_insights" and granularity == "day" and not (post_id or platform_post_id or group_by))
            else (granularity if granularity in ("total", "day") else "total")
        )
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/insights",
            platform=default_pl,
            account_id=aid,
            query={
                "accountId": aid,
                "platformPostId": platform_post_id or post_id,
                "fromDate": from_date,
                "toDate": to_date,
                "granularity": ins_granularity,
                "groupBy": group_by,
                "breakdown": breakdown,
                "metrics": metrics,
            },
        )["data"]
    if action == "ig_account_breakdown":
        aid = _require_account_id(account_id or None, platform="instagram")
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/insights",
            platform="instagram",
            account_id=aid,
            query={
                "accountId": aid,
                "granularity": "total",
                "groupBy": group_by or "mediaProductType",
                "metrics": metrics,
                "fromDate": from_date,
                "toDate": to_date,
            },
        )["data"]
    if action == "ig_online_followers":
        aid = _require_account_id(account_id or None, platform="instagram")
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/insights",
            platform="instagram",
            account_id=aid,
            query={"accountId": aid, "groupBy": "hour", "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "demographics":
        eff_pl = platform or "instagram"
        aid = _require_account_id(account_id or None, platform=eff_pl)
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/insights",
            platform=eff_pl,
            account_id=aid,
            query={
                "accountId": aid,
                "platformPostId": platform_post_id or post_id,
                "groupBy": "demographic",
                "breakdown": breakdown or "age",
                "fromDate": from_date,
                "toDate": to_date,
            },
        )["data"]
    if action == "story_insights":
        aid = _require_account_id(account_id or None, platform="instagram")
        target_id = story_id or platform_post_id or post_id
        if not target_id:
            raise ValueError("story_id (or platform_post_id) is required for story_insights.")
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/insights",
            platform="instagram",
            account_id=aid,
            query={"accountId": aid, "platformPostId": target_id},
        )["data"]
    if action == "yt_daily_views":
        aid = _require_account_id(account_id or None, platform="youtube")
        target_id = platform_post_id or post_id
        if not target_id:
            raise ValueError("post_id / platform_post_id (YouTube video ID) is required for yt_daily_views.")
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/insights",
            platform="youtube",
            account_id=aid,
            query={"accountId": aid, "platformPostId": target_id, "granularity": "day", "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "yt_video_retention":
        aid = _require_account_id(account_id or None, platform="youtube")
        target_id = platform_post_id or post_id
        if not target_id:
            raise ValueError("post_id / platform_post_id (YouTube video ID) is required for yt_video_retention.")
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/insights",
            platform="youtube",
            account_id=aid,
            query={"accountId": aid, "platformPostId": target_id, "groupBy": "retention", "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "metrics_catalog":
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/catalog",
            platform=platform or None,
            query={"entity": entity or "posts", "platform": platform},
        )["data"]
    if action == "share_card":
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/share-card",
            platform=platform or "instagram",
            account_id=account_id or None,
            query={"accountId": account_id, "profileId": profile_id, "platform": platform or "instagram", "period": period},
        )["data"]
    if action == "inbox_metrics":
        return zernio_request(
            version="v2",
            method="GET",
            path="/metrics/inbox",
            platform=platform or None,
            account_id=account_id or None,
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "fromDate": from_date, "toDate": to_date},
        )["data"]
    if action == "external_posts":
        return list_account_external_posts(account_id=account_id or None, limit=limit, cursor=cursor)
    raise ValueError(f"Unsupported analytics action: {action}")


# =========================================================================
# 4. Unified Inbox (Comments, YT Moderation, Post Likes, Mentions & DMs)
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
    mention_id: str = "",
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
    moderation_status: str = "",
    ban_author: bool = False,
    query_text: str = "",
    thread_action: str = "",
    target_app_id: str = "",
    limit: int = 25,
    cursor: str = "",
) -> dict:
    if action == "list_comments":
        path = "/comments" if post_id else "/comments/posts"
        q = {"accountId": account_id, "profileId": profile_id, "postId": post_id, "limit": limit, "cursor": cursor}
        if not post_id and platform:
            q["platform"] = platform
        return zernio_request(
            version="v2",
            method="GET",
            path=path,
            platform=platform or None,
            account_id=account_id or None,
            query=q,
        )["data"]
    if action == "create_comment":
        aid = _require_account_id(account_id or None, platform=platform)
        if not post_id or not message:
            raise ValueError("post_id and message are required for create_comment.")
        return zernio_request(
            version="v2",
            method="POST",
            path="/comments",
            platform=platform or None,
            account_id=aid,
            body={"accountId": aid, "postId": post_id, "message": message},
        )["data"]
    if action == "reply_comment":
        if not comment_id or not message:
            raise ValueError("comment_id and message are required for reply_comment.")
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/comments/{quote(str(comment_id), safe='')}/replies",
            platform=platform or None,
            account_id=account_id or None,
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
            version="v2",
            method="POST",
            path=f"/comments/{quote(str(comment_id), safe='')}/private-replies",
            platform=platform or None,
            account_id=account_id or None,
            body=body,
        )["data"]
    if action == "moderate_comment":
        if not comment_id:
            raise ValueError("comment_id is required for moderate_comment.")
        body = {}
        if moderation_status:
            if moderation_status not in ("published", "rejected", "heldForReview"):
                raise ValueError("moderation_status must be published, rejected, or heldForReview.")
            body["moderationStatus"] = moderation_status
            if ban_author and moderation_status == "rejected":
                body["banAuthor"] = True
        elif hidden is not None:
            body["hidden"] = bool(hidden)
        elif liked is not None:
            body["liked"] = bool(liked)
        else:
            raise ValueError("Specify hidden, liked, or moderation_status for moderate_comment.")
        return zernio_request(
            version="v2",
            method="PATCH",
            path=f"/comments/{quote(str(comment_id), safe='')}",
            platform=platform or None,
            account_id=account_id or None,
            body=body,
        )["data"]
    if action == "delete_comment":
        if not comment_id:
            raise ValueError("comment_id is required for delete_comment.")
        return zernio_request(
            version="v2",
            method="DELETE",
            path=f"/comments/{quote(str(comment_id), safe='')}",
            platform=platform or None,
            account_id=account_id or None,
            query={"accountId": account_id or None},
        )["data"]
    if action in ("like_post", "unlike_post"):
        aid = _require_account_id(account_id or None, platform=platform)
        if not post_id:
            raise ValueError("post_id is required to like/unlike a post.")
        method = "POST" if action == "like_post" else "DELETE"
        return zernio_request(
            version="v2",
            method=method,
            path=f"/accounts/{quote(aid, safe='')}/posts/{quote(str(post_id), safe='')}/like",
            platform=platform or None,
            account_id=aid,
            body={} if method == "POST" else None,
        )["data"]
    if action == "list_mentions":
        return zernio_request(
            version="v2",
            method="GET",
            path="/mentions",
            platform=platform or "instagram",
            account_id=account_id or None,
            query={"accountId": account_id, "profileId": profile_id, "platform": platform or "instagram", "limit": limit, "cursor": cursor},
        )["data"]
    if action == "sync_mentions":
        aid = _require_account_id(account_id or None, platform="instagram")
        return zernio_request(version="v2", method="POST", path="/mentions/syncs", platform="instagram", account_id=aid, body={"accountId": aid})["data"]
    if action == "reply_mention":
        if not mention_id or not message:
            raise ValueError("mention_id and message are required for reply_mention.")
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/mentions/{quote(str(mention_id), safe='')}/replies",
            platform=platform or None,
            account_id=account_id or None,
            body={"text": message},
        )["data"]
    if action == "list_conversations":
        return zernio_request(
            version="v2",
            method="GET",
            path="/conversations",
            platform=platform or None,
            account_id=account_id or None,
            query={"accountId": account_id, "profileId": profile_id, "platform": platform, "limit": limit, "cursor": cursor},
        )["data"]
    if action == "get_messages":
        if not conversation_id:
            raise ValueError("conversation_id is required for get_messages.")
        return zernio_request(
            version="v2",
            method="GET",
            path=f"/conversations/{quote(str(conversation_id), safe='')}/messages",
            platform=platform or None,
            account_id=account_id or None,
            query={"accountId": account_id or None, "limit": limit, "cursor": cursor},
        )["data"]
    if action == "search_messages":
        if not query_text:
            raise ValueError("query (query_text) is required for search_messages.")
        return zernio_request(
            version="v2",
            method="GET",
            path="/messages/search",
            platform=platform or None,
            account_id=account_id or None,
            query={"q": query_text, "accountId": account_id, "profileId": profile_id, "platform": platform, "limit": limit, "cursor": cursor},
        )["data"]
    if action == "send_dm":
        aid_dm = None if conversation_id else _require_account_id(account_id or None, platform=platform)
        body = {"conversationId": conversation_id} if conversation_id else {"accountId": aid_dm}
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
        return zernio_request(
            version="v2",
            method="POST",
            path="/messages",
            platform=platform or None,
            account_id=(aid_dm or account_id or None),
            body=body,
        )["data"]
    if action == "mark_read":
        if not conversation_id:
            raise ValueError("conversation_id is required.")
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/conversations/{quote(str(conversation_id), safe='')}/reads",
            platform=platform or None,
            account_id=account_id or None,
            body={},
        )["data"]
    if action == "typing_indicator":
        if not conversation_id:
            raise ValueError("conversation_id is required.")
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/conversations/{quote(str(conversation_id), safe='')}/typing-indicators",
            platform=platform or None,
            account_id=account_id or None,
            body={},
        )["data"]
    if action == "thread_control":
        if not conversation_id or not thread_action:
            raise ValueError("conversation_id and thread_action are required.")
        aid_tc = _require_account_id(account_id or None, platform=platform)
        body = {"accountId": aid_tc, "action": thread_action}
        if target_app_id:
            body["targetAppId"] = target_app_id
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/conversations/{quote(str(conversation_id), safe='')}/thread-control",
            platform=platform or None,
            account_id=aid_tc,
            body=body,
        )["data"]
    raise ValueError(f"Unsupported inbox action: {action}")


# =========================================================================
# 5. Unified v2 Automations & Webhooks v2
# =========================================================================


def _build_v2_comment_automation_payload(
    *,
    profile_id: str,
    account_id: str,
    name: str,
    trigger_kind: str = "comment",
    platform_post_id: str = "",
    keywords: list[str] | None = None,
    match_mode: str = "word",
    dm_message: str = "",
    comment_reply: str = "",
    public_reply_policy: str = "after_dm",
    repeat_policy: dict | None = None,
    follow_gate: dict | None = None,
    is_active: bool = True,
) -> dict:
    trig_type = {
        "comment": "comment.keyword",
        "live_comment": "comment.keyword",
        "story_reply": "story.reply",
        "story_mention": "story.mention",
    }.get(trigger_kind, "comment.keyword")

    trigger_obj: dict[str, Any] = {
        "type": trig_type,
        "profileId": profile_id,
        "accountId": account_id,
        "entry": ["audience" if follow_gate else "dm"],
    }
    if platform_post_id:
        trigger_obj["platformPostId"] = platform_post_id
    if keywords:
        trigger_obj["filter"] = {
            "left": {"var": "comment.text"},
            "op": "matches_text",
            "right": {"keywords": list(keywords), "mode": match_mode},
        }

    nodes: list[dict] = []
    edges: list[dict] = []
    if follow_gate:
        fg = dict(follow_gate)
        gate_text = str(fg.get("gateMessage") or "Follow first, then tap below to unlock!")
        decline_text = str(fg.get("declineMessage") or "Looks like you are not following yet — follow and tap again.")
        nodes.extend([
            {"id": "audience", "type": "condition", "config": {"rules": [{"id": "not_following", "variable": "contact.isFollower", "operator": "not_equals", "value": "true"}]}},
            {"id": "gate", "type": "messages.send", "config": {"via": "trigger", "unlock": "follow", "text": gate_text, "confirmLabel": "I'm following", "profileLabel": "Open profile"}},
            {"id": "decline", "type": "messages.send", "config": {"via": "trigger", "text": decline_text, "confirmLabel": "I'm following", "profileLabel": "Open profile"}},
            {"id": "gate_wait", "type": "wait_for_event", "config": {"event": "button_tap"}},
            {"id": "gate_check", "type": "condition", "config": {"rules": [{"id": "not_following", "variable": "contact.isFollower", "operator": "not_equals", "value": "true"}], "fresh": True}},
            {"id": "nudge", "type": "messages.send", "config": {"via": "trigger", "text": decline_text, "confirmLabel": "I'm following", "profileLabel": "Open profile"}},
        ])
        edges.extend([
            {"source": "audience", "target": "dm", "sourceHandle": "default"},
            {"source": "audience", "target": "gate", "sourceHandle": "unknown"},
            {"source": "audience", "target": "decline", "sourceHandle": "not_following"},
            {"source": "gate", "target": "gate_wait", "sourceHandle": "sent"},
            {"source": "decline", "target": "gate_wait", "sourceHandle": "sent"},
            {"source": "gate_wait", "target": "gate_check", "sourceHandle": "tapped"},
            {"source": "gate_check", "target": "dm", "sourceHandle": "default"},
            {"source": "gate_check", "target": "dm", "sourceHandle": "unknown"},
            {"source": "gate_check", "target": "nudge", "sourceHandle": "not_following"},
            {"source": "nudge", "target": "gate_wait"},
        ])

    nodes.append({"id": "dm", "type": "messages.send", "config": {"via": "trigger", "text": dm_message}})
    if comment_reply:
        nodes.append({"id": "reply", "type": "comments.reply", "config": {"text": comment_reply, "publicReplyPolicy": public_reply_policy, "secondsAfterTrigger": 0}})
        edges.append({"source": "dm", "target": "reply", "sourceHandle": "sent"})

    return {
        "name": name,
        "status": "active" if is_active else "paused",
        "trigger": trigger_obj,
        "graph": {"nodes": nodes, "edges": edges},
        "limits": {"repeat": repeat_policy or {"mode": "once"}},
    }


def handle_zernio_automations_and_webhooks(
    *,
    action: str,
    account_id: str = "",
    profile_id: str = "",
    automation_id: str = "",
    workflow_id: str = "",
    webhook_id: str = "",
    delivery_id: str = "",
    template_id: str = "",
    kind: str = "comment",
    name: str = "",
    trigger: str | dict = "comment",
    graph: dict | None = None,
    platform_post_id: str = "",
    keywords: list[str] | None = None,
    match_mode: str = "word",
    dm_message: str = "",
    comment_reply: str = "",
    public_reply_policy: str = "after_dm",
    repeat_policy: dict | None = None,
    follow_gate: dict | None = None,
    is_active: bool | None = None,
    nodes: list[dict] | None = None,
    edges: list[dict] | None = None,
    webhook_url: str = "",
    webhook_events: list[str] | None = None,
    limit: int = 50,
    cursor: str = "",
) -> dict:
    active_flag = True if is_active is None else bool(is_active)
    if action in ("list_automations", "list_comment_automations", "list_workflows"):
        resolved_kind = "workflow" if action == "list_workflows" else ("comment" if action == "list_comment_automations" else kind)
        return zernio_request(
            version="v2",
            method="GET",
            path="/automations",
            query={"kind": resolved_kind, "accountId": account_id, "profileId": profile_id, "limit": limit, "cursor": cursor},
        )["data"]
    if action == "get_automation":
        aid = automation_id or workflow_id
        if not aid:
            raise ValueError("automation_id is required.")
        return zernio_request(version="v2", method="GET", path=f"/automations/{quote(str(aid), safe='')}")["data"]
    if action == "create_automation":
        if not name or not isinstance(trigger, dict) or not isinstance(graph, dict):
            raise ValueError("name, trigger object, and graph object are required for v2 create_automation.")
        return zernio_request(
            version="v2",
            method="POST",
            path="/automations",
            body={"name": name, "status": "active" if active_flag else "paused", "trigger": trigger, "graph": graph},
        )["data"]
    if action == "create_comment_automation":
        aid = _require_account_id(account_id or None)
        pid = _require_profile_id(profile_id or None)
        if not name or not dm_message:
            raise ValueError("name and dm_message are required for create_comment_automation.")
        body = _build_v2_comment_automation_payload(
            profile_id=pid,
            account_id=aid,
            name=name,
            trigger_kind=str(trigger or "comment"),
            platform_post_id=platform_post_id,
            keywords=keywords,
            match_mode=match_mode,
            dm_message=dm_message,
            comment_reply=comment_reply,
            public_reply_policy=public_reply_policy,
            repeat_policy=repeat_policy,
            follow_gate=follow_gate,
            is_active=active_flag,
        )
        return zernio_request(version="v2", method="POST", path="/automations", body=body)["data"]
    if action == "toggle_comment_automation":
        target_id = automation_id or workflow_id
        if not target_id:
            raise ValueError("automation_id is required.")
        sub = "activate" if active_flag else "pause"
        return zernio_request(version="v2", method="POST", path=f"/automations/{quote(str(target_id), safe='')}/{sub}", body={})["data"]
    if action == "delete_automation":
        target_id = automation_id or workflow_id
        if not target_id:
            raise ValueError("automation_id is required.")
        return zernio_request(version="v2", method="DELETE", path=f"/automations/{quote(str(target_id), safe='')}")["data"]
    if action == "create_workflow":
        aid = _require_account_id(account_id or None)
        pid = _require_profile_id(profile_id or None)
        if not name or not nodes or not edges:
            raise ValueError("name, nodes, and edges are required for create_workflow.")
        return zernio_request(
            version="v2",
            method="POST",
            path="/automations",
            body={
                "name": name,
                "status": "active" if active_flag else "draft",
                "trigger": trigger if isinstance(trigger, dict) else {"type": "inbound_message", "profileId": pid, "accountId": aid, "entry": [nodes[0].get("id", "start")]},
                "graph": {"nodes": list(nodes), "edges": list(edges)},
            },
        )["data"]
    if action in ("activate_automation", "activate_workflow"):
        target_id = automation_id or workflow_id
        if not target_id:
            raise ValueError("automation_id / workflow_id is required.")
        return zernio_request(version="v2", method="POST", path=f"/automations/{quote(str(target_id), safe='')}/activate", body={})["data"]
    if action == "pause_automation":
        target_id = automation_id or workflow_id
        if not target_id:
            raise ValueError("automation_id is required for pause_automation.")
        return zernio_request(version="v2", method="POST", path=f"/automations/{quote(str(target_id), safe='')}/pause", body={})["data"]
    if action == "dry_run_automation":
        target_id = automation_id or workflow_id
        if not target_id:
            raise ValueError("automation_id is required for dry_run_automation.")
        return zernio_request(version="v2", method="POST", path=f"/automations/{quote(str(target_id), safe='')}/dry-runs", body={})["data"]
    if action == "list_automation_runs":
        target_id = automation_id or workflow_id
        if not target_id:
            raise ValueError("automation_id is required.")
        return zernio_request(
            version="v2",
            method="GET",
            path=f"/automations/{quote(str(target_id), safe='')}/runs",
            query={"limit": limit, "cursor": cursor},
        )["data"]
    if action == "list_templates":
        return zernio_request(version="v2", method="GET", path="/automations/templates", query={"limit": limit, "cursor": cursor})["data"]
    if action == "install_template":
        if not template_id:
            raise ValueError("template_id is required.")
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/automations/templates/{quote(str(template_id), safe='')}/install",
            body={"profileId": _require_profile_id(profile_id or None), "accountId": _require_account_id(account_id or None)},
        )["data"]
    if action == "export_collected_contacts":
        return zernio_request(
            version="v2",
            method="GET",
            path="/automations/collected-contacts/export",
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
    if action == "update_webhook":
        if not webhook_id:
            raise ValueError("webhook_id is required.")
        body = {}
        if webhook_url:
            body["url"] = webhook_url
        if webhook_events:
            body["events"] = list(webhook_events)
        if name:
            body["name"] = name
        if is_active is not None:
            body["isActive"] = bool(is_active)
        if not body:
            raise ValueError("Provide url, webhook_events, name, or is_active for update_webhook.")
        return zernio_request(version="v2", method="PATCH", path=f"/webhooks/{quote(str(webhook_id), safe='')}", body=body)["data"]
    if action == "delete_webhook":
        if not webhook_id:
            raise ValueError("webhook_id is required.")
        return zernio_request(version="v2", method="DELETE", path=f"/webhooks/{quote(str(webhook_id), safe='')}")["data"]
    if action == "test_webhook":
        if not webhook_id:
            raise ValueError("webhook_id is required.")
        return zernio_request(version="v2", method="POST", path=f"/webhooks/{quote(str(webhook_id), safe='')}/tests", body={})["data"]
    if action == "list_webhook_deliveries":
        path = f"/webhooks/{quote(str(webhook_id), safe='')}/deliveries" if webhook_id else "/webhook-deliveries"
        return zernio_request(version="v2", method="GET", path=path, query={"limit": limit, "cursor": cursor})["data"]
    if action == "redeliver_webhook":
        if not webhook_id or not delivery_id:
            raise ValueError("webhook_id and delivery_id are required.")
        return zernio_request(
            version="v2",
            method="POST",
            path=f"/webhooks/{quote(str(webhook_id), safe='')}/deliveries/{quote(str(delivery_id), safe='')}/redeliveries",
            body={},
        )["data"]
    raise ValueError(f"Unsupported automation/webhook action: {action}")
