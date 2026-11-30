# STUDIA: first Phase A deploy and cutover (runbook v2)

> **Date:** 2026-11-29
> **Host:** `studiaserver` (`192.168.0.9`, Ubuntu Server 26.04.1 LTS, Docker Compose v5.8.1)
> **Code:** branch `servidor/fase-a-container` at `https://github.com/ep-creator/STUDIA.git` (public)
> **Replaces:** [runbook v1](2026-11-29-runbook-deploy-fase-a.md), with the fixes from
> [its review](2026-11-29-review-runbook-deploy-fase-a.md)
> **Script and checklist reference:** `_app/servidor/README.md`

The site is offline from Step 1 until Step 6.

**Changes from v1:**

- Step 1: the Windows service is disabled, and errors are no longer hidden.
- Step 3: the `cloudflared` tag is checked before the build.
- Step 6: the tunnel hostname is removed from the old tunnel before it is added to the new one.
- Step 7: R2 region set, and the Healthchecks period set to 1 day.
- Step 8: restore drill added, and the power test adapted to a laptop.

---

## Step 1: Freeze Windows and take a fresh backup (Windows)

1. Close `abrir-remoto.bat` (and `abrir.bat`, if it is open). Nothing should be writing to the databases.
2. In an **Administrator** PowerShell, stop the old tunnel **and disable it**. It is set to `Automatic`, so a
   Windows restart would bring it back:
   ```powershell
   Stop-Service cloudflared
   Set-Service cloudflared -StartupType Disabled
   Get-Service cloudflared        # must show Stopped
   ```
3. Take a fresh backup (in a normal PowerShell):
   ```powershell
   $dest = "$env:USERPROFILE\Documents\STUDIA-backup-2026-11-29-deploy"
   New-Item -ItemType Directory -Force -Path "$dest\_estado" | Out-Null
   cd "C:\Antigravity\Refatoração Site Estudos"
   Copy-Item -Recurse -Force "Calculo 2", "Geometria Analítica", "_lixeira" $dest
   Copy-Item -Force "_app\.conta.toml", "_app\.segredos.toml" "$dest\_estado\"
   ```

---

## Step 2: New tunnel and Cache Rule (Cloudflare, browser)

1. In **Zero Trust → Networks → Tunnels → Create a tunnel → Cloudflared**, create a tunnel named **`studia-linux`**.
2. Copy its **token** (`eyJ...`). **Don't add a public hostname yet**: that happens in Step 6.
3. In **`enzop.dev.br` → Caching → Cache Rules**, confirm or create the rule **"STUDIA Bypass Private Routes"**:
   - **Expression:** `(starts_with(http.request.uri.path, "/api/") or starts_with(http.request.uri.path, "/arquivos/"))`
   - **Action:** Bypass cache

---

## Step 3: Code and variables (laptop, over SSH)

1. Clone the branch. The repository is public, so no key or login is needed:
   ```bash
   git clone -b servidor/fase-a-container https://github.com/ep-creator/STUDIA.git /opt/studia-app
   ```
2. **Confirm the `cloudflared` tag exists** before writing it down. If the pull fails, pick the latest stable tag on
   the project's releases page:
   ```bash
   docker pull cloudflare/cloudflared:2026.11.2
   ```
3. Fill in the variables (the file is `root:enzo 640` and already exists):
   ```bash
   sudoedit /etc/studia/stack.env
   ```
   ```env
   CLOUDFLARED_TAG=2026.11.2
   CF_TUNNEL_TOKEN=<token for studia-linux>
   ```

---

## Step 4: Move the data (Windows → laptop)

Use only `scp -r`. Piping `tar` through PowerShell 5.1 corrupts binary data.

1. In PowerShell on Windows:
   ```powershell
   cd "C:\Antigravity\Refatoração Site Estudos"
   scp -r "Calculo 2" "Geometria Analítica" _lixeira enzo@192.168.0.9:/srv/studia/
   scp _app/.conta.toml _app/.segredos.toml enzo@192.168.0.9:/srv/studia/_estado/
   ```
2. On the laptop:
   ```bash
   sudo chown -R 1000:1000 /srv/studia
   sudo chmod 600 /srv/studia/_estado/.conta.toml /srv/studia/_estado/.segredos.toml
   ls -la /srv/studia /srv/studia/_estado
   ```
   **Expected:** `Calculo 2/`, `Geometria Analítica/` and `_lixeira/` in `/srv/studia`; `.conta.toml` and
   `.segredos.toml` in `_estado/`.

---

## Step 5: Build the image and start it (laptop)

Run these commands by hand. **Don't** use `deploy.sh` yet: it starts with a backup, and that only works after
Step 7.

