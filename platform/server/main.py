"""TempMail Pro delivery platform: dashboard API, website hosting and mail proxy."""
from __future__ import annotations

import asyncio
import csv
import hmac
import io
import json
import mimetypes
import os
import pathlib
import re
import secrets
import time
import urllib.parse
from contextlib import asynccontextmanager
from typing import Any

import httpx
import qrcode
import qrcode.image.svg
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import config, db, deployer, domains as domain_service, inbound as inbound_mail, outbound, providers, security, telegram_auth
from .multi import adapters as multi_adapters
from .multi import engine as multi_engine
from .multi.base import ProviderError

TARGETS = ("web", "android", "backend")
_running: set[asyncio.Task] = set()
_locks: dict[str, asyncio.Lock] = {target: asyncio.Lock() for target in TARGETS}


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.ensure_dirs()
    db.connect()
    interrupted = db.mark_interrupted()
    if interrupted:
        print(f"[platform] marked {interrupted} interrupted deployment(s) as failed")
    monitor = asyncio.create_task(multi_engine.health_monitor())
    try:
        yield
    finally:
        monitor.cancel()
        try:
            await monitor
        except asyncio.CancelledError:
            pass
        await multi_adapters.close_shared_client()
        await providers.close_shared_client()
        await domain_service.close_shared_client()


app = FastAPI(title="TempMail Pro delivery platform", version="1.0.0", lifespan=lifespan)
_cors_origins = [
    origin
    for origin in dict.fromkeys(
        [
            config.PUBLIC_BASE_URL,
            config.BACKEND_PUBLIC_URL,
            config.SITE_PUBLIC_URL,
            config.PAGES_SITE_URL,
            *config.EXTRA_CORS_ORIGINS,
            "http://127.0.0.1:12000",
            "http://localhost:12000",
        ]
    )
    if origin
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Accept",
        "Authorization",
        "Content-Type",
        "If-None-Match",
        "X-Admin-Token",
        "X-Inbound-Secret",
        "X-Request-Id",
    ],
    expose_headers=["Retry-After", "X-Request-Id", "X-Checksum-SHA256"],
)


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "") or secrets.token_hex(8)


def _secure_response(response: Response, request: Request) -> Response:
    response.headers.setdefault("X-Request-Id", _request_id(request))
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-site")
    forwarded = request.headers.get("x-forwarded-proto", "")
    if request.url.scheme == "https" or forwarded == "https":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    path = request.url.path
    if path.startswith("/api/v1/security") or path.startswith("/api/v1/telegram"):
        response.headers.setdefault("Cache-Control", "no-store")
    if path == "/site" or path.startswith("/site/"):
        # Telegram Desktop renders Mini Apps in an iframe. Keep framing closed
        # everywhere else while allowing the official Telegram clients.
        if "X-Frame-Options" in response.headers:
            del response.headers["X-Frame-Options"]
        response.headers["Content-Security-Policy"] = (
            "frame-ancestors 'self' https://telegram.org https://*.telegram.org"
        )
    return response


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    request.state.request_id = request.headers.get("x-request-id") or secrets.token_hex(8)
    if request.method != "OPTIONS" and request.url.path.startswith("/api/"):
        bucket = security.bucket_for(request.url.path)
        if bucket is not None:
            name, limit, window = bucket
            allowed, retry = await security.LIMITER.allow(
                f"{name}:{security.client_ip(request)}", limit, window
            )
            if not allowed:
                return _secure_response(
                    JSONResponse(
                        {"detail": "too many requests"},
                        status_code=429,
                        headers={"Retry-After": str(retry)},
                    ),
                    request,
                )
        length = request.headers.get("content-length")
        if length and length.isdigit():
            limit = config.INBOUND_MAX_BYTES if request.url.path == "/api/v1/inbound" else config.SECURITY_MAX_BODY
            if int(length) > limit:
                return _secure_response(
                    JSONResponse({"detail": "request body too large"}, status_code=413),
                    request,
                )
    response = await call_next(request)
    return _secure_response(response, request)


def _safe_join(root: pathlib.Path, relative: str) -> pathlib.Path:
    candidate = (root / relative).resolve()
    root = root.resolve()
    if candidate != root and root not in candidate.parents:
        raise HTTPException(status_code=404, detail="not found")
    return candidate


def _active_web_root() -> pathlib.Path:
    version = db.get_setting("active_web_version")
    if version:
        artifact = config.ARTIFACTS_DIR / "web" / version
        if (artifact / "index.html").exists():
            return artifact
    return config.WEB_SOURCE_DIR


# ------------------------------------------------------------------ platform info


def _deployment_view(record: dict[str, Any] | None) -> dict[str, Any] | None:
    if record is None:
        return None
    view = dict(record)
    view["logUrl"] = f"/api/v1/deployments/{record['id']}/logs"
    return view


