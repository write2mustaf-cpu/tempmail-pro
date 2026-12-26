# TempMail Pro — delivery platform

The `platform/` service turns the repository into a one-click delivery console: it
builds the website, builds and signs the Android package from Kotlin sources,
runs the backend Docker image, and exposes one API that both clients can use.

| Target | What actually happens | Public result |
| :--- | :--- | :--- |
| `web` | The sources in `platform/web/` are copied into a versioned artifact, `build.json` is injected, the file set is validated and hashed, then activated. | `/site/` |
| `android` | A temporary `eclipse-temurin:21-jdk` container runs `./gradlew :app:assembleRelease` against the mounted repository and Android SDK, with the version, signing-cert fingerprint and shared API URL injected. `apksigner` verifies the result, then the APK is hashed, its ZIP structure is checked (`AndroidManifest.xml`, `classes.dex`, `resources.arsc`), copied to the artifact store and published. Existing `dist/` packages for older versions are published without a rebuild. | `/downloads/android/TempMailPro-<version>.apk` |
| `backend` | `docker pull` of `ghcr.io/write2mustaf-cpu/tempmail-pro:<version>`, replacement of the container, `docker run` with the saved environment variables and port mapping, then a real `/healthz` probe. | backend host (port 12001) |

Every run is recorded in SQLite with its stage, checksum, size, artifact path,
public URL and full log; a run interrupted by a restart is reported as failed
instead of staying "running" forever.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r platform/requirements.txt
platform/run.sh                      # http://0.0.0.0:12000
```

`platform/run.sh` prefers `.venv/bin/python` when it exists, so the service does
not depend on packages installed in a home directory that a sandbox reset may
clear. Background form:

```bash
platform/platformctl.sh start
platform/platformctl.sh status
platform/platformctl.sh restart
platform/platformctl.sh logs 80
platform/platformctl.sh docker     # start Docker, backend and bot if needed
platform/backendctl.sh status      # backend container / health
platform/backendctl.sh start       # recreate it if missing
platform/backendctl.sh logs 100
platform/stackctl.sh init          # create private runtime env files
platform/stackctl.sh start         # 24/7 Compose stack
platform/stackctl.sh status
platform/stackctl.sh logs
platform/stackctl.sh stop
```

The repository also exposes the same operations through `make`:

```bash
make setup      # runtime + test + asset dependencies
make test       # 127 platform tests
make assets     # rebuild promo PNG, MP4 and YouTube thumbnail
make deploy     # build and start the Compose stack
make publish    # rebuild/redeploy web, Android and backend through the API
make verify     # public URLs, containers and social assets
make repair     # verify, then attempt one stack repair
make release    # test, rebuild assets, deploy, publish and verify
make watchdog   # run the health loop in the foreground
```

`make publish` reads `platform/state/admin.env`, calls
`POST /api/v1/deployments` on the local platform, polls every deployment to a
terminal state, prints the public URL, and runs `make verify` at the end.
`make release` is the single-command path for a checkout that is already
configured: it tests, rebuilds the promo assets, starts the stack, redeploys all
three targets through the API, and verifies the public URLs.

`platformctl.sh` writes `platform/state/platform.pid`, verifies
`/api/v1/health`, and discovers an existing uvicorn process if the PID file is
missing. On start it also tries to launch a stopped Docker daemon (using
`sudo -n dockerd`, log at `platform/state/docker.log`), redeploys the backend
container if it is missing, and starts the Telegram bot if it is down. Set
`AUTO_BACKEND=0` or `AUTO_BOT=0` to disable either automatic step. The
dashboard and bot must both be running: the bot reports `تعذر جلب النطاقات`
when the platform API is down.

## Supervised standalone container

`platform/containerctl.sh` runs the platform as a `restart: always` Docker
container with a host-network socket, the state volume, the signed APK store,
the repository and the Android SDK mounted. Docker restarts the process after a
crash; the watchdog also revives a stopped platform, backend, or bot container,
and restarts Docker itself if the daemon disappears. It defers backend/bot
recovery while a platform deployment is active so it never races a replacement.

```bash
platform/containerctl.sh build   # rebuild after Dockerfile changes
platform/containerctl.sh start
platform/containerctl.sh start-watchdog
platform/containerctl.sh status
platform/containerctl.sh logs 100
platform/containerctl.sh restart
platform/containerctl.sh stop
```

The watchdog checks every 15 seconds, restarts a container that stays
`unhealthy` three times in a row, recreates a missing backend/bot after two
checks (30 seconds), and starts `dockerd` again if the socket has disappeared.
It records its activity in `platform/state/platform-watchdog.log`.

## Run 24/7 with Docker Compose

The repository ships a three-service stack with `restart: always`:
the website/API, the Telegram bot, and the backend image. The bot and website
share `platform/state/`. Compose creates the backend once, then the dashboard
can pull a new image and replace that container through the mounted Docker
socket, so the deploy button is not a stub.

```bash
# Docker must be running and enabled at boot:
sudo systemctl enable --now docker

