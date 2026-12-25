#!/usr/bin/env bash
# Start, stop or inspect the TempMail Pro backend container.
set -euo pipefail
cd "$(dirname "$0")/.."

PLATFORM_PORT="${PLATFORM_PORT:-12000}"
CONTAINER="tempmail-pro-backend"
SERVICE_URL="http://127.0.0.1:${PLATFORM_PORT}/api/v1"

docker_cmd() {
  if docker info >/dev/null 2>&1; then
    printf 'docker'
  elif sudo -n docker info >/dev/null 2>&1; then
    printf 'sudo -n docker'
  else
    echo "docker daemon is not reachable" >&2
    return 1
  fi
}

admin_token() {
  if [ -n "${PLATFORM_ADMIN_TOKEN:-}" ]; then
    printf '%s' "$PLATFORM_ADMIN_TOKEN"
    return
  fi
  if [ -f platform/state/admin.env ]; then
    # shellcheck disable=SC1091
    . platform/state/admin.env
    printf '%s' "${PLATFORM_ADMIN_TOKEN:-}"
  fi
}

api_get() {
  curl -fsS --max-time 10 "$1" 2>/dev/null || true
}

backend_running() {
  local payload
  payload=$(api_get "$SERVICE_URL/backend")
  if [ -z "$payload" ]; then
    return 1
  fi
  python3 -c 'import json,sys; d=json.load(sys.stdin); raise SystemExit(0 if d.get("running") else 1)' <<<"$payload"
}

wait_healthy() {
  for _ in $(seq 1 45); do
    if curl -fsS --max-time 3 http://127.0.0.1:12001/healthz >/dev/null 2>&1; then
      echo "Backend is healthy on port 12001."
      return 0
    fi
    sleep 2
  done
  echo "Backend did not answer /healthz on port 12001." >&2
  return 1
}

deploy_via_platform() {
  local token payload id status
  token=$(admin_token)
  if [ -z "$token" ]; then
    echo "PLATFORM_ADMIN_TOKEN is not configured; open the deployment panel to deploy the backend." >&2
    return 1
  fi
  payload=$(curl -fsS --max-time 20 -X POST "$SERVICE_URL/deployments/backend" \
    -H "X-Admin-Token: $token" -H 'Content-Type: application/json' -d '{}')
  id=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["deployment"]["id"])' <<<"$payload")
  echo "Backend deployment #$id started."
  for _ in $(seq 1 90); do
    payload=$(api_get "$SERVICE_URL/deployments/$id")
    status=$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("status",""))' <<<"$payload" 2>/dev/null || true)
    case "$status" in
      success)
        echo "Backend deployment #$id succeeded."
        return 0
        ;;
      failed)
        echo "Backend deployment #$id failed." >&2
        return 1
        ;;
    esac
    sleep 2
  done
  echo "Backend deployment #$id timed out." >&2
  return 1
}

start_backend() {
  local docker
  docker=$(docker_cmd)
  if backend_running; then
    echo "Backend is already running."
    wait_healthy
    return
  fi
  if $docker inspect "$CONTAINER" >/dev/null 2>&1; then
    echo "Starting existing backend container..."
    $docker start "$CONTAINER" >/dev/null
    wait_healthy
    return
  fi
  deploy_via_platform
}

stop_backend() {
  local docker
  docker=$(docker_cmd)
  $docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
  echo "Backend container removed."
}

status_backend() {
  local payload
  payload=$(api_get "$SERVICE_URL/backend")
  if [ -n "$payload" ]; then
    python3 -m json.tool <<<"$payload"
  else
    local docker
    docker=$(docker_cmd)
    $docker ps -a --filter "name=$CONTAINER" --format '{{.Names}} {{.Status}}'
  fi
}

logs_backend() {
  local token
  token=$(admin_token)
  if [ -n "$token" ]; then
    curl -fsS "$SERVICE_URL/backend/logs?tail=${2:-100}" -H "X-Admin-Token: $token" || true
  else
    local docker
    docker=$(docker_cmd)
    $docker logs --tail "${2:-100}" "$CONTAINER" 2>&1 || true
  fi
}

case "${1:-start}" in
  start|deploy) start_backend ;;
  stop) stop_backend ;;
  restart) stop_backend; start_backend ;;
  status) status_backend ;;
  logs) logs_backend "${@:2}" ;;
  *)
    echo "Usage: platform/backendctl.sh {start|stop|restart|status|logs [lines]}" >&2
    exit 2
    ;;
esac