```bash
cd /opt/studia-app
echo "GIT_SHA=$(git rev-parse --short HEAD)" > .versao
docker compose --env-file /etc/studia/stack.env --env-file .versao build studia
docker compose --env-file /etc/studia/stack.env --env-file .versao up -d
```

Check it:

```bash
docker compose --env-file /etc/studia/stack.env --env-file .versao ps     # studia (healthy), studia-tunnel (up)
docker exec studia python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8790/api/saude').read().decode())"
```

**Expected:** `"fuso": "America/Recife"`, `"offset": "-0300"`, and `data_local` equal to today's date in Recife.

**If the build fails,** stop here and send the error, especially if it happens in `npm ci` or `uv sync`. This is the
first time the image is built.

---

## Step 6: Move the address to the new tunnel and retire the Windows copy

1. **In this order** (an address can belong to only one tunnel):
   1. **Delete** `studia.enzop.dev.br` from the public hostnames of the old **`studia-pc`** tunnel.
   2. In **`enzop.dev.br` → DNS → Records**, check whether the `studia` CNAME is still there. If it is,
      **delete it**.
   3. In **`studia-linux` → Public Hostname → Add**: `studia.enzop.dev.br` → service **`http://studia:8790`**. Leave
      the HTTP Host Header empty (don't rewrite it).
   - **If every request returns 403 "requisição não permitida":** the tunnel isn't sending
     `Host: studia.enzop.dev.br`. Check the HTTP Host Header setting on the route.
2. **Test from the phone on mobile data**, outside the home Wi-Fi:
   - [ ] `https://studia.enzop.dev.br/api/saude` returns the Recife date.
   - [ ] `https://studia.enzop.dev.br/api/materias` without login returns **401**.
   - [ ] Login works. Subjects, lists, the PDF viewer and the page images load.
   - [ ] `/arquivos/<uid>/materia.db` and `/arquivos/<uid>/.indice/indice.db` return **404**.
   - [ ] An assistant reply **appears gradually** (it doesn't arrive all at once).
3. On Windows, in an **Administrator** PowerShell, uninstall the old tunnel. In Zero Trust, delete the `studia-pc`
   tunnel:
   ```powershell
   cloudflared service uninstall
   ```
4. On Windows, rename the subject folders so nobody edits stale data:
   - `Calculo 2` → `_arquivado-Calculo 2`
   - `Geometria Analítica` → `_arquivado-Geometria Analítica`
   - From now on, Windows also uses `https://studia.enzop.dev.br`.

---

## Step 7: Backups and alerts (laptop, password manager, Cloudflare)

1. **Before any backup:**
   - create the private R2 bucket `studia-backups` and an R2 token scoped to it (Object Read & Write);
   - save the **restic password** and the **R2 keys** in the password manager.
2. Fill in the backup variables:
   ```bash
   sudoedit /etc/studia/backup.env
   ```
   ```env
   RESTIC_REPOSITORY=s3:https://<ACCOUNT_ID>.r2.cloudflarestorage.com/studia-backups
   RESTIC_PASSWORD=<restic password>
   AWS_ACCESS_KEY_ID=<R2 key>
   AWS_SECRET_ACCESS_KEY=<R2 secret>
   AWS_DEFAULT_REGION=auto
   HC_PING_URL=https://hc-ping.com/<uuid>
   ALERTA_URL=https://ntfy.sh/<secret-topic>
   ```
3. Install the scripts and the timer (see "Instalar os scripts do host" in the README):
   ```bash
   cd /opt/studia-app/_app/servidor
   sudo install -m 750 studia-backup.sh /usr/local/sbin/studia-backup.sh
   sudo install -m 755 studia-alerta.sh /usr/local/sbin/studia-alerta.sh
   sudo install -m 644 studia-backup.service studia-backup.timer /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now studia-backup.timer
   echo 'DEVICESCAN -a -n standby -m <nomailer> -M exec /usr/local/sbin/studia-alerta.sh' | sudo tee /etc/smartd.conf
   sudo systemctl restart smartmontools
   sudo bash -a -c 'source /etc/studia/backup.env && restic init'
   ```
4. Run the first backup by hand:
   ```bash
   sudo systemctl start studia-backup.service
   sudo journalctl -u studia-backup.service -n 50 --no-pager      # ends with "backup ok: 1 instância(s)"
   ```
5. Set up monitoring:
   - **Healthchecks.io:** a check with period **1 day** and grace **2 hours**. The default period is 1 hour, which
     would report "down" every day.
   - **Uptime monitor** (UptimeRobot or similar): `https://studia.enzop.dev.br/api/saude` every 5 minutes.
   - **ntfy:** subscribe to the topic in `ALERTA_URL` in the app on your phone, then test it:
     `sudo /usr/local/sbin/studia-alerta.sh "alert test"`.

---

## Step 8: Phase A gate and merge

Everything below must pass before Phase A counts as done. The README checklist is the same list.

1. **Restore drill.** A backup that has never been restored doesn't count:
   ```bash
   sudo bash -a -c 'source /etc/studia/backup.env && restic restore latest --target /tmp/restauracao'
   sudo find /tmp/restauracao -name '*.db' -exec sh -c 'echo "$(sqlite3 -readonly "$1" "PRAGMA integrity_check;")  $1"' _ {} \;
   sudo find /tmp/restauracao -name '*.pdf' | wc -l ; sudo find /srv/studia -name '*.pdf' -not -path '*/.indice/*' | wc -l
   sudo rm -rf /tmp/restauracao
   ```
   Paths have spaces (`Calculo 2`), so use `find -exec`, never `for f in $(find …)`. `-readonly` stops `sqlite3` from
   creating a file when it gets a broken path.

   **Done on 2026-11-29:** 314 files restored, 103 of 103 PDFs, and all 5 databases `ok`: both subjects, both in
   `_lixeira`, and `_estado/gasto_ia.db`. The backup is still local (laptop plus a weekly copy on Windows); R2 comes
   later.

   **Expected:**
   - `ok` for both subjects, both databases in `_lixeira/`, and `_estado/gasto_ia.db`;
   - the same PDF count in both places.
2. **Update without dropping the tunnel:**
   - run `/opt/studia-app/_app/servidor/deploy.sh`;
   - **expected:** the backup runs first, `studia` comes back healthy within 30 s, and `studia-tunnel` keeps the same
     uptime in `docker ps`.
3. **Simulated crash:**
   - kill the app process from inside the container with the Python one-liner under "Queda simulada" in
     `_app/servidor/README.md`. The slim image has no `pkill`. Don't use `docker kill`, which can count as a manual
     stop;
   - **done on 2026-11-29:** it came back healthy in about 6 s (`RestartCount` 0 → 1);
   - **expected:** the container comes back by itself and turns healthy.
4. **Restart:** `sudo reboot`. Within about 2 minutes, all of these should be back without any command:
   - `studia` and `studia-tunnel`;
   - Tailscale, UFW and `laptop-server-tuning.service`;
   - `https://studia.enzop.dev.br`.
5. **Battery:** unplug the charger. STUDIA stays up, and `upower -i $(upower -e | grep BAT)` shows `discharging`.
   Plug it back in.
6. **Calculator benchmark**, inside the container:
   - measure spawn plus `sympy` and `scipy.integrate` import time, and the worker's peak VSZ;
   - record both;
   - if the cold start takes more than ~1.5 s, plan the switch to `forkserver` with preload;
   - the VSZ sets `RLIMIT_AS` in Phase C.

   **Done on 2026-11-29** (i5-5200U, inside the container, `OPENBLAS_NUM_THREADS=1`, 3 runs):

   | Measurement | Result |
   |---|---|
   | Cold start: spawn + `sympy` + `scipy.integrate` + one `quad` | **1.57–1.62 s** (sympy 0.44 s, scipy 0.66 s) |
   | Worker peak memory | **VmPeak ≈ 256 MB** (virtual), **VmHWM ≈ 104 MB** (resident) |
   | Derivative / closed-form integral / polar double integral / system | 1.13 s / 0.99 s / 1.29 s / 1.06 s, all correct |
   | Integral with no closed form (`exp(-x^2)*sin(x^3)` from 0 to 2) | 6.66 s: SymPy uses its whole 5 s, then the numeric phase finishes in ~1.6 s; correct result |

   **Decisions:**
   - **`forkserver`:** not now. The cold start is right at the threshold, but every tested calculation fits easily
     within its 5 s. The only slow case comes from SymPy using its full time before the numeric fallback, which
     `forkserver` doesn't change.
   - **Phase C cap:** `RLIMIT_AS` of **512 MB**, about twice the measured peak, keeping `OPENBLAS_NUM_THREADS=1`.
     The plan's original 512 MB guess only fits because of the single-thread setting.
   - **Possible improvement, not urgent:** for definite integrals, try the numeric method first, or in parallel. A
     difficult integral would then take ~1.6 s instead of ~6.6 s.
7. **Merge:**
   - open the PR `servidor/fase-a-container` → `main` and merge it;
   - then, on the laptop: `cd /opt/studia-app && git switch main && git pull`.
8. **Router:** reserve `192.168.0.9` for the laptop's Wi-Fi MAC address. The UFW LAN rule and the `scp` commands
   depend on that address.
   - Optional: Tailscale on Windows and the phone, for SSH from outside home.
