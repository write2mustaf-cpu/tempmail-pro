"""Parse raw MIME received by the custom-domain inbound webhook.

Cloudflare Email Routing hands the untouched message to a Worker, which posts
the bytes here. The parser is deliberately provider-agnostic: it accepts the
same message once for every recipient that belongs to a configured domain and
keeps the original bytes so attachments can be served later.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any, Iterable

MAX_RECIPIENTS = 20
MAX_ATTACHMENTS = 20
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ADDRESS_RE = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{4,253}$")
HEADER_RECIPIENTS = ("Delivered-To", "X-Original-To", "To", "Cc")


@dataclass
class InboundMessage:
    uid: str
    recipient: str
    sender: str
    subject: str
    intro: str
    text: str
    html: str
    raw_b64: str
    attachments: list[dict[str, Any]] = field(default_factory=list)
    size_bytes: int = 0
    created_at: str = ""

    def as_record(self) -> dict[str, Any]:
        return {
            "uid": self.uid,
            "recipient": self.recipient,
            "sender": self.sender,
            "subject": self.subject,
            "intro": self.intro,
            "text": self.text,
            "html": self.html,
            "raw_b64": self.raw_b64,
            "attachments": json.dumps(self.attachments, ensure_ascii=False),
            "size_bytes": self.size_bytes,
            "created_at": self.created_at,
        }


def _strip_html(value: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", value or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _iso(value: Any) -> str:
    if value is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        stamp = parsedate_to_datetime(str(value))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OverflowError):
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _recipients(message: Any, domains: set[str]) -> list[str]:
    values: list[str] = []
    for header in HEADER_RECIPIENTS:
        values.extend(str(value) for value in message.get_all(header, []))
    result: list[str] = []
    seen: set[str] = set()
    for _, address in getaddresses(values):
        address = (address or "").strip().lower()
        if not ADDRESS_RE.fullmatch(address):
            continue
        if address.split("@", 1)[1] not in domains:
            continue
        if address not in seen:
            seen.add(address)
            result.append(address)
        if len(result) >= MAX_RECIPIENTS:
            break
    return result


def _attachment_parts(message: Any) -> list[dict[str, Any]]:
    attachments: list[dict[str, Any]] = []
    total = 0
    for part in message.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        disposition = part.get_content_disposition()
        if not filename and disposition != "attachment":
            continue
        payload = part.get_payload(decode=True) or b""
        if total + len(payload) > MAX_ATTACHMENT_BYTES:
            continue
        total += len(payload)
        attachments.append(
            {
                "filename": str(filename or "attachment"),
                "contentType": part.get_content_type(),
                "size": len(payload),
                "contentB64": base64.b64encode(payload).decode("ascii"),
            }
        )
        if len(attachments) >= MAX_ATTACHMENTS:
            break
    return attachments


def parse(raw: bytes, domains: Iterable[str]) -> list[InboundMessage]:
    """Return one InboundMessage per custom-domain recipient."""
    domain_set = {str(domain).strip().lower().rstrip(".") for domain in domains if str(domain).strip()}
    if not raw or not domain_set:
        return []
    message = BytesParser(policy=policy.default).parsebytes(raw)
    recipients = _recipients(message, domain_set)
    if not recipients:
        return []

    sender = ""
    from_header = message.get("From")
    if from_header:
        addresses = getaddresses([str(from_header)])
        sender = addresses[0][1] if addresses else str(from_header)
    subject = str(message.get("Subject") or "").strip() or "(no subject)"
    created_at = _iso(message.get("Date"))
    text_parts: list[str] = []
    html_parts: list[str] = []
    for part in message.walk():
        if part.is_multipart() or part.get_filename() or part.get_content_disposition() == "attachment":
            continue
        content_type = part.get_content_type()
        if content_type not in {"text/plain", "text/html"}:
            continue
        try:
            content = part.get_content()
        except (LookupError, UnicodeDecodeError):
            content = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if content_type == "text/plain":
            text_parts.append(str(content))
        else:
            html_parts.append(str(content))
    text = "\n".join(text_parts).strip()
    html = "\n".join(html_parts).strip()
    if not text and html:
        text = _strip_html(html)
    intro = re.sub(r"\s+", " ", text)[:180]
    message_id = str(message.get("Message-ID") or "").strip()
    raw_b64 = base64.b64encode(raw).decode("ascii")
    attachments = _attachment_parts(message)
    result = []
    for recipient in recipients:
        digest = hashlib.sha256(f"{message_id}\0{recipient}".encode()).hexdigest()
        if not message_id:
            digest = hashlib.sha256(raw + b"\0" + recipient.encode()).hexdigest()
        result.append(
            InboundMessage(
                uid=digest,
                recipient=recipient,
                sender=sender,
                subject=subject,
                intro=intro,
                text=text,
                html=html,
                raw_b64=raw_b64,
                attachments=attachments,
                size_bytes=len(raw),
                created_at=created_at,
            )
        )
    return result
