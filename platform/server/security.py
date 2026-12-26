"""Request hardening, Play Integrity verification and the security event pipeline."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections import deque
from pathlib import Path
from typing import Any

import httpx

from . import config

ALLOWED_EVENTS = {
    "signature_mismatch",
    "debugger_attached",
    "rooted_device",
    "hook_framework",
    "emulator",
    "test_keys",
    "adb_enabled",
    "unofficial_installer",
    "pin_failure",
    "integrity_ok",
    "integrity_failed",
    "integrity_unconfigured",
    "integrity_unavailable",
    "integrity_request_failed",
    "integrity_nonce_unavailable",
    "integrity_verify_unreachable",
}
SEVERITIES = {"info", "low", "medium", "high", "critical"}
_EPHEMERAL_HASH_SECRET = secrets.token_hex(32)


class RateLimiter:
    """Small fixed-window limiter per client and bucket; enough to stop a single noisy caller."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def allow(self, key: str, limit: int, window: float) -> tuple[bool, int]:
        now = time.monotonic()
        async with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and now - bucket[0] >= window:
                bucket.popleft()
            if len(bucket) >= limit:
                retry = max(1, int(window - (now - bucket[0])))
                return False, retry
            bucket.append(now)
            if len(self._hits) > 10_000:
                for stale in [k for k, v in self._hits.items() if not v][:2_000]:
                    self._hits.pop(stale, None)
            return True, 0


LIMITER = RateLimiter()


def client_ip(request: Any) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64] or "unknown"
    client = getattr(request, "client", None)
    return str(getattr(client, "host", "unknown") or "unknown")[:64]


def bucket_for(path: str) -> tuple[str, int, float] | None:
    if not path.startswith("/api/"):
        return None
    if path.startswith("/api/v1/security/events"):
        return "security-events", 30, 60.0
    if path.startswith("/api/v1/security/"):
        return "security", 60, 60.0
    if path.startswith("/api/v1/telegram"):
        return "telegram-auth", 60, 60.0
    if path.startswith("/api/v1/deployments") or path.startswith("/api/v1/backend"):
        # The dashboard polls deployments every 2.5s while a build runs.
        return "deploy", 240, 60.0
    if path in {"/api/v1/token", "/api/v1/accounts"}:
        return "auth", 30, 60.0
    if path.startswith("/api/v1/mail"):
        return "mail", 240, 60.0
    return "api", 180, 60.0


def validate_event(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("event must be an object")
    kind = str(raw.get("kind") or "").strip()
    if kind not in ALLOWED_EVENTS:
        raise ValueError("unknown security event")
    severity = str(raw.get("severity") or "low").strip().lower()
    if severity not in SEVERITIES:
        severity = "low"
    detail = raw.get("detail")
    if not isinstance(detail, dict):
        detail = {}
    clean_detail = {
        str(key)[:48]: str(value)[:200]
        for key, value in list(detail.items())[:12]
        if re.fullmatch(r"[A-Za-z0-9_.-]{1,48}", str(key))
    }
    return {
        "kind": kind,
        "severity": severity,
        "version": str(raw.get("version") or "")[:32],
        "install_id": str(raw.get("installId") or raw.get("install_id") or "")[:64],
        "detail": clean_detail,
    }


def event_ip_hash(ip: str) -> str:
    secret = (config.SECURITY_HASH_SECRET or _EPHEMERAL_HASH_SECRET).encode()
    return hashlib.sha256(secret + ip.encode()).hexdigest()[:24]


def event_alert_text(event: dict[str, Any]) -> str:
    detail = json.dumps(event.get("detail") or {}, ensure_ascii=False)[:600]
    return (
        "🛡️ TempMail Pro security event\n"
        f"kind: {event.get('kind')}\n"
        f"severity: {event.get('severity')}\n"
        f"version: {event.get('version') or 'unknown'}\n"
        f"install: {event.get('install_id') or 'unknown'}\n"
        f"detail: {detail}"
    )


def telegram_credentials() -> tuple[str, list[str]]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    admins = os.environ.get("TELEGRAM_ADMIN_IDS", "").strip()
    if not token or not admins:
        env_file = Path(config.STATE_DIR) / "telegram.env"
        try:
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("TELEGRAM_BOT_TOKEN="):
                    token = line.split("=", 1)[1].strip()
                elif line.startswith("TELEGRAM_ADMIN_IDS="):
                    admins = line.split("=", 1)[1].strip()
        except OSError:
            pass
    ids = [item.strip() for item in re.split(r"[\s,]+", admins) if item.strip()]
    return token, ids


async def alert_event(event: dict[str, Any]) -> None:
    token, admins = telegram_credentials()
    if not token or not admins:
        return
    async with httpx.AsyncClient(timeout=5.0) as client:
        for chat_id in admins[:5]:
            try:
                await client.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": chat_id, "text": event_alert_text(event)},
                )
            except httpx.HTTPError:
                pass


