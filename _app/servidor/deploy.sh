#!/usr/bin/env bash
# Atualiza o STUDIA no servidor: backup -> git pull -> imagem nova -> recria TODAS as instâncias (o túnel fica de pé)
# -> confere a saúde -> guarda as 3 imagens mais novas para poder voltar.
# Uso (como enzo, em /opt/studia-app):  _app/servidor/deploy.sh
set -euo pipefail

RAIZ=$(cd "$(dirname "$0")/../.." && pwd)    # /opt/studia-app
cd "$RAIZ"
ENV_FILE=/etc/studia/stack.env
VERSAO="$RAIZ/.versao"                       # GIT_SHA da imagem no ar (fora do Git)
compose() { docker compose --env-file "$ENV_FILE" --env-file "$VERSAO" "$@"; }

[ -f "$VERSAO" ] || echo "GIT_SHA=local" > "$VERSAO"

# 1. Backup antes de tudo: as migrações rodam sozinhas ao abrir a matéria; voltar o código depois de uma migração exige
#    voltar os bancos também. Se o backup falhar, o deploy para aqui (set -e).
sudo /usr/local/sbin/studia-backup.sh

# 2. Código novo e imagem marcada com o commit
git pull --ff-only
GIT_SHA=$(git rev-parse --short HEAD)
export GIT_SHA
compose build studia

# 3. Recria as instâncias do app (studia e, se existir, studia-amigo), nunca o cloudflared
mapfile -t INSTANCIAS < <(compose config --services | grep -E '^studia(-|$)')
compose up -d --no-deps "${INSTANCIAS[@]}"

# 4. Espera cada uma ficar saudável (até 90 s)
for nome in "${INSTANCIAS[@]}"; do
  for _ in $(seq 1 45); do
    estado=$(docker inspect -f '{{.State.Health.Status}}' "$nome" 2>/dev/null || echo ausente)
    [ "$estado" = healthy ] && break
    sleep 2
  done
  if [ "$estado" != healthy ]; then
    echo "ERRO: $nome não ficou saudável ($estado). Veja 'docker logs $nome' e 'Voltar versão' em _app/servidor/README.md." >&2
    exit 1
  fi
  echo "$nome: saudável em studia:$GIT_SHA"
done
echo "GIT_SHA=$GIT_SHA" > "$VERSAO"

# 5. Mantém as 3 imagens mais novas (a do ar e duas para voltar); as em uso não saem
docker image ls studia --format '{{.Repository}}:{{.Tag}}' | tail -n +4 | xargs -r docker image rm 2>/dev/null || true