# One-time: create the private runtime files (never committed).
# Set the token and owner IDs in the environment for the first run:
TELEGRAM_BOT_TOKEN=... TELEGRAM_ADMIN_IDS=... platform/stackctl.sh init

# Build and start in the background:
USER_UID="$(id -u)" USER_GID="$(id -g)" docker compose up -d --build

# If the old host-run stack is active, stop it first and remove its backend
# container so Compose can own the same name:
# platform/botctl.sh stop && platform/platformctl.sh stop
# docker rm -f tempmail-pro-backend

# Status, health and logs:
docker compose ps
curl -fsS http://127.0.0.1:12000/api/v1/health
docker compose logs -f --tail=100 platform bot backend
```

The website is `http://<host>:12000/site/`, the dashboard is
`http://<host>:12000/deploy/`, the API is `http://<host>:12000/docs`, and the
backend is `http://<host>:12001/healthz`.

Update the platform/bot after a repository change:

```bash
docker compose up -d --build platform bot
```

Update the backend image from the dashboard (`تشغيل ونشر`) or from the host:

```bash
docker compose pull backend
docker compose up -d backend
```

The dashboard path uses the Docker Engine API over `/var/run/docker.sock`:
it pulls the requested tag, preserves the existing environment, port binding
and Compose network aliases, recreates `tempmail-pro-backend`, then waits for
`healthy` and probes `/healthz`. `DOCKER_GID` must match the host socket group
(`stat -c '%g' /var/run/docker.sock`, usually `995`). Because that socket is
powerful, every deployment endpoint stays behind the platform admin token.

Runtime state, logs, SQLite databases and the bot token stay in the bind mount
`platform/state/`; `.dockerignore` excludes that directory from the image.
`platform/state/` must be writable by the container UID/GID. Use
`USER_UID="$(id -u)" USER_GID="$(id -g)"` if the host user is not UID/GID `10001`.

### Start at boot with systemd

`deploy/tempmail-pro.service` starts the Compose stack after Docker at boot:

```bash
sudo cp deploy/tempmail-pro.service /etc/systemd/system/
sudo sed -i "s|/opt/tempmail-pro|$PWD|" /etc/systemd/system/tempmail-pro.service
sudo systemctl daemon-reload
sudo systemctl enable --now tempmail-pro
sudo systemctl status tempmail-pro
journalctl -u tempmail-pro -f
```

Use `systemctl restart tempmail-pro` after changing the repository or the
Compose file. `systemctl stop tempmail-pro` stops the containers; Docker's
`restart: always` starts them again after a daemon restart.

For an additional health loop, install the repository watchdog:

```bash
sudo cp deploy/tempmail-pro-watchdog.service deploy/tempmail-pro-watchdog.timer /etc/systemd/system/
sudo sed -i "s|/opt/tempmail-pro|$PWD|g" /etc/systemd/system/tempmail-pro-watchdog.service
sudo systemctl daemon-reload
sudo systemctl enable --now tempmail-pro-watchdog.timer
```

Every two minutes it runs `platform/verify_stack.sh --repair`. If the website,
APK, backend or a container fails, it runs `platform/stackctl.sh start` once
and re-checks. A healthy stack is left untouched.

On hosts without systemd, run the same loop directly:

```bash
nohup platform/watchdog.sh > platform/state/watchdog.log 2>&1 &
echo $! > platform/state/watchdog.pid
```

