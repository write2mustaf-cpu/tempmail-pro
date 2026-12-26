#!/usr/bin/env bash
# Supervise the platform as a restart-always Docker container.
# Docker restarts the process after a crash; the optional watchdog also recovers
# a stopped daemon, a stopped container, or a container stuck as unhealthy.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO_ROOT="$(pwd -P)"
NAME="tempmail-pro-platform"
IMAGE="${PLATFORM_IMAGE:-tempmail-pro-platform:local}"
STATE_DIR="$REPO_ROOT/platform/state"
WATCHDOG_PID="$STATE_DIR/platform-watchdog.pid"
WATCHDOG_LOG="$STATE_DIR/platform-watchdog.log"
DOCKER_LOG="$STATE_DIR/docker.log"
HEALTH_URL="http://127.0.0.1:${PLATFORM_PORT:-12000}/api/v1/health"
BACKEND_NAME="${BACKEND_NAME:-tempmail-pro-backend}"
BOT_NAME="${BOT_NAME:-tempmail-pro-bot}"
BACKEND_IMAGE="${BACKEND_IMAGE:-ghcr.io/write2mustaf-cpu/tempmail-pro:1.9.3}"
BACKEND_HEALTH_URL="${BACKEND_HEALTH_URL:-http://127.0.0.1:12001/healthz}"
BOT_HEARTBEAT="${BOT_HEARTBEAT:-$STATE_DIR/telegram-bot.heartbeat}"

if [ -f "$STATE_DIR/container.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$STATE_DIR/container.env"
  set +a
fi
PUBLIC_BASE_URL="${PUBLIC_BASE_URL:-https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev}"
SITE_PUBLIC_URL="${SITE_PUBLIC_URL:-$PUBLIC_BASE_URL}"
BACKEND_PUBLIC_URL="${BACKEND_PUBLIC_URL:-https://work-2-vhmserxphhsemrey.prod-runtime.all-hands.dev}"
BACKEND_INTERNAL_URL="${BACKEND_INTERNAL_URL:-http://127.0.0.1:12001}"
ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-/opt/android-sdk}"
ANDROID_CERT_SHA256="${ANDROID_CERT_SHA256:-9eef790382f96126fda57c45eaee203d648d074e9b868124b5c592549197f975}"