@app.get("/api/v1/platform")
def platform_info() -> dict[str, Any]:
    backend = deployer.container_status()
    active_web = db.get_setting("active_web_version")
    active_android = db.get_setting("active_android_version")
    apk = config.apk_path(active_android or config.latest_apk_version())
    return {
        "name": "TempMail Pro delivery platform",
        "publicBaseUrl": config.PUBLIC_BASE_URL,
        "backendPublicUrl": config.BACKEND_PUBLIC_URL,
        "site": {
            "url": config.site_url(),
            "activeVersion": active_web,
            "versions": sorted(
                (p.name for p in (config.ARTIFACTS_DIR / "web").glob("*") if p.is_dir()),
                reverse=True,
            )
            if (config.ARTIFACTS_DIR / "web").exists()
            else [],
        },
        "android": {
            "url": f"{config.PUBLIC_BASE_URL}/downloads/android/TempMailPro-{config.latest_apk_version()}.apk",
            "activeVersion": active_android,
            "versions": config.apk_versions(),
            "sizeBytes": apk.stat().st_size if apk.exists() else None,
        },
        "backend": backend,
        "mailProxy": f"{config.PUBLIC_BASE_URL}/api/v1/mail",
        "apiBase": f"{config.PUBLIC_BASE_URL}/api/v1",
        "docker": {
            "image": backend.get("image"),
            "hostPort": config.BACKEND_HOST_PORT,
        },
    }


def _site_view() -> dict[str, Any]:
    custom = bool(db.get_setting("site_public_url"))
    latest = db.latest_deployment("web")
    deployed = str((latest or {}).get("public_url") or "").rstrip("/")
    requires = (
        latest is None
        or latest.get("status") != "success"
        or deployed != config.site_url().rstrip("/")
    )
    return {
        "origin": config.site_origin(),
        "url": config.site_url(),
        "custom": custom,
        "environmentOrigin": config.SITE_PUBLIC_URL,
        "requiresRedeploy": requires,
    }


@app.get("/api/v1/site")
def site_config() -> dict[str, Any]:
    return _site_view()


@app.post("/api/v1/site")
async def set_site_config(request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        payload = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="invalid JSON") from exc
    raw = str((payload or {}).get("origin") or "").strip()
    if not raw:
        db.set_setting("site_public_url", "")
        return _site_view()
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(status_code=422, detail="origin must be an http(s) URL with a host")
    if parsed.username or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise HTTPException(status_code=422, detail="origin must not include credentials, a path, query or fragment")
    try:
        port = f":{parsed.port}" if parsed.port else ""
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="invalid port") from exc
    origin = f"{parsed.scheme}://{parsed.hostname}{port}"
    db.set_setting("site_public_url", origin)
    return _site_view()


@app.get("/api/v1/app/config")
def app_config() -> dict[str, Any]:
    """Single source of truth handed to the website and to new app builds."""
    version = db.get_setting("active_android_version") or config.latest_apk_version()
    return {
        "app": "TempMailPro",
        "version": version,
        "apiBase": f"{config.PUBLIC_BASE_URL}/api/v1",
        "mailApi": f"{config.PUBLIC_BASE_URL}/api/v1/mail",
        "siteUrl": config.site_url(),
        "apkUrl": f"{config.PUBLIC_BASE_URL}/downloads/android/TempMailPro-{version}.apk",
        "backendUrl": config.BACKEND_PUBLIC_URL,
        "features": [
            "addresses", "inbox", "categories", "verification-codes", "attachments", "qr",
            "domain-health", "domain-stats", "domain-quarantine", "provider-health",
            "telegram-webapp",
            *(["custom-domains"] if providers.custom_domains() else []),
        ],
    }


@app.post("/api/v1/telegram/auth")
async def telegram_webapp_auth(request: Request) -> dict[str, Any]:
    """Validate Telegram WebApp initData and return a compact signed session."""
    try:
        payload = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="invalid JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="expected an object")
    init_data = str(payload.get("initData") or payload.get("init_data") or "")
    if not telegram_auth.bot_token():
        raise HTTPException(status_code=503, detail="Telegram authentication is not configured")
    try:
        validated = telegram_auth.validate_init_data(
            init_data, max_age=config.TELEGRAM_INITDATA_MAX_AGE
        )
    except telegram_auth.TelegramAuthError as exc:
        raise HTTPException(status_code=401, detail="invalid Telegram initData") from exc
    user = validated["user"]
    session = telegram_auth.issue_session(user, ttl=config.TELEGRAM_SESSION_TTL)
    return {
        "ok": True,
        "user": user,
        "session": session,
        "registration": telegram_auth.registration_for(user["id"]),
        "authDate": validated["authDate"],
    }


@app.get("/api/v1/telegram/me")
def telegram_webapp_me(request: Request) -> dict[str, Any]:
    authorization = request.headers.get("authorization", "")
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    try:
        session = telegram_auth.verify_session(token)
    except telegram_auth.TelegramAuthError as exc:
        raise HTTPException(status_code=401, detail="invalid Telegram session") from exc
    user = session["user"]
    return {
        "ok": True,
        "user": user,
        "expiresAt": session["expiresAt"],
        "registration": telegram_auth.registration_for(user["id"]),
    }


