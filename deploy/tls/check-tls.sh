#!/usr/bin/env bash
# Verifica o certificado TLS publicado e avisa antes de ele vencer.
#
# Uso:
#   ./deploy/tls/check-tls.sh 104.161.32.245
#   WARN_PCT=40 ./deploy/tls/check-tls.sh sistema.apinil.com
#
# Sai com código 0 quando o certificado está válido e dentro da janela, 1 quando
# está expirado, vencendo ou quando o handshake falha. Serve para cron/systemd
# timer ou para o deploy falhar cedo em vez de publicar um site quebrado.
#
# A janela de aviso é proporcional à validade (WARN_PCT, padrão 25%), porque um
# certificado de IP do Let's Encrypt vive 160 horas: exigir "7 dias de folga"
# reprovaria todo certificado de IP recém-emitido. WARN_DAYS força um limite
# absoluto em dias, quando fizer sentido. WARN_ONLY=1 avisa sem falhar (usado no
# deploy, onde só expiração/cadeia inválida devem bloquear).
set -uo pipefail

NAME="${1:-}"
WARN_PCT="${WARN_PCT:-25}"
WARN_DAYS="${WARN_DAYS:-}"
PORT="${PORT:-443}"

if [ -z "$NAME" ]; then
  echo "Uso: $0 <dominio-ou-ip>" >&2
  exit 2
fi

fail() {
  echo "TLS FALHOU ($NAME): $1" >&2
  exit 1
}

pem="$(timeout 15 openssl s_client -connect "$NAME:$PORT" -servername "$NAME" </dev/null 2>/dev/null)"
[ -n "$pem" ] || fail "não foi possível abrir TLS em $NAME:$PORT"

# Além das datas, a cadeia precisa fechar contra as raízes do sistema: um
# certificado dentro do prazo mas não confiável (autoassinado, emitido por CA
# errada) quebra o navegador do mesmo jeito.
verify_code="$(printf '%s\n' "$pem" | sed -n 's/^ *Verify return code: \([0-9]*\).*/\1/p' | head -1)"
if [ -n "$verify_code" ] && [ "$verify_code" != "0" ]; then
  fail "cadeia não confiável (Verify return code: $verify_code)"
fi

cert="$(printf '%s\n' "$pem" | openssl x509 -noout -subject -issuer -dates -ext subjectAltName 2>/dev/null)" \
  || fail "o servidor não apresentou certificado"

printf 'Certificado de %s\n%s\n\n' "$NAME" "$cert"

not_before="$(printf '%s\n' "$cert" | sed -n 's/^notBefore=//p')"
not_after="$(printf '%s\n' "$cert" | sed -n 's/^notAfter=//p')"

if ! printf '%s\n' "$pem" | openssl x509 -noout -checkend 0 >/dev/null 2>&1; then
  fail "certificado EXPIRADO desde $not_after"
fi

# O certificado precisa cobrir o nome consultado, não só estar no prazo.
if ! printf '%s\n' "$cert" | grep -qF "$NAME"; then
  fail "o certificado não cita $NAME no subject/SAN"
fi

not_before_s="$(date -d "$not_before" +%s 2>/dev/null || true)"
not_after_s="$(date -d "$not_after" +%s 2>/dev/null || true)"
if [ -z "$not_before_s" ] || [ -z "$not_after_s" ]; then
  fail "não foi possível interpretar as datas do certificado"
fi

lifetime=$(( not_after_s - not_before_s ))
remaining=$(( not_after_s - $(date +%s) ))

if [ -n "$WARN_DAYS" ]; then
  limit=$(( WARN_DAYS * 86400 ))
  criterio="${WARN_DAYS} dias"
else
  limit=$(( lifetime * WARN_PCT / 100 ))
  criterio="${WARN_PCT}% da validade"
fi

echo "Validade: $(( lifetime / 3600 ))h | restante: $(( remaining / 3600 ))h | aviso em: $(( limit / 3600 ))h ($criterio)"

if [ "$remaining" -lt "$limit" ]; then
  echo "ATENÇÃO: o certificado vence em $(( remaining / 3600 ))h ($not_after)." >&2
  echo "Rode: sudo certbot renew --force-renewal && sudo systemctl reload nginx" >&2
  # No deploy (WARN_ONLY=1) a folga curta só avisa: um código novo não deve
  # ficar preso por um certificado que ainda é válido. A checagem diária usa o
  # modo estrito e falha para alguém agir.
  [ "${WARN_ONLY:-0}" = "1" ] && exit 0
  exit 1
fi

echo "OK: certificado válido e com folga acima de $criterio."
