# STUDIA — Phase A First Deploy & Cutover Runbook

> **Date:** 2026-11-29  
> **Host:** `studiaserver` (`192.168.0.9`, Ubuntu Server 26.04.1 LTS, Docker Compose v5.8.1)  
> **Source Branch:** `servidor/fase-a-container` (`https://github.com/ep-creator/STUDIA.git`)  
> **Pinned `cloudflared` Tag:** `2026.11.2`  
> **References:**
> - `docs/revisoes/2026-11-29-host-fase-a-concluido.md`
> - `docs/revisoes/2026-11-29-pre-deploy-fase-a.md`
> - `_app/servidor/README.md` (canonical container/host script reference)

---

## Step 1 — Freeze Windows & Take a Fresh Backup *(Windows PowerShell)*

1. Close `abrir-remoto.bat` so nothing writes to local SQLite files.
2. Stop the Windows `cloudflared` service (Administrator PowerShell or `services.msc`):
   ```powershell
   Stop-Service cloudflared -ErrorAction SilentlyContinue
   ```
3. Take a fresh pre-migration backup (captures today's latest study sessions after the morning copy):
   ```powershell
   $dest = "$env:USERPROFILE\Documents\STUDIA-backup-2026-11-29-deploy"
   New-Item -ItemType Directory -Force -Path "$dest\_estado" | Out-Null
   cd "c:\Antigravity\Refatoração Site Estudos"
   Copy-Item -Recurse "Calculo 2", "Geometria Analítica", "_lixeira" $dest
   Copy-Item "_app\.conta.toml", "_app\.segredos.toml" "$dest\_estado\"
   ```

---

## Step 2 — Create `studia-linux` Tunnel & Cache Rule *(Browser — Cloudflare)*

1. In **Cloudflare Zero Trust → Networks → Tunnels**, click **Create a tunnel → Cloudflared**, name it **`studia-linux`**, and save.
2. Copy the **`eyJ...` tunnel token** (leave the public hostname route untouched until Step 6 so the build finishes first).
3. In **Cloudflare Dashboard (`enzop.dev.br`) → Caching → Cache Rules**, confirm/add rule **"STUDIA Bypass Private Routes"**:
   - **Expression:** `(starts_with(http.request.uri.path, "/api/") or starts_with(http.request.uri.path, "/arquivos/"))`
   - **Action:** **Bypass cache**

---

## Step 3 — Clone `servidor/fase-a-container` & Populate `/etc/studia/stack.env` *(`studiaserver` SSH)*

1. Clone the repository into `/opt/studia-app`:
   ```bash
   git clone -b servidor/fase-a-container https://github.com/ep-creator/STUDIA.git /opt/studia-app
   ```
   *(If GitHub prompts for authentication because the repo is private, generate an SSH key on `studiaserver` and add its `.pub` key as a read-only GitHub Deploy Key.)*

2. Populate `/etc/studia/stack.env` (`root:enzo 640`, already pre-created):
   ```bash
   sudoedit /etc/studia/stack.env
   ```
   Contents:
   ```env
   CLOUDFLARED_TAG=2026.11.2
   CF_TUNNEL_TOKEN=<PASTE_STUDIA_LINUX_TOKEN>
   ```

---

## Step 4 — Transfer Data via `scp` & Set Ownership *(Windows PowerShell → `studiaserver` SSH)*

Use **`scp -r`** (never PowerShell piped `tar`, which re-encodes binary streams in PowerShell 5.1).

1. **Windows PowerShell:**
   ```powershell
   cd "c:\Antigravity\Refatoração Site Estudos"
   scp -r "Calculo 2" "Geometria Analítica" _lixeira enzo@192.168.0.9:/srv/studia/
   scp _app/.conta.toml _app/.segredos.toml enzo@192.168.0.9:/srv/studia/_estado/
   ```

2. **`studiaserver` SSH:**
   ```bash
   sudo chown -R 1000:1000 /srv/studia
   sudo chmod 600 /srv/studia/_estado/.conta.toml /srv/studia/_estado/.segredos.toml
   ls -la /srv/studia /srv/studia/_estado
   ```

---

## Step 5 — First Image Build & Container Launch *(`studiaserver` SSH)*

> **Important:** Run the manual first-start commands below — **do not** run `_app/servidor/deploy.sh` until Step 7 configures `/etc/studia/backup.env` and initializes Restic, because `deploy.sh` aborts if the pre-deploy backup fails.

```bash
cd /opt/studia-app
echo "GIT_SHA=$(git rev-parse --short HEAD)" > .versao
docker compose --env-file /etc/studia/stack.env --env-file .versao build studia
docker compose --env-file /etc/studia/stack.env --env-file .versao up -d
```

Verify both containers are running and `studia` reports `(healthy)`:
```bash
docker compose --env-file /etc/studia/stack.env --env-file .versao ps
docker compose --env-file /etc/studia/stack.env --env-file .versao exec -T studia \
  python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8790/api/saude').read().decode())"
```
Confirm `fuso` is `America/Recife` and `data_local` matches Recife date.

---

## Step 6 — Cloudflare Tunnel Cutover & Retire Windows Copy *(Browser + Phone + Windows)*

1. In **Cloudflare Zero Trust**, route `studia.enzop.dev.br` to **`http://studia:8790`** inside the **`studia-linux`** tunnel (and remove the route from the old `studia-pc` tunnel).
   - *Troubleshooting:* If all requests return `403` ("requisição não permitida"), inspect the route's HTTP Host Header setting in Zero Trust to confirm `Host: studia.enzop.dev.br` is preserved (`not` rewritten to `studia:8790`).
2. Test from **phone on mobile data (outside home Wi-Fi)**:
   - Unauthenticated `GET /api/materias` returns `401`.
   - Login works; subjects, lists, PDF viewer + Android PNG pages load.
   - `/arquivos/{uid}/materia.db` and `.indice/indice.db` return `404`.
   - AI tutor streaming arrives incrementally over Cloudflare (not buffered all at once).
3. Uninstall/remove the old `cloudflared` service on Windows.
4. On Windows, rename local subject folders so nobody accidentally writes stale data:
   - `Calculo 2` → `_arquivado-Calculo 2`
   - `Geometria Analítica` → `_arquivado-Geometria Analítica`
   - Windows now uses `https://studia.enzop.dev.br` as the single source of truth.

---

## Step 7 — Off-Server Secrets, Backups & Monitoring Alerts *(`studiaserver` + Password Manager + Cloudflare)*

1. **Before running any backup:** create the private Cloudflare R2 bucket + scoped R2 token, and save the **Restic password** and **R2 access/secret keys** in your password manager.
2. Populate `/etc/studia/backup.env` (`root:root 600`):
   ```bash
   sudoedit /etc/studia/backup.env
   ```
   Fill `RESTIC_REPOSITORY`, `RESTIC_PASSWORD`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `HC_PING_URL`, and `ALERTA_URL` as documented in `_app/servidor/README.md`.
3. Follow **"Instalar os scripts do host"** in `_app/servidor/README.md`:
   - Install `_app/servidor/studia-backup.sh` and `_app/servidor/studia-alerta.sh` into `/usr/local/sbin/`.
   - Install `studia-backup.service` and `studia-backup.timer` and enable (`systemctl enable --now studia-backup.timer`, nightly `03:30`, `Persistent=true`).
   - Configure `/etc/smartd.conf` with `-M exec /usr/local/sbin/studia-alerta.sh`.
   - Initialize Restic once: `sudo bash -a -c 'source /etc/studia/backup.env && restic init'`.
4. Run and verify the first manual backup:
   ```bash
   sudo systemctl start studia-backup.service
   sudo journalctl -u studia-backup.service -n 50 --no-pager
   ```
5. Verify external uptime monitor (`https://studia.enzop.dev.br/api/saude`) and Healthchecks.io dead-man's switch are active.

---

## Step 8 — Phase A Gate, Calculator Benchmark & PR Merge *(`studiaserver` + GitHub)*

Complete the checklist at the end of `_app/servidor/README.md`, specifically verifying:

1. **Zero-downtime app update (`_app/servidor/deploy.sh`):**
   - Run `_app/servidor/deploy.sh` → confirms backup runs first, `studia` rebuilds/restarts cleanly within 30s, and **`cloudflared` stays up uninterrupted**.
2. **Crash recovery test:**
   - Run `docker exec studia pkill -f "python -m estudos"` *(not `docker kill`, which Docker may treat as a manual stop)* and verify the container restarts automatically and returns healthy.
3. **Target-PC calculator benchmark (run inside `studia` container on `studiaserver`):**
   - Measure cold `spawn` + `sympy` + `scipy.integrate` import duration and peak worker VSZ (`OPENBLAS_NUM_THREADS=1`).
   - Record results: if cold start > ~1.5 s, plan switching Linux worker spawn to `forkserver` preload (`["sympy", "scipy.integrate"]`); use measured peak VSZ to size future Phase C `RLIMIT_AS`.
4. **Hard reboot survival:**
   - Run `sudo reboot` → verify `studia`, `cloudflared`, `laptop-server-tuning.service`, `tailscale`, `ufw`, and `https://studia.enzop.dev.br` recover automatically within ~2 minutes.
5. **Merge & switch server clone to `main`:**
   - Open PR `servidor/fase-a-container` → `main` on GitHub and merge once the gate passes.
   - On `studiaserver`:
     ```bash
     cd /opt/studia-app && git switch main && git pull
     ```
6. **Router polish:** Set a static DHCP reservation on the home router binding `192.168.0.9` to `studiaserver`'s Wi-Fi MAC address (and install Tailscale on Windows/phone for remote SSH).
