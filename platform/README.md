# TempMail Pro — delivery platform

The `platform/` service runs the website, the shared mail API, Android release builds,
the backend container and the Telegram bot from one dashboard.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r platform/requirements.txt
platform/run.sh                      # http://0.0.0.0:12000
```

Background and maintenance:

```bash
platform/platformctl.sh start|status|restart|logs 80|docker
platform/backendctl.sh status|start|logs 100
platform/stackctl.sh init|start|status|logs|stop
platform/containerctl.sh build|start|start-watchdog|status|logs 100|restart|stop
```

`platform/run.sh` prefers `.venv/bin/python`. `platformctl.sh` writes
`platform/state/platform.pid`, checks `/api/v1/health`, and can start Docker,
the backend and the bot unless `AUTO_BACKEND=0` or `AUTO_BOT=0`.

## 24/7 Docker Compose

```bash
sudo systemctl enable --now docker
TELEGRAM_BOT_TOKEN=... TELEGRAM_ADMIN_IDS=... platform/stackctl.sh init
USER_UID="$(id -u)" USER_GID="$(id -g)" docker compose up -d --build

docker compose ps
curl -fsS http://127.0.0.1:12000/api/v1/health
docker compose logs -f --tail=100 platform bot backend
```

Routes: website `/site/`, dashboard `/deploy/`, API `/docs`, backend
`http://127.0.0.1:12001/healthz`.

Update after a repository change:

```bash
docker compose up -d --build platform bot
docker compose pull backend && docker compose up -d backend
```

Runtime state, SQLite, logs, artifacts and secrets live in `platform/state/`
(mode 600, never committed). The Docker socket is powerful; every deployment
endpoint stays behind `PLATFORM_ADMIN_TOKEN`.

For boot-time startup use `deploy/tempmail-pro.service` and
`deploy/tempmail-pro-watchdog.{service,timer}`.

## API

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/platform` | versions, URLs, container state |
| `GET`/`POST` | `/api/v1/site` | read / set the public website origin |
| `GET` | `/api/v1/deployments` | latest deployment per target + history |
| `POST` | `/api/v1/deployments/{web\|android\|backend}` | deploy one target |
| `POST` | `/api/v1/deployments` | deploy web, Android and backend |
| `GET` | `/api/v1/deployments/{id}/logs` | plain-text build/deploy log |
| `GET` | `/api/v1/backend` | backend container / health |
| `GET`/`POST` | `/api/v1/backend/env` | read / save backend environment |
| `GET` | `/api/v1/app/config` | config delivered to web and app builds |
| `GET` | `/api/v1/releases/latest` | release manifest |
| `GET` | `/api/v1/qr?data=...` | QR SVG generated locally |
| `GET` | `/api/v1/mail/status` | provider, ranked domains, health |
| `GET` | `/api/v1/mail/providers` | provider catalog and capabilities |
| `GET` | `/api/v1/mail/domains` | ranked domains with health and stats |
| `GET` | `/api/v1/mail/domains/best` | best usable domain (`503` if none) |
| `POST` | `/api/v1/mail/domains/refresh` | force DNS refresh and re-rank |
| `GET`/`POST` | `/api/v1/mail/custom` | custom-domain readiness and secret |
| `POST` | `/api/v1/mail/send` | send from a configured custom domain |
| `POST` | `/api/v1/inbound` | raw MIME webhook (bearer secret) |
| `*` | `/api/v1/mail/{path}` | mail.tm-compatible shared API |

Interactive schema: `/docs`. Telegram WebApp auth uses
`POST /api/v1/telegram/auth` and `GET /api/v1/telegram/me`.

## Configuration

Environment-only; full list in `platform/server/config.py`. Common values:

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `PLATFORM_PORT` | `12000` | dashboard, site and API port |
| `PUBLIC_BASE_URL` | work host 1 | base for generated links |
| `SITE_PUBLIC_URL` | `PUBLIC_BASE_URL` | optional custom website origin |
| `BACKEND_IMAGE` | GHCR image | backend image to deploy |
| `BACKEND_HOST_PORT` | `12001` | map to backend port 80 |
| `MAIL_API_BASE` | `https://api.mail.tm` | primary mail provider |
| `MAIL_FALLBACK_DOMAINS` | Guerrilla aliases | fallback receiving domains |
| `MAILTM_DOMAINS` | empty | known Mail.tm domains when its list is empty |
| `CUSTOM_MAIL_DOMAINS` | empty | owned domains routed to the inbound webhook |
| `INBOUND_SECRET` | empty | bearer secret for `/api/v1/inbound` |
| `SMTP_HOST` | empty | relay; outbound sending stays disabled while empty |
| `PLATFORM_STATE_DIR` | `platform/state` | artifacts, logs and SQLite |
| `ANDROID_BUILD_ENABLED` | `1` | set `0` to publish existing `dist/` APKs only |

## Custom domain

Set `SITE_PUBLIC_URL` or use `POST /api/v1/site`; point DNS at the TLS proxy and
redeploy the web target. The API remains on `PUBLIC_BASE_URL`, so installed APKs
keep working.

For receiving mail on a domain you own, add it in the dashboard, generate the
webhook secret, and deploy `platform/inbound/cloudflare-worker.js` with
Cloudflare Email Routing. `POST /api/v1/mail/custom` is the API equivalent.

## Mail providers

`/api/v1/mail/*` mirrors the mail.tm contract used by the Android client.
Domains are ranked by health, source priority and observed success. Three
consecutive failures quarantine a domain for 30 minutes; a later success clears
it. Quarantined domains stay visible with `quarantined: true`.

`GET /api/v1/mail/status` picks in this order: a configured custom domain, the
clean platform domain, mail.tm when it publishes an active domain, then
Guerrilla Mail normalised to the same fields.

## Android builds

When sources, a release keystore and the Android SDK are available, the platform
builds `./gradlew :app:assembleRelease` in `eclipse-temurin:21-jdk`; otherwise it
publishes the signed APK already in `dist/`.

- `keystore/release.jks` is not in the repository. Passwords:
  `ANDROID_KEYSTORE_PASSWORD` and `ANDROID_KEY_ALIAS`.
- `updates/<version>.json` supplies `versionCode`.
- `apksigner` must report `ANDROID_CERT_SHA256`, otherwise the build is rejected.
- Host paths: `BUILD_REPO_DIR`, `HOST_REPO_ROOT`, `HOST_ANDROID_SDK`,
  `HOST_ANDROID_GRADLE_HOME`.

## Security

`platform/run.sh` creates `platform/state/admin.env` with
`PLATFORM_ADMIN_TOKEN` and `PLATFORM_SECURITY_HASH_SECRET`. Without a token only
an unproxied loopback caller may mutate state.

Responses carry request IDs, CSP/frame/referrer policies and HSTS; requests are
rate-limited; bodies over `SECURITY_MAX_BODY` (2 MB) are rejected. Play Integrity
endpoints are available under `/api/v1/security/*` and stay disabled until
`GOOGLE_APPLICATION_CREDENTIALS` and `PLAY_INTEGRITY_CLOUD_PROJECT` are set.