class PlayIntegrity:
    """Server-side decode of a Play Integrity token through the Google REST API.

    The app can request a token only when a Cloud project number is compiled in.
    Without GOOGLE_APPLICATION_CREDENTIALS this endpoint reports configured=false;
    it never labels an unverifiable install as trusted.
    """

    API = "https://playintegrity.googleapis.com/v1/{package}:decodeIntegrityToken"
    SCOPE = "https://www.googleapis.com/auth/playintegrity"

    @property
    def configured(self) -> bool:
        return bool(config.PLAY_INTEGRITY_CLOUD_PROJECT and os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))

    async def verify(self, token: str, nonce: str) -> dict[str, Any]:
        if not self.configured:
            return {"configured": False, "trusted": False, "reason": "not_configured"}
        try:
            from google.auth.transport.requests import Request as GoogleRequest
            from google.oauth2 import service_account
        except ImportError:
            return {"configured": False, "trusted": False, "reason": "google_auth_missing"}
        try:
            credentials = service_account.Credentials.from_service_account_file(
                os.environ["GOOGLE_APPLICATION_CREDENTIALS"], scopes=[self.SCOPE]
            )
            await asyncio.to_thread(credentials.refresh, GoogleRequest())
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    self.API.format(package=config.PLAY_INTEGRITY_PACKAGE),
                    headers={"Authorization": f"Bearer {credentials.token}"},
                    json={"integrity_token": token},
                )
                response.raise_for_status()
                payload = response.json()
        except Exception as exc:  # noqa: BLE001 - any Google failure is an unknown verdict, not a pass
            return {"configured": True, "trusted": False, "reason": exc.__class__.__name__}
        return self._verdict(payload, nonce)

    def _verdict(self, payload: dict[str, Any], nonce: str) -> dict[str, Any]:
        external = payload.get("tokenPayloadExternal") or {}
        request = external.get("requestDetails") or {}
        app = external.get("appIntegrity") or {}
        device = external.get("deviceIntegrity") or {}
        app_verdict = str(app.get("appRecognitionVerdict") or "UNKNOWN")
        device_verdicts = device.get("deviceRecognitionVerdict") or []
        device_text = ",".join(str(value) for value in device_verdicts)
        trusted = (
            request.get("requestPackageName") == config.PLAY_INTEGRITY_PACKAGE
            and hmac.compare_digest(str(request.get("nonce") or ""), nonce)
            and app_verdict == "PLAY_RECOGNIZED"
            and "MEETS_DEVICE_INTEGRITY" in device_verdicts
        )
        return {
            "configured": True,
            "trusted": trusted,
            "appRecognitionVerdict": app_verdict,
            "deviceRecognitionVerdict": device_text,
            "requestPackageName": request.get("requestPackageName"),
            "timestampMillis": request.get("timestampMillis"),
        }


PLAY_INTEGRITY = PlayIntegrity()
