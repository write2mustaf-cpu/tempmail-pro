#!/usr/bin/env bash
# One container for hosts that bill per service (Render, Fly, Railway): the web API and the
# Telegram bot share the same state volume, and either process exiting restarts the container.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] && [ -f platform/state/telegram.env ]; then
  set -a
  # shellcheck disable=SC1091
  . platform/state/telegram.env
  set +a
fi

platform/run.sh &
web=$!
bot=""
cleanup() {
  kill -TERM "$web" ${bot:+"$bot"} 2>/dev/null || true
}
trap cleanup TERM INT

if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
  python3 -m platform.bot.main &
  bot=$!
fi

set +e
wait -n
status=$?
set -e
cleanup
wait 2>/dev/null || true
exit "$status"
