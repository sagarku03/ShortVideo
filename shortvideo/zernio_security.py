"""Encrypted credential vault, secret redaction, SSRF/host guards & webhook verification for Zernio v2/v1.

Stores API keys, default account/profile IDs, and webhook signing secrets outside any Git
repository in ``~/.config/shortvideo/secrets.enc.json`` (mode ``0600``, AES-256-GCM + scrypt).
Zero third-party crypto packages required (pure-Python NIST FIPS-197 + SP 800-38D + stdlib scrypt).
"""

from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import stat
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

# =========================================================================
# Pure-Python AES-256-GCM (FIPS-197 + NIST SP 800-38D) — zero external deps
# =========================================================================

_SBOX = (
    0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76,
    0xCA, 0x82, 0xC9, 0x7D, 0xFA, 0x59, 0x47, 0xF0, 0xAD, 0xD4, 0xA2, 0xAF, 0x9C, 0xA4, 0x72, 0xC0,
    0xB7, 0xFD, 0x93, 0x26, 0x36, 0x3F, 0xF7, 0xCC, 0x34, 0xA5, 0xE5, 0xF1, 0x71, 0xD8, 0x31, 0x15,
    0x04, 0xC7, 0x23, 0xC3, 0x18, 0x96, 0x05, 0x9A, 0x07, 0x12, 0x80, 0xE2, 0xEB, 0x27, 0xB2, 0x75,
    0x09, 0x83, 0x2C, 0x1A, 0x1B, 0x6E, 0x5A, 0xA0, 0x52, 0x3B, 0xD6, 0xB3, 0x29, 0xE3, 0x2F, 0x84,
    0x53, 0xD1, 0x00, 0xED, 0x20, 0xFC, 0xB1, 0x5B, 0x6A, 0xCB, 0xBE, 0x39, 0x4A, 0x4C, 0x58, 0xCF,
    0xD0, 0xEF, 0xAA, 0xFB, 0x43, 0x4D, 0x33, 0x85, 0x45, 0xF9, 0x02, 0x7F, 0x50, 0x3C, 0x9F, 0xA8,
    0x51, 0xA3, 0x40, 0x8F, 0x92, 0x9D, 0x38, 0xF5, 0xBC, 0xB6, 0xDA, 0x21, 0x10, 0xFF, 0xF3, 0xD2,
    0xCD, 0x0C, 0x13, 0xEC, 0x5F, 0x97, 0x44, 0x17, 0xC4, 0xA7, 0x7E, 0x3D, 0x64, 0x5D, 0x19, 0x73,
    0x60, 0x81, 0x4F, 0xDC, 0x22, 0x2A, 0x90, 0x88, 0x46, 0xEE, 0xB8, 0x14, 0xDE, 0x5E, 0x0B, 0xDB,
    0xE0, 0x32, 0x3A, 0x0A, 0x49, 0x06, 0x24, 0x5C, 0xC2, 0xD3, 0xAC, 0x62, 0x91, 0x95, 0xE4, 0x79,
    0xE7, 0xC8, 0x37, 0x6D, 0x8D, 0xD5, 0x4E, 0xA9, 0x6C, 0x56, 0xF4, 0xEA, 0x65, 0x7A, 0xAE, 0x08,
    0xBA, 0x78, 0x25, 0x2E, 0x1C, 0xA6, 0xB4, 0xC6, 0xE8, 0xDD, 0x74, 0x1F, 0x4B, 0xBD, 0x8B, 0x8A,
    0x70, 0x3E, 0xB5, 0x66, 0x48, 0x03, 0xF6, 0x0E, 0x61, 0x35, 0x57, 0xB9, 0x86, 0xC1, 0x1D, 0x9E,
    0xE1, 0xF8, 0x98, 0x11, 0x69, 0xD9, 0x8E, 0x94, 0x9B, 0x1E, 0x87, 0xE9, 0xCE, 0x55, 0x28, 0xDF,
    0x8C, 0xA1, 0x89, 0x0D, 0xBF, 0xE6, 0x42, 0x68, 0x41, 0x99, 0x2D, 0x0F, 0xB0, 0x54, 0xBB, 0x16,
)
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _xtime(a: int) -> int:
    return ((a << 1) ^ 0x1B) & 0xFF if (a & 0x80) else ((a << 1) & 0xFF)


