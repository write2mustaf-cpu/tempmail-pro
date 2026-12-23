#!/usr/bin/env bash
# Start the Telegram bot for TempMail Pro.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f platform/state/telegram.env ]; then
  set -a
  # shellcheck disable=SC1091
  . platform/state/telegram.env
  set +a
fi
exec python3 -m platform.bot.main
