#!/usr/bin/env bash
# Instala/atualiza APENAS o vhost do nginx (sem certbot). Idempotente.
#
# É chamado pelo deploy para manter o vhost em sincronia com o repositório
# (por exemplo, ao adicionar o proxy de /etiquetas). O certificado precisa já
# existir: a emissão fica a cargo de `install-tls.sh`.
#
# Uso: sudo ./deploy/tls/install-vhost.sh <dominio-ou-ip>
set -euo pipefail

NAME="${1:-}"
CONF_DEST="/etc/nginx/sites-available/apinil.conf"
NGINX_BIN="$(command -v nginx || echo /usr/sbin/nginx)"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -z "$NAME" ]; then
  echo "Uso: sudo $0 <dominio-ou-ip>" >&2
  exit 1
fi

CERT="/etc/letsencrypt/live/$NAME/fullchain.pem"
KEY="/etc/letsencrypt/live/$NAME/privkey.pem"
if [ ! -f "$CERT" ] || [ ! -f "$KEY" ]; then
  echo "Certificado ausente em /etc/letsencrypt/live/$NAME; rode install-tls.sh." >&2
  exit 1
fi

# Cópia de segurança do arquivo atual antes de sobrescrever.
if [ -f "$CONF_DEST" ]; then
  cp "$CONF_DEST" "$CONF_DEST.bak-$(date +%Y%m%d%H%M%S)"
fi

sed -e "s|__SERVER_NAME__|$NAME|g" \
    -e "s|__CERT_FULLCHAIN__|$CERT|g" \
    -e "s|__CERT_PRIVKEY__|$KEY|g" \
    "$SRC_DIR/nginx-apinil.conf" > "$CONF_DEST"

# `http2 on;` só existe a partir do nginx 1.25.1.
NGINX_VERSION="$("$NGINX_BIN" -v 2>&1 | sed -n 's|.*nginx/\([0-9.]*\).*|\1|p')"
if printf '%s\n%s\n' "1.25.1" "$NGINX_VERSION" | sort -V -C; then
  sed -i 's|^\( *\)listen 443 ssl;|\1listen 443 ssl;\n\1http2 on;|' "$CONF_DEST"
else
  sed -i 's|^\( *\)listen 443 ssl;|\1listen 443 ssl http2;|' "$CONF_DEST"
  sed -i 's|^\( *\)listen \[::\]:443 ssl;|\1listen [::]:443 ssl http2;|' "$CONF_DEST"
fi

ln -sf "$CONF_DEST" /etc/nginx/sites-enabled/apinil.conf

# Se a configuração estiver inválida, `nginx -t` falha e o `set -e` interrompe
# antes do reload: o nginx segue servindo a configuração antiga.
"$NGINX_BIN" -t

if command -v systemctl >/dev/null 2>&1; then
  systemctl reload nginx 2>/dev/null || systemctl restart nginx 2>/dev/null || true
fi
"$NGINX_BIN" -s reload 2>/dev/null || true

echo "vhost instalado para $NAME (nginx $NGINX_VERSION)"
