#!/usr/bin/env bash
# Start the TempMail Pro delivery platform (dashboard + website + API + deployer).
set -euo pipefail
cd "$(dirname "$0")/.."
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
