"""Real HTTP adapters for the temporary-mail providers we can verify.

Every endpoint here comes from the provider's public documentation or from a
live probe recorded in `platform/README.md`. Providers whose documentation is
unreachable or whose API requires an unpublished schema are represented by
`UnavailableAdapter` and are never reported as active.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import secrets
import urllib.parse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from .. import config, db
from .base import Account, Adapter, Domain, Message, ProviderError

USER_AGENT = "TempMailPro/2.0 (+https://github.com/write2mustaf-cpu/tempmail-pro)"
_SHARED_CLIENT: httpx.AsyncClient | None = None
_CLIENT_LOOP: asyncio.AbstractEventLoop | None = None


def _client() -> httpx.AsyncClient:
    """Reuse TLS connections across provider calls; a fresh client per request
    costs several seconds against the upstream APIs."""
    global _SHARED_CLIENT, _CLIENT_LOOP
    loop = asyncio.get_running_loop()
    if _SHARED_CLIENT is None or _SHARED_CLIENT.is_closed or _CLIENT_LOOP is not loop:
        _SHARED_CLIENT = httpx.AsyncClient(
            timeout=config.MAIL_UPSTREAM_TIMEOUT,
            limits=httpx.Limits(
                max_connections=50,
                max_keepalive_connections=20,
                keepalive_expiry=1800.0,
            ),
        )
        _CLIENT_LOOP = loop
    return _SHARED_CLIENT


async def close_shared_client() -> None:
    global _SHARED_CLIENT, _CLIENT_LOOP
    client, _SHARED_CLIENT = _SHARED_CLIENT, None
    _CLIENT_LOOP = None
    if client is not None:
        await client.aclose()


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
        id=str(item.get("id") or item.get("_id") or item.get("messageId") or fallback_id or _message_id(provider, sender_address, created)),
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


class HttpAdapter(Adapter):
    base: str = ""

    async def _request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        data: Any = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        merged = {"Accept": "application/json", "User-Agent": USER_AGENT, **(headers or {})}
        try:
            response = await _client().request(
                method,
                url,
                headers=merged,
                params=params,
                json=json_body,
                data=data,
                timeout=timeout or config.MAIL_UPSTREAM_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(
                f"{self.id} network error: {exc}",
                provider=self.id,
                retryable=True,
            ) from exc
        if response.status_code >= 400:
            raise _error(self.id, response)
        return response

    def _url(self, path: str) -> str:
        return f"{self.base.rstrip('/')}/{path.lstrip('/')}"


class TempmEmailAdapter(HttpAdapter):
    id = "tempm.email"
    name = "tempm.email"
    docs = "https://tempm.email/en/api/"
    base = "https://api.tempm.email/v1"
    priority = 10
    capabilities = frozenset({"domains", "create", "inbox", "message", "mark-seen", "delete-account", "sse"})

    async def health(self, secret: str | None) -> dict[str, Any]:
        response = await self._request("GET", self._url("/domains"))
        items = response.json().get("items", [])
        return {"status": "healthy", "domains": len(items)}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/domains"))).json()
        return [
            Domain(str(item["domain"]).lower(), self.id, bool(item.get("active", True)))
            for item in payload.get("items", [])
            if isinstance(item, dict) and item.get("domain")
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        available = [item.domain for item in await self.domains(secret) if item.active]
        if not available:
            raise ProviderError("tempm.email has no active domain", provider=self.id, retryable=True)
        chosen_domain = (domain or (address.split("@")[-1] if address and "@" in address else None) or available[0]).lower()
        if chosen_domain not in available:
            chosen_domain = available[0]
        chosen_local = (local or (address.split("@")[0] if address and "@" in address else None) or secrets.token_hex(6)).lower()
        chosen_local = re.sub(r"[^a-z0-9._-]", "", chosen_local)[:64] or secrets.token_hex(6)
        body = {
            "address": f"{chosen_local}@{chosen_domain}",
            "password": password or secrets.token_urlsafe(18),
        }
        response = await self._request("POST", self._url("/accounts"), json_body=body)
        payload = response.json()
        account = payload.get("account") or {}
        return Account(
            address=str(account.get("address") or body["address"]),
            token=str(payload.get("token") or ""),
            provider=self.id,
            expires_at=payload.get("expires_at") or account.get("expires_at"),
            requested_address=address,
            detail={"accountId": account.get("id")},
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET", self._url("/messages"), params={"limit": 100}, headers={"Authorization": f"Bearer {token}"}
            )
        ).json()
        result = []
        for item in payload.get("items", []):
            if not isinstance(item, dict):
                continue
            text = str(item.get("preview") or item.get("text_body") or "")
            result.append(
                Message(
                    id=str(item.get("id")),
                    provider=self.id,
                    sender_name=str(item.get("sender_name") or ""),
                    sender_address=str(item.get("sender_email") or ""),
                    recipient=str(item.get("recipient") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=text,
                    text=text,
                    html="",
                    created_at=_iso(item.get("received_at")),
                    seen=bool(item.get("read")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        item = (
            await self._request(
                "GET",
                self._url(f"/messages/{urllib.parse.quote(message_id, safe='')}"),
                headers={"Authorization": f"Bearer {token}"},
            )
        ).json()
        text = str(item.get("text_body") or "")
        html = str(item.get("sanitized_html_body") or "")
        return Message(
            id=str(item.get("id") or message_id),
            provider=self.id,
            sender_name=str(item.get("sender_name") or ""),
            sender_address=str(item.get("sender_email") or ""),
            recipient=str(item.get("recipient") or ""),
            subject=str(item.get("subject") or "(no subject)"),
            intro=text,
            text=text or _html_text(html),
            html=html,
            created_at=_iso(item.get("received_at")),
            seen=bool(item.get("read")),
        )

    async def mark_seen(self, secret, token, message_id) -> None:
        await self._request(
            "PATCH",
            self._url(f"/messages/{urllib.parse.quote(message_id, safe='')}"),
            headers={"Authorization": f"Bearer {token}"},
            json_body={"read": True},
        )

    async def delete_account(self, secret, token) -> None:
        await self._request("DELETE", self._url("/accounts/me"), headers={"Authorization": f"Bearer {token}"})


class TempFastMailAdapter(HttpAdapter):
    id = "tempfastmail"
    name = "Temp Fast Mail"
    docs = "https://tempfastmail.com/api-documentation"
    base = "https://tempfastmail.com"
    priority = 15
    capabilities = frozenset({"create", "inbox", "message"})

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/"))
        return {"status": "healthy"}

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        payload = (await self._request("POST", self._url("/api/email-box"))).json()
        return Account(
            address=str(payload["email"]),
            token=str(payload["uuid"]),
            provider=self.id,
            requested_address=address,
            fallback=bool(address and str(payload["email"]).lower() != address.lower()),
            detail={"expiresInHours": 48},
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (await self._request("GET", self._url(f"/api/email-box/{urllib.parse.quote(token, safe='')}/emails"))).json()
        result = []
        for item in payload if isinstance(payload, list) else []:
            if not isinstance(item, dict):
                continue
            sender_name, sender_address = _sender(item.get("from_name") or item.get("from"))
            result.append(
                Message(
                    id=str(item.get("uuid")),
                    provider=self.id,
                    sender_name=sender_name,
                    sender_address=str(item.get("from") or sender_address),
                    recipient=str(item.get("real_to") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro="",
                    text="",
                    html="",
                    created_at=_iso(item.get("received_at")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        item = (
            await self._request(
                "GET",
                self._url(
                    f"/api/email-box/{urllib.parse.quote(token, safe='')}/email/{urllib.parse.quote(message_id, safe='')}"
                ),
            )
        ).json()
        html = str(item.get("html") or "")
        sender_name, sender_address = _sender(item.get("from_name") or item.get("from"))
        return Message(
            id=str(item.get("uuid") or message_id),
            provider=self.id,
            sender_name=sender_name,
            sender_address=str(item.get("from") or sender_address),
            recipient=str(item.get("real_to") or ""),
            subject=str(item.get("subject") or "(no subject)"),
            intro="",
            text=_html_text(html),
            html=html,
            created_at=_iso(item.get("received_at")),
        )


class MailTmAdapter(HttpAdapter):
    id = "mail.tm"
    name = "Mail.tm"
    docs = "https://docs.mail.tm/"
    base = "https://api.mail.tm"
    priority = 40
    capabilities = frozenset(
        {"domains", "create", "token", "inbox", "message", "mark-seen", "delete-message", "delete-account"}
    )

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/domains"), params={"page": 1})
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/domains"), params={"page": 1})).json()
        entries = payload if isinstance(payload, list) else payload.get("hydra:member", [])
        return [
            Domain(str(item["domain"]).lower(), self.id, bool(item.get("isActive", True)))
            for item in entries
            if isinstance(item, dict) and item.get("domain") and item.get("isActive", True)
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        available = [item.domain for item in await self.domains(secret) if item.active]
        if not available:
            raise ProviderError("Mail.tm has no active domain", provider=self.id, retryable=True)
        chosen_domain = (domain or (address.split("@")[-1] if address and "@" in address else None) or available[0]).lower()
        if chosen_domain not in available:
            chosen_domain = available[0]
        chosen_local = (local or (address.split("@")[0] if address and "@" in address else None) or secrets.token_hex(6)).lower()
        chosen_local = re.sub(r"[^a-z0-9._-]", "", chosen_local)[:64] or secrets.token_hex(6)
        chosen_address = f"{chosen_local}@{chosen_domain}"
        chosen_password = password or secrets.token_urlsafe(18)
        account = (
            await self._request(
                "POST", self._url("/accounts"), json_body={"address": chosen_address, "password": chosen_password}
            )
        ).json()
        token_payload = (
            await self._request(
                "POST", self._url("/token"), json_body={"address": chosen_address, "password": chosen_password}
            )
        ).json()
        return Account(
            address=str(account.get("address") or chosen_address),
            token=str(token_payload.get("token") or ""),
            provider=self.id,
            requested_address=address,
            detail={"accountId": account.get("id")},
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET", self._url("/messages"), params={"page": 1}, headers={"Authorization": f"Bearer {token}"}
            )
        ).json()
        entries = payload if isinstance(payload, list) else payload.get("hydra:member", [])
        result = []
        for item in entries:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("from"))
            result.append(
                Message(
                    id=str(item.get("id")),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient=str((item.get("to") or [{}])[0].get("address") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=str(item.get("intro") or ""),
                    text="",
                    html="",
                    created_at=_iso(item.get("createdAt")),
                    seen=bool(item.get("seen")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        item = (
            await self._request(
                "GET",
                self._url(f"/messages/{urllib.parse.quote(message_id, safe='')}"),
                headers={"Authorization": f"Bearer {token}"},
            )
        ).json()
        name, address = _sender(item.get("from"))
        html = "\n".join(str(part) for part in item.get("html") or [] if part)
        return Message(
            id=str(item.get("id") or message_id),
            provider=self.id,
            sender_name=name,
            sender_address=address,
            recipient=str((item.get("to") or [{}])[0].get("address") or ""),
            subject=str(item.get("subject") or "(no subject)"),
            intro=str(item.get("intro") or ""),
            text=str(item.get("text") or _html_text(html)),
            html=html,
            created_at=_iso(item.get("createdAt")),
            seen=bool(item.get("seen")),
        )

    async def mark_seen(self, secret, token, message_id) -> None:
        await self._request(
            "PATCH",
            self._url(f"/messages/{urllib.parse.quote(message_id, safe='')}"),
            headers={"Authorization": f"Bearer {token}"},
            json_body={"seen": True},
        )

    async def delete_message(self, secret, token, message_id) -> None:
        await self._request(
            "DELETE",
            self._url(f"/messages/{urllib.parse.quote(message_id, safe='')}"),
            headers={"Authorization": f"Bearer {token}"},
        )

    async def delete_account(self, secret, token) -> None:
        me = (await self._request("GET", self._url("/me"), headers={"Authorization": f"Bearer {token}"})).json()
        account_id = str(me.get("id") or me.get("address") or "")
        if account_id:
            await self._request(
                "DELETE", self._url(f"/accounts/{urllib.parse.quote(account_id, safe='')}"),
                headers={"Authorization": f"Bearer {token}"},
            )


class MailGwAdapter(MailTmAdapter):
    id = "mail.gw"
    name = "Mail.gw"
    docs = "https://docs.mail.gw/"
    base = "https://api.mail.gw"
    priority = 45


class LinshiAdapter(HttpAdapter):
    id = "linshi"
    name = "Linshi"
    docs = "https://linshi.xyz/"
    base = "https://linshi.xyz"
    priority = 30
    capabilities = frozenset({"domains", "create", "token", "inbox", "message", "delete-message"})

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/api/mails/probe"))
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        return [Domain("linshi.xyz", self.id)]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        chosen_local = (local or (address.split("@")[0] if address and "@" in address else None) or secrets.token_hex(6)).lower()
        chosen_local = re.sub(r"[^a-z0-9._+-]", "", chosen_local)[:64] or secrets.token_hex(6)
        chosen_address = f"{chosen_local}@linshi.xyz"
        return Account(
            address=chosen_address,
            token=chosen_address,
            provider=self.id,
            requested_address=address,
            fallback=bool(address and address.lower() != chosen_address),
        )

    async def _fetch(self, token: str) -> list[dict[str, Any]]:
        local = token.split("@", 1)[0]
        payload = (
            await self._request("GET", self._url(f"/api/mails/{urllib.parse.quote(local, safe='')}"))
        ).json()
        if not isinstance(payload, list):
            raise ProviderError("Linshi returned an unexpected inbox payload", provider=self.id, retryable=True)
        return [entry for entry in payload if isinstance(entry, dict)]

    @staticmethod
    def _raw_id(raw: dict[str, Any]) -> str:
        connection = raw.get("connection")
        if isinstance(connection, dict) and connection.get("id"):
            return str(connection["id"])
        for key in ("id", "messageId", "message_id"):
            if raw.get(key):
                return str(raw[key])
        return _message_id(raw.get("subject"), raw.get("text"), raw.get("html"))

    @staticmethod
    def _raw_sender(raw: dict[str, Any]) -> tuple[str, str]:
        items = raw.get("from")
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and item.get("address"):
                    return str(item.get("name") or ""), str(item["address"])
        headers = raw.get("headers")
        return _sender(headers.get("from") if isinstance(headers, dict) else "")

    async def inbox(self, secret, token) -> list[Message]:
        result = []
        for raw in await self._fetch(token):
            name, address = self._raw_sender(raw)
            text = str(raw.get("text") or _html_text(str(raw.get("html") or "")))
            result.append(
                Message(
                    id=self._raw_id(raw),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient=token,
                    subject=str(raw.get("subject") or "(no subject)"),
                    intro=text,
                    text=text,
                    html=str(raw.get("html") or ""),
                    created_at=_iso((raw.get("headers") or {}).get("date") if isinstance(raw.get("headers"), dict) else None),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        for raw in await self._fetch(token):
            if self._raw_id(raw) != message_id:
                continue
            name, address = self._raw_sender(raw)
            text = str(raw.get("text") or _html_text(str(raw.get("html") or "")))
            return Message(
                id=message_id,
                provider=self.id,
                sender_name=name,
                sender_address=address,
                recipient=token,
                subject=str(raw.get("subject") or "(no subject)"),
                intro=text,
                text=text,
                html=str(raw.get("html") or ""),
                created_at=_iso((raw.get("headers") or {}).get("date") if isinstance(raw.get("headers"), dict) else None),
            )
        raise ProviderError("message not found", provider=self.id, status=404, permanent=True)

    async def delete_message(self, secret, token, message_id) -> None:
        db.hide_message(token, message_id)


class GuerrillaAdapter(HttpAdapter):
    id = "guerrilla"
    name = "Guerrilla Mail"
    docs = "https://www.guerrillamail.com/GuerrillaMailAPI.html"
    base = "https://api.guerrillamail.com/ajax.php"
    priority = 80
    capabilities = frozenset({"domains", "create", "token", "inbox", "message", "mark-seen", "delete-message", "delete-account"})

    def _domains(self) -> list[str]:
        return [item.strip().lower() for item in config.MAIL_FALLBACK_DOMAINS if item.strip()]

    async def _ajax(self, params: dict[str, Any]) -> Any:
        payload = (
            await self._request(
                "GET", self.base, params={"lang": "en", "agent": USER_AGENT, **params}
            )
        ).json()
        return payload

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._ajax({"f": "get_email_list", "offset": 0, "limit": 1, "sid_token": "000000"})
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        return [Domain(domain, self.id) for domain in self._domains()]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        payload = await self._ajax({"f": "get_email_address"})
        sid = str(payload.get("sid_token") or "")
        chosen_local = (local or (address.split("@")[0] if address and "@" in address else "")).lower()
        final = str(payload.get("email_addr") or "")
        if chosen_local and re.fullmatch(r"[A-Za-z0-9._-]{3,24}", chosen_local):
            try:
                renamed = await self._ajax({"f": "set_email_user", "email_user": chosen_local, "sid_token": sid})
                final = str(renamed.get("email_addr") or final)
            except ProviderError:
                pass
        return Account(
            address=final,
            token=sid,
            provider=self.id,
            requested_address=address,
            fallback=bool(address and final.lower() != address.lower()),
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = await self._ajax({"f": "get_email_list", "offset": 0, "limit": 50, "sid_token": token})
        result = []
        for item in payload.get("list", []) if isinstance(payload, dict) else []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("mail_from"))
            result.append(
                Message(
                    id=str(item.get("mail_id")),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient="",
                    subject=str(item.get("mail_subject") or "(no subject)"),
                    intro=str(item.get("mail_excerpt") or ""),
                    text=str(item.get("mail_excerpt") or ""),
                    html="",
                    created_at=_iso(item.get("mail_timestamp")),
                    seen=str(item.get("mail_read") or "0") not in {"0", "false", "False"},
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = await self._ajax({"f": "fetch_email", "email_id": message_id, "sid_token": token})
        html = str(payload.get("mail_body") or "")
        name, address = _sender(payload.get("mail_from"))
        try:
            await self._ajax({"f": "mark_email_read", "email_id": message_id, "read": 1, "sid_token": token})
        except ProviderError:
            pass
        return Message(
            id=str(payload.get("mail_id") or message_id),
            provider=self.id,
            sender_name=name,
            sender_address=address,
            recipient="",
            subject=str(payload.get("mail_subject") or "(no subject)"),
            intro="",
            text=_html_text(html),
            html=html,
            created_at=_iso(payload.get("mail_timestamp")),
        )

    async def mark_seen(self, secret, token, message_id) -> None:
        await self._ajax({"f": "mark_email_read", "email_id": message_id, "read": 1, "sid_token": token})

    async def delete_message(self, secret, token, message_id) -> None:
        await self._ajax({"f": "del_email", "sid_token": token, "email_ids[]": message_id})

    async def delete_account(self, secret, token) -> None:
        await self._ajax({"f": "forget_me", "sid_token": token})


class DropMailAdapter(HttpAdapter):
    id = "dropmail"
    name = "DropMail"
    docs = "https://dropmail.me/api"
    base = "https://dropmail.me/api/graphql"
    priority = 20
    requires_key = True
    key_label = "DropMail account token"
    capabilities = frozenset({"domains", "create", "inbox", "message"})

    async def _graphql(self, token: str, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        response = await self._request(
            "POST",
            f"{self.base}/{urllib.parse.quote(token, safe='')}",
            json_body={"query": query, "variables": variables or {}},
        )
        payload = response.json()
        if payload.get("errors"):
            first = payload["errors"][0]
            code = str((first.get("extensions") or {}).get("code") or "")
            message = str(first.get("message") or "DropMail GraphQL error")
            raise ProviderError(
                f"DropMail: {message}",
                provider=self.id,
                code=code,
                permanent=code in {"authentication_error", "legacy_token_disabled", "invalid_token"},
                retryable=code not in {"authentication_error", "legacy_token_disabled"},
            )
        return payload.get("data") or {}

    async def health(self, secret: str | None) -> dict[str, Any]:
        if not secret:
            raise ProviderError("DropMail account token is not configured", provider=self.id, permanent=True)
        await self._graphql(secret, "query {domains {id, name}}")
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        if not secret:
            return []
        data = await self._graphql(secret, "query {domains {id, name, expiresAt, availableVia}}")
        return [
            Domain(str(item["name"]).lower(), self.id, True, detail={"id": item.get("id")})
            for item in data.get("domains", [])
            if isinstance(item, dict) and item.get("name")
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        if not secret:
            raise ProviderError("DropMail account token is not configured", provider=self.id, permanent=True)
        domain_id = None
        if domain:
            for item in await self.domains(secret):
                if item.domain == domain.lower():
                    domain_id = item.detail.get("id")
                    break
        if domain_id:
            query = (
                "mutation ($input: IntroduceSessionInput) "
                "{introduceSession(input: $input) {id, expiresAt, addresses {address}}}"
            )
            data = await self._graphql(secret, query, {"input": {"withAddress": True, "domainId": domain_id}})
        else:
            data = await self._graphql(
                secret, "mutation {introduceSession {id, expiresAt, addresses {address}}}"
            )
        session = data.get("introduceSession") or {}
        addresses = session.get("addresses") or [{}]
        chosen = str(addresses[0].get("address") or "")
        return Account(
            address=chosen,
            token=str(session.get("id") or ""),
            provider=self.id,
            expires_at=session.get("expiresAt"),
            requested_address=address,
            fallback=bool(address and chosen.lower() != address.lower()),
        )

    async def inbox(self, secret, token) -> list[Message]:
        if not secret:
            raise ProviderError("DropMail account token is not configured", provider=self.id, permanent=True)
        query = (
            "query ($id: ID!) {session(id: $id) {addresses {address} "
            "mails {id, rawSize, fromAddr, toAddr, text, headerSubject, headerFrom, receivedAt, html}}}"
        )
        data = await self._graphql(secret, query, {"id": token})
        session = data.get("session") or {}
        recipient = str(((session.get("addresses") or [{}])[0]).get("address") or "")
        result = []
        for item in session.get("mails", []) or []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("headerFrom") or item.get("fromAddr"))
            text = str(item.get("text") or "")
            result.append(
                Message(
                    id=str(item.get("id") or _message_id(item.get("fromAddr"), item.get("headerSubject"), item.get("receivedAt"))),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address or str(item.get("fromAddr") or ""),
                    recipient=str(item.get("toAddr") or recipient),
                    subject=str(item.get("headerSubject") or "(no subject)"),
                    intro=text,
                    text=text,
                    html=str(item.get("html") or ""),
                    created_at=_iso(item.get("receivedAt")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        for item in await self.inbox(secret, token):
            if item.id == message_id:
                return item
        raise ProviderError("message not found", provider=self.id, status=404, permanent=True)


class TempMailLolAdapter(HttpAdapter):
    id = "tempmail.lol"
    name = "TempMail.lol"
    docs = "https://tempmail.lol/api"
    base = "https://api.tempmail.lol/v2"
    priority = 50
    requires_key = True
    capabilities = frozenset({"create", "inbox", "message"})

    def _headers(self, secret: str | None) -> dict[str, str]:
        return {"Authorization": f"Bearer {secret}"} if secret else {}

    async def health(self, secret: str | None) -> dict[str, Any]:
        if not secret:
            raise ProviderError("TempMail.lol API key is not configured", provider=self.id, permanent=True)
        await self._request("GET", self._url("/inbox"), params={"token": "probe"}, headers=self._headers(secret))
        return {"status": "healthy"}

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        body = {"domain": domain, "prefix": local or (address.split("@")[0] if address and "@" in address else None)}
        payload = (
            await self._request("POST", self._url("/inbox/create"), headers=self._headers(secret), json_body=body)
        ).json()
        return Account(
            address=str(payload["address"]),
            token=str(payload["token"]),
            provider=self.id,
            requested_address=address,
            fallback=bool(address and str(payload["address"]).lower() != address.lower()),
        )

    async def _emails(self, token: str) -> list[dict[str, Any]]:
        payload = (await self._request("GET", self._url("/inbox"), params={"token": token})).json()
        if payload.get("expired"):
            raise ProviderError("TempMail.lol inbox expired", provider=self.id, status=410, permanent=True)
        return [item for item in payload.get("emails") or [] if isinstance(item, dict)]

    async def inbox(self, secret, token) -> list[Message]:
        result = []
        for item in await self._emails(token):
            name, address = _sender(item.get("from"))
            body = str(item.get("body") or "")
            html = str(item.get("html") or "")
            result.append(
                Message(
                    id=str(item.get("id") or _message_id(item.get("from"), item.get("subject"), item.get("date"))),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient=str(item.get("to") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=body,
                    text=body or _html_text(html),
                    html=html,
                    created_at=_iso(item.get("date")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        for item in await self.inbox(secret, token):
            if item.id == message_id:
                return item
        raise ProviderError("message not found", provider=self.id, status=404, permanent=True)


class TempMailPlusAdapter(HttpAdapter):
    id = "temp-mail.plus"
    name = "Temp-Mail.plus"
    docs = "https://temp-mail.plus/api-docs"
    base = "https://temp-mail.plus/api/v1"
    priority = 55
    requires_key = True
    capabilities = frozenset({"domains", "create", "inbox", "message", "delete-message", "delete-account"})

    def _key(self, secret: str | None) -> str:
        if not secret:
            raise ProviderError("Temp-Mail.plus API key is not configured", provider=self.id, permanent=True)
        return urllib.parse.quote(secret, safe="")

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url(f"/domains/{self._key(secret)}/free"))
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url(f"/domains/{self._key(secret)}/free"))).json()
        items = ((payload.get("data") or {}).get("domains") or [])
        return [
            Domain(str(item["domain"]).lower(), self.id)
            for item in items
            if isinstance(item, dict) and item.get("domain")
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        body: dict[str, Any] = {}
        if address and "@" in address:
            body["email"] = address.split("@")[0]
            body["domain"] = address.split("@")[-1]
        elif domain:
            body["domain"] = domain
        if local:
            body["email"] = local
        payload = (
            await self._request("POST", self._url(f"/email/create/{self._key(secret)}"), json_body=body)
        ).json()
        data = payload.get("data") or {}
        return Account(
            address=str(data.get("email") or ""),
            token=str(data.get("email_token") or ""),
            provider=self.id,
            expires_at=data.get("expire_at"),
            requested_address=address,
            fallback=bool(address and str(data.get("email") or "").lower() != address.lower()),
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request("GET", self._url(f"/messages/{urllib.parse.quote(token, safe='')}/{self._key(secret)}"))
        ).json()
        result = []
        for item in payload.get("messages") or []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("from_email") or item.get("from"))
            result.append(
                Message(
                    id=str(item.get("id")),
                    provider=self.id,
                    sender_name=str(item.get("from") or name),
                    sender_address=address,
                    recipient=str(item.get("to") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro="",
                    text="",
                    html="",
                    created_at=_iso(item.get("receivedAt")),
                    seen=str(item.get("is_seen") or "0") not in {"0", "false", "False"},
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = (
            await self._request("GET", self._url(f"/message/{urllib.parse.quote(message_id, safe='')}/{self._key(secret)}"))
        ).json()
        data = payload.get("data") or {}
        html = str(data.get("body") or data.get("html") or "")
        name, address = _sender(data.get("from_email") or data.get("from"))
        return Message(
            id=str(data.get("id") or message_id),
            provider=self.id,
            sender_name=str(data.get("from") or name),
            sender_address=address,
            recipient=str(data.get("to") or ""),
            subject=str(data.get("subject") or "(no subject)"),
            intro="",
            text=str(data.get("text") or _html_text(html)),
            html=html,
            created_at=_iso(data.get("receivedAt")),
        )

    async def delete_message(self, secret, token, message_id) -> None:
        await self._request("POST", self._url(f"/message/delete/{urllib.parse.quote(message_id, safe='')}/{self._key(secret)}"))

    async def delete_account(self, secret, token) -> None:
        await self._request("POST", self._url(f"/email/delete/{urllib.parse.quote(token, safe='')}/{self._key(secret)}"))


class TempInboxToolAdapter(HttpAdapter):
    id = "tempinboxtool"
    name = "TempInboxTool"
    docs = "https://tempinboxtool.com/en/temp-mail-api/"
    base = "https://tempinboxtool.com/api/v1"
    priority = 60
    requires_key = True
    capabilities = frozenset({"domains", "create", "inbox", "message", "delete-message", "delete-account"})

    def _headers(self, secret: str | None) -> dict[str, str]:
        if not secret:
            raise ProviderError("TempInboxTool API key is not configured", provider=self.id, permanent=True)
        return {"Authorization": f"Bearer {secret}"}

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/domains"), headers=self._headers(secret))
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/domains"), headers=self._headers(secret))).json()
        items = payload.get("domains") if isinstance(payload, dict) else payload
        return [
            Domain(str(item["domain"] if isinstance(item, dict) else item).lower(), self.id)
            for item in items or []
            if (item.get("domain") if isinstance(item, dict) else item)
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        body: dict[str, Any] = {"ttl": 3600}
        if domain:
            body["domain"] = domain
        payload = (
            await self._request("POST", self._url("/mailboxes"), headers=self._headers(secret), json_body=body)
        ).json()
        return Account(
            address=str(payload.get("address") or ""),
            token=str(payload.get("id") or ""),
            provider=self.id,
            requested_address=address,
            fallback=bool(address and str(payload.get("address") or "").lower() != address.lower()),
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET",
                self._url(f"/mailboxes/{urllib.parse.quote(token, safe='')}/messages"),
                headers=self._headers(secret),
            )
        ).json()
        items = payload.get("messages") if isinstance(payload, dict) else payload
        result = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("from") or item.get("sender"))
            result.append(
                Message(
                    id=str(item.get("id")),
                    provider=self.id,
                    sender_name=str(item.get("sender_name") or name),
                    sender_address=address,
                    recipient=str(item.get("to") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=str(item.get("preview") or item.get("intro") or ""),
                    text="",
                    html="",
                    created_at=_iso(item.get("received_at") or item.get("created_at")),
                    seen=bool(item.get("seen")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = (
            await self._request(
                "GET",
                self._url(f"/mailboxes/{urllib.parse.quote(token, safe='')}/messages/{urllib.parse.quote(message_id, safe='')}"),
                headers=self._headers(secret),
            )
        ).json()
        html = str(payload.get("html") or "")
        name, address = _sender(payload.get("from") or payload.get("sender"))
        return Message(
            id=str(payload.get("id") or message_id),
            provider=self.id,
            sender_name=str(payload.get("sender_name") or name),
            sender_address=address,
            recipient=str(payload.get("to") or ""),
            subject=str(payload.get("subject") or "(no subject)"),
            intro="",
            text=str(payload.get("text") or _html_text(html)),
            html=html,
            created_at=_iso(payload.get("received_at") or payload.get("created_at")),
        )

    async def delete_message(self, secret, token, message_id) -> None:
        await self._request(
            "DELETE",
            self._url(f"/mailboxes/{urllib.parse.quote(token, safe='')}/messages/{urllib.parse.quote(message_id, safe='')}"),
            headers=self._headers(secret),
        )

    async def delete_account(self, secret, token) -> None:
        await self._request(
            "DELETE", self._url(f"/mailboxes/{urllib.parse.quote(token, safe='')}"), headers=self._headers(secret)
        )


class YelMailAdapter(HttpAdapter):
    id = "yelmail"
    name = "YelMail"
    docs = "https://yelmail.com/developers"
    base = "https://yelmail.com/api/v1"
    priority = 65
    requires_key = True
    capabilities = frozenset({"domains", "create", "inbox", "message", "delete-message", "delete-account"})

    def _headers(self, secret: str | None) -> dict[str, str]:
        if not secret:
            raise ProviderError("YelMail API key is not configured", provider=self.id, permanent=True)
        return {"Authorization": f"Bearer {secret}"}

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/domains"), headers=self._headers(secret))
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/domains"), headers=self._headers(secret))).json()
        items = payload.get("domains") if isinstance(payload, dict) else payload
        return [
            Domain(str(item["domain"] if isinstance(item, dict) else item).lower(), self.id)
            for item in items or []
            if (item.get("domain") if isinstance(item, dict) else item)
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        body: dict[str, Any] = {}
        if address and "@" in address:
            body["localPart"] = address.split("@")[0]
            body["domain"] = address.split("@")[-1]
        payload = (
            await self._request("POST", self._url("/inboxes"), headers=self._headers(secret), json_body=body)
        ).json()
        data = payload.get("inbox") or payload
        return Account(
            address=str(data.get("address") or data.get("email") or ""),
            token=str(data.get("id") or ""),
            provider=self.id,
            requested_address=address,
            fallback=bool(address and str(data.get("address") or data.get("email") or "").lower() != address.lower()),
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET",
                self._url(f"/inboxes/{urllib.parse.quote(token, safe='')}/messages"),
                headers=self._headers(secret),
            )
        ).json()
        items = payload.get("messages") if isinstance(payload, dict) else payload
        result = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("from"))
            result.append(
                Message(
                    id=str(item.get("id")),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient=str(item.get("to") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=str(item.get("preview") or ""),
                    text="",
                    html="",
                    created_at=_iso(item.get("receivedAt") or item.get("createdAt")),
                    seen=bool(item.get("seen")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = (
            await self._request("GET", self._url(f"/messages/{urllib.parse.quote(message_id, safe='')}"), headers=self._headers(secret))
        ).json()
        data = payload.get("message") or payload
        html = str(data.get("html") or "")
        name, address = _sender(data.get("from"))
        return Message(
            id=str(data.get("id") or message_id),
            provider=self.id,
            sender_name=name,
            sender_address=address,
            recipient=str(data.get("to") or ""),
            subject=str(data.get("subject") or "(no subject)"),
            intro="",
            text=str(data.get("text") or _html_text(html)),
            html=html,
            created_at=_iso(data.get("receivedAt") or data.get("createdAt")),
        )

    async def delete_message(self, secret, token, message_id) -> None:
        await self._request("DELETE", self._url(f"/messages/{urllib.parse.quote(message_id, safe='')}"), headers=self._headers(secret))

    async def delete_account(self, secret, token) -> None:
        await self._request("DELETE", self._url(f"/inboxes/{urllib.parse.quote(token, safe='')}"), headers=self._headers(secret))


class TempMailFishAdapter(HttpAdapter):
    id = "tempmail.fish"
    name = "TempMail.fish"
    docs = "https://tempmail.fish/api"
    base = "https://api.tempmail.fish/v1"
    priority = 70
    requires_key = True
    capabilities = frozenset({"domains", "create", "inbox", "message", "delete-account"})

    def _headers(self, secret: str | None) -> dict[str, str]:
        if not secret:
            raise ProviderError("TempMail.fish API key is not configured", provider=self.id, permanent=True)
        return {"X-API-Key": secret}

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/emails/domains"), headers=self._headers(secret))
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/emails/domains"), headers=self._headers(secret))).json()
        items = payload if isinstance(payload, list) else payload.get("domains", [])
        return [
            Domain(str(item["domain"] if isinstance(item, dict) else item).lower(), self.id)
            for item in items or []
            if (item.get("domain") if isinstance(item, dict) else item)
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        if address and "@" in address and (domain or address.split("@")[-1]):
            body = {"alias": address.split("@")[0], "domain": address.split("@")[-1]}
            payload = (
                await self._request("POST", self._url("/emails/custom"), headers=self._headers(secret), json_body=body)
            ).json()
        else:
            payload = (await self._request("POST", self._url("/emails"), headers=self._headers(secret))).json()
        return Account(
            address=str(payload.get("email") or ""),
            token=str(payload.get("email") or ""),
            provider=self.id,
            requested_address=address,
            fallback=bool(address and str(payload.get("email") or "").lower() != address.lower()),
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request("GET", self._url(f"/emails/{urllib.parse.quote(token, safe='')}"), headers=self._headers(secret))
        ).json()
        items = payload if isinstance(payload, list) else payload.get("emails", [])
        result = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("from"))
            text = str(item.get("textBody") or "")
            result.append(
                Message(
                    id=str(item.get("id") or _message_id(item.get("from"), item.get("subject"), item.get("timestamp"))),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient=str(item.get("to") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=text,
                    text=text,
                    html=str(item.get("htmlBody") or ""),
                    created_at=_iso(item.get("timestamp")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        for item in await self.inbox(secret, token):
            if item.id == message_id:
                return item
        raise ProviderError("message not found", provider=self.id, status=404, permanent=True)

    async def delete_account(self, secret, token) -> None:
        await self._request("DELETE", self._url(f"/emails/{urllib.parse.quote(token, safe='')}"), headers=self._headers(secret))


class MailsacAdapter(HttpAdapter):
    id = "mailsac"
    name = "Mailsac"
    docs = "https://mailsac.com/pages/email-testing-api/"
    base = "https://mailsac.com/api"
    priority = 75
    requires_key = True
    capabilities = frozenset({"domains", "create", "inbox", "message", "delete-message", "delete-account"})

    def _headers(self, secret: str | None) -> dict[str, str]:
        if not secret:
            raise ProviderError("Mailsac API key is not configured", provider=self.id, permanent=True)
        return {"Mailsac-Key": secret}

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/domains"), headers=self._headers(secret))
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/domains"), headers=self._headers(secret))).json()
        items = payload if isinstance(payload, list) else payload.get("domains", [])
        return [
            Domain(str(item["domain"] if isinstance(item, dict) else item).lower(), self.id)
            for item in items or []
            if (item.get("domain") if isinstance(item, dict) else item)
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        if not address:
            domains = await self.domains(secret)
            if not domains:
                raise ProviderError("Mailsac has no available domain", provider=self.id, retryable=True)
            address = f"{secrets.token_hex(6)}@{domains[0].domain}"
        await self._request("POST", self._url(f"/addresses/{urllib.parse.quote(address, safe='')}"), headers=self._headers(secret), json_body={})
        return Account(address=address, token=address, provider=self.id, requested_address=address)

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET",
                self._url(f"/addresses/{urllib.parse.quote(token, safe='')}/messages"),
                params={"limit": 50},
                headers=self._headers(secret),
            )
        ).json()
        result = []
        for item in payload if isinstance(payload, list) else []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("from"))
            result.append(
                Message(
                    id=str(item.get("_id")),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient=token,
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=str(item.get("preview") or ""),
                    text="",
                    html="",
                    created_at=_iso(item.get("received")),
                    seen=bool(item.get("read")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = (
            await self._request(
                "GET",
                self._url(f"/addresses/{urllib.parse.quote(token, safe='')}/messages/{urllib.parse.quote(message_id, safe='')}"),
                headers=self._headers(secret),
            )
        ).json()
        html = str(payload.get("html") or "")
        name, address = _sender(payload.get("from"))
        return Message(
            id=str(payload.get("_id") or message_id),
            provider=self.id,
            sender_name=name,
            sender_address=address,
            recipient=token,
            subject=str(payload.get("subject") or "(no subject)"),
            intro="",
            text=str(payload.get("text") or _html_text(html)),
            html=html,
            created_at=_iso(payload.get("received")),
        )

    async def delete_message(self, secret, token, message_id) -> None:
        await self._request(
            "DELETE",
            self._url(f"/addresses/{urllib.parse.quote(token, safe='')}/messages/{urllib.parse.quote(message_id, safe='')}"),
            headers=self._headers(secret),
        )

    async def delete_account(self, secret, token) -> None:
        await self._request("DELETE", self._url(f"/addresses/{urllib.parse.quote(token, safe='')}"), headers=self._headers(secret))


class MailSlurpAdapter(HttpAdapter):
    id = "mailslurp"
    name = "MailSlurp"
    docs = "https://www.mailslurp.com/"
    base = "https://api.mailslurp.com"
    priority = 85
    requires_key = True
    capabilities = frozenset({"create", "inbox", "message", "delete-message", "delete-account"})

    def _headers(self, secret: str | None) -> dict[str, str]:
        if not secret:
            raise ProviderError("MailSlurp API key is not configured", provider=self.id, permanent=True)
        return {"x-api-key": secret}

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/inboxes"), params={"size": 1}, headers=self._headers(secret))
        return {"status": "healthy"}

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        body: dict[str, Any] = {"expiresIn": 3_600_000}
        if address:
            body["emailAddress"] = address
        payload = (
            await self._request("POST", self._url("/inboxes"), headers=self._headers(secret), json_body=body)
        ).json()
        return Account(
            address=str(payload.get("emailAddress") or ""),
            token=str(payload.get("id") or ""),
            provider=self.id,
            requested_address=address,
            fallback=bool(address and str(payload.get("emailAddress") or "").lower() != address.lower()),
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET", self._url(f"/inboxes/{urllib.parse.quote(token, safe='')}/emails"), headers=self._headers(secret)
            )
        ).json()
        items = payload.get("content") if isinstance(payload, dict) else payload
        result = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("from"))
            result.append(
                Message(
                    id=str(item.get("id")),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient=str(item.get("to") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=str(item.get("body") or "")[:180],
                    text="",
                    html="",
                    created_at=_iso(item.get("createdAt")),
                    seen=bool(item.get("read")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = (
            await self._request("GET", self._url(f"/emails/{urllib.parse.quote(message_id, safe='')}"), headers=self._headers(secret))
        ).json()
        html = str(payload.get("body") or "")
        name, address = _sender(payload.get("from"))
        return Message(
            id=str(payload.get("id") or message_id),
            provider=self.id,
            sender_name=name,
            sender_address=address,
            recipient=str(payload.get("to") or ""),
            subject=str(payload.get("subject") or "(no subject)"),
            intro="",
            text=_html_text(html),
            html=html,
            created_at=_iso(payload.get("createdAt")),
        )

    async def delete_message(self, secret, token, message_id) -> None:
        await self._request("DELETE", self._url(f"/emails/{urllib.parse.quote(message_id, safe='')}"), headers=self._headers(secret))

    async def delete_account(self, secret, token) -> None:
        await self._request("DELETE", self._url(f"/inboxes/{urllib.parse.quote(token, safe='')}"), headers=self._headers(secret))


class TempMailOrgAdapter(HttpAdapter):
    id = "temp-mail.org"
    name = "Temp-Mail.org"
    docs = "https://temp-mail.org/en/api"
    base = "https://temp-mail44.p.rapidapi.com/api/v3"
    priority = 90
    requires_key = True
    key_label = "RapidAPI key"
    capabilities = frozenset({"domains", "create", "inbox", "message", "delete-account"})

    def _headers(self, secret: str | None) -> dict[str, str]:
        if not secret:
            raise ProviderError("Temp-Mail.org RapidAPI key is not configured", provider=self.id, permanent=True)
        return {"X-RapidAPI-Key": secret, "X-RapidAPI-Host": "temp-mail44.p.rapidapi.com"}

    async def health(self, secret: str | None) -> dict[str, Any]:
        await self._request("GET", self._url("/domains"), headers=self._headers(secret))
        return {"status": "healthy"}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/domains"), headers=self._headers(secret))).json()
        items = payload.get("domains") if isinstance(payload, dict) else payload
        return [
            Domain(str(item["domain"] if isinstance(item, dict) else item).lower(), self.id)
            for item in items or []
            if (item.get("domain") if isinstance(item, dict) else item)
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        payload = (await self._request("POST", self._url("/email/new"), headers=self._headers(secret), json_body={})).json()
        data = payload.get("email") or payload
        return Account(
            address=str(data.get("address") or data.get("email") or ""),
            token=str(data.get("token") or data.get("id") or ""),
            provider=self.id,
            requested_address=address,
            fallback=bool(address and str(data.get("address") or data.get("email") or "").lower() != address.lower()),
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET", self._url(f"/email/{urllib.parse.quote(token, safe='')}/messages"), headers=self._headers(secret)
            )
        ).json()
        items = payload.get("messages") if isinstance(payload, dict) else payload
        result = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            name, address = _sender(item.get("from"))
            result.append(
                Message(
                    id=str(item.get("id") or item.get("_id")),
                    provider=self.id,
                    sender_name=name,
                    sender_address=address,
                    recipient=str(item.get("to") or ""),
                    subject=str(item.get("subject") or "(no subject)"),
                    intro=str(item.get("intro") or item.get("preview") or ""),
                    text="",
                    html="",
                    created_at=_iso(item.get("createdAt") or item.get("date")),
                )
            )
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = (
            await self._request(
                "GET",
                self._url(f"/email/{urllib.parse.quote(token, safe='')}/messages/{urllib.parse.quote(message_id, safe='')}"),
                headers=self._headers(secret),
            )
        ).json()
        data = payload.get("message") or payload
        html = str(data.get("body") or data.get("html") or "")
        name, address = _sender(data.get("from"))
        return Message(
            id=str(data.get("id") or message_id),
            provider=self.id,
            sender_name=name,
            sender_address=address,
            recipient=str(data.get("to") or ""),
            subject=str(data.get("subject") or "(no subject)"),
            intro="",
            text=str(data.get("text") or _html_text(html)),
            html=html,
            created_at=_iso(data.get("createdAt") or data.get("date")),
        )

    async def delete_account(self, secret, token) -> None:
        await self._request("DELETE", self._url(f"/email/{urllib.parse.quote(token, safe='')}"), headers=self._headers(secret))


class OneTimeMailAdapter(HttpAdapter):
    """1Time Mail (mail-server.1timetech.com) uses a reversed-base64 JSON envelope."""

    id = "1timetech"
    name = "1Time Mail"
    docs = "https://instant-mail.1timetech.com"
    base = "https://mail-server.1timetech.com/api"
    priority = 22
    capabilities = frozenset({"domains", "create", "inbox", "message"})

    async def _payload(self, response: httpx.Response) -> Any:
        return _one_time_payload(self.id, _reversed_json(response.json()))

    async def health(self, secret: str | None) -> dict[str, Any]:
        payload = await self._payload(await self._request("GET", self._url("/domains")))
        domains = payload.get("domains") if isinstance(payload, dict) else []
        return {"status": "healthy", "domains": len(domains or [])}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = await self._payload(await self._request("GET", self._url("/domains")))
        items = payload.get("domains") if isinstance(payload, dict) else []
        return [
            Domain(str(name).strip().lower(), self.id)
            for name in (items or [])
            if isinstance(name, str) and "." in name
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        requested_local = local or (address.split("@")[0] if address and "@" in address else None)
        requested_domain = domain or (address.split("@")[-1] if address and "@" in address else None)
        body: dict[str, Any] = {}
        if requested_local:
            body["name"] = requested_local
        if requested_domain:
            body["domain"] = requested_domain
        payload = await self._payload(await self._request("POST", self._url("/email"), json_body=body))
        if not isinstance(payload, dict):
            raise ProviderError("1Time Mail returned an invalid mailbox", provider=self.id, permanent=True)
        email = str(payload.get("email") or "").strip()
        mailbox_id = str(payload.get("id") or payload.get("_id") or "").strip()
        if not email:
            raise ProviderError("1Time Mail returned no address", provider=self.id, retryable=True)
        return Account(
            address=email,
            token=mailbox_id or email,
            provider=self.id,
            requested_address=address,
            fallback=bool(address and email.lower() != address.lower()),
            detail={"mailboxId": mailbox_id},
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = await self._payload(
            await self._request("GET", self._url(f"/email/{urllib.parse.quote(token, safe='')}/messages"))
        )
        items = payload if isinstance(payload, list) else (payload.get("messages") or payload.get("items") or [])
        result: list[Message] = []
        for index, item in enumerate(items if isinstance(items, list) else []):
            try:
                result.append(_parse_message(item, self.id, f"{token}:{index}"))
            except ProviderError:
                continue
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = await self._payload(
            await self._request(
                "GET",
                self._url(
                    f"/email/{urllib.parse.quote(token, safe='')}/messages/{urllib.parse.quote(message_id, safe='')}"
                ),
            )
        )
        if isinstance(payload, dict) and isinstance(payload.get("message"), dict):
            payload = payload["message"]
        if not payload:
            raise ProviderError("message not found", provider=self.id, status=404, permanent=True)
        return _parse_message(payload, self.id, message_id)


class OneTimeMail2Adapter(OneTimeMailAdapter):
    id = "1timetech2"
    name = "1Time Mail 2"
    base = "https://mail-server-2.1timetech.com/api"
    priority = 23


class TempMailIoAdapter(HttpAdapter):
    """The public temp-mail.io web client uses this unauthenticated v3 API."""

    id = "temp-mail.io"
    name = "Temp Mail (temp-mail.io)"
    docs = "https://docs.temp-mail.io"
    base = "https://api.internal.temp-mail.io/api"
    priority = 24
    capabilities = frozenset({"domains", "create", "inbox", "message"})

    async def health(self, secret: str | None) -> dict[str, Any]:
        payload = (await self._request("GET", self._url("/v3/domains"))).json()
        items = payload.get("domains") if isinstance(payload, dict) else []
        return {"status": "healthy", "domains": len(items or [])}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/v3/domains"))).json()
        items = payload.get("domains") if isinstance(payload, dict) else []
        return [
            Domain(str(item.get("name")).strip().lower(), self.id)
            for item in (items or [])
            if isinstance(item, dict) and item.get("name") and item.get("type") != "premium"
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        chosen_local = local or (address.split("@")[0] if address and "@" in address else None) or secrets.token_hex(6)
        chosen_domain = domain or (address.split("@")[-1] if address and "@" in address else None)
        body: dict[str, Any] = {"name": re.sub(r"[^a-z0-9._-]", "", chosen_local.lower())[:64] or secrets.token_hex(6)}
        if chosen_domain:
            body["domain"] = chosen_domain.lower()
        payload = (await self._request("POST", self._url("/v3/email/new"), json_body=body)).json()
        if not isinstance(payload, dict) or not payload.get("email"):
            raise ProviderError("temp-mail.io returned no address", provider=self.id, retryable=True)
        email = str(payload["email"]).strip()
        return Account(
            address=email,
            token=email,
            provider=self.id,
            requested_address=address,
            fallback=bool(address and email.lower() != address.lower()),
            detail={"upstreamToken": payload.get("token")},
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET",
                self._url(f"/v3/email/{urllib.parse.quote(token, safe='@')}/messages"),
                params={"limit": 100},
            )
        ).json()
        items = payload if isinstance(payload, list) else (payload.get("messages") or payload.get("items") or [])
        result: list[Message] = []
        for index, item in enumerate(items if isinstance(items, list) else []):
            try:
                result.append(_parse_message(item, self.id, f"{token}:{index}"))
            except ProviderError:
                continue
        return result

    async def message(self, secret, token, message_id) -> Message:
        try:
            payload = (
                await self._request(
                    "GET",
                    self._url(
                        f"/v3/email/{urllib.parse.quote(token, safe='@')}/messages/"
                        f"{urllib.parse.quote(message_id, safe='')}"
                    ),
                )
            ).json()
        except ProviderError as exc:
            if exc.status not in {400, 404, 405}:
                raise
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("message"), dict):
            payload = payload["message"]
        if isinstance(payload, dict) and (payload.get("code") or payload.get("error")):
            payload = None
        if isinstance(payload, dict) and payload:
            return _parse_message(payload, self.id, message_id)
        for item in await self.inbox(secret, token):
            if item.id == message_id:
                return item
        raise ProviderError("message not found", provider=self.id, status=404, permanent=True)


class TempMailIoOfficialAdapter(HttpAdapter):
    """Premium API documented at docs.temp-mail.io; needs an X-API-Key."""

    id = "temp-mail.io-official"
    name = "Temp Mail API (official)"
    docs = "https://docs.temp-mail.io/docs/getting-started"
    base = "https://api.temp-mail.io"
    priority = 26
    requires_key = True
    key_label = "Temp Mail API key"
    capabilities = frozenset({"domains", "create", "inbox", "message", "delete-account", "delete-message"})

    def _headers(self, secret: str | None) -> dict[str, str]:
        return {"X-API-Key": secret or ""}

    async def health(self, secret: str | None) -> dict[str, Any]:
        payload = (await self._request("GET", self._url("/v1/domains"), headers=self._headers(secret))).json()
        items = payload.get("domains") if isinstance(payload, dict) else []
        return {"status": "healthy", "domains": len(items or [])}

    async def domains(self, secret: str | None) -> list[Domain]:
        payload = (await self._request("GET", self._url("/v1/domains"), headers=self._headers(secret))).json()
        items = payload.get("domains") if isinstance(payload, dict) else []
        return [
            Domain(str(item.get("domain") or item.get("name")).strip().lower(), self.id)
            for item in (items or [])
            if isinstance(item, dict) and (item.get("domain") or item.get("name"))
        ]

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        payload = (
            await self._request("POST", self._url("/v1/emails"), headers=self._headers(secret), json_body={})
        ).json()
        email = str(payload.get("email") or "").strip() if isinstance(payload, dict) else ""
        if not email:
            raise ProviderError("Temp Mail API returned no address", provider=self.id, retryable=True)
        return Account(
            address=email,
            token=email,
            provider=self.id,
            requested_address=address,
            fallback=bool(address and email.lower() != address.lower()),
            detail={"ttl": payload.get("ttl")},
        )

    async def inbox(self, secret, token) -> list[Message]:
        payload = (
            await self._request(
                "GET",
                self._url(f"/v1/emails/{urllib.parse.quote(token, safe='@')}/messages"),
                headers=self._headers(secret),
            )
        ).json()
        items = payload.get("messages") if isinstance(payload, dict) else payload
        result: list[Message] = []
        for index, item in enumerate(items if isinstance(items, list) else []):
            try:
                result.append(_parse_message(item, self.id, f"{token}:{index}"))
            except ProviderError:
                continue
        return result

    async def message(self, secret, token, message_id) -> Message:
        payload = (
            await self._request(
                "GET",
                self._url(f"/v1/messages/{urllib.parse.quote(message_id, safe='')}"),
                headers=self._headers(secret),
            )
        ).json()
        return _parse_message(payload, self.id, message_id)

    async def delete_message(self, secret, token, message_id) -> None:
        await self._request(
            "DELETE",
            self._url(f"/v1/messages/{urllib.parse.quote(message_id, safe='')}"),
            headers=self._headers(secret),
        )

    async def delete_account(self, secret, token) -> None:
        await self._request(
            "DELETE",
            self._url(f"/v1/emails/{urllib.parse.quote(token, safe='@')}"),
            headers=self._headers(secret),
        )


class UnavailableAdapter(Adapter):
    available = False

    def __init__(
        self,
        *,
        id: str,
        name: str,
        docs: str,
        reason: str,
        priority: int = 200,
        requires_key: bool = False,
        key_label: str = "API key",
    ) -> None:
        self.id = id
        self.name = name
        self.docs = docs
        self.unavailable_reason = reason
        self.priority = priority
        self.requires_key = requires_key
        self.key_label = key_label

    async def health(self, secret: str | None) -> dict[str, Any]:
        raise ProviderError(self.unavailable_reason, provider=self.id, permanent=True, code="unavailable")

    async def create(self, secret, *, address=None, domain=None, local=None, password=None) -> Account:
        raise ProviderError(self.unavailable_reason, provider=self.id, permanent=True, code="unavailable")