@app.get("/api/v1/releases/latest")
def latest_release() -> dict[str, Any]:
    version = db.get_setting("active_android_version") or config.latest_apk_version()
    apk = config.apk_path(version)
    if not apk.exists():
        raise HTTPException(status_code=404, detail=f"APK {version} not published")
    release: dict[str, Any] = {}
    notes = config.UPDATES_DIR / f"{version}.json"
    if notes.exists():
        release = json.loads(notes.read_text(encoding="utf-8"))
    deployment = db.latest_deployment("android")
    return {
        "versionName": version,
        "versionCode": release.get("versionCode"),
        "sizeBytes": apk.stat().st_size,
        "sha256": deployment.get("checksum") if deployment and deployment.get("version") == version else None,
        "apkUrl": f"{config.PUBLIC_BASE_URL}/downloads/android/{apk.name}",
        "mandatory": bool(release.get("mandatory", False)),
        "minSupportedVersionCode": release.get("minSupportedVersionCode", 0),
        "changelog": release.get("changelog", []),
        "publishedAt": release.get("publishedAt") or (deployment or {}).get("finished_at"),
    }


# --------------------------------------------------------------------- deployments


@app.get("/api/v1/deployments")
def list_deployments() -> dict[str, Any]:
    latest = {target: _deployment_view(db.latest_deployment(target)) for target in TARGETS}
    return {
        "targets": latest,
        "history": [_deployment_view(record) for record in db.history(40)],
        "backendLive": deployer.container_status(),
    }


async def _start(target: str, version: str | None) -> dict[str, Any]:
    if target not in TARGETS:
        raise HTTPException(status_code=404, detail=f"unknown target {target}")
    lock = _locks[target]
    if lock.locked():
        raise HTTPException(status_code=409, detail=f"a {target} deployment is already running")
    deployment_id = db.create_deployment(target, version, "")
    db.set_log_path(deployment_id, str(deployer._log_path(deployment_id)))

    async def runner() -> None:
        async with lock:
            await asyncio.to_thread(deployer.deploy, deployment_id, target, version)

    task = asyncio.create_task(runner())
    _running.add(task)
    task.add_done_callback(_running.discard)
    return {"deployment": _deployment_view(db.get_deployment(deployment_id))}


@app.post("/api/v1/deployments/{target}")
async def deploy_target(target: str, request: Request) -> dict[str, Any]:
    _require_admin(request)
    payload: dict[str, Any] = {}
    if request.headers.get("content-length") not in (None, "0"):
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            payload = {}
    version = payload.get("version") if isinstance(payload, dict) else None
    return await _start(target, version)


def deployment_versions(payload: Any) -> dict[str, str | None]:
    if not isinstance(payload, dict):
        return {target: None for target in TARGETS}
    shared = payload.get("version")
    per_target = payload.get("versions")
    if not isinstance(per_target, dict):
        per_target = {}
    versions: dict[str, str | None] = {}
    for target in TARGETS:
        value = per_target.get(target, shared)
        versions[target] = str(value).strip() if value not in (None, "") else None
    return versions


@app.post("/api/v1/deployments")
async def deploy_all(request: Request) -> dict[str, Any]:
    _require_admin(request)
    payload: dict[str, Any] = {}
    if request.headers.get("content-length") not in (None, "0"):
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            payload = {}
    versions = deployment_versions(payload)
    started = []
    for target in TARGETS:
        if _locks[target].locked():
            continue
        started.append(await _start(target, versions[target]))
    if not started:
        raise HTTPException(status_code=409, detail="all deployments are already running")
    return {"deployments": [item["deployment"] for item in started]}


@app.get("/api/v1/deployments/{deployment_id}")
def get_deployment(deployment_id: int) -> dict[str, Any]:
    record = db.get_deployment(deployment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    return _deployment_view(record)


@app.get("/api/v1/deployments/{deployment_id}/logs", response_class=PlainTextResponse)
def deployment_logs(deployment_id: int, request: Request) -> str:
    _require_admin(request)
    if db.get_deployment(deployment_id) is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    return deployer.read_log(deployment_id) or "no output yet\n"


@app.get("/api/v1/backend", include_in_schema=True)
def backend_status() -> dict[str, Any]:
    return deployer.container_status()


@app.get("/api/v1/backend/logs", response_class=PlainTextResponse)
def backend_logs(request: Request, tail: int = 200) -> str:
    _require_admin(request)
    return deployer.container_logs(max(1, min(tail, 2000)))


@app.get("/api/v1/backend/env")
def backend_environment(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return {"env": deployer.backend_env(), "image": db.get_setting("backend_image", config.BACKEND_IMAGE)}


@app.post("/api/v1/backend/env")
async def set_backend_environment(request: Request) -> dict[str, Any]:
    _require_admin(request)
    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="expected an object")
    env = payload.get("env", {})
    if not isinstance(env, dict):
        raise HTTPException(status_code=400, detail="env must be an object")
    clean = {str(k): str(v) for k, v in env.items() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(k))}
    db.set_setting("backend_env", json.dumps(clean))
    if payload.get("image"):
        db.set_setting("backend_image", str(payload["image"]))
    return {"env": clean, "image": db.get_setting("backend_image", config.BACKEND_IMAGE)}


