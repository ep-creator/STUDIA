# STUDIA on the home server: what was done and how it works

> **Status on 2026-11-29:** Phase 0 and Phase A are done and merged into `main` (PRs #19 and #20). STUDIA runs 24/7
> on the laptop `studiaserver` and is served at **https://studia.enzop.dev.br**. Windows is no longer where the data
> lives.
>
> **Audience:** Enzo, to study the setup later, and Neon, for reviews and the next phases. Every command here was
> actually run. Nothing here is a secret: passwords and tokens live only in `/etc/studia/` on the server and in the
> password manager.
>
> **Related documents:**
> - [_app/servidor/README.md](../_app/servidor/README.md): the operations runbook, in Portuguese;
> - [runbook v2](revisoes/2026-11-29-runbook-deploy-fase-a-v2.md): the deploy as it happened, with results;
> - [plan v3](superpowers/plans/2026-11-29-servidor-linux-multiusuario-v3.md): the full plan, including Phases B and C;
> - [docs/revisoes/](revisoes/): every review between Claude and Neon.

---

## 1. The big picture

```
 Phone / Windows / any browser
            │  HTTPS (studia.enzop.dev.br)
            ▼
 ┌──────────────────────────┐   Cloudflare: DNS, HTTPS certificate, Cache Rule (never cache /api, /arquivos)
 │   Cloudflare (internet)  │
 └────────────┬─────────────┘
              │  tunnel "studia-linux" (the laptop connects OUT to Cloudflare; no port is open at home)
 ─ ─ ─ ─ ─ ─ ─│─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ home ─ ─
              ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ laptop "studiaserver" (Ubuntu Server 26.04, 192.168.0.9 on Wi-Fi,           │
 │                        100.82.2.64 on Tailscale)                            │
 │                                                                             │
 │  Docker network studia_net 172.28.0.0/24 (no port published to the laptop)  │
 │  ┌────────────────────────┐   http://studia:8790   ┌───────────────────────┐│
 │  │ studia-tunnel          │ ─────────────────────▶ │ studia (the app)      ││
 │  │ cloudflared 2026.11.2  │                        │ Python 3.13, FastAPI  ││
 │  │ fixed IP 172.28.0.2    │                        │ IP from .128–.255     ││
 │  └────────────────────────┘                        └──────────┬────────────┘│
 │                                                               │ /data       │
 │                                     /srv/studia  ◀────────────┘             │
 │  nightly 03:30 → /var/backups/studia-restic (encrypted)                     │
 └─────────────────────────────────────────────────────────────────────────────┘
              │ every Sunday 13:00, scp over the home network
              ▼
  Windows PC: C:\Users\enzop\STUDIA-backup-restic (encrypted copy)
```

**How a request flows:**

1. The browser asks Cloudflare for `studia.enzop.dev.br`.
2. Cloudflare sends it down the tunnel to the `cloudflared` container.
3. `cloudflared` passes it to the `studia` container, which reads and writes the files under `/srv/studia`.

Nothing on the home network listens for connections from the internet. The tunnel is an outgoing connection from the
laptop to Cloudflare.

---

## 2. Every app and system involved

| Piece | Where | What it does |
|---|---|---|
| **Cloudflare DNS** | `enzop.dev.br` → DNS | `studia` CNAME pointing at the tunnel (created automatically by the tunnel's route) |
| **Cloudflare Zero Trust tunnel `studia-linux`** | Networks → Tunnels | Public hostname `studia.enzop.dev.br` → `http://studia:8790`; the old `studia-pc` tunnel was removed |
| **Cloudflare Cache Rule** | `enzop.dev.br` → Caching → Cache Rules | "STUDIA Bypass Private Routes": never cache `/api/*` or `/arquivos/*` |
| **GitHub** `ep-creator/STUDIA` | github.com (public repo; the old name `plataforma-estudos` redirects) | The code; the server pulls from `main` |
| **Ubuntu Server 26.04.1 LTS** | laptop | Headless OS; kernel `7.0.0-44-generic` |
| **Docker Engine + Compose** (v5.8.1) | laptop | Runs the two containers, restarts them if they crash or after a reboot |
| **Beszel** `0.21.2` (Hub + Agent) | containers `beszel`, `beszel-agent` (`/opt/beszel`) | Mobile-friendly web dashboard for CPU, RAM, temp, disk, Wi-Fi and Docker containers; bound to `127.0.0.1:8090` and exposed privately over HTTPS via `tailscale serve --bg 8090` (never public) |
| **cloudflared** `2026.11.2` | container `studia-tunnel` | The tunnel connector. Its version is pinned in `stack.env`; update it on purpose |
| **STUDIA image** `studia:<commit>` | container `studia` | Built from `Dockerfile`: Python 3.13.13, uv 0.13.10, frontend built with Node 24.15.0 |
| **OpenSSH** | laptop | Key-only login (`01-hardening.conf`: no passwords, no root login) |
| **UFW firewall** | laptop | Denies all incoming connections except SSH from `tailscale0` and from `192.168.0.0/24` |
| **Tailscale** | laptop **and** Windows PC (same account) | Private network between your devices: SSH to the laptop from anywhere |
| **restic** | laptop (Windows only for restores) | Encrypted, deduplicated backups |
| **systemd timer** `studia-backup.timer` | laptop | Runs the backup every night at 03:30, and on the next boot if one was missed |
| **smartmontools** (`smartd`) | laptop | Watches the SSD's health; alerts through `studia-alerta.sh` |
| **unattended-upgrades** | laptop | Security updates; automatic reboot at 04:30 when an update needs one |
| **upower** | laptop | Shuts down cleanly if the battery runs out during a long power cut |
| **logind lid setting** | laptop | Closing the lid doesn't suspend |
| **`laptop-server-tuning.service`** | laptop | Turns off Wi-Fi power saving at boot (avoids lag and drops) |
| **Windows Task Scheduler** "STUDIA - copia do backup" | Windows PC | Copies the encrypted backup to the PC every Sunday 13:00, or as soon as the PC turns on after that time |
| **VS Code + Remote - SSH** | Windows PC | Opens server folders and a server terminal inside VS Code |
| **Google Gemini API** | Google | The AI tutor; key stored in `/srv/studia/_estado/.segredos.toml` |
| **Password manager** | Enzo | The restic backup password (and later the R2 keys) |

---

## 3. What was built: phases, PRs and code

### Phase 0: security fixes, on Windows before the move (PR #19)

- **Login bypass closed.** "Local" now requires the TCP connection itself to come from loopback. Before, any device on
  the Wi-Fi could send `Host: localhost` and skip the login (`seguranca.eh_requisicao_local`).
- **`/arquivos` locked down.** It serves only `fontes/`, `conteudo/`, `figuras/` and `anexos_ia/`. `materia.db`,
  `.indice/` and `.versoes/` return 404.
- **No caching of private content.** `Cache-Control: private, no-store` on files and image cutouts, so Cloudflare never
  keeps your PDFs or photos.

### Phase A.1: the app ready for a server (PR #20)

- **`estado_dir`:** account, Gemini key, model cache and the spend log live outside the code. On the server that's
  `/data/_estado`; on Windows it's still `_app/`.
- **Layered settings:** `_app/config.toml` → `<estado>/config.toml` → `STUDIA_*` environment variables →
  `--workspace` / `--estado` flags.
- **Trusted proxies:** visitor IP and HTTPS headers are believed only when they come from `proxies_confiaveis`. In
  Docker that's only the tunnel's fixed IP `172.28.0.2/32`, so nothing else can fake IPs to dodge the login limit.
- **`GET /api/saude`:** open without login; shows the date, time and timezone the app uses (`America/Recife`).
- **`gasto_ia.db`:** monthly AI spend kept outside the subjects. Deleting or trashing a subject no longer resets the
  month. The initial copy from the subjects (trash included) runs once, marked in a `meta` table.
- **`teto_rigido` and `chave_bloqueada` settings:** ready for the friend's instance in Phase B. With them, the monthly
  cap blocks instead of asking "continue?", and the key can't be changed from the screen.
- **`python -m estudos backup`:** consistent copy (`Connection.backup()`) of every `*.db`: subjects, trash and
  `_estado`.
- **Streaming:** assistant replies are sent with `no-cache, no-transform`, so Cloudflare shouldn't buffer them.
- **Smaller changes:**
  - upload limit 95 MB (Cloudflare's free plan stops at 100 MB);
  - `uv.lock` pins every Python package;
  - `fastembed` became optional;
  - the tutor prompts were added to the package data.

### Smart import: "Ler com IA" (branch `importacao/ia`)

- **What it adds:** photos (JPG/PNG/WebP) and `.txt` uploads, paste (Ctrl+V / "Colar texto"), and a "Ler com IA" button
  that sends a planning document to Gemini and fills the program / calendar / course-info drafts.
- **Settings** (`[importacao]` in `_app/config.toml`, overridable in `<estado>/config.toml`):
  - `ia_modelo = "gemini-4-neon"`: the model for reading (must have a price in `[precos]`, or startup fails);
  - `ia_tempo_limite_s = 170`: the read runs in a background thread (the POST answers 202 and the screen polls the
    GET every 2 s), so Cloudflare's 100 s cutoff no longer applies; above 170 s it fails with "tempo esgotado".
    A timed-out read is recorded as R$ 0 because the app never sees the token count, but Google may still bill it:
    check the Google billing page now and then;
  - `ia_max_paginas = 20` and `ia_max_mb = 12`: bigger files are refused before any call.
- **Spend:** reads go to the same `gasto_ia.db` and respect the same monthly cap (`teto_rigido` included) as the tutor.
- **Data:** migration `0008_leitura_ia.sql` adds the `leitura_ia` table (the raw AI result, model, tokens and cost of
  each read) to each subject's `materia.db`. It applies by itself when a subject is opened, after the backup
  `deploy.sh` already takes. Nothing new to install on the server.
- **Evaluation:** `python -m estudos.avaliacao importacao-ia [--so trecho] [--gravar]` reads the real planning
  documents and compares with what was confirmed; results in `docs/avaliacoes/`.

### Phase A.2: container and server scripts (PR #20)

- **`Dockerfile`:** runs the code from source in the repo's folder layout. `.dockerignore` is an allowlist, so no
  subject or secret can ever enter the image.
- **`docker-compose.yml`:**
  - network `172.28.0.0/24`, where Docker auto-assigns only `.128–.255`;
  - `cloudflared` pinned at `.2`;
  - no published ports;
  - a commented-out `studia-amigo` block for Phase B.
- **`_app/servidor/`:**

  | File | What it does |
  |---|---|
  | `deploy.sh` | Update: backup first, then `git pull`, build `studia:<commit>`, recreate the app, never the tunnel; keeps the last 3 images |
  | `instalar-backup.sh` | One-time setup of the whole backup (password, scripts, timer, `smartd`, first backup and check) |
  | `studia-backup.sh` + `.service` + `.timer` | The nightly backup |
  | `studia-alerta.sh` | Alerts to the journal, and to the phone once `ALERTA_URL` is set |
  | `copiar-backup-para-pc.ps1` | The weekly copy to Windows |
  | `restaurar-dev-local.ps1` | Brings a backup into `_dev-dados\` for testing on Windows with real data |
  | `README.md` | The runbook |

**Tests:** backend 754, frontend 244, `svelte-check` with 0 errors.

---

## 4. Where everything is

### On the server (`studiaserver`)

| Path | Owner | Contents |
|---|---|---|
| `/srv/studia/` | `enzo` (uid 1000) | **Your data**, seen by the app as `/data` |
| `/srv/studia/Calculo 2/`, `/srv/studia/Geometria Analítica/` | | Each subject: `materia.db` (progress, markings, lists, conversations), `fontes/` (PDFs), `conteudo/` (summaries), `figuras/`, `anexos_ia/` (photos sent to the AI), `.indice/` (search index, rebuilt automatically), `.versoes/` (edit history) |
| `/srv/studia/_lixeira/` | | Subjects in the trash |
| `/srv/studia/_estado/` | `700` | `.conta.toml` (login), `.segredos.toml` (Gemini key), `gasto_ia.db` (monthly spend) |
| `/opt/studia-app/` | `enzo` | Clone of the repo on `main`; `.versao` holds the commit of the running image |
| `/opt/beszel/` | `enzo` | Separate Beszel compose stack (`docker-compose.yml`, `beszel_data/`, `.env` `600` with agent public key) |
| `/etc/studia/stack.env` | `root:enzo 640` | `CLOUDFLARED_TAG`, `CF_TUNNEL_TOKEN` |
| `/etc/studia/backup.env` | `root 600` | `RESTIC_REPOSITORY`, `RESTIC_PASSWORD`, `COPIA_GRUPO` |
| `/var/backups/studia-restic/` | `root:enzo`, readable by the group only | The encrypted backup repository |
| `/usr/local/sbin/studia-backup.sh`, `studia-alerta.sh` | root | Installed copies of the scripts |
| `/etc/smartd.conf` | root | `DEVICESCAN -a -n standby -m <nomailer> -M exec /usr/local/sbin/studia-alerta.sh` |

### On the Windows PC

| Path | Contents |
|---|---|
| `C:\Antigravity\Refatoração Site Estudos\` | The code (repo on `main`). Edit here, push, then deploy on the server |
| `…\_arquivado-Calculo 2\`, `…\_arquivado-Geometria Analítica\`, `…\_lixeira\` | The **old** data from before the move (29/11, about 18:50). The app ignores folders starting with `_` |
| `…\_app\.conta.toml`, `…\_app\.segredos.toml` | Local copies, used only when running STUDIA locally for development |
| `C:\Users\enzop\STUDIA-backup-restic\` | **Weekly encrypted copy** of the server's backup |
| `C:\Users\enzop\.studia\copia-backup.log` | One line per weekly copy (`ok …` or `FALHOU …`) |
| `C:\Users\enzop\Documents\STUDIA-backup-2026-*` | Manual copies made before the move; can be deleted after some weeks of working backups |
| `C:\Users\enzop\.ssh\` | SSH key and `known_hosts` (the laptop is saved as `192.168.0.9`, `studiaserver` and `100.82.2.64`) |

---

## 5. How to use and operate it

### Day to day

Open **https://studia.enzop.dev.br**: on the phone (it installs as an app), the tablet and Windows. Every change goes
straight to the server.

### Getting into the server

| From | Command |
|---|---|
| Home or anywhere, with Tailscale on | `ssh enzo@studiaserver` |
| Home only | `ssh enzo@192.168.0.9` |
| VS Code | F1 → "Remote-SSH: Connect to Host…" → `enzo@studiaserver` → Open Folder `/opt/studia-app` or `/srv/studia` |

`sudo` asks for Enzo's password. In VS Code, only *look* at `/srv/studia`: saving a file there changes live data.
Never edit a `materia.db` by hand.

### Seeing what's happening

| What | Command (on the server) |
|---|---|
| Visual dashboard (phone / PC, Tailscale) | Open `https://studiaserver.<tailnet>.ts.net` (Beszel; installable as PWA) |
| Containers up and healthy? | `docker ps` |
| App requests, live | `docker logs -f studia` (Ctrl+C to stop) |
| Tunnel connected? | `docker logs studia-tunnel 2>&1 \| grep -i "registered tunnel connection"` |
| CPU and memory | `docker stats` |
| App's date and timezone | `curl -s https://studia.enzop.dev.br/api/saude` |
| Disk space | `df -h /` and `du -sh /srv/studia/*` |
| Peek inside a database | `sqlite3 -readonly "/srv/studia/Calculo 2/materia.db" ".tables"` |
| Next backup and last result | `systemctl list-timers studia-backup.timer` and `journalctl -u studia-backup.service -n 20` |
| List backups | `sudo bash -a -c 'source /etc/studia/backup.env && restic snapshots'` |
| SSD health | `sudo smartctl -H /dev/sda` |
| Weekly copy on Windows | `Get-Content $env:USERPROFILE\.studia\copia-backup.log -Tail 5` |

### Updating the app after a code change

1. On Windows: commit and push to `main`.
2. On the server:

   ```bash
   cd /opt/studia-app && _app/servidor/deploy.sh
   ```

   It runs a backup first and stops if the backup fails. Then it pulls, builds `studia:<commit>` and recreates only
   the app; the tunnel stays up. It waits for the app to be healthy and keeps the last 3 images for rollback.

**Rolling back:**

- **When no database migration happened (the usual case):**

  ```bash
  GIT_SHA=<previous> docker compose --env-file /etc/studia/stack.env up -d --no-deps studia
  ```

  Then write the same commit into `.versao`.
- **After a migration:**
  1. Stop `studia`.
  2. Restore the snapshot taken by the deploy into `/srv/studia`, then `chown -R 1000:1000 /srv/studia`.
  3. Start the previous image.
  *(Important: always take a `/srv/studia` backup before deploying schema migrations that rebuild tables such as `0009_provas_antigas.sql`.)*

### Past-Exam AI tagging settings (`[provas]`)

In `_app/config.toml` (or `<estado_dir>/config.toml`):
- `ia_modelo` (default `"gemini-3.8-flash"` — must have pricing in `[agente.precos]`). In the 2026-12-01 evaluation
  (`docs/avaliacoes/2026-12-01-provas-ia.md`) Flash matched `gemini-4-neon` on all 24 GA questions at a fifth of the cost.
- `ia_lote` (default `25` questions per text-only request)
- `ia_tempo_limite_s` (default `170` seconds per batch; Flash took 66 s for 24 questions)

### Backups

| Where | When | Kept | Protects against |
|---|---|---|---|
| `/var/backups/studia-restic` on the laptop | Every night at 03:30 | 14 daily, 8 weekly, 6 monthly | Mistakes, bugs, damaged databases |
| `C:\Users\enzop\STUDIA-backup-restic` on Windows | Sundays 13:00 | Mirror of the above | The laptop's SSD dying or the laptop breaking |
| Not yet: Cloudflare R2 | (later) | | Theft, fire or a power surge hitting the whole house |

**How the nightly backup works (`studia-backup.sh`):**

1. Inside the container, as uid 1000, `python -m estudos backup` copies every database consistently, even while the
   app is in use.
2. `rsync` copies everything except databases into a staging folder.
3. `restic` encrypts the result, sends only what changed, and applies the retention.
4. The staging folder is deleted.

Everything is encrypted with the **backup password**. Without it, neither copy can be opened.

**Restoring:**

- **On the server:** `sudo bash -a -c 'source /etc/studia/backup.env && restic restore latest --target /tmp/x'`. The
  data ends up in `/tmp/x/var/backups/studia-staging/studia/`.
- **On Windows, to test with real data:**
  1. `winget install restic.restic`, once.
  2. Run `.\_app\servidor\restaurar-dev-local.ps1`. It asks for the backup password and fills `_dev-dados\`.
  3. Run `cd _app\backend; .venv\Scripts\python.exe -m estudos --workspace ..\..\_dev-dados`.

### Things the laptop does on its own

- **Starts the app and the tunnel after any reboot or power return:** Docker uses `restart: unless-stopped`.
- **Brings the app back if it crashes:** tested, healthy again in ~6 s.
- **Installs security updates,** rebooting at 04:30 when needed, an hour after the backup.
- **Keeps running when the lid is closed;** shuts down cleanly when the battery is nearly empty.
- **Watches the SSD** (`smartd`).

---

## 6. What was verified (2026-11-29)

| Check | Result |
|---|---|
| Public site and timezone | `/api/saude` returns `America/Recife`, `-0300`, the right date |
| Login protection | `/api/*` and `/arquivos/*` return 401 without login; Cloudflare itself rejects a forged `CF-Connecting-IP` |
| No caching | Page `cf-cache-status: DYNAMIC`; PDFs `Cache-Control: private, no-store` |
| Data | Both subjects open (16 and 46 sources), PDFs load, `materia.db`/`-wal`/`.indice` return 404 |
| Databases | All 5 (2 subjects, 2 in the trash, `gasto_ia.db`) pass `quick_check` and `integrity_check` |
| AI spend | Month total R$ 2.763, identical to the old calculation |
| Tunnel | 4 connections to Cloudflare; site reached from a phone on mobile data |
| Crash recovery | App process killed → container healthy again in ~6 s |
| Update | `deploy.sh` ran the backup, built `studia:8a0a195`, tunnel untouched |
| Reboot | Everything back within ~1 min with no commands |
| Backup | First snapshot 165.5 MiB, `restic check`: no errors |
| Restore | 314 files, 103/103 PDFs, all 5 databases `ok` |
| Windows copy | All 11 repository files identical (SHA-256) |
| Calculator (i5-5200U) | Cold start 1.6 s; peak 256 MB virtual / 104 MB resident; normal calculations 1.0–1.3 s |
| Tailscale | PC ↔ laptop connected; SSH by `studiaserver` and `100.82.2.64` works (keys verified against the LAN ones) |

---

## 7. Problems found during the deploy, and their fixes

| Problem | Cause | Fix |
|---|---|---|
| Image build failed (`guia.md` not found) | The Help screen imports `docs/guia.md`, which the build didn't include | Build stage uses the repo layout; `.dockerignore` allows `docs/guia.md` |
| Tunnel container didn't start ("Address already in use") | Docker gave the app the tunnel's reserved IP `.2` | `ip_range: 172.28.0.128/25`, plus a test that locks the layout |
| Crash test command failed | The slim image has no `pkill` | Kill the process with a Python one-liner (in the README) |
| Restore check showed errors | `for f in $(find …)` breaks paths with spaces | `find -exec … sqlite3 -readonly`; the 4 stray files it created were removed |
| `smartd` didn't start after the reboot | `-M exec` requires `-m`; the server has no email | `-m <nomailer> -M exec …` |
| R2 needs a card | Cloudflare requires a payment method even on the free tier | Backups stay local (laptop + Windows) for now |

---

## 8. Open items

**To confirm:**
- [ ] **Streaming:** ask the assistant something on the phone and see the reply appear gradually.
- [ ] **SSH from outside home:** `ssh enzo@studiaserver` from another network (for example, phone hotspot).

**To do soon:**
- [ ] **Tailscale key expiry:** login.tailscale.com/admin/machines → `studiaserver` → ⋯ → **Disable key expiry**.
- [ ] **Router:** reserve `192.168.0.9` for the laptop's Wi-Fi MAC address. The weekly copy and the home-network SSH
      rule depend on it.
- [ ] **Backup password:** change it (`restic key passwd`, then the same value in `backup.env`), since it appeared in
      a chat.
- [ ] **Alerts to the phone:** `ALERTA_URL` (an ntfy.sh topic) and `HC_PING_URL` (Healthchecks.io, period 1 day,
      grace 2 h) in `backup.env` (can also plug `ntfy://ntfy.sh/<topic>` into Beszel Settings → Notifications). Without
      them, alerts only go to the server's journal.
- [ ] **Uptime monitor** (UptimeRobot or similar) on `https://studia.enzop.dev.br/api/saude`.

**Later:**
- [ ] **R2 off-site copy:** change `RESTIC_REPOSITORY` to `s3:https://<account>.r2.cloudflarestorage.com/studia-backups`
      and add the `AWS_*` keys.
- [ ] **Clean up Windows:** after a few weeks of working backups, delete the `Documents\STUDIA-backup-2026-*` folders
      and the `_arquivado-…` folders.
- [ ] **Battery:** check the BIOS for "Primarily AC use", to protect it from constant 100% charge.
- [ ] **Outdated doc:** `docs/acesso-movel.md` still describes the old Windows tunnel.

---

## 9. What comes next

- **Phase B, a friend as beta tester:**
  - a second container, `studia-amigo` (already sketched in `docker-compose.yml`);
  - its own data folder `/srv/studia-amigo`, its own subdomain and its own Google project Gemini key;
  - `teto_rigido` and `chave_bloqueada` turned on.

  What's still missing is the screen: hide the key field and show a calm "monthly limit reached" message.
- **Phase C, full multi-user:** a shared user database (`sistema.db`), invites and revocable sessions. Only when a
  third user arrives or self-service invites are needed. The design is in plan v3.
- **Possible improvement:** definite integrals with no exact formula currently wait 5 s for SymPy before the numeric
  method. Trying the numeric method first would make them ~1.6 s instead of ~6.6 s.
