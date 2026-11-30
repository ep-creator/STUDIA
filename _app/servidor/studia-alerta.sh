#!/usr/bin/env bash
# Alerta para o celular: grava no journal e manda para ALERTA_URL (ex.: um tópico do ntfy.sh). Instalar em
# /usr/local/sbin/. O servidor não tem e-mail, então o smartd usa este script (-m <nomailer> -M exec) em vez de -m root.
# Uso: studia-alerta.sh "mensagem"   (o smartd passa a mensagem em SMARTD_FULLMESSAGE)
set -uo pipefail
[ -r /etc/studia/backup.env ] && { set -a; source /etc/studia/backup.env; set +a; }
mensagem="${1:-${SMARTD_FULLMESSAGE:-${SMARTD_MESSAGE:-alerta sem mensagem}}}"
logger -t studia-alerta -- "$mensagem"
if [ -n "${ALERTA_URL:-}" ]; then
  curl -fsS -m 10 -H "Title: STUDIA $(hostname)" -d "$mensagem" "$ALERTA_URL" >/dev/null || logger -t studia-alerta "falhou ao enviar"
fi