# ----------------------------------------------------------------------- mail API


@app.post("/api/v1/inbound")
async def inbound_webhook(request: Request) -> dict[str, Any]:
    """Receive raw MIME from Cloudflare Email Routing / an Email Worker."""
    secret = config.inbound_secret()
    if not secret:
        raise HTTPException(status_code=503, detail="inbound mail is not configured")
    authorization = request.headers.get("authorization", "")
    provided = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    provided = provided or request.headers.get("x-inbound-secret", "").strip()
    if not hmac.compare_digest(provided.encode("utf-8"), secret.encode("utf-8")):
        raise HTTPException(status_code=401, detail="invalid inbound secret")
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=422, detail="empty message")
    if len(raw) > config.INBOUND_MAX_BYTES:
        raise HTTPException(status_code=413, detail="message too large")
    domains = providers.custom_domains()
    if not domains:
        raise HTTPException(status_code=409, detail="no custom mail domains configured")
    messages = inbound_mail.parse(raw, domains)
    if not messages:
        raise HTTPException(status_code=422, detail="no recipient on a configured custom domain")
    accepted = sum(1 for message in messages if db.save_custom_message(message.as_record()))
    return {
        "accepted": accepted,
        "duplicates": len(messages) - accepted,
        "recipients": [message.recipient for message in messages],
    }


def _custom_mail_view(secret: str = "") -> dict[str, Any]:
    from . import domains as domain_service

    domains = providers.custom_domains()
    stats = db.custom_inbound_stats(domains)
    records = domain_service.records(domains, {domain: "custom" for domain in domains})
    for record in records:
        inbound = stats.get(record["domain"]) or {}
        record["inbound"] = {
            "total": int(inbound.get("total") or 0),
            "unread": int(inbound.get("unread") or 0),
            "lastReceivedAt": inbound.get("last_received_at"),
        }
    return {
        "domains": domains,
        "records": records,
        "configured": bool(domains),
        "secret": secret,
        "secretConfigured": bool(config.inbound_secret()),
        "inboundUrl": f"{config.PUBLIC_BASE_URL}/api/v1/inbound",
        "mxTarget": "route via Cloudflare Email Routing to the Worker below",
        "retentionHours": config.CUSTOM_MAIL_TTL_HOURS,
        "maxBytes": config.INBOUND_MAX_BYTES,
        "sending": outbound.status_view(),
    }


@app.get("/api/v1/mail/custom")
def custom_mail_config() -> dict[str, Any]:
    return _custom_mail_view()


@app.post("/api/v1/mail/custom")
async def set_custom_mail_config(request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        payload = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="invalid JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="expected an object")
    if "domains" in payload:
        raw_domains = payload.get("domains") or []
        if isinstance(raw_domains, str):
            raw_domains = re.split(r"[,\s]+", raw_domains)
        if not isinstance(raw_domains, list):
            raise HTTPException(status_code=422, detail="domains must be a list")
        domains = []
        for value in raw_domains[:10]:
            domain = inbound_mail_domain(value)
            if domain and domain not in domains:
                domains.append(domain)
        db.set_setting("custom_mail_domains", json.dumps(domains))
    response_secret = ""
    if payload.get("generateSecret"):
        response_secret = secrets.token_urlsafe(32)
        db.set_setting("inbound_secret", response_secret)
    elif "secret" in payload:
        secret = str(payload.get("secret") or "").strip()
        if secret and len(secret) < 16:
            raise HTTPException(status_code=422, detail="secret must be at least 16 characters")
        db.set_setting("inbound_secret", secret)
        response_secret = secret
    return _custom_mail_view(response_secret)


def inbound_mail_domain(value: Any) -> str | None:
    from . import domains as domain_service

    return domain_service.normalize(value)


HOP_BY_HOP = {
    "host", "connection", "content-length", "accept-encoding", "transfer-encoding",
    "upgrade", "keep-alive", "proxy-authorization", "te", "trailer",
}
ALLOWED_MAIL_METHODS = {"GET", "POST", "PATCH", "DELETE"}


def _admin_allowed(request: Request) -> bool:
    expected = os.environ.get("PLATFORM_ADMIN_TOKEN", "").strip()
    if expected:
        provided = request.headers.get("x-admin-token", "")
        if not provided:
            authorization = request.headers.get("authorization", "")
            if authorization.lower().startswith("bearer "):
                provided = authorization[7:].strip()
        return bool(provided) and hmac.compare_digest(provided, expected)
    # Without a configured token, only an unproxied loopback caller may mutate state.
    # A request arriving through the runtime proxy carries X-Forwarded-For and is denied.
    host = str(getattr(getattr(request, "client", None), "host", "") or "")
    return (
        host in {"127.0.0.1", "::1"}
        and not request.headers.get("x-forwarded-for")
        and not request.headers.get("x-real-ip")
    )


def _require_admin(request: Request) -> None:
    if not _admin_allowed(request):
        raise HTTPException(status_code=401, detail="admin token required")


def _send_session(request: Request) -> str:
    sid = providers.token_secret(request.headers.get("authorization"))
    try:
        return outbound.session_mailbox(sid)["address"]
    except outbound.OutboundError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@app.get("/api/v1/mail/send/status")
def send_status(request: Request) -> dict[str, Any]:
    sid = providers.token_secret(request.headers.get("authorization"))
    mailbox = None
    if sid:
        try:
            mailbox = outbound.session_mailbox(sid)["address"]
        except outbound.OutboundError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return outbound.status_view(mailbox)


@app.get("/api/v1/mail/send/history")
def send_history(request: Request, limit: int = 20) -> dict[str, Any]:
    return {"messages": outbound.history_view(_send_session(request), limit)}


@app.post("/api/v1/mail/send")
async def send_mail(request: Request) -> JSONResponse:
    mailbox = _send_session(request)
    try:
        payload = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="invalid JSON") from exc
    try:
        result = await outbound.deliver(mailbox, payload)
    except outbound.OutboundError as exc:
        raise HTTPException(
            status_code=exc.status,
            detail=str(exc),
            headers={"X-SMTP-Code": str(exc.smtp_code)} if exc.smtp_code else None,
        ) from exc
    return JSONResponse(result, status_code=202)


