#!/usr/bin/env bash
# Start, stop, restart or inspect the TempMail Pro platform service.
set -euo pipefail
cd "$(dirname "$0")/.."

PID_FILE="platform/state/platform.pid"
LOG_FILE="platform/state/platform.log"
HEALTH_URL="http://127.0.0.1:${PLATFORM_PORT:-12000}/api/v1/health"
DOCKER_LOG="platform/state/docker.log"

is_platform_pid() {
  local pid="$1"
  [ -n "$pid" ] || return 1
  [ -r "/proc/$pid/cmdline" ] || return 1
  [ "$(awk '{print $3}' "/proc/$pid/stat" 2>/dev/null)" != "Z" ] || return 1
  tr '\0' ' ' < "/proc/$pid/cmdline" | grep -q 'platform.server.main:app'
}

running_pid() {
  local pid=""
  [ -f "$PID_FILE" ] && pid=$(cat "$PID_FILE" 2>/dev/null || true)
  if is_platform_pid "$pid"; then
    printf '%s\n' "$pid"
    return 0
  fi
  for path in /proc/[0-9]*/cmdline; do
    pid="${path#/proc/}"
    pid="${pid%/cmdline}"
    if is_platform_pid "$pid"; then
      printf '%s\n' "$pid"
      return 0
    fi
  done
  return 1
}

healthy() {
  curl -fsS --max-time 3 "$HEALTH_URL" >/dev/null 2>&1
}

ensure_docker() {
  if docker info >/dev/null 2>&1; then
    return 0
  fi
  if sudo -n docker info >/dev/null 2>&1; then
    return 0
  fi
  if ! command -v dockerd >/dev/null 2>&1; then
    echo "Docker is not installed; backend deployments will be unavailable." >&2
    return 1
  fi
  mkdir -p platform/state
  echo "Starting Docker daemon..."
  setsid nohup sudo -n dockerd > "$DOCKER_LOG" 2>&1 < /dev/null &
  for _ in $(seq 1 30); do
    sleep 0.5
    if docker info >/dev/null 2>&1 || sudo -n docker info >/dev/null 2>&1; then
      echo "Docker daemon ready."
      return 0
    fi
  done
  echo "Docker daemon did not become ready; backend deployments will need manual attention." >&2
  return 1
}

ensure_backend() {
  [ "${AUTO_BACKEND:-1}" = "0" ] && return 0
  healthy || return 0
  local backend
  backend=$(curl -fsS --max-time 5 "http://127.0.0.1:${PLATFORM_PORT:-12000}/api/v1/backend" 2>/dev/null || true)
  if [ -n "$backend" ] && python3 -c 'import json,sys; d=json.load(sys.stdin); raise SystemExit(0 if d.get("running") else 1)' <<<"$backend"; then
    return 0
  fi
  echo "Backend is not running; starting it..."
  platform/backendctl.sh start || echo "Backend could not be started automatically." >&2
}

ensure_bot() {
  [ "${AUTO_BOT:-1}" = "0" ] && return 0
  healthy || return 0
  if platform/botctl.sh status >/dev/null 2>&1; then
    return 0
  fi
  echo "Bot is not running; starting it..."
  platform/botctl.sh start || echo "Bot could not be started automatically." >&2
}

start_platform() {
  if pid=$(running_pid); then
    echo "Platform already running (PID $pid)."
    ensure_backend || true
    ensure_bot || true
    return 0
  fi
  ensure_docker || true
  rm -f "$PID_FILE"
  setsid nohup platform/run.sh > "$LOG_FILE" 2>&1 < /dev/null &
  launched=$!
  echo "$launched" > "$PID_FILE"
  for _ in $(seq 1 30); do
    sleep 0.5
    if pid=$(running_pid); then
      if healthy; then
        echo "Platform started (PID $pid)."
        echo "$pid" > "$PID_FILE"
        ensure_backend || true
        ensure_bot || true
        return 0
      fi
    fi
  done
  rm -f "$PID_FILE"
  echo "Platform did not become healthy. Last log lines:" >&2
  tail -25 "$LOG_FILE" >&2 || true
  return 1
}

stop_platform() {
  if ! pid=$(running_pid); then
    rm -f "$PID_FILE"
    echo "Platform is not running."
    return 0
  fi
  kill "$pid"
  for _ in $(seq 1 20); do
    if ! is_platform_pid "$pid"; then
      rm -f "$PID_FILE"
      echo "Platform stopped."
      return 0
    fi
    sleep 0.5
  done
  kill -9 "$pid" 2>/dev/null || true
  rm -f "$PID_FILE"
  echo "Platform force-stopped."
}

status_platform() {
  if pid=$(running_pid); then
    echo "Platform running (PID $pid)."
    if healthy; then
      echo "Health: OK ($HEALTH_URL)"
    else
      echo "Health: DOWN ($HEALTH_URL)" >&2
      return 1
    fi
  else
    echo "Platform is not running."
    return 1
  fi
}

case "${1:-start}" in
  start) start_platform ;;
  stop) stop_platform ;;
  restart) stop_platform; start_platform ;;
  status) status_platform ;;
  logs) tail -n "${2:-50}" "$LOG_FILE" ;;
  docker) ensure_docker; ensure_backend || true; ensure_bot || true ;;
  *)
    echo "Usage: platform/platformctl.sh {start|stop|restart|status|logs [lines]|docker}" >&2
    exit 2
    ;;
esac
