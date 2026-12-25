"""Shared parsing helpers for the provider adapters."""
from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from .base import Message, ProviderError

USER_AGENT = "TempMailPro/2.0 (+https://github.com/write2mustaf-cpu/tempmail-pro)"


def _iso(value: Any) -> str:
    if not value:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 10_000_000_000 else value
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (OverflowError, OSError, ValueError):
            return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        try:
            parsed = parsedate_to_datetime(text)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (TypeError, ValueError, OverflowError):
            return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _html_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", html or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _sender(raw: str | dict[str, Any] | None) -> tuple[str, str]:
    if isinstance(raw, dict):
        return str(raw.get("name") or ""), str(raw.get("address") or raw.get("email") or "")
    value = str(raw or "").strip()
    match = re.match(r"^\s*\"?([^\"<]+)\"?\s*<([^>]+)>\s*$", value)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return "", value


def _message_id(*parts: Any) -> str:
    seed = "|".join(str(part or "") for part in parts)
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]


def _error(provider: str, response: httpx.Response, *, permanent_codes: set[int] | None = None) -> ProviderError:
    status = response.status_code
    permanent_codes = permanent_codes or {400, 401, 403, 404, 422}
    try:
        payload = response.json()
    except ValueError:
        payload = response.text[:300]
    message = ""
    if isinstance(payload, dict):
        message = str(
            payload.get("message")
            or payload.get("error")
            or payload.get("detail")
            or payload.get("error_description")
            or payload
        )
    else:
        message = str(payload)
    retry_after = None
    header = response.headers.get("retry-after")
    if header:
        try:
            retry_after = float(header)
        except ValueError:
            retry_after = None
    return ProviderError(
        f"{provider} HTTP {status}: {message[:240]}",
        provider=provider,
        status=status,
        permanent=status in permanent_codes,
        retryable=status in {408, 425, 429} or status >= 500,
        retry_after=retry_after,
    )


def _reversed_json(payload: Any) -> Any:
    """Decode the reversed-base64 envelope used by the 1Time Mail servers."""
    if not isinstance(payload, dict):
        return payload
    data = payload.get("data")
    if not isinstance(data, str) or not data:
        return payload
    try:
        raw = base64.urlsafe_b64decode(data[::-1] + "=" * (-len(data) % 4))
        return json.loads(raw.decode())
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return payload


def _one_time_payload(provider: str, payload: Any) -> Any:
    if isinstance(payload, dict) and payload.get("success") is False:
        raise ProviderError(
            str(payload.get("message") or payload.get("error") or "provider rejected the request"),
            provider=provider,
            status=400,
            permanent=True,
        )
    return payload


def _recipient(value: Any) -> str:
    if isinstance(value, list) and value:
        value = value[0]
    if isinstance(value, dict):
        return str(value.get("address") or value.get("email") or "")
    return str(value or "")


def _attachments(value: Any) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            size = int(item.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        result.append(
            {
                "id": str(item.get("id") or item.get("attachmentId") or ""),
                "name": str(item.get("name") or item.get("filename") or item.get("file_name") or "attachment"),
                "size": size,
                "url": str(item.get("url") or item.get("download_url") or ""),
            }
        )
    return result


def _parse_message(item: Any, provider: str, fallback_id: str = "") -> Message:
    if not isinstance(item, dict):
        raise ProviderError("provider returned an invalid message", provider=provider, permanent=True)
    if item.get("success") is False or item.get("code") in {101, 404}:
        raise ProviderError(
            str(item.get("message") or item.get("error") or "message not found"),
            provider=provider,
            status=404,
            permanent=True,
        )
    raw_from = item.get("from") or item.get("sender") or item.get("from_address") or item.get("fromAddress")
    sender_name, sender_address = _sender(raw_from)
    if not sender_address:
        sender_address = str(item.get("from_email") or item.get("sender_email") or "")
    html = str(item.get("html") or item.get("body_html") or item.get("html_body") or "")
    text = str(
        item.get("text")
        or item.get("body_text")
        or item.get("body")
        or item.get("snippet")
        or item.get("intro")
        or ""
    )
    if not text and html:
        text = _html_text(html)
    created = (
        item.get("created_at")
        or item.get("createdAt")
        or item.get("received_at")
        or item.get("date")
        or item.get("timestamp")
    )
    return Message(
        id=str(
            item.get("id")
            or item.get("_id")
            or item.get("messageId")
            or fallback_id
            or _message_id(provider, sender_address, created)
        ),
        provider=provider,
        sender_name=sender_name,
        sender_address=sender_address,
        recipient=_recipient(item.get("to") or item.get("recipient")),
        subject=str(item.get("subject") or item.get("title") or "(no subject)"),
        intro=text,
        text=text,
        html=html,
        created_at=_iso(created),
        seen=bool(item.get("seen") or item.get("read") or item.get("is_read")),
        attachments=_attachments(item.get("attachments")),
    )


_OTP_KEYWORDS = r"(?:verification|verify|code|otp|passcode|pin|confirm|رمز|كود|تحقق|تأكيد|подтвержд\w*|код)"


def extract_otp(text: str) -> str | None:
    """Return a verification code that sits next to a verification keyword."""
    cleaned = _html_text(text)
    match = re.search(
        rf"(?is){_OTP_KEYWORDS}.{{0,40}}?(?=[0-9A-Za-z]{{4,8}}\b)(?=[0-9A-Za-z]*\d)([0-9A-Za-z]{{4,8}})",
        cleaned,
    )
    if not match:
        match = re.search(
            rf"(?is)\b(?=[0-9A-Za-z]{{4,8}}\b)(?=[0-9A-Za-z]*\d)"
            rf"([0-9A-Za-z]{{4,8}})(?=.{{0,20}}?{_OTP_KEYWORDS})",
            cleaned,
        )
    if not match:
        return None
    candidate = match.group(1)
    return candidate if any(char.isdigit() for char in candidate) else None