def _aes256_key_expansion(key: bytes) -> list[list[int]]:
    if len(key) != 32:
        raise ValueError("AES-256 requires a 32-byte key.")
    nk, nr = 8, 14
    w: list[int] = [int.from_bytes(key[4 * i : 4 * i + 4], "big") for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        temp = w[i - 1]
        if i % nk == 0:
            rot = ((temp << 8) | (temp >> 24)) & 0xFFFFFFFF
            sub = (
                (_SBOX[(rot >> 24) & 0xFF] << 24)
                | (_SBOX[(rot >> 16) & 0xFF] << 16)
                | (_SBOX[(rot >> 8) & 0xFF] << 8)
                | _SBOX[rot & 0xFF]
            )
            temp = sub ^ (_RCON[(i // nk) - 1] << 24)
        elif i % nk == 4:
            temp = (
                (_SBOX[(temp >> 24) & 0xFF] << 24)
                | (_SBOX[(temp >> 16) & 0xFF] << 16)
                | (_SBOX[(temp >> 8) & 0xFF] << 8)
                | _SBOX[temp & 0xFF]
            )
        w.append(w[i - nk] ^ temp)

    round_keys: list[list[int]] = []
    for r in range(nr + 1):
        rk = []
        for c in range(4):
            word = w[4 * r + c]
            rk.extend(((word >> 24) & 0xFF, (word >> 16) & 0xFF, (word >> 8) & 0xFF, word & 0xFF))
        round_keys.append(rk)
    return round_keys


def _aes256_encrypt_block(block16: bytes, round_keys: list[list[int]]) -> bytes:
    s = [block16[i] ^ round_keys[0][i] for i in range(16)]
    for r in range(1, 15):
        # SubBytes
        s = [_SBOX[b] for b in s]
        # ShiftRows (column-major 4x4 state)
        s = [
            s[0], s[5], s[10], s[15],
            s[4], s[9], s[14], s[3],
            s[8], s[13], s[2], s[7],
            s[12], s[1], s[6], s[11],
        ]
        # MixColumns (skip on final round 14)
        if r < 14:
            ns = [0] * 16
            for c in range(4):
                i = 4 * c
                a0, a1, a2, a3 = s[i], s[i + 1], s[i + 2], s[i + 3]
                t = a0 ^ a1 ^ a2 ^ a3
                ns[i] = a0 ^ t ^ _xtime(a0 ^ a1)
                ns[i + 1] = a1 ^ t ^ _xtime(a1 ^ a2)
                ns[i + 2] = a2 ^ t ^ _xtime(a2 ^ a3)
                ns[i + 3] = a3 ^ t ^ _xtime(a3 ^ a0)
            s = ns
        rk = round_keys[r]
        s = [s[i] ^ rk[i] for i in range(16)]
    return bytes(s)


def _gf128_mul(x: int, y: int) -> int:
    z = 0
    v = y
    r_const = 0xE1 << 120
    for i in range(127, -1, -1):
        if (x >> i) & 1:
            z ^= v
        lsb = v & 1
        v >>= 1
        if lsb:
            v ^= r_const
    return z


def _ghash(h_int: int, aad: bytes, ciphertext: bytes) -> bytes:
    def _pad16(b: bytes) -> bytes:
        rem = len(b) % 16
        return b if rem == 0 else b + b"\x00" * (16 - rem)

    stream = (
        _pad16(aad)
        + _pad16(ciphertext)
        + (len(aad) * 8).to_bytes(8, "big")
        + (len(ciphertext) * 8).to_bytes(8, "big")
    )
    y = 0
    for off in range(0, len(stream), 16):
        blk = int.from_bytes(stream[off : off + 16], "big")
        y = _gf128_mul(y ^ blk, h_int)
    return y.to_bytes(16, "big")


def _gcm_j0(h_int: int, iv: bytes) -> bytes:
    if len(iv) == 12:
        return iv + b"\x00\x00\x00\x01"
    return _ghash(h_int, b"", iv)


def _gcm_gctr(round_keys: list[list[int]], icb: bytes, data: bytes) -> bytes:
    if not data:
        return b""
    out = bytearray()
    prefix = icb[:12]
    ctr = int.from_bytes(icb[12:], "big")
    for off in range(0, len(data), 16):
        cb = prefix + (ctr & 0xFFFFFFFF).to_bytes(4, "big")
        ks = _aes256_encrypt_block(cb, round_keys)
        chunk = data[off : off + 16]
        out.extend(a ^ b for a, b in zip(chunk, ks))
        ctr = (ctr + 1) & 0xFFFFFFFF
    return bytes(out)


def _inc32(block16: bytes) -> bytes:
    ctr = (int.from_bytes(block16[12:], "big") + 1) & 0xFFFFFFFF
    return block16[:12] + ctr.to_bytes(4, "big")


def aes_256_gcm_encrypt(key: bytes, iv: bytes, plaintext: bytes, aad: bytes = b"") -> tuple[bytes, bytes]:
    """Encrypt plaintext under AES-256-GCM and return (ciphertext, 16-byte auth tag)."""
    rk = _aes256_key_expansion(key)
    h_int = int.from_bytes(_aes256_encrypt_block(b"\x00" * 16, rk), "big")
    j0 = _gcm_j0(h_int, iv)
    ciphertext = _gcm_gctr(rk, _inc32(j0), plaintext)
    s_tag = _ghash(h_int, aad, ciphertext)
    ej0 = _aes256_encrypt_block(j0, rk)
    tag = bytes(a ^ b for a, b in zip(ej0, s_tag))
    return ciphertext, tag


def aes_256_gcm_decrypt(key: bytes, iv: bytes, ciphertext: bytes, tag: bytes, aad: bytes = b"") -> bytes:
    """Verify AES-256-GCM authentication tag in constant time and return plaintext."""
    if len(tag) != 16:
        raise ValueError("Invalid AES-GCM auth tag length.")
    rk = _aes256_key_expansion(key)
    h_int = int.from_bytes(_aes256_encrypt_block(b"\x00" * 16, rk), "big")
    j0 = _gcm_j0(h_int, iv)
    s_tag = _ghash(h_int, aad, ciphertext)
    ej0 = _aes256_encrypt_block(j0, rk)
    expected_tag = bytes(a ^ b for a, b in zip(ej0, s_tag))
    if not hmac.compare_digest(expected_tag, tag):
        raise ValueError("AES-256-GCM authentication tag mismatch.")
    return _gcm_gctr(rk, _inc32(j0), ciphertext)


# =========================================================================
# Encrypted Vault (~/.config/shortvideo/secrets.enc.json) & Redaction
# =========================================================================

DEFAULT_VAULT_DIR = Path.home() / ".config" / "shortvideo"
DEFAULT_KEY_DIR = Path.home() / ".local" / "share" / "shortvideo"

_KNOWN_SECRETS: set[str] = set()
_SENSITIVE_FIELD_RE = re.compile(
    r"^(api_?key|access_?token|authorization|secret|webhook_?secret|password|token|ig_?access_?token)$",
    re.IGNORECASE,
)


def _resolve_vault_dir(vault_dir: Path | str | None = None) -> Path:
    if vault_dir is not None:
        return Path(vault_dir).expanduser().resolve()
    env_dir = os.environ.get("SHORTVIDEO_VAULT_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return DEFAULT_VAULT_DIR.resolve()


def _get_vault_paths(vault_dir: Path | str | None = None) -> dict[str, Path]:
    vdir = _resolve_vault_dir(vault_dir)
    if vault_dir is not None or os.environ.get("SHORTVIDEO_VAULT_DIR", "").strip():
        kdir = vdir / ".keystore"
    else:
        kdir = DEFAULT_KEY_DIR.resolve()
    return {
        "dir": vdir,
        "vault_file": vdir / "secrets.enc.json",
        "salt_file": vdir / "vault.salt",
        "device_key_file": kdir / ".device.key",
    }


def register_known_secret(secret: str | None) -> None:
    """Register a runtime secret so it is scrubbed from all logs, errors, and tool outputs."""
    if not isinstance(secret, str):
        return
    trimmed = secret.strip()
    if len(trimmed) >= 6:
        _KNOWN_SECRETS.add(trimmed)


def mask_secret(secret: str | None) -> str | None:
    """Return a masked preview (e.g. 'zn_****ab12'); never exposes the full secret."""
    if not isinstance(secret, str):
        return None
    s = secret.strip()
    if not s:
        return None
    if len(s) <= 8:
        return "****"
    prefix = s[: s.index("_") + 1] if ("_" in s and s.index("_") <= 6) else s[:2]
    return f"{prefix}****{s[-4:]}"


def redact_secrets(value: Any, _seen: set[int] | None = None) -> Any:
    """Recursively scrub known secrets, Bearer tokens, webhook secrets & signed R2 URL signatures."""
    if value is None:
        return None
    if isinstance(value, str):
        out = value
        for s in sorted(_KNOWN_SECRETS, key=len, reverse=True):
            if s in out:
                out = out.replace(s, "[REDACTED_SECRET]")
            enc = quote(s, safe="")
            if enc != s and enc in out:
                out = out.replace(enc, "[REDACTED_SECRET]")
        out = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-+/=]{8,}", r"\1[REDACTED]", out, flags=re.I)
        out = re.sub(r"\bwhsec_[A-Za-z0-9+/=_-]{6,}", "whsec_[REDACTED]", out, flags=re.I)
        out = re.sub(r"\b(?:zn|zm|live|sk)_[A-Za-z0-9._\-]{8,}", "[REDACTED_API_KEY]", out, flags=re.I)
        out = re.sub(r"\bEAAG[A-Za-z0-9]{10,}\b", "[REDACTED_META_TOKEN]", out)
        out = re.sub(r"(access_token=)[^&\s\"'`]+", r"\1[REDACTED]", out, flags=re.I)
        out = re.sub(r"(X-Amz-Signature=)[A-Za-z0-9]+", r"\1[REDACTED]", out, flags=re.I)
        return out
    if isinstance(value, BaseException):
        return redact_secrets(str(value))
    if _seen is None:
        _seen = set()
    if isinstance(value, list):
        oid = id(value)
        if oid in _seen:
            return "[Circular]"
        _seen.add(oid)
        return [redact_secrets(v, _seen) for v in value]
    if isinstance(value, dict):
        oid = id(value)
        if oid in _seen:
            return "[Circular]"
        _seen.add(oid)
        cleaned: dict[Any, Any] = {}
        for k, v in value.items():
            if isinstance(k, str) and _SENSITIVE_FIELD_RE.match(k) and isinstance(v, str):
                cleaned[k] = mask_secret(v) or "[REDACTED]"
            else:
                cleaned[k] = redact_secrets(v, _seen)
        return cleaned
    return value


def _ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def assert_outside_git_repo(target_dir: Path | str) -> None:
    """Refuse to read or write an encrypted secret vault inside a Git repository."""
    cur = Path(target_dir).resolve()
    for _ in range(8):
        if (cur / ".git").exists():
            raise RuntimeError(f"Security refusal: credential vault must NEVER sit inside a git repository ({cur}).")
        if cur.parent == cur:
            break
        cur = cur.parent


def _ensure_secret_hex(file_path: Path) -> str:
    _ensure_private_dir(file_path.parent)
    if file_path.exists():
        try:
            os.chmod(file_path, 0o600)
        except OSError:
            pass
        existing = file_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    token_hex = secrets.token_hex(32)
    file_path.write_text(f"{token_hex}\n", encoding="utf-8")
    try:
        os.chmod(file_path, 0o600)
    except OSError:
        pass
    return token_hex


def _derive_vault_keys(salt_file: Path, device_key_file: Path) -> list[bytes]:
    salt_hex = _ensure_secret_hex(salt_file)
    salt_bytes = f"shortvideo:{salt_hex}".encode("utf-8")
    master_override = os.environ.get("SHORTVIDEO_MASTER_KEY", "").strip()
    if master_override:
        return [hashlib.scrypt(master_override.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=32)]

    try:
        uname = getpass.getuser() or "android"
    except Exception:
        uname = os.environ.get("USER") or "android"
    device_secret = _ensure_secret_hex(device_key_file)
    candidates = [f"{uname}:{device_secret}:shortvideo-vault-v1"]
    homes = list(
        dict.fromkeys(
            h for h in (str(Path.home()), os.environ.get("HOME", ""), "/data/data/ai.antigem/files/home", "/data/user/0/ai.antigem/files/home") if h
        )
    )
    for h in homes:
        candidates.append(f"{h}:{uname}:{device_secret}:shortvideo-vault-v1")
    return [hashlib.scrypt(base.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=32) for base in candidates]


def read_encrypted_vault(vault_dir: Path | str | None = None) -> dict:
    """Decrypt and return the vault dictionary (or {} if not yet created)."""
    paths = _get_vault_paths(vault_dir)
    vfile = paths["vault_file"]
    if not vfile.exists():
        return {}
    assert_outside_git_repo(paths["dir"])
    try:
        os.chmod(vfile, 0o600)
    except OSError:
        pass
    raw = json.loads(vfile.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("alg") != "aes-256-gcm" or not all(raw.get(k) for k in ("iv", "tag", "ciphertext")):
        raise ValueError("Corrupt encrypted credential vault format.")
    iv = base64.b64decode(raw["iv"])
    tag = base64.b64decode(raw["tag"])
    ciphertext = base64.b64decode(raw["ciphertext"])

    keys = _derive_vault_keys(paths["salt_file"], paths["device_key_file"])
    last_err: Exception | None = None
    for k in keys:
        try:
            plain = aes_256_gcm_decrypt(k, iv, ciphertext, tag)
            obj = json.loads(plain.decode("utf-8"))
            return obj if isinstance(obj, dict) else {}
        except Exception as exc:
            last_err = exc
    raise last_err or RuntimeError("Unable to decrypt ShortVideo credential vault.")


def write_encrypted_vault(data: dict, vault_dir: Path | str | None = None) -> Path:
    """Encrypt and save vault atomically outside any Git repo with mode 0600."""
    paths = _get_vault_paths(vault_dir)
    assert_outside_git_repo(paths["dir"])
    assert_outside_git_repo(paths["device_key_file"].parent)
    _ensure_private_dir(paths["dir"])
    key = _derive_vault_keys(paths["salt_file"], paths["device_key_file"])[0]
    iv = secrets.token_bytes(12)
    plain = json.dumps(data, ensure_ascii=False).encode("utf-8")
    ciphertext, tag = aes_256_gcm_encrypt(key, iv, plain)
    payload = {
        "v": 1,
        "alg": "aes-256-gcm",
        "iv": base64.b64encode(iv).decode("ascii"),
        "tag": base64.b64encode(tag).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "updatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    tmp_file = paths["dir"] / f".{paths['vault_file'].name}.tmp"
    tmp_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp_file, 0o600)
    except OSError:
        pass
    os.replace(tmp_file, paths["vault_file"])
    try:
        os.chmod(paths["vault_file"], 0o600)
    except OSError:
        pass
    return paths["vault_file"]


def save_secure_credentials(
    *,
    zernio_api_key: str | None = None,
    zernio_platform_api_keys: dict[str, str] | None = None,
    zernio_default_account_id: str | None = None,
    zernio_default_profile_id: str | None = None,
    zernio_webhook_secret: str | None = None,
    zernio_default_accounts: dict[str, str] | None = None,
    zernio_default_profiles: dict[str, str] | None = None,
    ig_user_id: str | None = None,
    ig_access_token: str | None = None,
    vault_dir: Path | str | None = None,
) -> dict:
    """Encrypt & store Zernio credentials (including optional per-platform workspace API keys) outside Git (0600)."""
    current = read_encrypted_vault(vault_dir)
    next_data = dict(current)

    if zernio_api_key is not None and str(zernio_api_key).strip():
        next_data["zernioApiKey"] = str(zernio_api_key).strip()
        register_known_secret(next_data["zernioApiKey"])
    if isinstance(zernio_platform_api_keys, dict):
        merged_keys = dict(next_data.get("zernioPlatformApiKeys") or {})
        for plat, pkey in zernio_platform_api_keys.items():
            p_name = str(plat or "").strip().lower()
            if not p_name:
                continue
            val = str(pkey or "").strip()
            if val:
                merged_keys[p_name] = val
                register_known_secret(val)
            else:
                merged_keys.pop(p_name, None)
        next_data["zernioPlatformApiKeys"] = merged_keys
    if zernio_default_account_id is not None:
        next_data["zernioDefaultAccountId"] = str(zernio_default_account_id).strip() or None
    if zernio_default_profile_id is not None:
        next_data["zernioDefaultProfileId"] = str(zernio_default_profile_id).strip() or None
    if zernio_webhook_secret is not None and str(zernio_webhook_secret).strip():
        next_data["zernioWebhookSecret"] = str(zernio_webhook_secret).strip()
        register_known_secret(next_data["zernioWebhookSecret"])
    if isinstance(zernio_default_accounts, dict):
        merged_map = dict(next_data.get("zernioDefaultAccounts") or {})
        for plat, aid in zernio_default_accounts.items():
            p_key = str(plat or "").strip().lower()
            if not p_key:
                continue
            if aid and str(aid).strip():
                merged_map[p_key] = str(aid).strip()
            else:
                merged_map.pop(p_key, None)
        next_data["zernioDefaultAccounts"] = merged_map
        if not next_data.get("zernioDefaultAccountId") and merged_map.get("instagram"):
            next_data["zernioDefaultAccountId"] = merged_map["instagram"]
    if isinstance(zernio_default_profiles, dict):
        merged_prof = dict(next_data.get("zernioDefaultProfiles") or {})
        for plat, pid in zernio_default_profiles.items():
            p_key = str(plat or "").strip().lower()
            if not p_key:
                continue
            if pid and str(pid).strip():
                merged_prof[p_key] = str(pid).strip()
            else:
                merged_prof.pop(p_key, None)
        next_data["zernioDefaultProfiles"] = merged_prof
        if not next_data.get("zernioDefaultProfileId"):
            first_prof = merged_prof.get("instagram") or next(iter(merged_prof.values()), None)
            if first_prof:
                next_data["zernioDefaultProfileId"] = first_prof
    if ig_user_id is not None:
        next_data["igUserId"] = str(ig_user_id).strip() or None
    if ig_access_token is not None and str(ig_access_token).strip():
        next_data["igAccessToken"] = str(ig_access_token).strip()
        register_known_secret(next_data["igAccessToken"])

    vfile = write_encrypted_vault(next_data, vault_dir)
    return {
        "saved": True,
        "encryption": "aes-256-gcm",
        "permissions": "0600",
        "vaultOutsideRepo": "/ShortVideo/" not in str(vfile),
        "vaultPath": str(vfile),
        "zernioConfigured": bool(next_data.get("zernioApiKey") or next_data.get("zernioPlatformApiKeys")),
        "zernioKeyMask": mask_secret(next_data.get("zernioApiKey")),
        "platformApiKeyMasks": {
            p: mask_secret(k) for p, k in (next_data.get("zernioPlatformApiKeys") or {}).items()
        },
        "defaultAccountId": next_data.get("zernioDefaultAccountId") or None,
        "defaultProfileId": next_data.get("zernioDefaultProfileId") or None,
        "defaultAccounts": dict(next_data.get("zernioDefaultAccounts") or {}),
        "defaultProfiles": dict(next_data.get("zernioDefaultProfiles") or {}),
        "webhookSecretMask": mask_secret(next_data.get("zernioWebhookSecret")),
        "metaConfigured": bool(next_data.get("igUserId") and next_data.get("igAccessToken")),
        "metaTokenMask": mask_secret(next_data.get("igAccessToken")),
    }


def clear_secure_credentials(vault_dir: Path | str | None = None) -> dict:
    """Delete encrypted secrets vault file."""
    paths = _get_vault_paths(vault_dir)
    if paths["vault_file"].exists():
        paths["vault_file"].unlink()
    return {"cleared": True, "zernioConfigured": False, "metaConfigured": False}


def resolve_zernio_credentials(vault_dir: Path | str | None = None) -> dict:
    """Resolve Zernio API key, default account/profile IDs & webhook secret (env -> ~/.bashrc -> vault)."""
    from .word_timing_sync import resolve_env_secret

    vault: dict = {}
    try:
        vault = read_encrypted_vault(vault_dir)
    except Exception:
        vault = {}

    env_key = resolve_env_secret("ZERNIO_API_KEY") or None
    vault_key = str(vault.get("zernioApiKey") or "").strip() or None
    api_key = env_key or vault_key
    if api_key:
        register_known_secret(api_key)

    webhook_secret = resolve_env_secret("ZERNIO_WEBHOOK_SECRET") or str(vault.get("zernioWebhookSecret") or "").strip() or None
    if webhook_secret:
        register_known_secret(webhook_secret)

    platform_keys: dict[str, str] = {}
    for p, pk in (vault.get("zernioPlatformApiKeys") or {}).items():
        p_norm = str(p or "").strip().lower()
        k_norm = str(pk or "").strip()
        if p_norm and k_norm:
            platform_keys[p_norm] = k_norm
            register_known_secret(k_norm)
    for plat_env in ("INSTAGRAM", "YOUTUBE", "FACEBOOK"):
        env_pk = resolve_env_secret(f"ZERNIO_API_KEY_{plat_env}") or None
        if env_pk:
            platform_keys[plat_env.lower()] = env_pk
            register_known_secret(env_pk)

    acct_map = dict(vault.get("zernioDefaultAccounts") or {})
    prof_map = dict(vault.get("zernioDefaultProfiles") or {})
    default_acc = (
        resolve_env_secret("ZERNIO_ACCOUNT_ID")
        or str(vault.get("zernioDefaultAccountId") or "").strip()
        or acct_map.get("instagram")
        or next(iter(acct_map.values()), None)
        or None
    )
    default_prof = (
        resolve_env_secret("ZERNIO_PROFILE_ID")
        or str(vault.get("zernioDefaultProfileId") or "").strip()
        or prof_map.get("instagram")
        or next(iter(prof_map.values()), None)
        or None
    )

    return {
        "apiKey": api_key,
        "platformApiKeys": platform_keys,
        "source": "env" if env_key else ("encrypted_vault" if (vault_key or platform_keys) else "none"),
        "defaultAccountId": default_acc,
        "defaultProfileId": default_prof,
        "defaultAccounts": acct_map,
        "defaultProfiles": prof_map,
        "webhookSecret": webhook_secret,
    }


def resolve_zernio_api_key(
    *,
    platform: str | None = None,
    account_id: str | None = None,
    vault_dir: Path | str | None = None,
) -> str | None:
    """Resolve the exact Zernio API key for a platform/account workspace (falls back to primary key)."""
    creds = resolve_zernio_credentials(vault_dir)
    pkeys = creds.get("platformApiKeys") or {}
    acct_map = creds.get("defaultAccounts") or {}

    if platform:
        pl = str(platform).strip().lower()
        if pkeys.get(pl):
            return pkeys[pl]

    if account_id:
        aid = str(account_id).strip()
        for pl, mapped_aid in acct_map.items():
            if mapped_aid == aid and pkeys.get(pl):
                return pkeys[pl]

    return creds.get("apiKey") or next(iter(pkeys.values()), None)


def resolve_meta_credentials(
    ig_user_id: str | None = None,
    access_token: str | None = None,
    vault_dir: Path | str | None = None,
) -> dict:
    """Resolve optional Meta Graph API credentials from args, env, or encrypted vault."""
    from .word_timing_sync import resolve_env_secret

    vault: dict = {}
    try:
        vault = read_encrypted_vault(vault_dir)
    except Exception:
        vault = {}

    env_uid = resolve_env_secret("IG_USER_ID") or None
    env_tok = resolve_env_secret("IG_ACCESS_TOKEN") or None
    resolved_user = (ig_user_id or env_uid or str(vault.get("igUserId") or "").strip() or None)
    resolved_token = (access_token or env_tok or str(vault.get("igAccessToken") or "").strip() or None)
    if resolved_token:
        register_known_secret(resolved_token)

    src = "none"
    if ig_user_id and access_token:
        src = "explicit_param"
    elif env_uid and env_tok:
        src = "env"
    elif vault.get("igUserId") and vault.get("igAccessToken"):
        src = "encrypted_vault"

    return {"igUserId": resolved_user, "accessToken": resolved_token, "source": src}


def get_credential_security_status(repo_dir: Path | str | None = None, vault_dir: Path | str | None = None) -> dict:
    """Audit encrypted vault permissions & status without exposing plaintext secrets."""
    z = resolve_zernio_credentials(vault_dir)
    m = resolve_meta_credentials(vault_dir=vault_dir)
    paths = _get_vault_paths(vault_dir)

    dir_perms = None
    file_perms = None
    try:
        if paths["dir"].exists():
            dir_perms = f"0{oct(stat.S_IMODE(paths['dir'].stat().st_mode))[2:]}"
        if paths["vault_file"].exists():
            file_perms = f"0{oct(stat.S_IMODE(paths['vault_file'].stat().st_mode))[2:]}"
    except OSError:
        pass

    gitignore_ok = False
    rdir = Path(repo_dir) if repo_dir else Path(__file__).resolve().parent.parent
    gi_file = rdir / ".gitignore"
    if gi_file.exists():
        gi_txt = gi_file.read_text(encoding="utf-8", errors="ignore")
        gitignore_ok = bool(re.search(r"\*secrets\*\.json", gi_txt) and re.search(r"\.env", gi_txt))

    return {
        "zernio": {
            "configured": bool(z["apiKey"] or z.get("platformApiKeys")),
            "source": z["source"],
            "keyMask": mask_secret(z["apiKey"]),
            "platformApiKeys": {
                p: {"configured": True, "keyMask": mask_secret(k)}
                for p, k in (z.get("platformApiKeys") or {}).items()
            },
            "multiWorkspaceEnabled": bool(z.get("platformApiKeys")),
            "defaultAccountId": z["defaultAccountId"],
            "defaultProfileId": z["defaultProfileId"],
            "defaultAccounts": z["defaultAccounts"],
            "defaultProfiles": z["defaultProfiles"],
            "hasWebhookSecret": bool(z["webhookSecret"]),
            "webhookSecretMask": mask_secret(z["webhookSecret"]),
        },
        "metaGraphApi": {
            "configured": bool(m["igUserId"] and m["accessToken"]),
            "source": m["source"],
            "igUserIdMask": mask_secret(m["igUserId"]),
            "tokenMask": mask_secret(m["accessToken"]),
        },
        "vaultSecurity": {
            "encryption": "aes-256-gcm + scrypt",
            "vaultOutsideRepo": True,
            "vaultPath": str(paths["vault_file"]),
            "dirPermissions": dir_perms or "not_created",
            "filePermissions": file_perms or "not_created",
            "gitignoreSecretRules": gitignore_ok,
        },
    }


def assert_safe_zernio_auth_url(url_str: str) -> str:
    """Enforce that Bearer tokens are ONLY sent over HTTPS to official Zernio API hosts (or ZERNIO_TEST_ORIGIN)."""
    u = urlparse(str(url_str))
    origin = f"{u.scheme}://{u.netloc}"
    test_origin = os.environ.get("ZERNIO_TEST_ORIGIN", "").strip().rstrip("/")
    if test_origin and origin == test_origin:
        return str(url_str)
    if u.scheme.lower() != "https":
        raise ValueError(f"Refused insecure Zernio request scheme: {u.scheme}")
    host = (u.hostname or "").lower()
    if host not in ("api.zernio.com", "zernio.com") and not host.endswith(".zernio.com"):
        raise ValueError(f"Blocked sending Zernio API credentials to untrusted host: {host}")
    return str(url_str)


def assert_safe_external_https_url(url_str: str) -> str:
    """Validate presigned storage/media URLs against private/loopback SSRF before uploading."""
    u = urlparse(str(url_str))
    origin = f"{u.scheme}://{u.netloc}"
    test_origin = os.environ.get("ZERNIO_TEST_ORIGIN", "").strip().rstrip("/")
    if test_origin and origin == test_origin:
        return str(url_str)
    if u.scheme.lower() != "https":
        raise ValueError(f"Refused non-HTTPS external URL: {u.scheme}")
    host = (u.hostname or "").lower()
    if not host or host in ("localhost", "localhost.localdomain"):
        raise ValueError(f"Blocked private/loopback upload host: {host}")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Blocked private/loopback upload host: {host}")
    except ValueError as exc:
        if "Blocked private/loopback" in str(exc):
            raise
    return str(url_str)


def verify_zernio_webhook_signature(
    *,
    headers: dict[str, Any] | None = None,
    raw_body: bytes | str = "",
    secret: str | None = None,
    max_skew_seconds: int = 300,
    now_unix_sec: int | None = None,
    vault_dir: Path | str | None = None,
) -> dict:
    """Verify Standard Webhooks v2 (webhook-id/timestamp/signature) or legacy v1 X-Zernio-Signature."""
    resolved = secret or resolve_zernio_credentials(vault_dir)["webhookSecret"]
    if not resolved:
        return {"valid": False, "reason": "webhook_secret_missing"}
    register_known_secret(resolved)

    norm_headers: dict[str, str] = {}
    for k, v in (headers or {}).items():
        val = v[0] if isinstance(v, list) and v else v
        norm_headers[str(k).lower()] = str(val or "")

    body_str = raw_body.decode("utf-8", "replace") if isinstance(raw_body, (bytes, bytearray)) else str(raw_body or "")
    now_sec = int(time.time()) if now_unix_sec is None else int(now_unix_sec)

    msg_id = norm_headers.get("webhook-id")
    ts_raw = norm_headers.get("webhook-timestamp")
    sig_header = norm_headers.get("webhook-signature")
    if msg_id and ts_raw and sig_header:
        try:
            ts_val = int(float(ts_raw))
        except ValueError:
            return {"valid": False, "reason": "timestamp_out_of_window"}
        if abs(now_sec - ts_val) > max_skew_seconds:
            return {"valid": False, "reason": "timestamp_out_of_window"}

        hmac_key = base64.b64decode(resolved[6:]) if resolved.startswith("whsec_") else resolved.encode("utf-8")
        expected = hmac.new(hmac_key, f"{msg_id}.{ts_raw}.{body_str}".encode("utf-8"), hashlib.sha256).digest()
        matched = False
        for part in sig_header.split():
            if not part.startswith("v1,"):
                continue
            try:
                received = base64.b64decode(part[3:])
            except Exception:
                continue
            if len(received) == len(expected) and hmac.compare_digest(received, expected):
                matched = True
                break
        return {"valid": matched, "version": "v2", "reason": "ok" if matched else "signature_mismatch"}

    legacy_sig = norm_headers.get("x-zernio-signature")
    if legacy_sig:
        expected_hex = hmac.new(resolved.encode("utf-8"), body_str.encode("utf-8"), hashlib.sha256).hexdigest()
        rec_hex = re.sub(r"^sha256=", "", legacy_sig.strip())
        matched = len(expected_hex) == len(rec_hex) and hmac.compare_digest(expected_hex, rec_hex)
        return {"valid": matched, "version": "v1", "reason": "ok" if matched else "signature_mismatch"}

    return {"valid": False, "reason": "missing_signature_headers"}
