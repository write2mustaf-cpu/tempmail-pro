#!/usr/bin/env bash
# Start, stop, restart or inspect the TempMail Pro platform service.
set -euo pipefail
cd "$(dirname "$0")/.."

PID_FILE="platform/state/platform.pid"
LOG_FILE="platform/state/platform.log"
HEALTH_URL="http://127.0.0.1:${PLATFORM_PORT:-12000}/api/v1/health"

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

start_platform() {
  if pid=$(running_pid); then
    echo "Platform already running (PID $pid)."
    return 0
  fi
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
  *)
    echo "Usage: platform/platformctl.sh {start|stop|restart|status|logs [lines]}" >&2
    exit 2
    ;;
esac
