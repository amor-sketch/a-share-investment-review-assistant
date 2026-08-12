#!/usr/bin/env sh
set -eu

PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$PROJECT_ROOT"
docker compose stop
echo "投律已停止；账户数据和 Docker 数据卷均已保留。"
