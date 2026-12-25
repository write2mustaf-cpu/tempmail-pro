#!/usr/bin/env bash
# Start the repository's 24/7 Docker Compose stack.
set -euo pipefail
cd "$(dirname "$0")/.."

for file in platform/state/admin.env platform/state/telegram.env; do
  if [ ! -f "$file" ]; then
    echo "missing $file; start the platform once or create the runtime env files" >&2
    exit 2
  fi
done

DOCKER=(docker)
if ! docker info >/dev/null 2>&1; then
  if ! sudo -n docker info >/dev/null 2>&1; then
    if command -v systemctl >/dev/null 2>&1 && systemctl is-system-running >/dev/null 2>&1; then
      sudo -n systemctl start docker
    else
      sudo -n setsid nohup dockerd > platform/state/docker.log 2>&1 &
      sleep 5
    fi
  fi
  DOCKER=(sudo -n env "USER_UID=$(id -u)" "USER_GID=$(id -g)" docker)
fi

export USER_UID="$(id -u)" USER_GID="$(id -g)"
case "${1:-start}" in
  start)
    "${DOCKER[@]}" compose up -d --build
    "${DOCKER[@]}" compose ps
    ;;
  stop)
    "${DOCKER[@]}" compose down
    ;;
  restart)
    "${DOCKER[@]}" compose up -d --build --force-recreate
    ;;
  status)
    "${DOCKER[@]}" compose ps
    ;;
  logs)
    shift || true
    "${DOCKER[@]}" compose logs -f --tail=100 "$@"
    ;;
  *)
    echo "usage: $0 {start|stop|restart|status|logs [service...]}" >&2
    exit 2
    ;;
esac