Configuration is environment-only (see `platform/server/config.py`):

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `PLATFORM_PORT` | `12000` | dashboard / site / API port |
| `PUBLIC_BASE_URL` | work host 1 | base used in every generated link |
| `BACKEND_PUBLIC_URL` | work host 2 | public URL of the backend service |
| `SITE_PUBLIC_URL` | `PUBLIC_BASE_URL` | optional custom website origin; set it after DNS + TLS are proxied to this service |
| `BACKEND_IMAGE` | `ghcr.io/write2mustaf-cpu/tempmail-pro:1.9.3` | default image |
| `BACKEND_HOST_PORT` | `12001` | host port mapped to container port 80 |
| `BACKEND_INTERNAL_URL` | empty | internal backend base for Compose health probes, e.g. `http://backend:80` |
| `BACKEND_DOCKER_SOCKET` | `/var/run/docker.sock` | Docker socket used to pull/recreate the backend from the dashboard |
| `BACKEND_MANAGED_EXTERNALLY` | `0` | set to `1` when Compose owns the backend; the dashboard then replaces the existing container instead of creating a second one |
| `MAIL_API_BASE` | `https://api.mail.tm` | primary mail provider |
| `MAIL_FALLBACK_DOMAINS` | 11 verified Guerrilla aliases | comma-separated receiving domains exposed when the primary provider has no active domain |
| `MAIL_FALLBACK_DOMAIN` | first of `MAIL_FALLBACK_DOMAINS` | legacy single-domain override, still supported |
| `MAILTM_DOMAINS` | empty | optional comma-separated Mail.tm domains for when `/domains` is temporarily empty but a known domain is still accepted |
| `CUSTOM_MAIL_DOMAINS` | empty | comma-separated domains you own and route to the inbound webhook; the dashboard setting overrides this |
| `INBOUND_SECRET` | empty | bearer secret for `/api/v1/inbound`; the dashboard can generate and store it instead |
| `INBOUND_MAX_BYTES` | `10485760` | maximum raw MIME size accepted by the webhook |
| `CUSTOM_MAIL_TTL_HOURS` | `72` | custom-domain messages older than this are deleted on the next read/write |
| `SMTP_HOST` | empty | SMTP relay used for outbound mail; sending stays disabled while empty |
| `SMTP_PORT` | `587` | relay port |
| `SMTP_SECURITY` | `starttls` | `starttls`, `ssl` or `none` |
| `SMTP_USERNAME` | empty | relay login; leave empty for an unauthenticated local relay |
| `SMTP_PASSWORD` | empty | relay password, read from the environment only |
| `SMTP_FROM_NAME` | `TempMail Pro` | display name on outbound messages |
| `SMTP_TIMEOUT` | `20` | relay timeout in seconds |
| `MAIL_SEND_MAX_PER_HOUR` | `20` | outbound attempts per mailbox per hour |
| `MAIL_SEND_MAX_PER_DAY` | `100` | outbound attempts per mailbox per day |
| `MAIL_SEND_MAX_RECIPIENTS` | `5` | recipients per message |
| `MAIL_SEND_MAX_BYTES` | `65536` | text + HTML size limit |
| `PLATFORM_STATE_DIR` | `platform/state` | artifacts, logs, SQLite file |
| `TELEGRAM_WEBAPP_URL` | active `/site/` URL | optional override for the official OPEN menu button |
| `TELEGRAM_INITDATA_MAX_AGE` | `86400` | maximum accepted `auth_date` age in seconds |
| `TELEGRAM_SESSION_TTL` | `2592000` | signed WebApp session lifetime in seconds |
| `TELEGRAM_SESSION_SECRET` | derived from bot token | optional dedicated session signing secret |

