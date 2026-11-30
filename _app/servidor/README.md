# STUDIA no servidor Linux

Como o STUDIA roda no notebook `studiaserver` (Ubuntu Server 26.04, Docker). O plano completo e o porquê de cada
escolha: [plano v3](../../docs/superpowers/plans/2026-11-29-servidor-linux-multiusuario-v3.md) e
[notas do host](../../docs/revisoes/2026-11-29-notas-host-fase-a.md).

## Pastas

| Onde | Dono | O que é |
|---|---|---|
| `/opt/studia-app` | `enzo` | clone do repositório (código, `docker-compose.yml`, estes scripts) |
| `/srv/studia` | `1000:1000` | os dados (`/data` no contêiner): matérias, `_lixeira/`, `_estado/` |
| `/srv/studia/_estado` | `1000:1000`, `700` | `.conta.toml`, `.segredos.toml`, `gasto_ia.db`, `config.toml` da instância |
| `/etc/studia` | `root:enzo`, `750` | `stack.env` (`640`, `root:enzo`) e `backup.env` (`600`, `root:root`) |
| `/var/backups/studia-staging` | `root`, `700` | cópia temporária do backup (apagada no fim) |

## Arquivos de variáveis

`/etc/studia/stack.env` (lido pelo `docker compose`):

```
CLOUDFLARED_TAG=<versão estável do cloudflared, ex.: 2026.11.0>
CF_TUNNEL_TOKEN=<token do túnel studia-linux>
# Fase B:
# FRIEND_GEMINI_API_KEY=<chave do projeto do Google do amigo>
```

`/etc/studia/backup.env` (só root; guardar senha e chaves também no gerenciador de senhas ANTES do primeiro backup):

```
RESTIC_REPOSITORY=s3:https://<ACCOUNT_ID>.r2.cloudflarestorage.com/studia-backups
RESTIC_PASSWORD=<senha do restic>
AWS_ACCESS_KEY_ID=<chave R2>
AWS_SECRET_ACCESS_KEY=<segredo R2>
AWS_DEFAULT_REGION=auto
HC_PING_URL=https://hc-ping.com/<uuid>
ALERTA_URL=https://ntfy.sh/<tópico-secreto>
```

## Instalar os scripts do host (uma vez)

```bash
cd /opt/studia-app/_app/servidor
sudo install -m 750 studia-backup.sh /usr/local/sbin/studia-backup.sh
sudo install -m 755 studia-alerta.sh /usr/local/sbin/studia-alerta.sh
sudo install -m 644 studia-backup.service studia-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now studia-backup.timer
# SMART: alerta pelo script, não por e-mail (o servidor não tem e-mail)
echo 'DEVICESCAN -a -n standby -M exec /usr/local/sbin/studia-alerta.sh' | sudo tee /etc/smartd.conf
sudo systemctl restart smartmontools
sudo bash -c 'set -a; source /etc/studia/backup.env; restic init'   # cria o repositório no R2, uma vez
```

## Primeira subida

```bash
cd /opt/studia-app
echo "GIT_SHA=$(git rev-parse --short HEAD)" > .versao
docker compose --env-file /etc/studia/stack.env --env-file .versao build studia
docker compose --env-file /etc/studia/stack.env --env-file .versao up -d
```

No painel Zero Trust, a rota pública `studia.enzop.dev.br` aponta para `http://studia:8790`.

## Atualizar

```bash
/opt/studia-app/_app/servidor/deploy.sh
```

Faz o backup (se falhar, para), `git pull`, gera `studia:<commit>`, recria **todas** as instâncias do app (nunca o
túnel), espera ficarem saudáveis e guarda as 3 imagens mais novas.

## Voltar versão

- **Sem migração de banco no meio** (o caso comum):
  `GIT_SHA=<commit anterior> docker compose --env-file /etc/studia/stack.env up -d --no-deps studia` e escrever o
  mesmo `GIT_SHA` em `.versao`.
- **Com migração** (o código novo já mexeu no esquema): parar o `studia`, restaurar o snapshot do restic feito pelo
  deploy em `/srv/studia`, `chown -R 1000:1000 /srv/studia`, e só então subir a imagem anterior.

## Restaurar um backup

O snapshot guarda `/var/backups/studia-staging/<instância>/`, já no formato de `/srv/<instância>`:

```bash
sudo bash -c 'set -a; source /etc/studia/backup.env; restic restore latest --target /tmp/restauracao'
# a pasta pronta fica em /tmp/restauracao/var/backups/studia-staging/studia/
```

## Testar no Windows com as matérias reais

O Windows não tem mais as matérias (as pastas viraram `_arquivado-…`). Para testar uma mudança com dados reais,
traga o último backup para `_dev-dados\` (descartável, fora do Git; nada volta para o servidor):

```powershell
winget install restic.restic        # uma vez
# credenciais do gerenciador de senhas em %USERPROFILE%\.studia\backup.env (mesmo formato do backup.env)
.\_app\servidor\restaurar-dev-local.ps1            # sem _estado (conta, chave, gasto); -ComEstado traz junto
cd _app\backend; .venv\Scripts\python.exe -m estudos --workspace ..\..\_dev-dados
```

O script confere cada banco com `integrity_check`: rodá-lo é também o teste de restauração de outra máquina.

## Conferências da Fase A (antes de dar como pronta)

- [ ] `curl -s https://studia.enzop.dev.br/api/saude`: `fuso` = `America/Recife` e `data_local` = data de Recife.
- [ ] A tela abre por `https://studia.enzop.dev.br` (se tudo der 403 "requisição não permitida", o túnel não está
      mandando `Host: studia.enzop.dev.br`: conferir a rota).
- [ ] `/api/*` e `/arquivos/*` sem login: 401. `/arquivos/<uid>/materia.db`: 404. PDF com
      `Cache-Control: private, no-store`.
- [ ] A resposta do assistente aparece aos poucos no celular (streaming).
- [ ] `deploy.sh` termina e o site volta em até 30 s sem o túnel reiniciar (`docker ps`: `studia-tunnel` com o mesmo
      tempo de vida).
- [ ] Queda simulada: matar o processo do app por dentro e ver o contêiner voltar sozinho (`RestartCount` sobe 1,
      saudável em segundos). A imagem slim não tem `pkill`; o próprio Python acha e mata o processo. (Não usar
      `docker kill`: pode contar como parada manual, e o `restart: unless-stopped` não religa.)
      ```bash
      docker exec studia python -c "import os; [os.kill(int(p), 9) for p in os.listdir('/proc') if p.isdigit() and int(p) not in (1, os.getpid()) and b'-m estudos' in open(f'/proc/{p}/cmdline', 'rb').read().replace(b'\0', b' ')]"
      docker inspect -f '{{.State.Health.Status}} restarts={{.RestartCount}}' studia
      ```
- [ ] `sudo reboot`: o STUDIA e o túnel voltam em até 2 min sem comando.
- [ ] Tirar o carregador: o notebook segue no ar pela bateria (`upower -i $(upower -e | grep BAT)` mostra
      `discharging`). Num notebook "tirar da tomada" não corta a energia; a queda longa é coberta pelo
      `CriticalPowerAction=PowerOff` e, sem "ligar com a tomada" na BIOS, alguém aperta o botão depois.
- [ ] `sudo systemctl start studia-backup.service` termina, e o snapshot tem `materia.db` das matérias **e da
      lixeira** e `_estado/gasto_ia.db`, todos com `PRAGMA integrity_check` = `ok` depois de restaurar.
- [ ] Calculadora: tempo de partida do SymPy/SciPy e memória (VSZ) medidos no notebook e anotados.