DOCKER=()
docker_ok() { docker info >/dev/null 2>&1 || sudo -n docker info >/dev/null 2>&1; }
docker_cmd() {
  if docker info >/dev/null 2>&1; then
    DOCKER=(docker)
  else
    DOCKER=(sudo -n docker)
  fi
}
ensure_docker() {
  docker_ok && return 0
  if ! command -v dockerd >/dev/null 2>&1; then
    echo "Docker is not installed." >&2
    return 1
  fi
  if sudo -n test -f /var/run/docker.pid; then
    local stale
    stale="$(sudo -n cat /var/run/docker.pid 2>/dev/null || true)"
    if [ -n "$stale" ] && ! sudo -n kill -0 "$stale" 2>/dev/null; then
      sudo -n rm -f /var/run/docker.pid /var/run/docker.sock
    fi
  fi
  echo "Starting Docker daemon..."
  setsid nohup sudo -n dockerd >>"$DOCKER_LOG" 2>&1 </dev/null &
  for _ in $(seq 1 40); do
    sleep 0.5
    docker_ok && return 0
  done
  echo "Docker daemon did not become ready." >&2
  return 1
}
exists() {
  docker_cmd
  "${DOCKER[@]}" inspect "$NAME" >/dev/null 2>&1
}
container_status() {
  docker_cmd
  "${DOCKER[@]}" inspect "$NAME" --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' 2>/dev/null || true
}
healthy() { curl -fsS --max-time 3 "$HEALTH_URL" >/dev/null 2>&1; }
service_status() {
  docker_cmd
  "${DOCKER[@]}" inspect "$1" --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' 2>/dev/null || true
}
backend_healthy() { curl -fsS --max-time 3 "$BACKEND_HEALTH_URL" >/dev/null 2>&1; }
bot_heartbeat_ok() {
  [ -f "$BOT_HEARTBEAT" ] && [ $(( $(date +%s) - $(stat -c %Y "$BOT_HEARTBEAT" 2>/dev/null || echo 0) )) -lt 300 ]
}
deployment_active() {
  local payload
  payload="$(curl -fsS --max-time 3 "http://127.0.0.1:${PLATFORM_PORT:-12000}/api/v1/deployments" 2>/dev/null)" || return 0
  printf '%s' "$payload" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
active = {"queued", "running", "building", "pulling", "starting", "publishing"}
history = data.get("history") or []
sys.exit(0 if any(str(item.get("status", "")).lower() in active for item in history) else 1)
'
}
ensure_backend() {
  docker_cmd
  if [ -n "$(service_status "$BACKEND_NAME" | awk '{print $1}')" ]; then
    "${DOCKER[@]}" start "$BACKEND_NAME" >/dev/null 2>&1 || true
  else
    "${DOCKER[@]}" run -d --name "$BACKEND_NAME" --restart always \
      -p "12001:80" "$BACKEND_IMAGE" >/dev/null
  fi
  for _ in $(seq 1 30); do
    backend_healthy && return 0
    sleep 2
  done
  return 1
}
ensure_bot() {
  docker_cmd
  if [ -n "$(service_status "$BOT_NAME" | awk '{print $1}')" ]; then
    "${DOCKER[@]}" start "$BOT_NAME" >/dev/null 2>&1 || true
  else
    [ -s "$STATE_DIR/telegram.env" ] || { echo "Bot env is missing; cannot recreate it." >&2; return 1; }
    local webapp_url="${SITE_PUBLIC_URL%/}"
    case "$webapp_url" in
      */site) webapp_url="$webapp_url/" ;;
      *) webapp_url="$webapp_url/site/" ;;
    esac
    "${DOCKER[@]}" run -d --name "$BOT_NAME" --restart always --network host --init \
      --user "$(id -u):$(id -g)" --log-opt max-size=10m --log-opt max-file=3 \
      --env-file "$STATE_DIR/telegram.env" \
      -e PLATFORM_INTERNAL_URL="http://127.0.0.1:${PLATFORM_PORT:-12000}" \
      -e PLATFORM_STATE_DIR=/app/platform/state \
      -e TELEGRAM_WEBAPP_URL="$webapp_url" \
      --health-cmd 'python3 -c "import os,sys,time; p=\"/app/platform/state/telegram-bot.heartbeat\"; sys.exit(0 if os.path.exists(p) and time.time()-os.path.getmtime(p) < 300 else 1)"' \
      --health-interval 60s --health-timeout 5s --health-retries 3 --health-start-period 60s \
      -v "$REPO_ROOT/platform:/app/platform:ro" \
      -v "$STATE_DIR:/app/platform/state" \
      "$IMAGE" python -m platform.bot.main >/dev/null
  fi
  for _ in $(seq 1 20); do
    bot_heartbeat_ok && return 0
    sleep 3
  done
  return 1
}
run_container() {
  docker_cmd
  mkdir -p "$STATE_DIR" "$REPO_ROOT/dist"
  local docker_gid
  docker_gid="$(stat -c '%g' /var/run/docker.sock 2>/dev/null || echo 995)"
  "${DOCKER[@]}" run -d \
    --name "$NAME" \
    --restart always \
    --network host \
    --init \
    --user "$(id -u):$(id -g)" \
    --group-add "$docker_gid" \
    --log-opt max-size=10m \
    --log-opt max-file=3 \
    -e PLATFORM_HOST=0.0.0.0 \
    -e PLATFORM_PORT="${PLATFORM_PORT:-12000}" \
    -e PUBLIC_BASE_URL="$PUBLIC_BASE_URL" \
    -e SITE_PUBLIC_URL="$SITE_PUBLIC_URL" \
    -e BACKEND_PUBLIC_URL="$BACKEND_PUBLIC_URL" \
    -e BACKEND_INTERNAL_URL="$BACKEND_INTERNAL_URL" \
    -e BACKEND_MANAGED_EXTERNALLY=1 \
    -e PLATFORM_STATE_DIR=/app/platform/state \
    -e BUILD_REPO_DIR=/workspace \
    -e UPDATES_DIR=/workspace/updates \
    -e HOST_REPO_ROOT="$REPO_ROOT" \
    -e HOST_ANDROID_SDK="$ANDROID_SDK_ROOT" \
    -e HOST_ANDROID_GRADLE_HOME="$STATE_DIR/gradle" \
    -e ANDROID_BUILD_USER="$(id -u):$(id -g)" \
    -e ANDROID_BUILD_ENABLED=1 \
    -e ANDROID_CERT_SHA256="$ANDROID_CERT_SHA256" \
    -v "$REPO_ROOT/platform:/app/platform:ro" \
    -v "$STATE_DIR:/app/platform/state" \
    -v "$REPO_ROOT:/workspace:ro" \
    -v "$REPO_ROOT/dist:/app/dist" \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v "$ANDROID_SDK_ROOT:/opt/android-sdk:ro" \
    "$IMAGE"
}
start_container() {
  ensure_docker
  docker_cmd
  if exists; then
    if [ "$("${DOCKER[@]}" inspect "$NAME" --format '{{.State.Status}}')" = "running" ]; then
      echo "Platform already running."
    else
      echo "Starting existing platform container..."
      "${DOCKER[@]}" start "$NAME" >/dev/null
    fi
  else
    echo "Creating platform container..."
    run_container >/dev/null
  fi
  for _ in $(seq 1 30); do
    healthy && { echo "Platform healthy ($HEALTH_URL)."; return 0; }
    sleep 1
  done
  echo "Platform did not become healthy. Recent logs:" >&2
  "${DOCKER[@]}" logs --tail 30 "$NAME" >&2 || true
  return 1
}
watchdog_loop() {
  trap 'exit 0' TERM INT
  local unhealthy=0 backend_misses=0 bot_misses=0 backend_failures=0 bot_failures=0
  while true; do
    if ! docker_ok; then
      ensure_docker || true
      unhealthy=0
      sleep 15
      continue
    fi
    if ! exists; then
      echo "[$(date -u +%FT%TZ)] container missing; starting"
      start_container || true
      unhealthy=0
      sleep 15
      continue
    fi
    read -r status health <<<"$(container_status)"
    if [ "$status" != "running" ]; then
      echo "[$(date -u +%FT%TZ)] container $status; starting"
      start_container || true
      unhealthy=0
    elif [ "$health" = "unhealthy" ]; then
      unhealthy=$((unhealthy + 1))
      echo "[$(date -u +%FT%TZ)] container unhealthy ($unhealthy/3)"
      if [ "$unhealthy" -ge 3 ]; then
        echo "[$(date -u +%FT%TZ)] restarting unhealthy container"
        docker_cmd
        "${DOCKER[@]}" restart "$NAME" >/dev/null || true
        unhealthy=0
      fi
    else
      unhealthy=0
    fi

    if deployment_active; then
      echo "[$(date -u +%FT%TZ)] deployment active; deferring backend/bot recovery"
      sleep 15
      continue
    fi

    read -r bstatus _ <<<"$(service_status "$BACKEND_NAME")"
    if [ "$bstatus" != "running" ]; then
      backend_misses=$((backend_misses + 1))
      echo "[$(date -u +%FT%TZ)] backend ${bstatus:-missing} ($backend_misses/2)"
      if [ "$backend_misses" -ge 2 ]; then
        echo "[$(date -u +%FT%TZ)] recovering backend"
        ensure_backend && echo "Backend healthy ($BACKEND_HEALTH_URL)." || echo "Backend recovery failed." >&2
        backend_misses=0
      fi
    elif ! backend_healthy; then
      backend_failures=$((backend_failures + 1))
      echo "[$(date -u +%FT%TZ)] backend health failed ($backend_failures/3)"
      if [ "$backend_failures" -ge 3 ]; then
        docker_cmd
        "${DOCKER[@]}" restart "$BACKEND_NAME" >/dev/null 2>&1 || true
        backend_failures=0
      fi
    else
      backend_misses=0
      backend_failures=0
    fi

    read -r tstatus _ <<<"$(service_status "$BOT_NAME")"
    if [ "$tstatus" != "running" ]; then
      bot_misses=$((bot_misses + 1))
      echo "[$(date -u +%FT%TZ)] bot ${tstatus:-missing} ($bot_misses/2)"
      if [ "$bot_misses" -ge 2 ]; then
        echo "[$(date -u +%FT%TZ)] recovering bot"
        ensure_bot && echo "Bot heartbeat is fresh." || echo "Bot recovery failed." >&2
        bot_misses=0
      fi
    elif ! bot_heartbeat_ok; then
      bot_failures=$((bot_failures + 1))
      echo "[$(date -u +%FT%TZ)] bot heartbeat stale ($bot_failures/3)"
      if [ "$bot_failures" -ge 3 ]; then
        docker_cmd
        "${DOCKER[@]}" restart "$BOT_NAME" >/dev/null 2>&1 || true
        bot_failures=0
      fi
    else
      bot_misses=0
      bot_failures=0
    fi
    sleep 15
  done
}
watchdog_running() {
  local pid=""
  [ -f "$WATCHDOG_PID" ] && pid="$(cat "$WATCHDOG_PID" 2>/dev/null || true)"
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null
}
start_watchdog() {
  if watchdog_running; then
    echo "Watchdog already running (PID $(cat "$WATCHDOG_PID"))."
    return 0
  fi
  mkdir -p "$STATE_DIR"
  setsid nohup bash "$REPO_ROOT/platform/containerctl.sh" watchdog >>"$WATCHDOG_LOG" 2>&1 </dev/null &
  echo $! >"$WATCHDOG_PID"
  echo "Watchdog started (PID $(cat "$WATCHDOG_PID"))."
}
stop_watchdog() {
  if watchdog_running; then
    kill "$(cat "$WATCHDOG_PID")" 2>/dev/null || true
    rm -f "$WATCHDOG_PID"
    echo "Watchdog stopped."
  else
    rm -f "$WATCHDOG_PID"
    echo "Watchdog is not running."
  fi
}