@app.api_route("/api/v1/mail/{path:path}", methods=sorted(ALLOWED_MAIL_METHODS))
async def mail_proxy(path: str, request: Request) -> Response:
    """One API for the website and for the Android client.

    mail.tm keeps its native shape; when it has no active domain the platform
    answers with Guerrilla Mail normalised to the same fields.
    """
    raw = await request.body()
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    authorization = request.headers.get("authorization")
    sid = providers.token_secret(authorization)
    method = request.method

    try:
        if path in {"health", "healthz"} and method == "GET":
            return JSONResponse(
                {"status": "ok", "time": providers._iso(time.time())},
                headers={"Cache-Control": "no-store"},
            )

        if path == "status" and method == "GET":
            return JSONResponse(await providers.provider_status())

        if path in {"providers/catalog", "provider/catalog"} and method == "GET":
            return JSONResponse(
                {"providers": await multi_engine.provider_catalog(), "checkedAt": providers._iso(time.time())}
            )

        if path in {"providers/diagnostics", "provider/diagnostics"} and method in {"GET", "POST"}:
            _require_admin(request)
            create = request.query_params.get("create", "").strip().lower() in {"1", "true", "yes"}
            return JSONResponse(await multi_engine.diagnostics(create=create))

        if path in {"providers/errors", "provider/errors"} and method == "GET":
            limit = int(request.query_params.get("limit", "100") or 100)
            provider = request.query_params.get("provider") or None
            rows = await multi_engine.provider_events(limit=limit, provider=provider)
            if request.query_params.get("format", "").lower() == "csv":
                buffer = io.StringIO()
                writer = csv.DictWriter(
                    buffer,
                    fieldnames=["id", "provider", "kind", "http_status", "permanent", "message", "created_at"],
                    extrasaction="ignore",
                )
                writer.writeheader()
                writer.writerows(rows)
                return Response(
                    content=buffer.getvalue(),
                    media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=provider-errors.csv"},
                )
            return JSONResponse({"events": rows, "count": len(rows)})

        if path in {"providers/refresh", "provider/refresh"} and method == "POST":
            _require_admin(request)
            await multi_engine.domain_catalog(force=True)
            return JSONResponse(await multi_engine.diagnostics(create=False))

        if path.startswith("providers/") and path.count("/") == 2:
            _, provider_id, action = path.split("/")
            adapter = multi_engine.get_adapter(provider_id)
            if adapter is None:
                raise HTTPException(status_code=404, detail="unknown provider")
            if action == "test" and method in {"GET", "POST"}:
                _require_admin(request)
                create = request.query_params.get("create", "").strip().lower() in {"1", "true", "yes"}
                return JSONResponse(await multi_engine.test_adapter(adapter, create=create))
            if action == "domains" and method == "GET":
                secret = multi_engine.secret_for(adapter)
                try:
                    domains = await adapter.domains(secret)
                except ProviderError as exc:
                    return JSONResponse(
                        status_code=exc.status if exc.status and 400 <= exc.status < 600 else 502,
                        content={"provider": provider_id, "error": str(exc)},
                    )
                return JSONResponse(
                    {
                        "provider": provider_id,
                        "domains": [
                            {"domain": item.domain, "active": item.active, "selectable": item.selectable}
                            for item in domains
                        ],
                    }
                )
            if action == "key" and method == "POST":
                _require_admin(request)
                key = str(payload.get("apiKey") or payload.get("key") or "").strip()
                result = await multi_engine.save_key(provider_id, key)
                return JSONResponse(result)
            if action == "key" and method == "DELETE":
                _require_admin(request)
                removed = multi_engine.remove_key(provider_id)
                return JSONResponse({"provider": provider_id, "removed": bool(removed)})
            if action == "enable" and method == "POST":
                _require_admin(request)
                enabled = bool(payload.get("enabled", True))
                db.set_provider_enabled(provider_id, enabled)
                return JSONResponse({"provider": provider_id, "enabled": enabled})
            if action == "inbox-test" and method == "POST":
                _require_admin(request)
                secret = multi_engine.secret_for(adapter)
                account = await adapter.create(secret)
                messages = await adapter.inbox(secret, account.token)
                try:
                    await adapter.delete_account(secret, account.token)
                    cleaned = True
                except ProviderError:
                    cleaned = False
                return JSONResponse(
                    {
                        "provider": provider_id,
                        "address": account.address,
                        "messages": len(messages),
                        "cleaned": cleaned,
                    }
                )

        if path in {"providers", "provider"} and method == "GET":
            force = request.query_params.get("refresh", "").strip().lower() in {"1", "true", "yes"}
            payload = await providers.provider_catalog(force=force)
            return JSONResponse(
                payload,
                headers={
                    "X-Mail-Provider": payload["activeProvider"],
                    "X-Mail-Recommended": payload.get("recommendedDomain") or "",
                    "Cache-Control": "public, max-age=30, stale-while-revalidate=300",
                },
            )

        if path in {"domains/best", "domains/recommended"} and method == "GET":
            force = request.query_params.get("refresh", "").strip().lower() in {"1", "true", "yes"}
            payload = await providers.best_domain(force=force)
            if not payload.get("domain"):
                raise HTTPException(status_code=503, detail="no usable mail domain")
            return JSONResponse(
                payload,
                headers={
                    "X-Mail-Domain": payload["domain"],
                    "Cache-Control": "public, max-age=30, stale-while-revalidate=300",
                },
            )

        if path == "domains/refresh" and method == "POST":
            payload = await providers.domain_health(force=True)
            return JSONResponse(
                payload,
                headers={
                    "X-Mail-Provider": payload["activeProvider"],
                    "X-Mail-Recommended": payload.get("recommendedDomain") or "",
                },
            )

        if path.startswith("domains/") and path.endswith("/check") and method == "POST":
            name = path[len("domains/"):-len("/check")].strip("/")
            detail = await providers.domain_detail(name, force=True)
            if detail is None:
                raise HTTPException(status_code=404, detail="unknown domain")
            return JSONResponse(detail)

        if (
            path.startswith("domains/")
            and path.count("/") == 1
            and method == "GET"
            and path.split("/", 1)[1] not in {"health", "best", "recommended", "refresh"}
        ):
            name = path.split("/", 1)[1]
            detail = await providers.domain_detail(name)
            if detail is None:
                raise HTTPException(status_code=404, detail="unknown domain")
            return JSONResponse(detail)

        if path in {"domains", "domains/health"} and method == "GET":
            force = request.query_params.get("refresh", "").strip().lower() in {"1", "true", "yes"}
            if path == "domains/health":
                payload = await providers.domain_health(force=force)
                return JSONResponse(
                    payload,
                    headers={
                        "Cache-Control": "public, max-age=30, stale-while-revalidate=300",
                        "X-Mail-Provider": payload["activeProvider"],
                        "X-Mail-Recommended": payload.get("recommendedDomain") or "",
                    },
                )
            status = await providers.provider_status(force=force)
            records = status.get("domainRecords") or [
                {"domain": domain, "isActive": True} for domain in status["domains"]
            ]
            health = status.get("health") or {}
            return JSONResponse(
                records,
                headers={
                    "X-Mail-Provider": status["activeProvider"],
                    "X-Mail-Recommended": status.get("recommendedDomain") or "",
                    "X-Mail-Domains-Source": (
                        "custom" if (status.get("custom") or {}).get("configured")
                        else ("linshi" if (status.get("linshi") or {}).get("active")
                              else ("mail.tm" if status["primary"]["active"] else "fallback"))
                    ),
                    "X-Mail-Domains-Count": str(len(records)),
                    "X-Mail-Domains-Healthy": str(health.get("healthy", 0)),
                    "X-Mail-Domains-Quarantined": str(health.get("quarantined", 0)),
                    "X-Mail-Domains-Checked": str(status.get("checkedAt") or ""),
                    "X-Mail-Domains-Stale": "1" if status.get("stale") else "0",
                    "Cache-Control": "public, max-age=60, stale-while-revalidate=300",
                },
            )

        if path == "accounts" and method == "POST":
            account = await providers.create_account(
                str(payload.get("address", "")), str(payload.get("password", ""))
            )
            return JSONResponse(account, status_code=201)

        if path == "token" and method == "POST":
            return JSONResponse(await providers.issue_token(
                str(payload.get("address", "")), str(payload.get("password", ""))
            ))

        if sid:
            if path == "messages" and method == "GET":
                return JSONResponse(await providers.list_messages(sid))
            if path.startswith("messages/"):
                message_id = path.split("/", 1)[1]
                if method == "GET":
                    return JSONResponse(await providers.message_detail(sid, message_id))
                if method == "PATCH":
                    await providers.mark_seen(sid, message_id)
                    return JSONResponse({"id": message_id, "seen": True})
                if method == "DELETE":
                    await providers.delete_message(sid, message_id)
                    return Response(status_code=204)
            if path.startswith("accounts/") and method == "DELETE":
                await providers.forget(sid)
                return Response(status_code=204)
            if path == "me" and method == "GET":
                session = db.find_mail_session_by_secret(sid)
                return JSONResponse({"id": session["address"] if session else None,
                                     "address": session["address"] if session else None})
    except httpx.HTTPError as exc:
        return JSONResponse(status_code=502, content={"detail": "mail provider unreachable", "error": str(exc)})
    except RuntimeError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})
    except ProviderError as exc:
        status = exc.status if exc.status and 400 <= exc.status < 600 else 502
        return JSONResponse(
            status_code=status,
            content={
                "detail": str(exc),
                "provider": exc.provider,
                "code": exc.code,
                "permanent": exc.permanent,
                "retryable": exc.retryable,
            },
        )
    except outbound.OutboundError as exc:
        return JSONResponse(
            status_code=exc.status,
            content={"detail": str(exc), "smtpCode": exc.smtp_code},
        )
    except providers.MailNotFound as exc:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in HOP_BY_HOP and key.lower() not in {"origin", "referer"}
    }
    try:
        upstream = await providers.passthrough(method, path, request.url.query, headers, raw)
    except httpx.HTTPError as exc:
        return JSONResponse(status_code=502, content={"detail": "mail upstream unreachable", "error": str(exc)})
    if method == "GET" and path.startswith("messages/") and upstream.status_code == 200:
        try:
            payload = upstream.json()
        except ValueError:
            payload = None
        if isinstance(payload, dict):
            text = payload.get("text") or " ".join(payload.get("html") or [])
            payload["otp"] = providers.extract_otp(f"{payload.get('subject', '')} {text}")
            return JSONResponse(payload, status_code=upstream.status_code)
    passthrough_headers = {
        key: value
        for key, value in upstream.headers.items()
        if key.lower() in {"content-type", "retry-after", "cache-control"}
    }
    passthrough_headers.setdefault("X-Mail-Upstream", config.MAIL_API_BASE)
    return Response(content=upstream.content, status_code=upstream.status_code, headers=passthrough_headers)


