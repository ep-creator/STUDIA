#!/usr/bin/env bash
# Backup noturno do STUDIA (studia-backup.timer, 03:30), como root no host. Instalar em /usr/local/sbin/.
#
#  1. Os bancos: `python -m estudos backup` DENTRO do contêiner, como uid 1000 (Connection.backup(), cópia consistente).
#     Rodar SQLite como root aqui criaria -wal/-shm de root e trancaria o app fora dos próprios bancos.
#  2. O resto (PDFs, resumos, conta, chave): rsync sem nenhum *.db. As duas regras se espelham: o passo 1 copia todo
#     *.db menos .indice/ e _backup_dbs/, que é exatamente o que o rsync pula. Matérias, lixeira e _estado entram.
#  3. Uma árvore só em $STAGING -> restic. Sem --exclude='*.db' no restic: aqui os bancos são as cópias.
#     O repositório é o do backup.env: uma pasta no próprio notebook (/var/backups/studia-restic, cópia semanal para o
#     PC Windows por copiar-backup-para-pc.ps1) ou, mais tarde, o R2 (s3:https://...).
set -euo pipefail

# RESTIC_REPOSITORY, RESTIC_PASSWORD; opcionais: COPIA_GRUPO, HC_PING_URL, ALERTA_URL, AWS_* (só para o R2)
set -a
source /etc/studia/backup.env
set +a
STAGING=/var/backups/studia-staging
ALERTA=/usr/local/sbin/studia-alerta.sh

falhou() {
  "$ALERTA" "Backup do STUDIA falhou (linha $1)" || true
  [ -n "${HC_PING_URL:-}" ] && curl -fsS -m 10 "$HC_PING_URL/fail" >/dev/null || true
}
trap 'falhou $LINENO' ERR

# contêiner -> pasta de dados no host
declare -A INSTANCIAS=([studia]=/srv/studia [studia-amigo]=/srv/studia-amigo)

rm -rf "$STAGING"
install -d -m 700 "$STAGING"
copiadas=0
for nome in "${!INSTANCIAS[@]}"; do
  dados=${INSTANCIAS[$nome]}
  if ! docker inspect -f '{{.State.Running}}' "$nome" 2>/dev/null | grep -q true; then
    [ -d "$dados" ] && { "$ALERTA" "Backup: $nome existe em $dados mas não está rodando"; exit 1; }
    continue   # instância que ainda não existe (ex.: a do amigo antes da Fase B)
  fi
  docker exec "$nome" python -m estudos backup --destino /data/_backup_dbs
  rsync -a --delete \
    --exclude='*.db' --exclude='*.db-wal' --exclude='*.db-shm' \
    --exclude='/_backup_dbs/' --exclude='.indice/' --exclude='.versoes/_upload/' --exclude='/_estado/.modelos/' \
    "$dados/" "$STAGING/$nome/"
  rsync -a --exclude='.backup-studia' "$dados/_backup_dbs/" "$STAGING/$nome/"
  rm -rf "$dados/_backup_dbs"
  copiadas=$((copiadas + 1))
done
[ "$copiadas" -gt 0 ] || { "$ALERTA" "Backup: nenhuma instância do STUDIA rodando"; exit 1; }

restic backup --tag studia --host studiaserver "$STAGING"
restic forget --prune --tag studia --keep-daily 14 --keep-weekly 8 --keep-monthly 6
# Repositório local: legível pelo grupo do enzo (só leitura), para a cópia semanal do Windows buscar por scp.
# O conteúdo é criptografado pelo restic; sem a senha, a cópia não abre.
if [[ "$RESTIC_REPOSITORY" == /* && -n "${COPIA_GRUPO:-}" ]]; then
  chgrp -R "$COPIA_GRUPO" "$RESTIC_REPOSITORY"
  chmod -R g+rX,g-w,o-rwx "$RESTIC_REPOSITORY"
fi
rm -rf "$STAGING"   # cópia sem criptografia: não fica no disco

# Espaço livre abaixo de 15% vira alerta (o backup em si deu certo)
uso=$(df --output=pcent /srv | tail -1 | tr -dc '0-9')
[ "$uso" -le 85 ] || "$ALERTA" "Disco do servidor com ${uso}% em uso"

[ -n "${HC_PING_URL:-}" ] && curl -fsS -m 10 "$HC_PING_URL" >/dev/null || true
echo "backup ok: $copiadas instância(s)"
