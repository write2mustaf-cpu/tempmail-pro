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
PYTHON_BIN="${PYTHON_BIN:-}"
if [ -z "$PYTHON_BIN" ]; then
  if [ -x .venv/bin/python ]; then
    PYTHON_BIN=.venv/bin/python
  else
    PYTHON_BIN=python3
  fi
fi

exec "$PYTHON_BIN" -m platform.bot.main