@app.get("/api/v1/attachment")
async def attachment_proxy(url: str, request: Request) -> Response:
    if url.startswith(providers.CUSTOM_PREFIX):
        sid = providers.token_secret(request.headers.get("authorization"))
        if not sid:
            raise HTTPException(status_code=401, detail="mailbox token required")
        try:
            content, media_type = providers.custom_attachment(sid, url[len(providers.CUSTOM_PREFIX):])
        except providers.MailNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": "attachment"},
        )
    if url.startswith(providers.LINSHI_PREFIX):
        sid = providers.token_secret(request.headers.get("authorization"))
        if not sid:
            raise HTTPException(status_code=401, detail="mailbox token required")
        try:
            content, media_type = await providers.linshi_attachment(
                sid, url[len(providers.LINSHI_PREFIX):]
            )
        except providers.MailNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": "attachment"},
        )
    if url.startswith(providers.GUERRILLA_PREFIX):
        sid = providers.token_secret(request.headers.get("authorization"))
        if not sid:
            raise HTTPException(status_code=401, detail="provider session required")
        try:
            content, media_type = await providers.attachment(sid, url[len(providers.GUERRILLA_PREFIX):])
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return Response(content=content, media_type=media_type, headers={"Content-Disposition": "attachment"})

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != urllib.parse.urlparse(config.MAIL_API_BASE).hostname:
        raise HTTPException(status_code=400, detail="only known attachment URLs are proxied")
    headers = {}
    authorization = request.headers.get("authorization")
    if authorization:
        headers["Authorization"] = authorization
    try:
        async with httpx.AsyncClient(timeout=config.MAIL_UPSTREAM_TIMEOUT, follow_redirects=False) as client:
            upstream = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/octet-stream"),
        headers={"Content-Disposition": upstream.headers.get("content-disposition", "attachment")},
    )


