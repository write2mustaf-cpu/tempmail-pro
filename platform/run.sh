#!/usr/bin/env bash
# Start the TempMail Pro delivery platform (dashboard + website + API + deployer).
set -euo pipefail
cd "$(dirname "$0")/.."
ADMIN_ENV=platform/state/admin.env
if [ ! -f "$ADMIN_ENV" ]; then
  mkdir -p platform/state
  (
    umask 077
    printf 'PLATFORM_ADMIN_TOKEN=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > "$ADMIN_ENV"
    printf 'PLATFORM_SECURITY_HASH_SECRET=%s\n' "$(python3 -c 'import secrets; print(secrets.token_hex(32))')" >> "$ADMIN_ENV"
  )
  echo "[platform] generated admin credentials in $ADMIN_ENV (mode 600)" >&2
fi
set -a
# shellcheck disable=SC1090
. "$ADMIN_ENV"
set +a
PYTHON="${PYTHON:-}"
if [ -z "$PYTHON" ]; then
  if [ -x .venv/bin/python ]; then
    PYTHON=.venv/bin/python
  else
    PYTHON=python3
  fi
fi
exec "$PYTHON" -m uvicorn platform.server.main:app \
  --host "${PLATFORM_HOST:-0.0.0.0}" \
  --port "${PLATFORM_PORT:-12000}" \
  --proxy-headers --forwarded-allow-ips '*'