## API

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/platform` | versions, URLs, container state |
| `GET`/`POST` | `/api/v1/site` | read / set the website origin (custom domain) without changing the API or APK |
| `GET` | `/api/v1/deployments` | latest per target + history |
| `POST` | `/api/v1/deployments/{web\|android\|backend}` | start a deployment (`{"version": "1.9.11"}` optional) |
| `POST` | `/api/v1/deployments` | deploy all three targets; optional `{"versions": {"web": "1.9.12", "android": "1.9.11", "backend": "1.9.3"}}` |
| `GET` | `/api/v1/deployments/{id}` | one record |
| `GET` | `/api/v1/deployments/{id}/logs` | plain-text build log |
| `GET` | `/api/v1/backend` | container status / health |
| `GET` | `/api/v1/backend/logs?tail=200` | `docker logs` |
| `GET`/`POST` | `/api/v1/backend/env` | read / save `-e` variables |
| `POST` | `/api/v1/telegram/auth` | validate WebApp `initData` and return a signed 30-day session |
| `GET` | `/api/v1/telegram/me` | restore a Telegram session from `Authorization: Bearer ...` |
| `GET` | `/api/v1/app/config` | config handed to web and app builds |
| `GET` | `/api/v1/releases/latest` | release manifest |
| `GET` | `/api/v1/qr?data=...` | QR SVG generated locally |
| `GET` | `/api/v1/mail/status` | active provider, ranked domains, `recommendedDomain`, health and capabilities |
| `GET` | `/api/v1/mail/providers` | provider catalog with health, capabilities and blocklist flags for every adapter |
| `GET` | `/api/v1/mail/domains` | ranked domain records with health, source, score, SPF/DMARC readiness and usage stats |
| `GET` | `/api/v1/mail/domains/health` | DNS MX + SPF + DMARC health plus `healthy/degraded/unknown/unreachable/quarantined` summary |
| `GET` | `/api/v1/mail/domains/best` | the single best domain right now (`503` when none is usable) |
| `GET` | `/api/v1/mail/domains/{domain}` | one domain with stats, health and quarantine reason |
| `POST` | `/api/v1/mail/domains/refresh` | force a DNS refresh and re-rank |
| `POST` | `/api/v1/mail/domains/{domain}/check` | force a health check for one domain |
| `GET`/`POST` | `/api/v1/mail/custom` | owned domains, SPF/DMARC/inbound readiness, retention and the inbound secret |
| `GET` | `/api/v1/mail/send/status` | relay readiness, allowed custom domains and sending limits |
| `POST` | `/api/v1/mail/send` | send from the authenticated custom-domain mailbox (`to`, `subject`, `text`, optional `html`) |
| `GET` | `/api/v1/mail/send/history` | recent outbound attempts for the authenticated mailbox |
| `POST` | `/api/v1/inbound` | raw MIME webhook for Cloudflare Email Routing (bearer secret) |
| `*` | `/api/v1/mail/{path}` | shared mail API (mail.tm shape) |

Interactive schema: `/docs`.

### Telegram Mini App / OPEN button

On startup the bot calls the official Bot API `setChatMenuButton` with a
`web_app` button whose text is `OPEN` and whose URL is the active website
(`/site/`). Telegram renders it next to the message field in private chats,
using Telegram's own blue/white button chrome; no inline keyboard is used.
Set `TELEGRAM_WEBAPP_URL` only when the public site URL must be overridden.

The website loads the official Telegram Web App SDK from
`platform/web/assets/telegram-web-app.js` (vendored so the strict CSP stays
self-only), calls `ready()` and `expand()`, and posts `Telegram.WebApp.initData`
to `/api/v1/telegram/auth`. The server recomputes the HMAC-SHA256 signature
with the bot token, checks `auth_date`, rejects tampered or expired data, and
returns a compact HMAC-signed session for `localStorage`/`/telegram/me`. The
topbar chip shows the verified Telegram name and whether that Telegram account
is already registered with the bot. Normal browser visits keep the anonymous
website experience.

`/site/` responses deliberately omit `X-Frame-Options` and send
`Content-Security-Policy: frame-ancestors 'self' https://telegram.org
https://*.telegram.org` so Telegram Desktop can embed the Mini App; every
other route keeps `X-Frame-Options: DENY`. HTTPS is mandatory. The bot's
`setChatMenuButton` call is idempotent and is repeated after every restart.

## Custom website domain

`SITE_PUBLIC_URL` (or the dashboard field saved through `POST /api/v1/site`)
changes the website link, canonical URL, Open Graph URL and the URL written
into `build.json` without touching the APK or the shared API. The dashboard
value overrides the environment; use **استعادة الافتراضي** to clear it.
The API stays on `PUBLIC_BASE_URL`, so an app installed from the public APK
keeps working. Point the custom domain's DNS at a TLS-terminating reverse proxy
that forwards `/site/` and `/api/` to this service, then restart the platform
and redeploy the web target so `index.html` and `build.json` pick up the new
origin. No certificate can be issued for a domain this environment does not control.

## Custom mail domain