@app.get("/api/v1/qr")
def qr_svg(data: str) -> Response:
    if not data or len(data) > 512:
        raise HTTPException(status_code=400, detail="data must be 1..512 characters")
    image = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=12, border=2)
    import io

    buffer = io.BytesIO()
    image.save(buffer)
    return Response(content=buffer.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


# ------------------------------------------------------------------- security


@app.get("/api/v1/security/admin")
def security_admin_state(request: Request) -> dict[str, Any]:
    configured = bool(os.environ.get("PLATFORM_ADMIN_TOKEN", "").strip())
    return {
        "configured": configured,
        "loopbackOnly": not configured,
        "admin": _admin_allowed(request),
        "integrityConfigured": security.PLAY_INTEGRITY.configured,
    }


@app.post("/api/v1/security/nonce")
async def security_nonce() -> dict[str, Any]:
    nonce = secrets.token_urlsafe(32)
    db.save_security_nonce(nonce, config.SECURITY_NONCE_TTL)
    return {"nonce": nonce, "expiresIn": config.SECURITY_NONCE_TTL}


@app.post("/api/v1/security/integrity")
async def security_integrity(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="invalid JSON") from exc
    nonce = str((payload or {}).get("nonce") or "")[:128]
    token = str((payload or {}).get("token") or "")[:20_000]
    if not nonce or not token:
        raise HTTPException(status_code=422, detail="nonce and token are required")
    if not db.consume_security_nonce(nonce):
        raise HTTPException(status_code=409, detail="nonce is expired or already used")
    result = await security.PLAY_INTEGRITY.verify(token, nonce)
    event = {
        "kind": "integrity_ok" if result.get("trusted") else "integrity_failed",
        "severity": "info" if result.get("trusted") else "medium",
        "version": str((payload or {}).get("version") or "")[:32],
        "install_id": "",
        "detail": {
            "configured": bool(result.get("configured")),
            "app": str(result.get("appRecognitionVerdict") or ""),
            "device": str(result.get("deviceRecognitionVerdict") or ""),
            "reason": str(result.get("reason") or ""),
        },
        "ip_hash": security.event_ip_hash(security.client_ip(request)),
    }
    db.add_security_event(event)
    if not result.get("trusted"):
        asyncio.create_task(security.alert_event(event))
    return JSONResponse(result)


@app.post("/api/v1/security/events")
async def security_events(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="invalid JSON") from exc
    raw_events = (payload or {}).get("events")
    if not isinstance(raw_events, list) or len(raw_events) > 50:
        raise HTTPException(status_code=422, detail="events must be a list of at most 50")
    accepted = 0
    for raw in raw_events:
        try:
            event = security.validate_event(raw)
        except ValueError:
            continue
        event["ip_hash"] = security.event_ip_hash(security.client_ip(request))
        db.add_security_event(event)
        accepted += 1
        if event["severity"] in {"high", "critical"}:
            asyncio.create_task(security.alert_event(event))
    return {"accepted": accepted}


@app.get("/api/v1/security/events")
def security_event_list(request: Request, limit: int = 50) -> dict[str, Any]:
    _require_admin(request)
    return {"events": db.list_security_events(limit)}


# ------------------------------------------------------------------------- hosting


@app.get("/healthz", response_class=PlainTextResponse)
def healthz() -> str:
    return "ok\n"


@app.get("/api/v1/health")
def api_health() -> dict[str, Any]:
    return {"status": "ok", "time": deployer._utc(), "targets": list(TARGETS)}


@app.get("/site", include_in_schema=False)
def site_root_redirect() -> RedirectResponse:
    return RedirectResponse(url="/site/")


@app.api_route("/site/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def serve_site(path: str) -> FileResponse:
    root = _active_web_root()
    relative = path or "index.html"
    candidate = _safe_join(root, relative)
    if candidate.is_dir():
        candidate = candidate / "index.html"
    if not candidate.exists():
        candidate = _safe_join(root, "index.html")
    media_type, _ = mimetypes.guess_type(candidate.name)
    return FileResponse(candidate, media_type=media_type, headers={"Cache-Control": "no-cache"})


@app.api_route("/downloads/android/{filename}", methods=["GET", "HEAD"], include_in_schema=False)
def download_apk(filename: str) -> FileResponse:
    active = db.get_setting("active_android_version") or config.latest_apk_version()
    if filename == "latest.apk":
        filename = f"TempMailPro-{active}.apk"
    if not re.fullmatch(r"TempMailPro-\d+\.\d+\.\d+\.apk", filename):
        raise HTTPException(status_code=404, detail="unknown artifact")
    candidate = config.ARTIFACTS_DIR / "android" / active / filename
    if not candidate.exists():
        candidate = config.DIST_DIR / filename
    if not candidate.exists():
        raise HTTPException(status_code=404, detail="artifact not deployed yet")
    return FileResponse(
        candidate,
        media_type="application/vnd.android.package-archive",
        filename=filename,
        headers={"X-Checksum-SHA256": deployer._sha256(candidate)},
    )


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/deploy/")


app.mount("/deploy", StaticFiles(directory=config.DASHBOARD_DIR, html=True), name="dashboard")
