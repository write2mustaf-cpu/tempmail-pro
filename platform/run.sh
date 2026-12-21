#!/usr/bin/env bash
# Start the TempMail Pro delivery platform (dashboard + website + API + deployer).
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m uvicorn platform.server.main:app \
  --host "${PLATFORM_HOST:-0.0.0.0}" \
  --port "${PLATFORM_PORT:-12000}" \
  --proxy-headers --forwarded-allow-ips '*'
