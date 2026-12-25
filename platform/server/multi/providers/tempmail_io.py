"""Temp Mail (temp-mail.io) adapters: the public v3 API and the official keyed API."""
from __future__ import annotations

import re
import secrets
import urllib.parse
from typing import Any

from .base import Account, Domain, Message, ProviderError
from .common import _parse_message
from .http import HttpMailProvider


class TempMailIoAdapter(HttpMailProvider):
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


class TempMailIoOfficialAdapter(HttpMailProvider):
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
