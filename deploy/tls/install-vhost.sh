#!/usr/bin/env bash
# Instala/atualiza o vhost do nginx (sem certbot). Idempotente.
#
# Uso:
#   sudo ./deploy/tls/install-vhost.sh <dominio-ou-cert> [outros-dominios ...]
#
# O certificado é localizado em /etc/letsencrypt/live (pelo nome ou pelo SAN que
# cobre o domínio). Escreve /etc/nginx/sites-available/apinil-<cert>.conf com
# `server_name` para todos os domínios informados.
#
# É chamado pelo deploy para manter o vhost em sincronia com o repositório
# (por exemplo, o proxy de /etiquetas).
#
# Vhosts habilitados que declarem os MESMOS server_names (instalações antigas)
# são desabilitados com cópia de segurança e restaurados se a nova configuração
# não passar no `nginx -t`.
set -euo pipefail

ALVO="${1:-}"
shift || true
EXTRAS=("$@")

NGINX_BIN="$(command -v nginx || echo /usr/sbin/nginx)"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -z "$ALVO" ]; then
  echo "Uso: sudo $0 <dominio-ou-cert> [outros-dominios...]" >&2
  exit 1
fi

# Localiza o certificado: primeiro pelo nome da pasta, depois pelo SAN.
CERT_NAME=""
if [ -f "/etc/letsencrypt/live/$ALVO/fullchain.pem" ]; then
  CERT_NAME="$ALVO"
else
  for pasta in /etc/letsencrypt/live/*/; do
    [ -f "$pasta/fullchain.pem" ] || continue
    nome="$(basename "$pasta")"
    [ "$nome" = "README" ] && continue
    if openssl x509 -in "$pasta/fullchain.pem" -noout -text 2>/dev/null | grep -Eq "DNS:$ALVO([,[:space:]]|$)"; then
      CERT_NAME="$nome"
      break
    fi
  done
fi

if [ -z "$CERT_NAME" ]; then
  echo "Nenhum certificado em /etc/letsencrypt/live cobre $ALVO." >&2
  exit 1
fi

CERT="/etc/letsencrypt/live/$CERT_NAME/fullchain.pem"
KEY="/etc/letsencrypt/live/$CERT_NAME/privkey.pem"
if [ ! -f "$CERT" ] || [ ! -f "$KEY" ]; then
  echo "Certificado ausente em /etc/letsencrypt/live/$CERT_NAME." >&2
  exit 1
fi

SERVER_NAMES="$ALVO"
for extra in ${EXTRAS[@]+"${EXTRAS[@]}"}; do
  [ -n "$extra" ] && SERVER_NAMES="$SERVER_NAMES $extra"
done

CONF_DEST="/etc/nginx/sites-available/apinil-$CERT_NAME.conf"

TMP="$(mktemp)"
sed -e "s|__SERVER_NAME__|$SERVER_NAMES|g" \
    -e "s|__CERT_FULLCHAIN__|$CERT|g" \
    -e "s|__CERT_PRIVKEY__|$KEY|g" \
    "$SRC_DIR/nginx-apinil.conf" > "$TMP"

# `http2 on;` só existe a partir do nginx 1.25.1.
NGINX_VERSION="$("$NGINX_BIN" -v 2>&1 | sed -n 's|.*nginx/\([0-9.]*\).*|\1|p')"
if printf '%s\n%s\n' "1.25.1" "$NGINX_VERSION" | sort -V -C; then
  sed -i 's|^\( *\)listen 443 ssl;|\1listen 443 ssl;\n\1http2 on;|' "$TMP"
else
  sed -i 's|^\( *\)listen 443 ssl;|\1listen 443 ssl http2;|' "$TMP"
  sed -i 's|^\( *\)listen \[::\]:443 ssl;|\1listen [::]:443 ssl http2;|' "$TMP"
fi

if [ -f "$CONF_DEST" ]; then
  cp "$CONF_DEST" "$CONF_DEST.bak-$(date +%Y%m%d%H%M%S)"
fi
mv "$TMP" "$CONF_DEST"
ln -sf "$CONF_DEST" "/etc/nginx/sites-enabled/$(basename "$CONF_DEST")"

# Desabilita vhosts antigos que declaram os mesmos server_names.
BACKUP="/etc/nginx/sites-enabled.apinil-antigos-$(date +%Y%m%d%H%M%S)"
CONFLITOS=()
if [ -d /etc/nginx/sites-enabled ]; then
  for arquivo in /etc/nginx/sites-enabled/*; do
    [ -e "$arquivo" ] || continue
    [ "$(basename "$arquivo")" = "$(basename "$CONF_DEST")" ] && continue
    for nome in $SERVER_NAMES; do
      if awk -v n="$nome" '$1=="server_name"{for(i=2;i<=NF;i++){gsub(/;/,"",$i); if($i==n) found=1}} END{exit !found}' "$arquivo" 2>/dev/null; then
        mkdir -p "$BACKUP"
        mv "$arquivo" "$BACKUP/"
        CONFLITOS+=("$BACKUP/$(basename "$arquivo")")
        echo "vhost antigo desabilitado: $(basename "$arquivo") (cópia em $BACKUP)"
        break
      fi
    done
  done
fi

if ! "$NGINX_BIN" -t; then
  echo "Configuração inválida; restaurando os vhosts anteriores." >&2
  for antigo in ${CONFLITOS[@]+"${CONFLITOS[@]}"}; do
    if [ -e "$antigo" ]; then
      mv "$antigo" "/etc/nginx/sites-enabled/$(basename "$antigo")"
    fi
  done
  "$NGINX_BIN" -t >/dev/null 2>&1 || true
  exit 1
fi

if command -v systemctl >/dev/null 2>&1; then
  systemctl reload nginx 2>/dev/null || systemctl restart nginx 2>/dev/null || true
fi
"$NGINX_BIN" -s reload 2>/dev/null || true

echo "vhost instalado: $SERVER_NAMES (cert $CERT_NAME, nginx $NGINX_VERSION, arquivo $(basename "$CONF_DEST"))"
