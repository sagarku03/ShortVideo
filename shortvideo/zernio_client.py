"""Zernio v2/v1 HTTP client with presigned streaming upload, 30-min URL cache, retries & secret redaction."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import shutil
import ssl
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

from .zernio_security import (
    assert_safe_external_https_url,
    assert_safe_zernio_auth_url,
    redact_secrets,
    register_known_secret,
    resolve_zernio_api_key,
    resolve_zernio_credentials,
)

UPLOAD_CACHE_TTL_SEC = 30 * 60
_SSL_CTX = ssl.create_default_context()

MIME_MAP = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    ".srt": "application/x-subrip",
    ".vtt": "text/vtt",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".wav": "audio/wav",
}


class ZernioApiError(RuntimeError):
    """Structured error raised on Zernio HTTP/API failure with automatic secret scrubbing."""

    def __init__(self, message: str, **meta: Any) -> None:
        clean_msg = str(redact_secrets(message or "Zernio API error"))
        super().__init__(clean_msg)
        self.status = int(meta.get("status") or 500)
        self.code = str(meta.get("code") or "api_error")
        self.err_type = str(meta.get("type") or "api_error")
        self.param = meta.get("param")
        self.request_id = meta.get("request_id")
        self.retryable = bool(meta.get("retryable"))
        self.doc_url = meta.get("doc_url")
        self.details = redact_secrets(meta.get("details"))


def infer_mime_type(file_path: str | Path) -> str:
    """Infer MIME type for video/image/subtitle/audio files."""
    ext = Path(str(file_path or "")).suffix.lower()
    return MIME_MAP.get(ext, "application/octet-stream")


def get_zernio_base_url(version: str = "v2") -> str:
    """Return official Zernio API v2/v1 base URL or ZERNIO_TEST_ORIGIN for local tests."""
    test_origin = os.environ.get("ZERNIO_TEST_ORIGIN", "").strip().rstrip("/")
    if test_origin:
        return f"{test_origin}/api/v1" if version == "v1" else f"{test_origin}/v2"
    return "https://zernio.com/api/v1" if version == "v1" else "https://api.zernio.com/v2"


def _get_upload_cache_path() -> Path | None:
    base_tmp = Path(os.environ.get("TMPDIR") or tempfile.gettempdir())
    try:
        base_tmp.mkdir(parents=True, exist_ok=True)
        return base_tmp / "shortvideo-zernio-upload-cache.json"
    except OSError:
        return None


def _build_upload_cache_key(file_path: Path, st: os.stat_result, mime: str, key_scope: str = "") -> str:
    origin = get_zernio_base_url("v2")
    raw = f"{origin}|{key_scope}|{file_path.resolve()}|{st.st_size}|{int(st.st_mtime_ns)}|{mime}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _read_cached_upload(cache_key: str) -> dict | None:
    cpath = _get_upload_cache_path()
    if not cpath or not cpath.exists():
        return None
    try:
        db = json.loads(cpath.read_text(encoding="utf-8"))
        entry = db.get(cache_key) if isinstance(db, dict) else None
        if not isinstance(entry, dict) or not entry.get("url") or not entry.get("expiresAt"):
            return None
        if time.time() > float(entry["expiresAt"]):
            return None
        return entry
    except Exception:
        return None


def _write_cached_upload(cache_key: str, record: dict) -> None:
    cpath = _get_upload_cache_path()
    if not cpath:
        return
    try:
        now = time.time()
        db: dict = {}
        if cpath.exists():
            try:
                loaded = json.loads(cpath.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    db = loaded
            except Exception:
                db = {}
        db = {
            k: v
            for k, v in db.items()
            if isinstance(v, dict) and v.get("expiresAt") and now <= float(v["expiresAt"])
        }
        db[cache_key] = {
            "uploadId": record.get("uploadId"),
            "filename": record.get("filename"),
            "contentType": record.get("contentType"),
            "sizeBytes": record.get("sizeBytes"),
            "url": record.get("url"),
            "expiresAt": now + UPLOAD_CACHE_TTL_SEC,
        }
        cpath.write_text(json.dumps(db, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(cpath, 0o600)
        except OSError:
            pass
    except Exception:
        pass


def _parse_json_safe(raw: str) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"data": parsed}
    except Exception:
        return {"raw": redact_secrets(raw)}


def _send_http_request(
    url_str: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body_bytes: bytes | None = None,
    file_stream_path: Path | None = None,
    timeout_sec: float = 25.0,
) -> tuple[int, dict[str, str], str]:
    u = urlparse(url_str)
    scheme = u.scheme.lower()
    host = u.hostname or ""
    port = u.port or (443 if scheme == "https" else 80)
    path_q = u.path or "/"
    if u.query:
        path_q = f"{path_q}?{u.query}"

    conn = (
        http.client.HTTPSConnection(host, port, timeout=timeout_sec, context=_SSL_CTX)
        if scheme == "https"
        else http.client.HTTPConnection(host, port, timeout=timeout_sec)
    )
    try:
        hdrs = dict(headers or {})
        if file_stream_path is not None:
            conn.putrequest(method, path_q)
            for k, v in hdrs.items():
                conn.putheader(k, v)
            conn.endheaders()
            with open(file_stream_path, "rb") as fh:
                while True:
                    chunk = fh.read(262144)
                    if not chunk:
                        break
                    conn.send(chunk)
        else:
            conn.request(method, path_q, body=body_bytes, headers=hdrs)

        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, resp_headers, raw
    finally:
        conn.close()


def zernio_request(
    *,
    version: str = "v2",
    method: str = "GET",
    path: str,
    query: dict[str, Any] | None = None,
    body: Any = None,
    idempotency_key: str | None = None,
    api_key: str | None = None,
    platform: str | None = None,
    account_id: str | None = None,
    max_retries: int = 2,
    vault_dir: Path | str | None = None,
) -> dict:
    """Call Zernio API v2 or v1 with per-platform workspace key routing, host checks & secret scrubbing."""
    token = str(
        api_key
        or resolve_zernio_api_key(platform=platform, account_id=account_id, vault_dir=vault_dir)
        or ""
    ).strip()
    if not token:
        raise ZernioApiError(
            "Zernio API key not configured. Call zernio_auth_security or set ZERNIO_API_KEY env.",
            status=401,
            code="missing_api_key",
            type="authentication_error",
        )
    register_known_secret(token)

    upper_method = str(method or "GET").upper()
    clean_path = path if str(path).startswith("/") else f"/{path}"
    base_url = f"{get_zernio_base_url(version)}{clean_path}"

    q_pairs: dict[str, str] = {}
    if isinstance(query, dict):
        for k, v in query.items():
            if v is None or v == "":
                continue
            if isinstance(v, (list, tuple)):
                if len(v) > 0:
                    q_pairs[k] = ",".join(str(x) for x in v)
            else:
                q_pairs[k] = str(v)
    full_url = f"{base_url}?{urlencode(q_pairs)}" if q_pairs else base_url
    assert_safe_zernio_auth_url(full_url)

    idem_key = idempotency_key or (str(uuid.uuid4()) if upper_method in ("POST", "PATCH") else None)
    body_bytes = (
        json.dumps(body, ensure_ascii=False).encode("utf-8")
        if (body is not None and upper_method not in ("GET", "HEAD"))
        else None
    )

    for attempt in range(max_retries + 1):
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "X-Request-Id": str(uuid.uuid4()),
        }
        if idem_key:
            headers["Idempotency-Key"] = idem_key
        if body_bytes is not None:
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(body_bytes))

        try:
            status, resp_hdrs, raw = _send_http_request(
                full_url,
                method=upper_method,
                headers=headers,
                body_bytes=body_bytes,
                timeout_sec=25.0,
            )
        except Exception as net_exc:
            if attempt < max_retries:
                time.sleep(0.8 * (attempt + 1))
                continue
            raise ZernioApiError(
                str(net_exc) or "Network request failed",
                status=504,
                code="network_error",
                retryable=True,
            )

        parsed = _parse_json_safe(raw)
        if 200 <= status < 300:
            def _to_int(val: str | None) -> int | None:
                try:
                    return int(val) if val is not None else None
                except ValueError:
                    return None

            return {
                "status": status,
                "location": resp_hdrs.get("location"),
                "data": parsed,
                "rateLimit": {
                    "limit": _to_int(resp_hdrs.get("x-ratelimit-limit")),
                    "remaining": _to_int(resp_hdrs.get("x-ratelimit-remaining")),
                    "reset": _to_int(resp_hdrs.get("x-ratelimit-reset")),
                },
            }

        err_raw = parsed.get("error")
        if isinstance(err_raw, dict):
            err_obj = err_raw
        else:
            err_obj = {
                "code": parsed.get("code") or ("rate_limited" if status == 429 else "api_error"),
                "type": parsed.get("type") or "api_error",
                "message": err_raw if isinstance(err_raw, str) else (parsed.get("message") or f"HTTP {status}"),
                "details": parsed.get("details"),
                "retryable": status == 429 or status >= 500,
            }

        should_retry = attempt < max_retries and (status == 429 or status >= 502 or bool(err_obj.get("retryable")))
        if should_retry:
            det = err_obj.get("details") if isinstance(err_obj.get("details"), dict) else {}
            retry_after = resp_hdrs.get("retry-after") or det.get("retryAfterSeconds") or 1
            try:
                wait_sec = min(5.0, max(0.3, float(retry_after)))
            except (TypeError, ValueError):
                wait_sec = 1.0
            time.sleep(wait_sec)
            continue

        raise ZernioApiError(
            str(err_obj.get("message") or f"Zernio API HTTP {status}"),
            status=status,
            code=err_obj.get("code"),
            type=err_obj.get("type"),
            param=err_obj.get("param"),
            request_id=err_obj.get("requestId") or resp_hdrs.get("x-request-id"),
            retryable=bool(err_obj.get("retryable")),
            doc_url=err_obj.get("docUrl"),
            details=err_obj.get("details"),
        )

    raise ZernioApiError("Exhausted Zernio request retries.", status=504, code="retry_exhausted")


def wait_for_job(
    job_id_or_location: str,
    *,
    timeout_sec: float = 300.0,
    interval_sec: float = 2.0,
    api_key: str | None = None,
    platform: str | None = None,
    account_id: str | None = None,
    vault_dir: Path | str | None = None,
) -> dict:
    """Poll Zernio v2 async job (`GET /v2/jobs/{jobId}`) until succeeded or failed."""
    raw = str(job_id_or_location or "").strip()
    job_id = raw.split("/")[-1] if "/" in raw else raw
    if not job_id:
        raise ValueError("Missing jobId for wait_for_job.")

    deadline = time.time() + float(timeout_sec)
    while time.time() < deadline:
        res = zernio_request(
            version="v2",
            method="GET",
            path=f"/jobs/{job_id}",
            api_key=api_key,
            platform=platform,
            account_id=account_id,
            vault_dir=vault_dir,
        )
        data = res.get("data") or {}
        st = data.get("status")
        if st in ("succeeded", "completed"):
            return data
        if st in ("failed", "error"):
            errs = data.get("errors") or []
            first = errs[0] if (isinstance(errs, list) and errs and isinstance(errs[0], dict)) else {}
            raise ZernioApiError(
                str(first.get("message") or data.get("error") or f"Zernio job {job_id} failed"),
                status=422,
                code=first.get("code") or "job_failed",
                details=errs or data,
            )
        time.sleep(float(interval_sec))

    raise ZernioApiError(
        f"Timed out polling Zernio job {job_id}",
        status=504,
        code="job_timeout",
        retryable=True,
    )


def _curl_put_upload(
    curl_bin: str,
    put_url: str,
    src: Path,
    mime: str,
    *,
    is_local: bool = False,
) -> tuple[int, str]:
    """Stream a file PUT via curl across IPv6/HTTP2 -> auto/HTTP2 -> HTTP/1.1 profiles."""
    profiles = [["--http1.1"]] if is_local else [["-6", "--http2"], ["--http2"], ["--http1.1"]]
    last_err = ""
    for proto_flags in profiles:
        cmd = [
            curl_bin, *proto_flags, "-sS",
            "--connect-timeout", "25",
            "--keepalive-time", "20",
            "--retry", "2",
            "--retry-delay", "5",
            "--retry-all-errors",
            "--max-time", "1200",
            "-o", os.devnull,
            "-w", "%{http_code}",
            "-H", "Expect:",
            "-H", f"Content-Type: {mime}",
            "-T", str(src),
            put_url,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        code_str = (res.stdout or "").strip()
        if res.returncode == 0 and code_str.isdigit():
            code = int(code_str)
            if 200 <= code < 300:
                return code, ""
            if 400 <= code < 500:
                return code, (res.stderr or "").strip()
            last_err = f"HTTP {code}"
        else:
            last_err = (res.stderr or "").strip() or f"curl rc={res.returncode}"
    return 0, last_err


def upload_local_media(
    *,
    file_path: str | Path,
    filename: str | None = None,
    content_type: str | None = None,
    api_key: str | None = None,
    platform: str | None = None,
    account_id: str | None = None,
    bypass_cache: bool = False,
    vault_dir: Path | str | None = None,
) -> dict:
    """Upload a local file cleanly via Zernio v2 3-step presign flow scoped per workspace API key."""
    if not file_path:
        raise ValueError("Missing local media file_path.")
    src = Path(file_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Local media file not found: {file_path}")
    st = src.stat()
    if not src.is_file() or st.st_size <= 0:
        raise ValueError(f"Media file is empty or invalid: {file_path}")
    if st.st_size > 5 * 1024 * 1024 * 1024:
        raise ValueError("Media file exceeds Zernio 5 GB presign limit.")

    resolved_key = str(
        api_key
        or resolve_zernio_api_key(platform=platform, account_id=account_id, vault_dir=vault_dir)
        or ""
    ).strip()
    key_scope = hashlib.sha256(resolved_key.encode("utf-8")).hexdigest()[:10] if resolved_key else "default"

    resolved_name = filename or src.name
    mime = content_type or infer_mime_type(src)
    cache_key = None if bypass_cache else _build_upload_cache_key(src, st, mime, key_scope=key_scope)
    if cache_key:
        cached = _read_cached_upload(cache_key)
        if cached:
            return {
                "uploadId": cached.get("uploadId"),
                "filename": cached.get("filename") or resolved_name,
                "contentType": cached.get("contentType") or mime,
                "sizeBytes": cached.get("sizeBytes") or st.st_size,
                "url": cached["url"],
                "cacheHit": True,
            }

    start_res = zernio_request(
        version="v2",
        method="POST",
        path="/media/uploads",
        body={
            "filename": resolved_name,
            "contentType": mime,
            "size": st.st_size,
        },
        api_key=resolved_key or api_key,
        platform=platform,
        account_id=account_id,
        vault_dir=vault_dir,
    )
    sdata = start_res.get("data") or {}
    upload_id = sdata.get("id")
    upload_url = sdata.get("uploadUrl")
    fallback_url = sdata.get("url")
    if not upload_id or not upload_url:
        raise ZernioApiError("Zernio /v2/media/uploads did not return id and uploadUrl.")

    safe_put_url = assert_safe_external_https_url(upload_url)
    # SECURITY: NEVER send Authorization Bearer token to external object-storage URL!
    put_host = (urlparse(safe_put_url).hostname or "").lower()
    is_local_put = put_host in ("127.0.0.1", "localhost", "::1")
    curl_bin = shutil.which("curl")
    put_status = 0
    last_exc: Exception | None = None
    last_curl_err = ""

    # Large external uploads (>1 MB) avoid Python http.client IPv4/CLAT stalls by preferring curl IPv6+HTTP/2 first.
    if curl_bin and not is_local_put and st.st_size >= 1_000_000:
        put_status, last_curl_err = _curl_put_upload(
            curl_bin, safe_put_url, src, mime, is_local=False
        )

    if not (200 <= put_status < 300) and not (400 <= put_status < 500):
        py_attempts = 1 if (curl_bin and not is_local_put) else 2
        for attempt in range(py_attempts):
            try:
                put_status, _, _ = _send_http_request(
                    safe_put_url,
                    method="PUT",
                    headers={
                        "Content-Type": mime,
                        "Content-Length": str(st.st_size),
                    },
                    file_stream_path=src,
                    timeout_sec=180.0,
                )
                if 200 <= put_status < 300:
                    last_exc = None
                    break
                if put_status < 500:
                    break
            except (OSError, http.client.HTTPException, TimeoutError) as exc:
                last_exc = exc
            if attempt + 1 < py_attempts:
                time.sleep(2.0)

    if not (200 <= put_status < 300) and curl_bin and (is_local_put or st.st_size < 1_000_000):
        put_status, last_curl_err = _curl_put_upload(
            curl_bin, safe_put_url, src, mime, is_local=is_local_put
        )
        if 200 <= put_status < 300:
            last_exc = None

    if put_status < 200 or put_status >= 300:
        detail = last_exc or last_curl_err
        if detail:
            raise ZernioApiError(
                f"Direct media PUT failed after retry + curl fallback: {detail}",
                status=502,
                code="media_put_failed",
            ) from (last_exc if isinstance(last_exc, BaseException) else None)
        raise ZernioApiError(
            f"Direct media PUT failed with HTTP {put_status}",
            status=put_status or 502,
            code="media_put_failed",
        )

    complete_res = zernio_request(
        version="v2",
        method="POST",
        path=f"/media/uploads/{upload_id}/complete",
        body={},
        api_key=resolved_key or api_key,
        platform=platform,
        account_id=account_id,
        vault_dir=vault_dir,
    )
    public_url = (complete_res.get("data") or {}).get("url") or fallback_url
    result = {
        "uploadId": upload_id,
        "filename": resolved_name,
        "contentType": mime,
        "sizeBytes": st.st_size,
        "url": public_url,
        "cacheHit": False,
    }
    if cache_key and public_url:
        _write_cached_upload(cache_key, result)
    return result
