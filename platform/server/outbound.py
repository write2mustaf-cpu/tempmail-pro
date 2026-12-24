"""Outbound mail for operator-owned custom domains.

Sending is deliberately narrow: only a mailbox session created for a domain in
``custom_mail_domains`` may send, only from its own address, with a small
recipient/size budget and per-mailbox rate limits. The relay is a standard SMTP
server supplied through the environment, so the platform never stores a mail
password in the web database.
"""
from __future__ import annotations

import asyncio
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, getaddresses, make_msgid
from typing import Any

from . import config, db, providers

ADDRESS_RE = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{4,253}$")
SUBJECT_MAX = 200
SECURITY_MODES = {"starttls", "ssl", "none"}


class OutboundError(Exception):
    def __init__(self, message: str, status: int = 502, smtp_code: int | None = None):
        super().__init__(message)
        self.status = status
        self.smtp_code = smtp_code


def _strip_html(value: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", value or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _clean_header(value: Any, name: str, limit: int) -> str:
    text = str(value or "").strip()
    if "\r" in text or "\n" in text:
        raise OutboundError(f"{name} must be a single line", 422)
    if len(text) > limit:
        raise OutboundError(f"{name} is too long", 422)
    return text


def parse_recipients(value: Any) -> list[str]:
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = [str(item) for item in value]
    else:
        raise OutboundError("to must be an address or a list of addresses", 422)
    if any("\r" in item or "\n" in item for item in values):
        raise OutboundError("invalid recipient", 422)
    parsed: list[str] = []
    for _, address in getaddresses(values):
        address = (address or "").strip().lower()
        if not ADDRESS_RE.fullmatch(address):
            continue
        if address not in parsed:
            parsed.append(address)
    if not parsed:
        raise OutboundError("no valid recipient", 422)
    if len(parsed) > config.MAIL_SEND_MAX_RECIPIENTS:
        raise OutboundError(
            f"too many recipients (max {config.MAIL_SEND_MAX_RECIPIENTS})", 422
        )
    return parsed


def validate(payload: Any, sender: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise OutboundError("expected an object", 422)
    sender = (sender or "").strip().lower()
    if not ADDRESS_RE.fullmatch(sender):
        raise OutboundError("invalid sender", 422)
    domain = sender.split("@", 1)[1]
    if domain not in config.custom_mail_domains():
        raise OutboundError("sending is only available for configured custom domains", 403)
    if payload.get("from") and str(payload["from"]).strip().lower() != sender:
        raise OutboundError("from must match the authenticated mailbox", 403)

    recipients = parse_recipients(payload.get("to"))
    subject = _clean_header(payload.get("subject"), "subject", SUBJECT_MAX) or "(no subject)"
    text_value = payload.get("text")
    html_value = payload.get("html")
    text = "" if text_value is None else str(text_value)
    html = "" if html_value is None else str(html_value)
    if len(text.encode("utf-8")) + len(html.encode("utf-8")) > config.MAIL_SEND_MAX_BYTES:
        raise OutboundError("message is too large", 413)
    if not text and html:
        text = _strip_html(html)
    if not text and not html:
        raise OutboundError("text or html is required", 422)
    return {"to": recipients, "subject": subject, "text": text, "html": html}


def build_message(sender: str, values: dict[str, Any]) -> EmailMessage:
    message = EmailMessage()
    message["From"] = formataddr((config.SMTP_FROM_NAME or "TempMail Pro", sender))
    message["To"] = ", ".join(values["to"])
    message["Subject"] = values["subject"]
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain=sender.split("@", 1)[1])
    message.set_content(values["text"])
    if values.get("html"):
        message.add_alternative(values["html"], subtype="html")
    return message


def send_sync(message: EmailMessage, settings: dict[str, Any] | None = None) -> int:
    settings = settings or config.smtp_settings()
    host = str(settings.get("host") or "").strip()
    if not host:
        raise OutboundError("SMTP relay is not configured", 503)
    security = str(settings.get("security") or "starttls").lower()
    if security not in SECURITY_MODES:
        raise OutboundError("SMTP_SECURITY must be starttls, ssl or none", 503)
    port = int(settings.get("port") or 587)
    timeout = float(settings.get("timeout") or 20)

    server: smtplib.SMTP
    try:
        if security == "ssl":
            server = smtplib.SMTP_SSL(host, port, timeout=timeout, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
        with server:
            server.ehlo()
            if security == "starttls":
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
            username = str(settings.get("username") or "")
            if username:
                server.login(username, str(settings.get("password") or ""))
            server.send_message(message)
        return 250
    except smtplib.SMTPResponseException as exc:
        raise OutboundError(f"SMTP rejected the message: {exc.smtp_error}", 502, exc.smtp_code) from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise OutboundError(f"SMTP delivery failed: {type(exc).__name__}: {exc}"[:300], 502) from exc


async def send(message: EmailMessage, settings: dict[str, Any] | None = None) -> int:
    return await asyncio.to_thread(send_sync, message, settings)


def session_mailbox(sid: str | None, *, include_limits: bool = False) -> dict[str, Any]:
    if not sid or not sid.startswith(providers.CUSTOM_PREFIX):
        raise OutboundError("a custom-domain mailbox token is required", 401)
    session = db.find_mail_session_by_secret(sid)
    if not session or session.get("provider") != "custom":
        raise OutboundError("unknown mailbox session", 401)
    mailbox = str(session.get("address") or "")
    if mailbox.split("@", 1)[-1] not in config.custom_mail_domains():
        raise OutboundError("mailbox domain is no longer configured", 403)
    if not include_limits:
        return {"address": mailbox, "session": session}
    used_hour = db.count_outbound_since(mailbox, 1)
    used_day = db.count_outbound_since(mailbox, 24)
    return {
        "address": mailbox,
        "session": session,
        "usedLastHour": used_hour,
        "usedLastDay": used_day,
        "remainingLastHour": max(0, config.MAIL_SEND_MAX_PER_HOUR - used_hour),
        "remainingLastDay": max(0, config.MAIL_SEND_MAX_PER_DAY - used_day),
    }


def enforce_limits(mailbox: str) -> None:
    if db.count_outbound_since(mailbox, 1) >= config.MAIL_SEND_MAX_PER_HOUR:
        raise OutboundError("hourly sending limit reached", 429)
    if db.count_outbound_since(mailbox, 24) >= config.MAIL_SEND_MAX_PER_DAY:
        raise OutboundError("daily sending limit reached", 429)


def status_view(mailbox: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "configured": config.smtp_configured(),
        "host": config.SMTP_HOST or None,
        "port": config.SMTP_PORT,
        "security": config.SMTP_SECURITY,
        "authConfigured": bool(config.SMTP_USERNAME),
        "fromName": config.SMTP_FROM_NAME,
        "allowedDomains": config.custom_mail_domains(),
        "limits": {
            "perHour": config.MAIL_SEND_MAX_PER_HOUR,
            "perDay": config.MAIL_SEND_MAX_PER_DAY,
            "recipients": config.MAIL_SEND_MAX_RECIPIENTS,
            "bytes": config.MAIL_SEND_MAX_BYTES,
        },
        "requiredEnvironment": ["SMTP_HOST", "SMTP_PORT", "SMTP_SECURITY", "SMTP_USERNAME", "SMTP_PASSWORD"],
    }
    if mailbox:
        payload["mailbox"] = mailbox
        payload["usedLastHour"] = db.count_outbound_since(mailbox, 1)
        payload["usedLastDay"] = db.count_outbound_since(mailbox, 24)
    return payload


def history_view(mailbox: str, limit: int = 20) -> list[dict[str, Any]]:
    return db.list_outbound_messages(mailbox, limit)


async def deliver(mailbox: str, payload: Any) -> dict[str, Any]:
    if not config.smtp_configured():
        raise OutboundError("SMTP relay is not configured", 503)
    enforce_limits(mailbox)
    values = validate(payload, mailbox)
    message = build_message(mailbox, values)
    message_id = db.save_outbound_message(mailbox, ", ".join(values["to"]), values["subject"])
    try:
        smtp_code = await send(message)
    except OutboundError as exc:
        db.finish_outbound_message(message_id, "failed", smtp_code=exc.smtp_code, error=str(exc))
        raise
    db.finish_outbound_message(message_id, "sent", smtp_code=smtp_code)
    return {
        "id": message_id,
        "status": "sent",
        "accepted": len(values["to"]),
        "recipients": values["to"],
        "smtpCode": smtp_code,
    }
