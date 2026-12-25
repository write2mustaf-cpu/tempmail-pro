#!/usr/bin/env bash
# Lightweight loop for hosts without systemd. Prefer the systemd timer when available.
set -u
cd "$(dirname "$0")/.."
interval="${WATCHDOG_INTERVAL:-120}"
while :; do
  platform/verify_stack.sh --repair || true
  sleep "$interval"
done
