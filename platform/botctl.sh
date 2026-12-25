#!/usr/bin/env bash
# Start, stop, restart or inspect the TempMail Pro Telegram bot.
set -euo pipefail
cd "$(dirname "$0")/.."

PID_FILE="platform/state/telegram-bot.pid"
LOG_FILE="platform/state/telegram-bot.log"

is_bot_pid() {
  local pid="$1"
  [ -n "$pid" ] || return 1
  [ -r "/proc/$pid/cmdline" ] || return 1
  [ "$(awk '{print $3}' "/proc/$pid/stat" 2>/dev/null)" != "Z" ] || return 1
  tr '\0' ' ' < "/proc/$pid/cmdline" | grep -q 'platform.bot.main'
}

running_pid() {
  local pid=""
  [ -f "$PID_FILE" ] && pid=$(cat "$PID_FILE" 2>/dev/null || true)
  if is_bot_pid "$pid"; then
    printf '%s\n' "$pid"
    return 0
  fi
  return 1
}

start_bot() {
  if pid=$(running_pid); then
    echo "Bot already running (PID $pid)."
    return 0
  fi
  rm -f "$PID_FILE"
  setsid nohup platform/run-bot.sh > "$LOG_FILE" 2>&1 < /dev/null &
  for _ in $(seq 1 20); do
    sleep 0.5
    if pid=$(running_pid); then
      echo "Bot started (PID $pid)."
      return 0
    fi
    if grep -q 'another Telegram bot instance' "$LOG_FILE" 2>/dev/null; then
      echo "A bot instance already holds the instance lock." >&2
      return 1
    fi
  done
  echo "Bot did not start. Last log lines:" >&2
  tail -20 "$LOG_FILE" >&2 || true
  return 1
}

stop_bot() {
  if ! pid=$(running_pid); then
    rm -f "$PID_FILE"
    echo "Bot is not running."
    return 0
  fi
  kill "$pid"
  for _ in $(seq 1 20); do
    if ! is_bot_pid "$pid"; then
      rm -f "$PID_FILE"
      echo "Bot stopped."
      return 0
    fi
    sleep 0.5
  done
  kill -9 "$pid" 2>/dev/null || true
  rm -f "$PID_FILE"
  echo "Bot force-stopped."
}

status_bot() {
  if pid=$(running_pid); then
    echo "Bot running (PID $pid)."
    tail -1 "$LOG_FILE" 2>/dev/null || true
  else
    echo "Bot is not running."
    return 1
  fi
}

case "${1:-start}" in
  start) start_bot ;;
  stop) stop_bot ;;
  restart) stop_bot; start_bot ;;
  status) status_bot ;;
  logs) tail -n "${2:-50}" "$LOG_FILE" ;;
  *)
    echo "Usage: platform/botctl.sh {start|stop|restart|status|logs [lines]}" >&2
    exit 2
    ;;
esac
