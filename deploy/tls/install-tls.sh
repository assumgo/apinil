#!/usr/bin/env bash
# Instala o TLS de produção da Apinil no servidor (nginx do host + certbot).
#
# Uso:
#   sudo ./deploy/tls/install-tls.sh sistema.apinil.com admin@apinil.com
#   sudo ./deploy/tls/install-tls.sh 104.161.32.245 admin@apinil.com
#
# Com um nome DNS o certificado vale 90 dias e é instalado pelo plugin do
# certbot. Com um IP o Let's Encrypt só emite o perfil `shortlived` (160 horas),
# que exige renovação a cada ~3 dias — prefira um nome DNS sempre que houver um.
#
# O script é idempotente: pode ser rodado de novo para reinstalar a configuração
# ou reemitir o certificado.
set -euo pipefail

NAME="${1:-}"
EMAIL="${2:-}"
WEBROOT="${WEBROOT:-/var/www/certbot}"
CONF_DEST="/etc/nginx/sites-available/apinil.conf"
NGINX_BIN="$(command -v nginx || echo /usr/sbin/nginx)"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$(id -u)" -ne 0 ]; then
  echo "Execute como root: sudo $0 <dominio-ou-ip> <email>" >&2
  exit 1
fi

if [ -z "$NAME" ] || [ -z "$EMAIL" ]; then
  echo "Uso: sudo $0 <dominio-ou-ip> <email>" >&2
  exit 1
fi

if [[ "$NAME" =~ ^[0-9.]+$ ]]; then
  MODE="ip"
  echo "==> Modo IP: $NAME (perfil shortlived, validade de 160 horas)"
else
  MODE="dns"
  echo "==> Modo DNS: $NAME (validade de 90 dias)"
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y nginx ca-certificates curl

# O certbot dos repositórios da distro costuma ser antigo demais para
# certificado de IP (precisa 5.4+). O snap entrega a versão atual.
if ! command -v certbot >/dev/null 2>&1; then
  if ! command -v snap >/dev/null 2>&1; then
    apt-get install -y snapd
  fi
  if ! snap list certbot >/dev/null 2>&1; then
    snap install --classic certbot
  fi
  if [ -x /snap/bin/certbot ]; then
    ln -sf /snap/bin/certbot /usr/local/bin/certbot
  fi
fi

CERTBOT="$(command -v certbot || true)"
if [ -z "$CERTBOT" ]; then
  echo "certbot não encontrado depois da instalação. Instale-o e rode de novo." >&2
  exit 1
fi
echo "    certbot: $CERTBOT ($("$CERTBOT" --version 2>&1 | head -1))"

mkdir -p "$WEBROOT/.well-known/acme-challenge"

# Servidores sem systemd (container, OpenRC) precisam recarregar pelo binário.
nginx_reload() {
  if command -v systemctl >/dev/null 2>&1; then
    systemctl reload nginx 2>/dev/null || systemctl restart nginx 2>/dev/null || true
  fi
  "$NGINX_BIN" -t >/dev/null 2>&1 && "$NGINX_BIN" -s reload 2>/dev/null || true
}

