#!/usr/bin/env bash
# Instala o backup do STUDIA no notebook e roda o primeiro. Uso (uma vez):
#   cd /opt/studia-app && git pull --ff-only && sudo bash _app/servidor/instalar-backup.sh
#
# - Repositório restic local em /var/backups/studia-restic (criptografado), legível pelo grupo do enzo para a cópia
#   semanal do Windows (copiar-backup-para-pc.ps1). R2 pode entrar depois trocando RESTIC_REPOSITORY no backup.env.
# - Se /etc/studia/backup.env ainda não tem senha, gera uma forte e mostra UMA vez: guarde no gerenciador de senhas.
# - Instala studia-backup.sh, studia-alerta.sh, o timer das 03:30 e o alerta do smartd; roda e confere o 1º backup.
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "Rode com sudo: sudo bash $0" >&2; exit 1; }
AQUI=$(cd "$(dirname "$0")" && pwd)
ENV=/etc/studia/backup.env
GRUPO=$(id -gn "${SUDO_USER:-enzo}")
REPO_PADRAO=/var/backups/studia-restic

# 1. Variáveis do backup (senha gerada aqui se ainda não houver)
install -d -m 750 -o root -g "$GRUPO" /etc/studia
touch "$ENV"
if ! grep -q '^RESTIC_PASSWORD=..' "$ENV"; then
  SENHA=$(head -c 32 /dev/urandom | base64 | tr -d '/+=' | head -c 40)
  cat > "$ENV" <<EOF
# Backup do STUDIA (só root). Senha também no gerenciador de senhas: sem ela o backup não abre.
RESTIC_REPOSITORY=$REPO_PADRAO
RESTIC_PASSWORD=$SENHA
# Grupo que pode LER o repositório (para a cópia semanal do Windows por scp)
COPIA_GRUPO=$GRUPO
# Opcionais: HC_PING_URL=https://hc-ping.com/<uuid>   ALERTA_URL=https://ntfy.sh/<tópico>
EOF
  echo
  echo "================================================================================"
  echo " SENHA DO BACKUP (restic). Guarde AGORA no gerenciador de senhas:"
  echo
  echo "     $SENHA"
  echo
  echo " Sem ela, nem o backup do notebook nem a cópia do Windows podem ser abertos."
  echo "================================================================================"
  echo
  read -r -p "Já guardou a senha? Digite 'sim' para continuar: " ok
  [ "$ok" = "sim" ] || { echo "Parei. A senha está em $ENV (sudo cat $ENV)." >&2; exit 1; }
fi
chown root:root "$ENV"
chmod 600 "$ENV"
set -a
source "$ENV"
set +a

# 2. Scripts, timer e alerta do disco
install -m 750 "$AQUI/studia-backup.sh" /usr/local/sbin/studia-backup.sh
install -m 755 "$AQUI/studia-alerta.sh" /usr/local/sbin/studia-alerta.sh
install -m 644 "$AQUI/studia-backup.service" "$AQUI/studia-backup.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now studia-backup.timer
# "-m <nomailer>": sem e-mail no servidor; o smartd só roda o script do -M exec (sem -m, o -M é erro fatal)
LINHA_SMARTD='DEVICESCAN -a -n standby -m <nomailer> -M exec /usr/local/sbin/studia-alerta.sh'
if ! grep -qxF "$LINHA_SMARTD" /etc/smartd.conf 2>/dev/null; then
  if [ -f /etc/smartd.conf ] && [ ! -f /etc/smartd.conf.original ]; then cp /etc/smartd.conf /etc/smartd.conf.original; fi
  echo "$LINHA_SMARTD" > /etc/smartd.conf
fi
systemctl restart smartmontools 2>/dev/null || systemctl restart smartd 2>/dev/null || true
echo "smartd: $(systemctl is-active smartmontools 2>/dev/null || systemctl is-active smartd)"

# 3. Repositório (pasta com setgid: o que o restic criar herda o grupo do enzo)
if [[ "$RESTIC_REPOSITORY" == /* ]]; then
  install -d -m 2750 -o root -g "${COPIA_GRUPO:-root}" "$RESTIC_REPOSITORY"
fi
restic cat config >/dev/null 2>&1 || restic init

# 4. Primeiro backup e conferência
systemctl start studia-backup.service
journalctl -u studia-backup.service -n 12 --no-pager -o cat
echo
restic snapshots --compact
restic check
echo
echo "Pronto: backup noturno às 03:30 em $RESTIC_REPOSITORY. Próximo: systemctl list-timers studia-backup.timer"
