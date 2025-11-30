#!/usr/bin/env bash
set -euo pipefail

# 이 스크립트 위치 기준으로 docker-compose 실행
BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$BASE_DIR"

# docker compose 명령 (docker-compose 쓰면 여기만 바꾸면 됨)
COMPOSE="docker compose"

MODE="${1:-restart}"

usage() {
  cat <<EOF
Usage: $0 [restart|rebuild|rebuild-nocache]

  restart        : down -> up -d
  rebuild        : down -> up -d --build
  rebuild-nocache: down -> up -d --build --no-cache
EOF
  exit 1
}

case "$MODE" in
  restart)
    echo "[INFO] Restart (down -> up -d)"
    $COMPOSE down
    $COMPOSE up -d
    ;;
  rebuild)
    echo "[INFO] Rebuild (down -> up -d --build)"
    $COMPOSE down
    $COMPOSE up -d --build
    ;;
  rebuild-nocache)
    echo "[INFO] Full rebuild (down -> up -d --build --no-cache)"
    $COMPOSE down
    $COMPOSE up -d --build --no-cache
    ;;
  *)
    echo "[ERROR] Invalid mode: $MODE"
    usage
    ;;
esac

echo "[INFO] Done: $MODE"
