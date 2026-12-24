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
_STATUS_ORDER = {"healthy": 0, "degraded": 1, "unknown": 2, "unreachable": 3, "quarantined": 4}
_SOURCE_ORDER = {
    "custom": 0,
    "tempm.email": 1,
    "tempfastmail": 2,
    "linshi": 3,
    "mail.tm": 4,
    "guerrilla": 5,
}
_BASE_SCORE = {"healthy": 100.0, "degraded": 70.0, "unknown": 50.0, "unreachable": 10.0, "quarantined": 0.0}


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


def _stats_for(domains: Iterable[str]) -> dict[str, dict[str, Any]]:
    names = normalize_all(domains)
    if not names:
        return {}
    try:
        from . import db

        return db.domain_stats(names)
    except Exception:
        # A stats failure must never take the domain inventory down with it.
        return {}


def effective_status(domain: str, stats: dict[str, Any] | None = None) -> str:
    health = _health_for(domain)["status"]
    if health == "unreachable":
        return health
    if (stats or {}).get("quarantined"):
        return "quarantined"
    return health


def score(domain: str, status: str | None = None, stats: dict[str, Any] | None = None) -> float:
    """Reliability score: DNS health first, then observed provider success."""
    status = status or effective_status(domain, stats)
    stats = stats or {}
    successes = int(stats.get("successes") or 0)
    failures = int(stats.get("failures") or 0)
    attempts = successes + failures
    reliability = successes / attempts if attempts else 0.5
    streak = int(stats.get("consecutive_failures") or 0)
    return round(max(0.0, _BASE_SCORE.get(status, 0.0) + reliability * 30 - min(streak, 6) * 5), 1)


def rank(
    domains: Iterable[str],
    sources: dict[str, str] | None = None,
    stats: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    """Health first, then clean source, then observed reliability."""
    ordered = normalize_all(domains)
    sources = sources or {}
    stats = stats if stats is not None else _stats_for(ordered)
    position = {domain: index for index, domain in enumerate(ordered)}
    return sorted(
        ordered,
        key=lambda domain: (
            _STATUS_ORDER.get(effective_status(domain, stats.get(domain)), 9),
            _SOURCE_ORDER.get(sources.get(domain, "provider"), 9),
            -score(domain, effective_status(domain, stats.get(domain)), stats.get(domain)),
            position[domain],
        ),
    )


def records(domains: Iterable[str], sources: dict[str, str] | None = None) -> list[dict[str, Any]]:
    sources = sources or {}
    names = normalize_all(domains)
    stats = _stats_for(names)
    result = []
    for domain in rank(names, sources, stats):
        health = _health_for(domain)
        stat = stats.get(domain) or {}
        status = effective_status(domain, stat)
        result.append(
            {
                "domain": domain,
                "isActive": status not in {"unreachable", "quarantined"},
                "healthy": status == "healthy",
                "status": status,
                "source": sources.get(domain, "provider"),
                "score": score(domain, status, stat),
                "successes": int(stat.get("successes") or 0),
                "failures": int(stat.get("failures") or 0),
                "consecutiveFailures": int(stat.get("consecutive_failures") or 0),
                "quarantined": status == "quarantined",
                "lastError": stat.get("last_error"),
                "lastSuccessAt": stat.get("last_success_at"),
                "lastFailureAt": stat.get("last_failure_at"),
                "quarantineUntil": stat.get("quarantine_until") if status == "quarantined" else None,
                "mx": health.get("mx", []),
                "checkedAt": _iso(health["checkedAt"]) if health.get("checkedAt") else None,
                "latencyMs": health.get("latencyMs"),
                "error": health.get("error"),
            }
        )
    return result


def summary(domains: Iterable[str]) -> dict[str, int]:
    counts = {"healthy": 0, "degraded": 0, "unknown": 0, "unreachable": 0, "quarantined": 0}
    names = normalize_all(domains)
    stats = _stats_for(names)
    for domain in names:
        status = effective_status(domain, stats.get(domain))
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
