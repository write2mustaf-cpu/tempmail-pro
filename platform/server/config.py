"""Runtime configuration for the deployment platform.

Every value can be overridden from the environment so the same code runs on a
laptop, in CI, or behind a reverse proxy without edits.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
from typing import Any

PLATFORM_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = PLATFORM_DIR.parent

STATE_DIR = pathlib.Path(os.environ.get("PLATFORM_STATE_DIR", PLATFORM_DIR / "state"))
ARTIFACTS_DIR = STATE_DIR / "artifacts"
LOGS_DIR = STATE_DIR / "logs"
DB_PATH = pathlib.Path(os.environ.get("PLATFORM_DB", STATE_DIR / "platform.db"))

WEB_SOURCE_DIR = PLATFORM_DIR / "web"
DASHBOARD_DIR = PLATFORM_DIR / "dashboard"
DIST_DIR = REPO_ROOT / "dist"
UPDATES_DIR = pathlib.Path(os.environ.get("UPDATES_DIR", str(REPO_ROOT / "updates")))

HOST = os.environ.get("PLATFORM_HOST", "0.0.0.0")
PORT = int(os.environ.get("PLATFORM_PORT", "12000"))

# Public entry points. Render/Fly expose their own hostname, so prefer it when the
# operator did not pin a custom domain.
PUBLIC_BASE_URL = (
    os.environ.get("PUBLIC_BASE_URL")
    or os.environ.get("RENDER_EXTERNAL_URL")
    or "http://localhost:12000"
).rstrip("/")
BACKEND_PUBLIC_URL = (os.environ.get("BACKEND_PUBLIC_URL") or PUBLIC_BASE_URL).rstrip("/")

# Public address of the website. Point this at a custom host once DNS and TLS
# terminate in front of the platform; the API keeps using PUBLIC_BASE_URL.
SITE_PUBLIC_URL = os.environ.get("SITE_PUBLIC_URL", PUBLIC_BASE_URL).rstrip("/")
SITE_URL = f"{SITE_PUBLIC_URL}/site/"

# The static GitHub Pages copy is a separate browser origin, so its API calls
# need an explicit CORS entry. Set PAGES_SITE_URL to "" to disable it.
PAGES_SITE_URL = os.environ.get(
    "PAGES_SITE_URL", "https://write2mustaf-cpu.github.io"
).rstrip("/")
EXTRA_CORS_ORIGINS = tuple(
    origin.strip().rstrip("/")
    for origin in os.environ.get("EXTRA_CORS_ORIGINS", "").split(",")
    if origin.strip()
)

# Telegram Mini App. The bot sets the official menu button to this URL; the
# server verifies WebApp initData before trusting the Telegram identity.
TELEGRAM_INITDATA_MAX_AGE = int(os.environ.get("TELEGRAM_INITDATA_MAX_AGE", "86400"))
TELEGRAM_SESSION_TTL = int(os.environ.get("TELEGRAM_SESSION_TTL", str(30 * 24 * 60 * 60)))


def site_origin() -> str:
    """Website origin, preferring the dashboard setting over the environment."""
    from . import db

    return (db.get_setting("site_public_url") or SITE_PUBLIC_URL).rstrip("/")


def site_url() -> str:
    return f"{site_origin()}/site/"


# Backend service (the published download mirror image).
BACKEND_IMAGE = os.environ.get("BACKEND_IMAGE", "ghcr.io/write2mustaf-cpu/tempmail-pro:1.9.3")
BACKEND_CONTAINER = os.environ.get("BACKEND_CONTAINER", "tempmail-pro-backend")
BACKEND_HOST_PORT = int(os.environ.get("BACKEND_HOST_PORT", "12001"))
BACKEND_INTERNAL_URL = os.environ.get("BACKEND_INTERNAL_URL", "").rstrip("/")
BACKEND_DOCKER_SOCKET = os.environ.get("BACKEND_DOCKER_SOCKET", "/var/run/docker.sock")
BACKEND_MANAGED_EXTERNALLY = os.environ.get("BACKEND_MANAGED_EXTERNALLY", "0").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

MAIL_API_BASE = os.environ.get("MAIL_API_BASE", "https://api.mail.tm").rstrip("/")
MAIL_UPSTREAM_TIMEOUT = float(os.environ.get("MAIL_UPSTREAM_TIMEOUT", "25"))
# Optional Mail.tm domains for when /domains is temporarily empty but the
# operator knows a domain is still accepted. Comma-separated.
MAILTM_DOMAINS = [
    item.strip().lower()
    for item in os.environ.get("MAILTM_DOMAINS", "").split(",")
    if item.strip()
]
# Receiving domains used when the primary provider publishes no active domain.
# Guerrilla accepts all of these aliases for one mailbox (verified by SMTP).
_DEFAULT_FALLBACK_DOMAINS = (
    "guerrillamail.com,grr.la,sharklasers.com,guerrillamailblock.com,"
    "guerrillamail.net,guerrillamail.org,guerrillamail.biz,guerrillamail.de,"
    "spam4.me,pokemail.net,guerrillamail.info"
)
_legacy_fallback = os.environ.get("MAIL_FALLBACK_DOMAIN", "").strip().lower()
MAIL_FALLBACK_DOMAINS = [
    item.strip().lower()
    for item in (
        os.environ.get("MAIL_FALLBACK_DOMAINS")
        or (_legacy_fallback if _legacy_fallback else _DEFAULT_FALLBACK_DOMAINS)
    ).split(",")
    if item.strip()
]
MAIL_FALLBACK_DOMAIN = MAIL_FALLBACK_DOMAINS[0] if MAIL_FALLBACK_DOMAINS else "guerrillamail.com"

# Extra retired domains, in addition to the built-in list. Comma-separated.
MAIL_RETIRED_DOMAINS = [
    item.strip().lower()
    for item in os.environ.get("MAIL_RETIRED_DOMAINS", "").split(",")
    if item.strip()
]
DOMAIN_HEALTH_ENABLED = os.environ.get("DOMAIN_HEALTH_ENABLED", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
DOMAIN_HEALTH_TTL = float(os.environ.get("DOMAIN_HEALTH_TTL", "600"))
DOMAIN_HEALTH_TIMEOUT = float(os.environ.get("DOMAIN_HEALTH_TIMEOUT", "5"))

# Custom mail domains are domains the operator owns and routes to the inbound
# webhook. They are the only domains that sites do not classify as disposable.
# Values can come from the environment or from the dashboard setting.
CUSTOM_MAIL_DOMAINS = [
    item.strip().lower().rstrip(".")
    for item in os.environ.get("CUSTOM_MAIL_DOMAINS", "").split(",")
    if item.strip()
]
INBOUND_SECRET = os.environ.get("INBOUND_SECRET", "").strip()
INBOUND_MAX_BYTES = int(os.environ.get("INBOUND_MAX_BYTES", str(10 * 1024 * 1024)))
CUSTOM_MAIL_TTL_HOURS = int(os.environ.get("CUSTOM_MAIL_TTL_HOURS", "72"))

# Outbound mail. Sending is intentionally limited to mailboxes on custom
# domains the operator owns; the relay is a normal authenticated SMTP server.
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_SECURITY = os.environ.get("SMTP_SECURITY", "starttls").strip().lower()
SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "").strip()
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_TIMEOUT = float(os.environ.get("SMTP_TIMEOUT", "20"))
SMTP_FROM_NAME = os.environ.get("SMTP_FROM_NAME", "TempMail Pro").strip()
MAIL_SEND_MAX_PER_HOUR = int(os.environ.get("MAIL_SEND_MAX_PER_HOUR", "20"))
MAIL_SEND_MAX_PER_DAY = int(os.environ.get("MAIL_SEND_MAX_PER_DAY", "100"))
MAIL_SEND_MAX_RECIPIENTS = int(os.environ.get("MAIL_SEND_MAX_RECIPIENTS", "5"))
MAIL_SEND_MAX_BYTES = int(os.environ.get("MAIL_SEND_MAX_BYTES", str(64 * 1024)))


def smtp_settings() -> dict[str, Any]:
    return {
        "host": SMTP_HOST,
        "port": SMTP_PORT,
        "security": SMTP_SECURITY,
        "username": SMTP_USERNAME,
        "password": SMTP_PASSWORD,
        "timeout": SMTP_TIMEOUT,
        "fromName": SMTP_FROM_NAME,
    }


def smtp_configured() -> bool:
    return bool(SMTP_HOST)


def custom_mail_domains() -> list[str]:
    """Dashboard value wins; otherwise use the environment."""
    from . import db

    raw = db.get_setting("custom_mail_domains")
    try:
        values = json.loads(raw) if raw else CUSTOM_MAIL_DOMAINS
    except (TypeError, ValueError):
        values = CUSTOM_MAIL_DOMAINS
    if not isinstance(values, list):
        return []
    return [str(value).strip().lower().rstrip(".") for value in values if str(value).strip()]


def inbound_secret() -> str:
    from . import db

    return (db.get_setting("inbound_secret") or INBOUND_SECRET).strip()


def _web_version() -> str:
    try:
        value = (WEB_SOURCE_DIR / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        value = ""
    return value or "1.9.12"


DEFAULT_WEB_VERSION = os.environ.get("DEFAULT_WEB_VERSION") or _web_version()
DEFAULT_ANDROID_VERSION = os.environ.get("DEFAULT_ANDROID_VERSION", "1.10.2")

# Android builds run in a short-lived JDK container that mounts the repository,
# the host SDK and a Gradle cache. BUILD_REPO_DIR is the path this process reads
# from; HOST_REPO_ROOT is the same directory as Docker sees it on the host.
BUILD_REPO_DIR = pathlib.Path(os.environ.get("BUILD_REPO_DIR", str(REPO_ROOT)))
HOST_REPO_ROOT = pathlib.Path(os.environ.get("HOST_REPO_ROOT", str(REPO_ROOT)))
HOST_ANDROID_SDK = pathlib.Path(os.environ.get("HOST_ANDROID_SDK", "/opt/android-sdk"))
HOST_ANDROID_GRADLE_HOME = pathlib.Path(
    os.environ.get("HOST_ANDROID_GRADLE_HOME", str(STATE_DIR / "gradle"))
)
ANDROID_BUILDER_IMAGE = os.environ.get("ANDROID_BUILDER_IMAGE", "eclipse-temurin:21-jdk")
ANDROID_BUILD_USER = os.environ.get("ANDROID_BUILD_USER", "10001:10001")
ANDROID_BUILD_ENABLED = os.environ.get("ANDROID_BUILD_ENABLED", "1").strip().lower() not in {
    "0", "false", "no", "off",
}
ANDROID_KEYSTORE = os.environ.get("ANDROID_KEYSTORE", "keystore/release.jks")
ANDROID_KEYSTORE_PASSWORD = os.environ.get("ANDROID_KEYSTORE_PASSWORD", "tempmailpro")
ANDROID_KEY_ALIAS = os.environ.get("ANDROID_KEY_ALIAS", "tempmail")
# Published APKs must carry the production certificate. A platform source build
# signed with a developer keystore is rejected instead of being shipped.
ANDROID_CERT_SHA256 = os.environ.get(
    "ANDROID_CERT_SHA256",
    "9eef790382f96126fda57c45eaee203d648d074e9b868124b5c592549197f975",
).replace(":", "").lower()
ANDROID_APKSIGNER = os.environ.get("ANDROID_APKSIGNER", "").strip()
ANDROID_BUILD_TIMEOUT = int(os.environ.get("ANDROID_BUILD_TIMEOUT", "1800"))


def apk_versions() -> list[str]:
    """Released APKs present in dist/, newest first."""
    versions = []
    for path in DIST_DIR.glob("TempMailPro-*.apk"):
        match = re.match(r"TempMailPro-(\d+\.\d+\.\d+)\.apk$", path.name)
        if match:
            versions.append(match.group(1))
    return sorted(versions, key=lambda v: tuple(int(p) for p in v.split(".")), reverse=True)


def latest_apk_version() -> str:
    versions = apk_versions()
    return versions[0] if versions else DEFAULT_ANDROID_VERSION


def apk_path(version: str) -> pathlib.Path:
    return DIST_DIR / f"TempMailPro-{version}.apk"


def ensure_dirs() -> None:
    for path in (STATE_DIR, ARTIFACTS_DIR, LOGS_DIR, STATE_DIR / "gradle"):
        path.mkdir(parents=True, exist_ok=True)

# Security controls. The admin token protects deployment/site/provider mutations.
# Without it, mutations are accepted only from an unproxied loopback client.
SECURITY_HASH_SECRET = os.environ.get("PLATFORM_SECURITY_HASH_SECRET", "").strip()
PLAY_INTEGRITY_PACKAGE = os.environ.get(
    "PLAY_INTEGRITY_PACKAGE", "com.bhnsoftech.tempmailpro"
).strip()
PLAY_INTEGRITY_CLOUD_PROJECT = os.environ.get("PLAY_INTEGRITY_CLOUD_PROJECT", "").strip()
SECURITY_NONCE_TTL = int(os.environ.get("SECURITY_NONCE_TTL", "300"))
SECURITY_EVENT_RETENTION_DAYS = int(os.environ.get("SECURITY_EVENT_RETENTION_DAYS", "90"))
SECURITY_MAX_BODY = int(os.environ.get("SECURITY_MAX_BODY", str(2 * 1024 * 1024)))
