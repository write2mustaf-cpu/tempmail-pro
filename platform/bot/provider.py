"""Unified provider layer for the Telegram bot.

The platform already exposes many mail adapters behind one API.  This module
adds the bot-side cache, periodic health checks and per-domain fallback so a
single unhealthy provider never makes mailbox creation fail.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

LOG = logging.getLogger("tempmailpro.bot.providers")


class ProviderHub:
    def __init__(self, platform: Any, interval: int = 180) -> None:
        self.platform = platform
        self.interval = max(30, int(interval))
        self.catalog: dict[str, Any] = {}
        self.domains: list[dict[str, Any]] = []
        self.checked_at = 0.0
        self.error = ""
        self._task: asyncio.Task[Any] | None = None
        self._lock = asyncio.Lock()

    async def refresh(self, force: bool = False) -> dict[str, Any]:
        if not force and self.checked_at and time.monotonic() - self.checked_at < 45:
            return self.snapshot()
        async with self._lock:
            try:
                catalog = await self.platform.provider_catalog()
                if isinstance(catalog, dict):
                    self.catalog = catalog
                records = await self.platform.domain_records()
                if isinstance(records, list):
                    self.domains = [item for item in records if isinstance(item, dict)]
                self.error = ""
            except Exception as exc:
                self.error = str(exc)[:240]
                LOG.warning("provider refresh failed: %s", exc)
            self.checked_at = time.monotonic()
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        providers = self.catalog.get("providers") or []
        if isinstance(providers, dict):
            providers = providers.get("providers") or list(providers.values())
        multi = self.catalog.get("multiProviders") or []
        if isinstance(multi, dict):
            multi = multi.get("providers") or list(multi.values())
        combined = []
        seen = set()
        for item in list(providers) + list(multi):
            if not isinstance(item, dict):
                continue
            provider_id = str(item.get("id") or item.get("provider") or "")
            if not provider_id or provider_id in seen:
                continue
            seen.add(provider_id)
            combined.append(item)
        healthy = 0
        for item in combined:
            health = item.get("health")
            status = item.get("status")
            if isinstance(health, dict):
                status = health.get("status") or status
            if str(status or "").lower() in {"healthy", "active", "ok"}:
                healthy += 1
        active_domains = [item for item in self.domains if item.get("isActive", True)]
        return {
            "providers": combined,
            "domains": active_domains,
            "healthy": healthy,
            "total": len(combined),
            "error": self.error,
            "checkedAt": self.checked_at,
        }

    def domain_names(self) -> list[str]:
        names = []
        for item in self.domains:
            domain = str(item.get("domain") or "").strip().lower()
            if domain and item.get("isActive", True) and domain not in names:
                names.append(domain)
        return names

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._health_loop())

    async def _health_loop(self) -> None:
        while True:
            await self.refresh(force=True)
            await asyncio.sleep(self.interval)

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass

    async def create_mailbox(
        self,
        alias: str | None,
        domain: str | None = None,
        preferred: str = "",
    ) -> dict[str, Any]:
        if not self.domains:
            await self.refresh()
        candidates: list[str] = []
        if domain:
            candidates.append(domain.strip().lower())
        preferred = str(preferred or "").strip().lower()
        if preferred:
            candidates.append(preferred)
        for name in self.domain_names():
            if name not in candidates:
                candidates.append(name)
        last_error: Exception | None = None
        for candidate in candidates:
            try:
                mailbox = await self.platform.create_mailbox(alias, candidate)
                if isinstance(mailbox, dict) and mailbox.get("address") and mailbox.get("token"):
                    mailbox.setdefault("domain", candidate)
                    return mailbox
                raise RuntimeError("provider returned an incomplete mailbox")
            except Exception as exc:
                last_error = exc
                LOG.warning("mailbox creation failed on %s: %s", candidate, exc)
        if not candidates:
            return await self.platform.create_mailbox(alias, domain)
        if last_error:
            raise last_error
        raise RuntimeError("no usable mail domain")

    async def toggle(self, provider_id: str, enabled: bool) -> dict[str, Any]:
        result = await self.platform.provider_enable(provider_id, enabled)
        await self.refresh(force=True)
        return result
