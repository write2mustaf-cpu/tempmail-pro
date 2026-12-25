"""1Time Mail (mail-server.1timetech.com) adapters."""
from __future__ import annotations

import urllib.parse
from typing import Any

import httpx

from .base import Account, Domain, Message, ProviderError
from .common import _one_time_payload, _parse_message, _reversed_json
from .http import HttpMailProvider


class OneTimeMailAdapter(HttpMailProvider):
    """1Time Mail uses a reversed-base64 JSON envelope."""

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