The Guerrilla aliases are on every disposable-email blocklist, so registration
forms reject them even though delivery works. A domain you own is the only way
to get an address sites accept. Add it under **بريد النطاق المخصص** in the
dashboard, generate the webhook secret, and follow
[`inbound/README.md`](inbound/README.md) to deploy the included Cloudflare
Email Worker. The platform then accepts addresses on that domain through the
same `/accounts`, `/token` and `/messages` endpoints, so the website and APK
need no changes. `POST /api/v1/mail/custom` is the API equivalent; the secret is
returned only when it is generated or explicitly set.

## Mail providers

`/api/v1/mail/*` mirrors the mail.tm contract the Android client already uses
(`/domains`, `/accounts`, `/token`, `/messages`, `/messages/{id}`, `PATCH seen`,
`DELETE`). `GET /api/v1/mail/status` reports the decision: a configured custom
domain wins, then the clean `linshi.xyz` provider, then Mail.tm when
`/domains` publishes an active domain, then Guerrilla Mail normalised to the
same fields. The Linshi inbox endpoint is probed separately, so a DNS record
alone cannot make a dead provider look active.

The catalog also includes the two public 1Time Mail servers
(`mail-server.1timetech.com/api` and `mail-server-2.1timetech.com/api`) and the
unauthenticated temp-mail.io v3 endpoint used by its web client. The official
`api.temp-mail.io/v1` adapter is available when a premium `X-API-Key` is saved
in the dashboard. `custom-mail/v1` and `mob2.temp-mail.org` are listed as
unavailable because the first needs private custom-domain credentials and the
second returns Cloudflare 403 to non-browser clients.

`/domains` records are ranked by DNS health, source priority and observed
provider success. The platform records every account/token result and every
Linshi inbox fetch; three consecutive failures quarantine a domain for 30
minutes, and a later success clears the quarantine immediately. Quarantined
domains stay visible in the API with `quarantined: true` and `isActive: false`
instead of disappearing silently. The Mail.tm empty-domain result is cached for
60 seconds, so the platform switches back automatically when Mail.tm recovers.
`MAILTM_DOMAINS` is an escape hatch for an operator who knows a domain Mail.tm
still accepts while its public domain list is empty.

Message detail responses include an `otp` field extracted from the subject and
body next to verification keywords, and the same routing supports attachments,
marking messages seen, deleting messages, and deleting the provider account.

## Android builds

The pipeline builds from Kotlin sources when the source tree, a release keystore
and the Android SDK are available; otherwise it falls back to the signed package
already in `dist/` and says so in the log.

- The builder image is `eclipse-temurin:21-jdk` (override with `ANDROID_BUILDER_IMAGE`).
- `keystore/release.jks` is required for signing. Passwords come from
  `ANDROID_KEYSTORE_PASSWORD` (default `tempmailpro`) and `ANDROID_KEY_ALIAS`
  (default `tempmail`).
- `updates/<version>.json` supplies the `versionCode`; the platform also accepts
  the `versionCode` in `app/build.gradle` when the manifest is absent.
- Before publishing, the platform runs `apksigner verify --print-certs` and
  requires the signer to match `ANDROID_CERT_SHA256` (production by default).
  Set `ANDROID_APKSIGNER` when the binary is not under `HOST_ANDROID_SDK`.
  A developer-signed local build is rejected, so it cannot replace the
  production app on users' devices.
- Compose passes the host paths the Docker daemon needs: `BUILD_REPO_DIR`,
  `HOST_REPO_ROOT`, `HOST_ANDROID_SDK`, `HOST_ANDROID_GRADLE_HOME`, plus
  `ANDROID_BUILD_USER` to match the repository owner.
- Set `ANDROID_BUILD_ENABLED=0` to disable source builds.
- The platform image includes a headless JRE so `apksigner` can verify the
  published package even when the platform itself runs in Docker.


## Telegram bot

The bot is a full mailbox console that uses the same platform API as the website
and the Android client. It never keeps a second mailbox database.

- colored inline buttons on every screen (`primary`, `success`, `danger`);
- a compact hierarchical inline menu: **صندوق جديد**, then **البريد** and
  **حسابي**, then **الخدمات**, and **الإدارة** for owners only; each branch opens
  a submenu in place instead of printing every button on one screen;
- breadcrumbs, a **رجوع** button on every submenu, a **الرئيسية** shortcut on
  deep pages, and an automatic return home for expired or removed callbacks;
