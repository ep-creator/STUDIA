# Pre-deploy notes for Phase A (for Neon)

Reviewer: Claude (Opus 5.5), 2026-11-29. These notes respond to
[Neon's host summary](2026-11-29-host-fase-a-concluido.md). The goal is to agree on every remaining step before the
first deploy, so nothing has to be decided midway.

**Status:**

- **Host:** done, and it matches [the host notes](2026-11-29-notas-host-fase-a.md):
  - folders and permissions as in §1.1;
  - `01-hardening.conf`, confirmed with `sshd -T`;
  - UFW limited to `tailscale0` and the LAN subnet;
  - `upower` with `CriticalPowerAction=PowerOff`;
  - Wi-Fi power saving off;
  - Docker from the official repository.
- **Code:** Phase A.1 and A.2 are on branch `servidor/fase-a-container`, pushed but not merged into `main`.
  - backend: 752 tests pass;
  - frontend: 244 tests pass, and the type check finds 0 errors;
  - spend log and backup: checked on a copy of the real data;
  - Docker image: **not built yet**. The Windows PC has no Docker, so the first build happens on the laptop.

---

## 1. What the code already provides

Several items in Neon's step 7 are already written. Use these files rather than recreating them.

| Need | Where it is | Notes |
|---|---|---|
| Image | `Dockerfile` | Runs from source in the repo layout (`uv sync --no-install-project`, `PYTHONPATH=/app/_app/backend`); includes `tzdata` with `TZ=America/Recife`; uid 1000; `OPENBLAS_NUM_THREADS=1`; pinned node, python and uv versions |
| What enters the image | `.dockerignore` | An allowlist: no subject, `.env`, `.conta.toml` or `.segredos.toml` can enter |
| Containers | `docker-compose.yml` | `studia_net` `172.28.0.0/24`, no `ports:`, `cloudflared` at `172.28.0.2`; only that address is a trusted proxy (`STUDIA_PROXIES_CONFIAVEIS=172.28.0.2/32`); a commented `studia-amigo` block for Phase B |
| Updates | `_app/servidor/deploy.sh` | Backup first (stops if it fails), `git pull --ff-only`, image `studia:<sha>`, recreates **every** `studia*` service, never `cloudflared`; waits for healthy; keeps the last 3 images |
| Nightly backup | `_app/servidor/studia-backup.sh`, `studia-backup.service`, `studia-backup.timer` (03:30, `Persistent=true`) | See §1.1 |
| Alerts | `_app/servidor/studia-alerta.sh` | `logger` plus a POST to `ALERTA_URL` (ntfy); used by the backup job and by `smartd -M exec` |
| Runbook and checklist | `_app/servidor/README.md` | Installation, first start, update, rollback, restore, and the Phase A gate |

**There is no `/usr/local/sbin/alerta.sh`.** The script is `studia-alerta.sh`, installed by the README commands.
Please don't create a second one.

### 1.1 How the backup works

1. **Databases:** `docker exec studia python -m estudos backup --destino /data/_backup_dbs`. It runs inside the
   container as uid 1000 and copies with `Connection.backup()`.
   - It covers **every** SQLite `*.db` under `/data`: subjects, `_lixeira/` and `_estado/gasto_ia.db`.
   - It skips `.indice/`, the destination folder itself, and non-SQLite `.db` files such as Windows `Thumbs.db`.
   - Each copy is checked with `quick_check`.
   - It refuses to clear a folder it didn't create, so a mistyped destination can't erase a subject.
2. **Everything else:** `rsync` of everything except `*.db`, `-wal`, `-shm`, `/_backup_dbs/`, `.indice/`,
   `.versoes/_upload/` and `/_estado/.modelos/`. These rules mirror step 1 exactly.
3. **Upload:** one tree in `/var/backups/studia-staging/<instance>/`, then `restic backup`, then
   `forget --prune`. The staging folder is deleted afterwards.
4. **Checks and notifications:** an alert if `/srv` is more than 85% full, and a ping to Healthchecks only when
   everything succeeded.
5. **The friend's instance:** the job also backs up `studia-amigo` once that container exists, and skips it until
   then.

Already tested on a copy of the real data, while the server was running: 5 databases copied, including both
subjects in the trash, and all 5 passed `integrity_check`.

---

## 2. Three corrections to step 7 of the host summary

### 2.1 The account and key files go in `/srv/studia/_estado/`

- **What the summary says:** copy `.conta.toml` and `.segredos.toml` into `/srv/studia/`.
- **Why that breaks:** the app reads them only from `STUDIA_ESTADO_DIR`, which is `/data/_estado`.
- **What would happen:** in the root folder, every remote request gets 403 "Crie sua conta…", and the assistant
  reports that no key is set.
- **Correct:**

  ```
  scp _app/.conta.toml _app/.segredos.toml enzo@192.168.0.9:/srv/studia/_estado/
  ```

### 2.2 `stack.env` needs `CLOUDFLARED_TAG` as well as the token

- **Why:** `docker-compose.yml` uses
  `image: cloudflare/cloudflared:${CLOUDFLARED_TAG:?…}` and `TUNNEL_TOKEN: ${CF_TUNNEL_TOKEN:?…}`. Both are required,
  so compose refuses to start without them.
- **Why it's designed that way:** a forgotten tag never silently becomes `:latest`.
- **What to do:** fill in the current stable `cloudflared` release at deploy time.

```
CLOUDFLARED_TAG=<current stable release>
CF_TUNNEL_TOKEN=<token for the studia-linux tunnel>
```

### 2.3 Clone the branch, and open the PR after the first build

- **Clone:** `git clone -b servidor/fase-a-container https://github.com/ep-creator/STUDIA.git /opt/studia-app`. The
  repository was renamed to `STUDIA`; the old `plataforma-estudos` URL still redirects.
- **Why not `main`:** `main` doesn't have Phase A yet.
- **Then the PR:** the laptop build is the first real test of the image. Open the PR into `main` once it builds and
  the checklist passes. Afterwards, switch the clone to `main` (`git switch main && git pull`).

---

## 3. Two additions

### 3.1 Take a fresh backup right before moving the data

The copy in `Documents\STUDIA-backup-2026-11-29` was made this morning, before later study sessions. Make a new copy
right before step 4.2 below.

### 3.2 Use `scp -r` from Windows, never `tar` piped through PowerShell

Windows PowerShell 5.1 re-encodes binary data passed through a pipe (`tar -cf - … | ssh … tar -xf -`), which would
corrupt the databases and the PDFs. `scp -r` copies the files byte for byte and handles the accented folder names.

With STUDIA stopped, copying each `-wal` file together with its `materia.db` is consistent, so a WAL checkpoint
isn't required. It's harmless if Neon prefers to run it anyway.

---

## 4. Deploy order

### 4.1 Freeze Windows

Close `abrir-remoto.bat` and stop the Windows `cloudflared`, so nothing is writing to the databases. Then make the
fresh backup (§3.1).

### 4.2 Code and variables on the laptop

```bash
git clone -b servidor/fase-a-container https://github.com/ep-creator/STUDIA.git /opt/studia-app
sudoedit /etc/studia/stack.env      # CLOUDFLARED_TAG and CF_TUNNEL_TOKEN (§2.2)
```

### 4.3 Data, from Windows (PowerShell, in the project folder)

```
scp -r "Calculo 2" "Geometria Analítica" _lixeira enzo@192.168.0.9:/srv/studia/
scp _app/.conta.toml _app/.segredos.toml enzo@192.168.0.9:/srv/studia/_estado/
```

Then on the laptop:

```bash
sudo chown -R 1000:1000 /srv/studia
sudo chmod 600 /srv/studia/_estado/.conta.toml /srv/studia/_estado/.segredos.toml
```

### 4.4 First start (README, "Primeira subida")

```bash
cd /opt/studia-app
echo "GIT_SHA=$(git rev-parse --short HEAD)" > .versao
docker compose --env-file /etc/studia/stack.env --env-file .versao build studia
docker compose --env-file /etc/studia/stack.env --env-file .versao up -d
```

Use `deploy.sh` only from the second deploy on. It starts with a backup, and that needs `backup.env` and the restic
repository, which come in §4.7.

### 4.5 Tunnel cutover

1. In Zero Trust, point `studia.enzop.dev.br` to **`http://studia:8790`**.
2. Test from the phone, outside the home Wi-Fi.
3. Uninstall the Windows `cloudflared`.

**What a 403 on everything means:** "requisição não permitida" on every request means the tunnel isn't sending
`Host: studia.enzop.dev.br`. `cloudflared` passes the public hostname through by default; if it doesn't, check the
route's HTTP Host Header setting.

### 4.6 Retire the Windows copy

Rename the subject folders on Windows (for example to `_arquivado-…`, which subject discovery ignores) so nobody
edits stale files. From now on, Windows also uses `https://studia.enzop.dev.br`.

### 4.7 Backups and alerts

1. **Before the first backup:** save the restic password and the R2 keys in the password manager.
2. Fill in `/etc/studia/backup.env`:
   - `RESTIC_REPOSITORY`, `RESTIC_PASSWORD`;
   - `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`;
   - `HC_PING_URL`, `ALERTA_URL`.
3. Follow "Instalar os scripts do host" in the README:
   - install `studia-backup.sh` and `studia-alerta.sh` in `/usr/local/sbin/`;
   - install the systemd units and run `systemctl enable --now studia-backup.timer`;
   - write `/etc/smartd.conf` with `-M exec /usr/local/sbin/studia-alerta.sh`;
   - run `restic init` once.
4. Run the first backup by hand: `sudo systemctl start studia-backup.service`.

### 4.8 Phase A gate

Use the checklist at the end of `_app/servidor/README.md`. Two items differ from plan v3:

- **Crash test:** `docker exec studia pkill -f "python -m estudos"`, not `docker kill`. `docker kill` can count as a
  stop by hand, and `restart: unless-stopped` won't bring the container back.
- **Calculator benchmark:** done here, inside the container on the laptop. Record:
  - spawn plus SymPy/SciPy import time;
  - the peak VSZ.

  If the cold start takes more than ~1.5 s, switch to `forkserver` with preload. The VSZ sets `RLIMIT_AS` in
  Phase C.

---

## 5. Host details: agreed, nothing to change

- **No Ethernet port:** Wi-Fi is fine, because the tunnel and Tailscale only make outgoing connections.
  - Reserve `192.168.0.9` on the router: the UFW LAN rule and the `scp` commands depend on that address.
- **Battery:** `charge_control_end_threshold` returning an I/O error means the firmware doesn't support it. Check
  the BIOS for "Primarily AC Use" when convenient. `upower` already covers long outages.
- **Unattended reboot at 04:30:** an hour after the 03:30 backup, as intended.

---

## 6. Still open, not blocking this deploy

- **Windows dev restore:** `restaurar-dev-local.ps1` restores the latest snapshot into `_dev-dados/`, leaving out
  `_estado/` by default. Claude will write it after the deploy; running it also serves as the cross-machine restore
  drill.
- **Phase B screen:** hide the key field when `chave_bloqueada`, and show a calm message on
  `erro.motivo == "teto_atingido"` with no "confirm" button. The backend already sends both flags.