# Um servidor pode hospedar outros sites (este hospeda o sag.govidros.com.br).
# Desabilitar todos os vhosts derrubaria esses sites, então por padrão nada é
# tocado: só os que declararem o mesmo `server_name` deste certificado são
# desabilitados, com cópia de segurança.
if [ -d /etc/nginx/sites-enabled ]; then
  BACKUP="/etc/nginx/sites-enabled.apinil-backup-$(date +%Y%m%d%H%M%S)"
  moved=0
  for f in /etc/nginx/sites-enabled/*; do
    [ -e "$f" ] || continue
    [ "$(basename "$f")" = "apinil.conf" ] && continue
    if awk -v n="$NAME" '$1=="server_name"{for(i=2;i<=NF;i++){gsub(/;/,"",$i); if($i==n) found=1}} END{exit !found}' "$f" 2>/dev/null; then
      mkdir -p "$BACKUP"
      mv "$f" "$BACKUP/"
      echo "    vhost com o mesmo server_name desabilitado: $(basename "$f") (cópia em $BACKUP)"
      moved=1
    fi
  done
  [ "$moved" -eq 0 ] && echo "==> Nenhum outro vhost usa o server_name $NAME; nada foi desabilitado"
fi

# A configuração final aponta para arquivos que ainda não existem na primeira
# execução. Por isso a primeira subida é só HTTP, para o desafio ACME passar.
if [ ! -f "/etc/letsencrypt/live/$NAME/fullchain.pem" ]; then
  cat > "$CONF_DEST" <<BOOTSTRAP
server {
    listen 80;
    listen [::]:80;
    server_name $NAME;
    location ^~ /.well-known/acme-challenge/ {
        root $WEBROOT;
        default_type text/plain;
        try_files \$uri =404;
    }
    location / {
        return 503;
    }
}
BOOTSTRAP
  ln -sf "$CONF_DEST" /etc/nginx/sites-enabled/apinil.conf
  "$NGINX_BIN" -t
  nginx_reload

  echo "==> Emitindo certificado para $NAME"
  if [ "$MODE" = "ip" ]; then
    "$CERTBOT" certonly --webroot -w "$WEBROOT" \
      --cert-name "$NAME" \
      --ip-address "$NAME" \
      --preferred-profile shortlived \
      --email "$EMAIL" --agree-tos --non-interactive
  else
    "$CERTBOT" certonly --webroot -w "$WEBROOT" \
      --cert-name "$NAME" \
      -d "$NAME" \
      --email "$EMAIL" --agree-tos --non-interactive
  fi
else
  echo "==> Certificado já existe em /etc/letsencrypt/live/$NAME"
fi

echo "==> Instalando a configuração final"
sed -e "s|__SERVER_NAME__|$NAME|g" \
    -e "s|__CERT_FULLCHAIN__|/etc/letsencrypt/live/$NAME/fullchain.pem|g" \
    -e "s|__CERT_PRIVKEY__|/etc/letsencrypt/live/$NAME/privkey.pem|g" \
    "$SRC_DIR/nginx-apinil.conf" > "$CONF_DEST"

# `http2 on;` só existe a partir do nginx 1.25.1. Em versões anteriores o HTTP/2
# é habilitado pelo parâmetro do listen, então o instalador ajusta a diretiva
# em vez de exigir uma versão específica do nginx do host.
NGINX_VERSION="$("$NGINX_BIN" -v 2>&1 | sed -n 's|.*nginx/\([0-9.]*\).*|\1|p')"
if printf '%s\n%s\n' "1.25.1" "$NGINX_VERSION" | sort -V -C; then
  sed -i 's|^\( *\)listen 443 ssl;|\1listen 443 ssl;\n\1http2 on;|' "$CONF_DEST"
else
  sed -i 's|^\( *\)listen 443 ssl;|\1listen 443 ssl http2;|' "$CONF_DEST"
  sed -i 's|^\( *\)listen \[::\]:443 ssl;|\1listen [::]:443 ssl http2;|' "$CONF_DEST"
fi
echo "    nginx $NGINX_VERSION: HTTP/2 configurado"

ln -sf "$CONF_DEST" /etc/nginx/sites-enabled/apinil.conf

# O plugin do certbot não instala certificado de IP: quem recarrega é este hook.
mkdir -p /etc/letsencrypt/renewal-hooks/deploy
cat > /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh <<'HOOK'
#!/bin/sh
# Recarrega o nginx depois de cada renovação para carregar o certificado novo.
# Se o systemd não estiver disponível, recarrega pelo próprio nginx.
nginx -t || exit 1
systemctl reload nginx 2>/dev/null || nginx -s reload
HOOK
chmod +x /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh

# A config de renovação pode ter um renew_hook próprio, que tem precedência
# sobre o hook global. Neste servidor ele mandava recarregar o Apache, que não
# roda — a renovação gravava o certificado novo e o nginx seguia servindo o
# antigo até expirar. Corrigimos o hook gravado na config do certificado.
RENEWAL_CONF="/etc/letsencrypt/renewal/$NAME.conf"
if [ -f "$RENEWAL_CONF" ]; then
  if grep -q "^renew_hook" "$RENEWAL_CONF"; then
    echo "    renew_hook atual: $(grep '^renew_hook' "$RENEWAL_CONF")"
    sed -i 's|^renew_hook.*|renew_hook = systemctl reload nginx|' "$RENEWAL_CONF"
  else
    sed -i '/^\[renewalparams\]/a renew_hook = systemctl reload nginx' "$RENEWAL_CONF"
  fi
  echo "    renew_hook corrigido para: systemctl reload nginx"
fi

systemctl enable --now nginx 2>/dev/null || true
"$NGINX_BIN" -t
nginx_reload

echo "==> Conferindo a renovação automática"
"$CERTBOT" renew --dry-run

echo "==> Verificando o site"
sleep 1
if ! "$SRC_DIR/check-tls.sh" "$NAME"; then
  echo "FALHOU: https://$NAME/ não está com certificado válido." >&2
  exit 1
fi

echo
echo "TLS de $NAME instalado. Renovação automática:"
echo "  systemctl list-timers | grep certbot"
echo "  certbot certificates"
