#!/usr/bin/env bash
# Rebuild and redeploy web, Android and backend through the running platform API.
# Requires platform/state/admin.env and a healthy platform service.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f platform/state/admin.env ]; then
  echo "platform/state/admin.env is missing; run platform/stackctl.sh init" >&2
  exit 2
fi
set -a
# shellcheck disable=SC1091
. platform/state/admin.env
set +a
: "${PLATFORM_ADMIN_TOKEN:?PLATFORM_ADMIN_TOKEN is missing}"

BASE_URL="${PLATFORM_INTERNAL_URL:-http://127.0.0.1:12000}"
PYTHON="${PYTHON:-.venv/bin/python}"
[ -x "$PYTHON" ] || PYTHON=python3
PAYLOAD="${DEPLOY_PAYLOAD:-{}}"
AUTH="Authorization: Bearer $PLATFORM_ADMIN_TOKEN"

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
http_code="$(curl -sS -o "$tmp" -w '%{http_code}' -X POST -H "$AUTH" -H 'Content-Type: application/json' -d "$PAYLOAD" "$BASE_URL/api/v1/deployments" || true)"
if [ "$http_code" != "200" ]; then
  echo "Deployment request failed (HTTP $http_code):" >&2
  cat "$tmp" >&2
  exit 1
fi
response="$(cat "$tmp")"
ids="$(printf '%s' "$response" | "$PYTHON" -c 'import json,sys; print(" ".join(str(item["id"]) for item in json.load(sys.stdin)["deployments"]))')"
if [ -z "$ids" ]; then
  echo "No deployment was started (all targets may already be running)." >&2
  exit 1
fi
printf 'Started deployment IDs: %s\n' "$ids"

for id in $ids; do
  printf '\nDeployment %s\n' "$id"
  deadline=$((SECONDS + 1200))
  while :; do
    record="$(curl -fsS -H "$AUTH" "$BASE_URL/api/v1/deployments/$id")"
    read -r status target version public_url < <(
      printf '%s' "$record" | "$PYTHON" -c '
import json,sys
d=json.load(sys.stdin)
print(d.get("status","unknown"), d.get("target","?"), d.get("version") or "-", d.get("public_url") or "-")
'
    )
    printf '  %s: %s %s\n' "$target" "$status" "$version"
    case "$status" in
      success)
        printf '  URL: %s\n' "$public_url"
        break
        ;;
      failed)
        echo "  --- log ---" >&2
        curl -fsS -H "$AUTH" "$BASE_URL/api/v1/deployments/$id/logs" >&2 || true
        exit 1
        ;;
    esac
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "Deployment $id timed out." >&2
      exit 1
    fi
    sleep 3
  done
done

platform/verify_stack.sh
