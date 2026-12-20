#!/usr/bin/env bash
# Prepara um servidor Ubuntu/Debian e publica uma tag do repositório.
# Uso, no servidor: sudo ./scripts/prepare-server.sh v0.1.0
set -euo pipefail

REF="${1:-main}"
APP_DIR="${APP_DIR:-/opt/apinil}"
REPO="${REPO:-https://github.com/assumgo/apinil.git}"
# O site escuta só em loopback: a porta pública 80/443 é do nginx do host.
# WEB_PORT, e não PORT: o .env de produção usa PORT para o container do auth.
WEB_PORT="${WEB_PORT:-8080}"

if [ "$(id -u)" -ne 0 ]; then
  echo "Execute como root: sudo $0 $REF" >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl git

if ! command -v docker >/dev/null 2>&1; then
  apt-get install -y docker.io docker-compose-v2
fi
systemctl enable --now docker

if [ ! -d "$APP_DIR/.git" ]; then
  git clone "$REPO" "$APP_DIR"
fi

cd "$APP_DIR"
git fetch --tags origin
git checkout "$REF"
WEB_PORT="$WEB_PORT" docker compose up -d --build
docker compose ps
echo "Apinil ${REF} publicado em ${APP_DIR}, container do site em 127.0.0.1:${WEB_PORT}."
echo "Para publicar com HTTPS, rode depois: sudo ./deploy/tls/install-tls.sh <dominio-ou-ip> <email>"
