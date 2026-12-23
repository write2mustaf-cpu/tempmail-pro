"""Mail providers behind one API surface.

mail.tm is the provider the Android client talks to. When it publishes no active
domains (it does happen), the platform transparently serves Guerrilla Mail in the
same mail.tm JSON shape so the website, and any future app build pointed at this
API, keep working.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any

import httpx

from . import config, db, domains as domain_service

GUERRILLA_API = "https://api.guerrillamail.com/ajax.php"
GUERRILLA_PREFIX = "guerrilla:"
# the Guerrilla API issues only this domain, whatever the caller asks for
GUERRILLA_DOMAINS = domain_service.normalize_all(config.MAIL_FALLBACK_DOMAINS)
AGENT = "TempMailPro/1.9.3 (web)"

# `primary` is the last good Mail.tm answer. A transient upstream failure must
# never erase domains that worked a minute ago.
_domain_cache: dict[str, Any] = {"at": 0.0, "primary": [], "error": None, "stale": False}
_CACHE_SECONDS = 300
_EMPTY_CACHE_SECONDS = 60


def _iso(timestamp: Any) -> str | None:
    try:
        value = int(timestamp)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    return datetime.fromtimestamp(value, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _strip_html(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", html or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _sender(raw: str) -> dict[str, str]:
    raw = (raw or "").strip()
    match = re.match(r"^\s*(?:\"?([^\"<]+)\"?\s*)?<([^>]+)>\s*$", raw)
    if match:
        return {"name": (match.group(1) or "").strip(), "address": match.group(2).strip()}
    return {"name": "", "address": raw}


def token_for(sid: str) -> str:
    return f"{GUERRILLA_PREFIX}{sid}"


def token_secret(authorization: str | None) -> str | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization[7:].strip()
    return token[len(GUERRILLA_PREFIX):] if token.startswith(GUERRILLA_PREFIX) else None


async def guerrilla(params: dict[str, Any]) -> Any:
    query = {"lang": "en", "agent": AGENT, **params}
    async with httpx.AsyncClient(timeout=config.MAIL_UPSTREAM_TIMEOUT) as client:
        response = await client.get(GUERRILLA_API, params=query)
    response.raise_for_status()
    try:
        return response.json()
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"guerrilla returned non-JSON: {response.text[:200]}") from exc


async def mailtm_domains(force: bool = False) -> list[str]:
    now = time.time()
    ttl = _CACHE_SECONDS if _domain_cache["primary"] else _EMPTY_CACHE_SECONDS
    if not force and _domain_cache["at"] and now - _domain_cache["at"] < ttl:
        return list(_domain_cache["primary"])
    try:
        async with httpx.AsyncClient(timeout=config.MAIL_UPSTREAM_TIMEOUT) as client:
            response = await client.get(
                f"{config.MAIL_API_BASE}/domains",
                params={"page": 1},
                headers={"Accept": "application/json", "User-Agent": AGENT},
            )
        response.raise_for_status()
        payload = response.json()
        entries = payload if isinstance(payload, list) else payload.get("hydra:member", [])
        fetched = domain_service.normalize_all(
            entry.get("domain")
            for entry in entries
            if isinstance(entry, dict) and entry.get("isActive", True) and entry.get("domain")
        )
        error = None
    except (httpx.HTTPError, ValueError) as exc:
        fetched = []
        error = str(exc)[:200]
    if fetched:
        _domain_cache["primary"] = fetched
        _domain_cache["stale"] = False
    elif error:
        # Keep the last good answer; only mark it stale so callers can surface it.
        _domain_cache["stale"] = bool(_domain_cache["primary"])
    else:
        _domain_cache["primary"] = []
        _domain_cache["stale"] = False
    _domain_cache["at"] = now
    _domain_cache["error"] = error
    return list(_domain_cache["primary"])


async def domain_inventory(force: bool = False) -> dict[str, Any]:
    """One de-duplicated, health-ranked inventory for every client."""
    primary = await mailtm_domains(force=force)
    configured = domain_service.normalize_all(config.MAILTM_DOMAINS)
    primary_domains = domain_service.normalize_all([*primary, *configured])
    candidates = domain_service.normalize_all([*primary_domains, *GUERRILLA_DOMAINS])
    await domain_service.check(candidates, force=force)
    sources = {domain: ("mail.tm" if domain in primary_domains else "guerrilla") for domain in candidates}
    records = domain_service.records(candidates, sources)
    checked_at = time.time()
    return {
        "domains": [record["domain"] for record in records],
        "records": records,
        "primary": primary_domains,
        "fallback": GUERRILLA_DOMAINS,
        "health": domain_service.summary(candidates),
        "error": _domain_cache["error"],
        "stale": bool(_domain_cache["stale"]),
        "checkedAt": _iso(checked_at),
    }


async def provider_status(force: bool = False) -> dict[str, Any]:
    inventory = await domain_inventory(force=force)
    return {
        "activeProvider": "mail.tm" if inventory["primary"] else "guerrilla",
        "domains": inventory["domains"],
        "domainRecords": inventory["records"],
        "health": inventory["health"],
        "checkedAt": inventory["checkedAt"],
        "stale": inventory["stale"],
        "primary": {
            "base": config.MAIL_API_BASE,
            "domains": inventory["primary"],
            "active": bool(inventory["primary"]),
            "error": inventory["error"],
            "checkedAt": _iso(_domain_cache["at"]),
            "configuredDomains": config.MAILTM_DOMAINS,
            "stale": inventory["stale"],
        },
        "fallback": {"provider": "guerrilla", "domains": GUERRILLA_DOMAINS},
        "capabilities": [
            "domains", "accounts", "token", "messages", "message-detail",
            "message-delete", "message-seen", "attachments", "otp",
        ],
    }


async def domain_health(force: bool = False) -> dict[str, Any]:
    inventory = await domain_inventory(force=force)
    return {
        "activeProvider": "mail.tm" if inventory["primary"] else "guerrilla",
        "domains": inventory["records"],
        "summary": inventory["health"],
        "checkedAt": inventory["checkedAt"],
        "stale": inventory["stale"],
    }


async def available_domains() -> list[str]:
    return (await domain_inventory())["domains"]


async def _guerrilla_account(address: str) -> dict[str, str]:
    created = await guerrilla({"f": "get_email_address"})
    sid = created.get("sid_token")
    if not sid:
        raise RuntimeError("guerrilla did not return a session")
    local = address.split("@")[0]
    renamed_ok = False
    if re.fullmatch(r"[A-Za-z0-9._-]{3,24}", local):
        try:
            renamed = await guerrilla({"f": "set_email_user", "email_user": local, "sid_token": sid})
            if renamed.get("email_addr"):
                created = renamed
                renamed_ok = True
        except (httpx.HTTPError, RuntimeError):
            pass
    final = created.get("email_addr") or address
    requested_domain = address.split("@")[-1].lower()
    visible = f"{local}@{requested_domain}" if renamed_ok and requested_domain in GUERRILLA_DOMAINS else final
    # Save the requested alias first so message.to shows the address the user chose.
    db.save_mail_session(visible, "guerrilla", sid)
    if final.lower() != visible.lower():
        db.save_mail_session(final, "guerrilla", sid)
    return {"id": visible, "address": visible, "sid": sid}


async def create_account(address: str, password: str) -> dict[str, Any]:
    domain = address.split("@")[-1].lower()
    domains = await mailtm_domains()
    if domains and domain in domains:
        async with httpx.AsyncClient(timeout=config.MAIL_UPSTREAM_TIMEOUT) as client:
            response = await client.post(
                f"{config.MAIL_API_BASE}/accounts",
                json={"address": address, "password": password},
                headers={"Accept": "application/json", "User-Agent": AGENT},
            )
        if response.status_code < 300:
            payload = response.json()
            db.save_mail_session(payload.get("address", address), "mail.tm", password)
            return payload
    created = await _guerrilla_account(address)
    return {"id": created["id"], "address": created["address"], "provider": "guerrilla"}


async def issue_token(address: str, password: str) -> dict[str, Any]:
    session = db.get_mail_session(address)
    if session and session["provider"] == "guerrilla":
        return {"id": address, "token": token_for(session["secret"])}
    domains = await mailtm_domains()
    if domains and address.split("@")[-1].lower() in domains:
        async with httpx.AsyncClient(timeout=config.MAIL_UPSTREAM_TIMEOUT) as client:
            response = await client.post(
                f"{config.MAIL_API_BASE}/token",
                json={"address": address, "password": password},
                headers={"Accept": "application/json", "User-Agent": AGENT},
            )
        if response.status_code < 300:
            return response.json()
    created = await _guerrilla_account(address)
    return {"id": created["address"], "token": token_for(created["sid"])}


def _flag(value: Any) -> bool:
    try:
        return int(value or 0) > 0
    except (TypeError, ValueError):
        return bool(value)


def extract_otp(text: str) -> str | None:
    """Return a verification code that sits next to a verification keyword."""
    cleaned = _strip_html(text)
    keywords = r"(?:verification|verify|code|otp|passcode|pin|confirm|رمز|كود|تحقق|تأكيد|подтвержд\w*|код)"
    match = re.search(
        rf"(?is){keywords}.{{0,40}}?(?=[0-9A-Za-z]{{4,8}}\b)(?=[0-9A-Za-z]*\d)([0-9A-Za-z]{{4,8}})",
        cleaned,
    )
    if not match:
        match = re.search(
            rf"(?is)\b(?=[0-9A-Za-z]{{4,8}}\b)(?=[0-9A-Za-z]*\d)"
            rf"([0-9A-Za-z]{{4,8}})(?=.{{0,20}}?{keywords})",
            cleaned,
        )
    if not match:
        return None
    candidate = match.group(1)
    return candidate if any(char.isdigit() for char in candidate) else None


def _summary(entry: dict[str, Any], address: str) -> dict[str, Any]:
    excerpt = entry.get("mail_excerpt") or ""
    return {
        "id": str(entry.get("mail_id")),
        "from": _sender(entry.get("mail_from", "")),
        "to": [{"address": address}],
        "subject": entry.get("mail_subject") or "(no subject)",
        "intro": excerpt[:180],
        "seen": _flag(entry.get("mail_read")),
        "hasAttachments": _flag(entry.get("att")),
        "size": len(excerpt),
        "createdAt": _iso(entry.get("mail_timestamp")),
    }


async def list_messages(sid: str) -> list[dict[str, Any]]:
    payload = await guerrilla({"f": "get_email_list", "offset": 0, "limit": 20, "sid_token": sid})
    session = db.find_mail_session_by_secret(sid)
    address = session["address"] if session else ""
    entries = payload.get("list", []) if isinstance(payload, dict) else []
    return [_summary(entry, address) for entry in entries]


async def message_detail(sid: str, message_id: str) -> dict[str, Any]:
    payload = await guerrilla({"f": "fetch_email", "email_id": message_id, "sid_token": sid})
    session = db.find_mail_session_by_secret(sid)
    address = session["address"] if session else ""
    body = payload.get("mail_body") or ""
    attachments = payload.get("attachments") or []
    if not attachments and isinstance(payload.get("att_info"), list):
        attachments = [
            {
                "attachment_id": f"{payload.get('mail_id', message_id)}:{item.get('p') or index}",
                "filename": item.get("f") or "attachment",
                "content_type": item.get("t"),
            }
            for index, item in enumerate(payload["att_info"], start=1)
            if isinstance(item, dict)
        ]
    try:
        await guerrilla({"f": "mark_email_read", "email_id": message_id, "read": 1, "sid_token": sid})
    except (httpx.HTTPError, RuntimeError):
        pass
    return {
        "id": str(payload.get("mail_id", message_id)),
        "from": _sender(payload.get("mail_from", "")),
        "to": [{"address": address}],
        "subject": payload.get("mail_subject") or "(no subject)",
        "createdAt": _iso(payload.get("mail_timestamp")),
        "html": [body],
        "text": _strip_html(body),
        "otp": extract_otp(f"{payload.get('mail_subject', '')} {_strip_html(body)}"),
        "hasAttachments": bool(attachments),
        "attachments": [
            {
                "id": str(item.get("attachment_id") or item.get("id") or ""),
                "filename": item.get("filename") or "attachment",
                "size": item.get("size") or 0,
                "contentType": item.get("content_type"),
                "downloadUrl": (
                    f"{config.PUBLIC_BASE_URL}/api/v1/attachment?url="
                    + urllib.parse.quote(f"{GUERRILLA_PREFIX}{item.get('attachment_id') or item.get('id')}", safe="")
                ),
            }
            for item in attachments
            if isinstance(item, dict)
        ],
    }


async def delete_message(sid: str, message_id: str) -> None:
    await guerrilla({"f": "del_email", "sid_token": sid, "email_ids[]": message_id})


async def forget(sid: str) -> None:
    await guerrilla({"f": "forget_me", "sid_token": sid})
    db.delete_mail_session_by_secret(sid)


async def attachment(sid: str, attachment_id: str) -> tuple[bytes, str]:
    mail_id, _, part = attachment_id.partition(":")
    params = {"f": "attachment", "attachment_id": mail_id, "sid_token": sid, "agent": AGENT}
    if part:
        params["part"] = part
    async with httpx.AsyncClient(timeout=config.MAIL_UPSTREAM_TIMEOUT) as client:
        response = await client.get(GUERRILLA_API, params=params)
    response.raise_for_status()
    if not response.content:
        raise RuntimeError("the provider does not expose this attachment through its API")
    return response.content, response.headers.get("content-type", "application/octet-stream")


async def passthrough(method: str, path: str, query: str, headers: dict[str, str], body: bytes) -> httpx.Response:
    url = f"{config.MAIL_API_BASE}/{path}"
    if query:
        url = f"{url}?{query}"
    async with httpx.AsyncClient(timeout=config.MAIL_UPSTREAM_TIMEOUT) as client:
        return await client.request(method, url, headers=headers, content=body or None)
