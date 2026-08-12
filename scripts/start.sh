#!/usr/bin/env sh
set -eu

PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENV_FILE="$PROJECT_ROOT/.env"
EXAMPLE_FILE="$PROJECT_ROOT/.env.example"
APP_URL="http://127.0.0.1:8080"

random_secret() {
  LC_ALL=C tr -dc 'A-Za-z0-9_-' </dev/urandom | head -c "${1:-64}"
}

command -v docker >/dev/null 2>&1 || {
  echo "未找到 Docker，请先安装 Docker Engine 与 Compose v2。" >&2
  exit 1
}
command -v curl >/dev/null 2>&1 || {
  echo "未找到 curl，请先安装 curl 后重试。" >&2
  exit 1
}
docker info >/dev/null 2>&1 || {
  echo "Docker 服务尚未启动。" >&2
  exit 1
}

if [ ! -f "$ENV_FILE" ]; then
  if docker volume ls --format '{{.Name}}' | grep -qx 'investment-review-assistant_postgres_data'; then
    secret_key='development-only-change-me-at-least-32-characters'
    encryption_key="$secret_key"
    database_password='investment'
    minio_password='investment-local-password'
    echo "检测到既有数据卷，已保留旧版本机密钥以避免账户数据失效。" >&2
  else
    secret_key=$(random_secret 64)
    encryption_key=$(random_secret 64)
    database_password=$(random_secret 48)
    minio_password=$(random_secret 48)
  fi
  sed \
    -e "s/replace-with-at-least-32-random-characters-here/$secret_key/" \
    -e "s/replace-with-an-independent-random-secret/$encryption_key/" \
    -e "s/replace-with-a-random-database-password/$database_password/" \
    -e "s/replace-with-a-long-local-password/$minio_password/" \
    "$EXAMPLE_FILE" >"$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "已创建仅保存在本机且不会上传 GitHub 的 .env。"
fi

cd "$PROJECT_ROOT"
docker compose up --build --detach

attempt=0
until curl --fail --silent --show-error "$APP_URL" >/dev/null 2>&1; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 90 ]; then
    docker compose ps
    echo "投律未能在预期时间内就绪。" >&2
    exit 1
  fi
  sleep 2
done

echo "投律已经就绪：$APP_URL"
