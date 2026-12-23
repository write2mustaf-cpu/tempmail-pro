"""Domain inventory validation and health checks.

The mail providers are external and their domain lists change without notice.
This module keeps one canonical, de-duplicated inventory and annotates each
domain with a DNS health result so clients can prefer domains that can actually
receive mail instead of showing a stale list.
"""
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime, timezone
from typing import Any, Iterable

import httpx

from . import config

DOMAIN_RE = re.compile(
    r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)
RETIRED_DOMAINS = frozenset(
    {
        "mail.tm",
        "punkproof.com",
        "deltajohnsons.com",
        "telegmail.com",
        "wireconnected.com",
        "laafd.com",
        "tidissajiiu.com",
        "bltiwd.com",
        "ozelgun.com",
        *config.MAIL_RETIRED_DOMAINS,
    }
)

_HEALTH: dict[str, dict[str, Any]] = {}
_HEALTH_LOCK = asyncio.Lock()
_STATUS_ORDER = {"healthy": 0, "degraded": 1, "unknown": 2, "unreachable": 3}


def normalize(value: Any) -> str | None:
    domain = str(value or "").strip().lower().rstrip(".")
    if not DOMAIN_RE.fullmatch(domain):
        return None
    if domain in RETIRED_DOMAINS:
        return None
    return domain


def normalize_all(values: Iterable[Any]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        domain = normalize(value)
        if domain and domain not in seen:
            seen.add(domain)
            result.append(domain)
    return result


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _health_for(domain: str) -> dict[str, Any]:
    return _HEALTH.get(
        domain,
        {"status": "unknown", "mx": [], "checkedAt": 0.0, "error": None, "latencyMs": None},
    )


def rank(domains: Iterable[str]) -> list[str]:
    """Keep the provider order inside each health bucket, best domains first."""
    ordered = normalize_all(domains)
    return sorted(ordered, key=lambda domain: _STATUS_ORDER.get(_health_for(domain)["status"], 9))


def records(domains: Iterable[str], sources: dict[str, str] | None = None) -> list[dict[str, Any]]:
    sources = sources or {}
    result = []
    for domain in rank(domains):
        health = _health_for(domain)
        result.append(
            {
                "domain": domain,
                "isActive": health["status"] != "unreachable",
                "healthy": health["status"] == "healthy",
                "status": health["status"],
                "source": sources.get(domain, "provider"),
                "mx": health.get("mx", []),
                "checkedAt": _iso(health["checkedAt"]) if health.get("checkedAt") else None,
                "latencyMs": health.get("latencyMs"),
                "error": health.get("error"),
            }
        )
    return result


def summary(domains: Iterable[str]) -> dict[str, int]:
    counts = {"healthy": 0, "degraded": 0, "unknown": 0, "unreachable": 0}
    for domain in normalize_all(domains):
        status = _health_for(domain)["status"]
        counts[status] = counts.get(status, 0) + 1
    return counts


async def _lookup(domain: str) -> dict[str, Any]:
    started = time.monotonic()
    headers = {"Accept": "application/dns-json", "User-Agent": "TempMailPro-domain-health/1.0"}
    endpoints = (
        ("https://dns.google/resolve", {"name": domain, "type": "MX"}),
        ("https://cloudflare-dns.com/dns-query", {"name": domain, "type": "MX"}),
    )
    last_error: str | None = None
    async with httpx.AsyncClient(timeout=config.DOMAIN_HEALTH_TIMEOUT, headers=headers) as client:
        for url, params in endpoints:
            try:
                response = await client.get(url, params=params)
                response.raise_for_status()
                payload = response.json()
                answers = payload.get("Answer") or []
                mx = [str(item.get("data", "")) for item in answers if item.get("type") == 15]
                addresses = [str(item.get("data", "")) for item in answers if item.get("type") == 1]
                latency = round((time.monotonic() - started) * 1000)
                if mx:
                    return {"status": "healthy", "mx": mx, "latencyMs": latency, "error": None}
                if addresses:
                    # No MX record, but the host resolves. Mail delivery may still
                    # work through the A/AAAA fallback, so do not discard it.
                    return {"status": "degraded", "mx": [], "latencyMs": latency, "error": None}
                if payload.get("Status") == 3:
                    return {"status": "unreachable", "mx": [], "latencyMs": latency, "error": "nxdomain"}
                last_error = f"no MX/A records (status {payload.get('Status')})"
            except (httpx.HTTPError, ValueError, TypeError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"[:160]
    return {
        "status": "unknown",
        "mx": [],
        "latencyMs": round((time.monotonic() - started) * 1000),
        "error": last_error,
    }


async def check(domains: Iterable[str], force: bool = False) -> dict[str, dict[str, Any]]:
    """Return health metadata for every domain, refreshing expired entries."""
    candidates = normalize_all(domains)
    if not config.DOMAIN_HEALTH_ENABLED:
        return {domain: _health_for(domain) for domain in candidates}
    now = time.time()
    stale = [
        domain
        for domain in candidates
        if force or domain not in _HEALTH or now - float(_HEALTH[domain].get("checkedAt", 0)) >= config.DOMAIN_HEALTH_TTL
    ]
    if stale:
        async with _HEALTH_LOCK:
            # Re-check inside the lock: another request may have refreshed the
            # same domain while this one was waiting.
            now = time.time()
            pending = [
                domain
                for domain in candidates
                if force
                or domain not in _HEALTH
                or now - float(_HEALTH[domain].get("checkedAt", 0)) >= config.DOMAIN_HEALTH_TTL
            ]
            if pending:
                results = await asyncio.gather(*(_lookup(domain) for domain in pending), return_exceptions=True)
                checked = time.time()
                for domain, result in zip(pending, results):
                    if isinstance(result, BaseException):
                        result = {
                            "status": "unknown",
                            "mx": [],
                            "latencyMs": None,
                            "error": f"{type(result).__name__}: {result}"[:160],
                        }
                    _HEALTH[domain] = {**result, "checkedAt": checked}
    return {domain: _health_for(domain) for domain in candidates}