case "${1:-start}" in
  start) start_container ;;
  stop)
    stop_watchdog
    docker_cmd
    "${DOCKER[@]}" stop "$NAME" >/dev/null 2>&1 || true
    echo "Platform stopped."
    ;;
  restart)
    stop_watchdog
    docker_cmd
    "${DOCKER[@]}" restart "$NAME" >/dev/null 2>&1 || start_container
    start_watchdog
    ;;
  status)
    state="$(container_status)"
    echo "Platform: ${state:-missing}"
    echo "Backend: $(service_status "$BACKEND_NAME")"
    echo "Bot: $(service_status "$BOT_NAME")"
    watchdog_running && echo "Watchdog: running (PID $(cat "$WATCHDOG_PID"))" || echo "Watchdog: stopped"
    healthy && echo "Health: OK ($HEALTH_URL)" || { echo "Health: DOWN ($HEALTH_URL)" >&2; false; }
    ;;
  build)
    ensure_docker
    docker_cmd
    "${DOCKER[@]}" build -f platform/Dockerfile \
      --build-arg APK_VERSION="${APK_VERSION:-1.10.9}" \
      -t "$IMAGE" .
    ;;
  logs)
    docker_cmd
    "${DOCKER[@]}" logs --tail "${2:-50}" "$NAME" 2>&1
    ;;
  watchdog) watchdog_loop ;;
  start-watchdog) start_watchdog ;;
  stop-watchdog) stop_watchdog ;;
  *)
    echo "Usage: platform/containerctl.sh {build|start|stop|restart|status|logs [lines]|start-watchdog|stop-watchdog}" >&2
    exit 2
    ;;
esac