- at most six content buttons per screen: five inbox messages plus
  **⚙️ خيارات الصندوق**, five domains plus the random-domain action, and the
  message reader keeps one link when attachments exist;
- the reply keyboard is removed with a separate `ReplyKeyboardRemove` message on
  `/start`; the Telegram OPEN menu button is preserved;
- Arabic and English settings, notification toggles, watch interval, preferred
  domain, address QR, and JSON export;
- multiple mailboxes per chat with an active-account switcher, labels, and pinning;
- referral points: every verified friend who joins through a user's deep link
  earns points; 100 points redeem one permanent extra mailbox (up to 20 bonus
  mailboxes), with copy/share buttons and anti-double-credit checks;
- paginated inbox, unread-only view, search, favorites, and paged long bodies;
- message reader with OTP copy button, clickable links (with a warning when the
  real host is not the platform host), cleaned HTML, and paged long bodies;
- attachment listing and delivery as Telegram documents (49 MB cap);
- a persistent watcher stored in SQLite that survives bot restarts and alerts on
  new messages without replaying old ones;
- automatic provider failover when a domain or provider fails during mailbox
  creation, using the platform's ranked provider catalog;
- automatic re-login when a mailbox token expires, with the new token persisted;
- an owner panel for statistics, broadcast with progress and a confirmation
  step, ban/unban safeguards, provider enable/disable, error log, verified
  backups, and multi-channel forced subscription (add/remove any number of
  channels, with every channel checked before access);
- owner-controlled global settings: maintenance mode, open/closed registration,
  per-user inbox limit, default watch interval, switches for inbox creation,
  watching, attachments, exports, QR and account deletion, broadcast delay,
  command/callback rate limits, and throttled error alerts;
- an append-only owner audit log (`owner_audit` in `bot.db`) for settings,
  broadcasts, bans, channel changes, provider changes, backups and resets;
- forced subscription is checked before registration and before every command,
  button, or callback; mandatory phone registration then gates all mailbox use.

```bash
platform/botctl.sh start
platform/botctl.sh status
platform/botctl.sh restart
platform/botctl.sh logs 80
```

The bot holds an exclusive instance lock, so two pollers cannot run against the
same token, and writes its real PID to `platform/state/telegram-bot.pid`.
It keeps the last confirmed Telegram update in
`platform/state/telegram_offset.json`; mailbox sessions, settings, favorites,
watches, bans, and errors live in `platform/state/bot.db`. All private files are
written with mode `0600`.

Private environment file (ignored by git):

```bash
TELEGRAM_BOT_TOKEN=...
PLATFORM_INTERNAL_URL=http://127.0.0.1:12000
TELEGRAM_ADMIN_IDS=123456789
# required only for owner provider enable/disable:
PLATFORM_ADMIN_TOKEN=...
```

In Compose the bot loads both `platform/state/telegram.env` and
`platform/state/admin.env`. The admin token is used only by the owner-only
provider toggle, never by ordinary user commands. Copy `.env.example` to `.env`
for a local run.

### Mandatory phone registration

Every update passes through the registration gate in `Bot.dispatch` before any
message handler or callback runs. The gate accepts a Telegram `request_contact`
reply only when `contact.user_id` equals the sender's `from.id`, then validates
the number as E.164 and stores it in `platform/state/bot_users.db` (mode `0600`).
A phone number can belong to only one Telegram account. The phone cannot be
changed from the bot; the user can delete the account and register again.

Unregistered users receive the welcome/registration keyboard for `/start`, and
the locked-access prompt for every other command, button, or callback. Registered
users keep their registration across bot restarts. `/deleteaccount confirm`
removes the registration, phone number, saved mailboxes, settings, favorites,
watches, and bans. Registration attempts are rate-limited to five per ten minutes
per chat.

Commands:

| Command | Purpose |
| --- | --- |
| `/start`, `/menu` | Welcome and the hierarchical inline menu |
| `/new [alias\|address@domain]` | Create a temporary mailbox with provider failover |
| `/messages [page]` | Paginated inbox with codes and unread counts |
| `/unread` | Unread messages only |
| `/search query` | Search subject, sender, intro and OTP codes |
| `/read ID` | Read a message, copy its code, and open its links safely |
| `/attachments ID` | List and send message attachments |
| `/readall` | Mark every unread message as read |
| `/help` | Grouped command reference |
| `/deleteaccount confirm` | Delete the registration, phone number, and all bot data |
| `/profile` | Registration, masked phone, mailbox count, active address, unread count |
| `/export` | Send a JSON export of the account and mailbox summaries |
| `/delete ID` | Delete a message |
| `/clear confirm` | Delete every message in the active mailbox |
| `/accounts` | List saved mailboxes, switch, label, pin, or delete |
| `/switch ID\|address` | Select the active mailbox |
| `/remove [ID\|address]` | Delete a saved mailbox after confirmation |
| `/domains` | List available domains and create on one |
| `/watch [15-300]` | Start a persistent watcher |
| `/cancel` | Stop the watcher |
| `/settings` | Language, notifications, interval, preferred domain |
| `/favorites` | Open saved messages |
| `/site` | Public website URL |
| `/apk` | Android APK URL and direct file button |
| `/apkfile` | Send the published APK as a Telegram document |
| `/status` | Website, APK, backend and deployment status |
| `/backend` | Backend container health |
| `/versions` | Published web and APK versions |
| `/id` | Show your Telegram identifiers |
| `/owner` | Owner-only panel |
| `/ownersettings` (or `/config`) | Owner-only settings: maintenance, registration, limits, invite points/link, feature switches and rate limits |
| `/safety` | Owner-only security summary and controls |
| `/audit` | Owner-only audit log |
| `/maintenance on\|off` | Enable or disable owner-only maintenance mode |
| `/registration on\|off` | Open or close new registrations |
| `/maxaccounts 1..100` | Set the inbox limit per user |
| `/broadcast text` | Owner-only broadcast; it asks for confirmation before sending |
| `/ban ID [reason]`, `/unban ID` | Owner-only access control; owners cannot be banned |
| `/providers`, `/errors`, `/backup` | Owner-only provider, error, and verified backup tools |
| `/setchannel @channel`, `/addchannel @channel` | Owner-only: add or update a forced-subscription channel after validating bot admin rights |
| `/delchannel @channel` | Owner-only: remove one forced-subscription channel |
| `/channels` | Owner-only: list forced-subscription channels and remove buttons |
| `/setchannel off` | Owner-only: disable forced subscription and clear all channels |
| `/invite`, `/points` | Referral link, points balance, invite count, and extra-mailbox redemption |
| `/invitesettings` (or `/refsettings`) | Owner-only: edit points per invite, extra-mailbox cost, bonus-slot cap, and the invite-link base |

### Outbound mail

Outbound mail is opt-in and restricted to custom domains you own. Configure a
relay through the `SMTP_*` variables, restart the platform, then use a token
issued for a `custom:` mailbox:

```bash
curl -X POST "$API/api/v1/mail/send" \
  -H "Authorization: Bearer custom:..." \
  -H "Content-Type: application/json" \
  -d '{"to":"you@example.com","subject":"Hello","text":"From my domain"}'
```

The platform records every attempt, returns `202` on acceptance, and enforces
the per-mailbox hour/day/recipient/size limits above. It will not send from a
provider address or from a domain that is no longer in `CUSTOM_MAIL_DOMAINS`.

## Security controls

`platform/run.sh` generates `platform/state/admin.env` (mode 600) with
`PLATFORM_ADMIN_TOKEN` and `PLATFORM_SECURITY_HASH_SECRET`. Deployments, site
changes, backend environment/log access, custom mail settings and provider
operations require the admin token. Without a configured token, only an
unproxied loopback caller may mutate state.

Every API response receives `X-Request-Id`, `X-Content-Type-Options`,
`X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP and HSTS
(on HTTPS). Requests are rate-limited per client and bucket; bodies above
`SECURITY_MAX_BODY` (2 MB by default) are rejected.

Security endpoints:

- `POST /api/v1/security/nonce` — one-time Play Integrity nonce.
- `POST /api/v1/security/integrity` — server-side Play Integrity decode.
- `POST /api/v1/security/events` — batched client signals.
- `GET /api/v1/security/events` — admin-only event list.
- `GET /api/v1/security/admin` — configuration/health summary.

Set `GOOGLE_APPLICATION_CREDENTIALS` and `PLAY_INTEGRITY_CLOUD_PROJECT` to
enable Google Play Integrity verification. Without them the endpoint reports
`configured=false` and never returns `trusted=true`. See `SECURITY.md` for the
full model and verification commands.
