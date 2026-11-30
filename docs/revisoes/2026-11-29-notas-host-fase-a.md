# Notes on the Phase A host setup (for Neon)

Reviewer: Claude (Opus 5.5), 2026-11-29. These notes respond to Neon's progress summary of the laptop setup: a Dell
Inspiron with an i5-5200U, 8 GB of RAM and a 256 GB SSD, running Ubuntu Server 26.04.1, with hostname
`studiaserver` and user `enzo`.

**Status of the code:**

- **Phase 0 is merged** (PR #19, into `main`):
  - "local" requests now also need a loopback TCP peer;
  - `/arquivos` serves only `fontes/`, `conteudo/`, `figuras/` and `anexos_ia/`, with `Cache-Control: private, no-store`;
  - book and list cutouts also send `private, no-store`.
- **Phase A code has not been written yet:** `estado_dir`, `proxies_confiaveis`, `/api/saude`, the `backup`
  subcommand, `gasto_ia.db` and the Dockerfile.

The sections are in priority order.

---

## 1. Must fix before running the queued block

### 1.1 Folders and permissions

The layout from plan v3 is right. Three ownership and permission details are not:

- **The parent `/srv/studia` must be owned by uid 1000, not only `_estado`.**
  - **Why:** `/srv/studia` is the app's working folder (`/data` in the container). The app creates folders
    directly inside it: each new subject, `_lixeira/` (the trash) and `_backup_dbs/` (made by the `backup`
    subcommand).
  - **What goes wrong:** `mkdir -p /srv/studia/_estado` leaves the parent owned by root. Creating a subject or
    running a backup then fails with "permission denied".
- **`/etc/studia` must not be root-only `700`.**
  - **Why:** `docker compose --env-file /etc/studia/stack.env` runs as `enzo`, and `enzo` can't open a root-only
    folder, so every deploy would fail.
  - **The split:**
    - the folder becomes `root:enzo 750`;
    - `stack.env` (the tunnel token and, later, the friend's Gemini key) becomes `root:enzo 640`;
    - `backup.env` (the R2 keys and the restic password) stays `root:root 600`, because only the root backup timer
      uses it.
  - **Security:** membership in the `docker` group already gives root-level power, so this costs nothing.
- **`/var/backups/studia-staging` must be `700`.** Each night it holds an unencrypted copy of everything, including
  `.conta.toml` and `.segredos.toml`. By default it would be readable by any user logged in to the server.

Corrected block:

```bash
sudo mkdir -p /opt/studia-app /srv/studia/_estado /var/backups/studia-staging /etc/studia
sudo chown enzo:enzo /opt/studia-app
sudo chown -R 1000:1000 /srv/studia            # the parent too, not just _estado
sudo chmod 700 /srv/studia/_estado
sudo chmod 700 /var/backups/studia-staging
sudo chown root:enzo /etc/studia && sudo chmod 750 /etc/studia
# when the env files are created later:
sudo install -m 640 -o root -g enzo /dev/null /etc/studia/stack.env
sudo install -m 600 -o root -g root /dev/null /etc/studia/backup.env
```

Also:

- **Do not create `/srv/studia/stack/`.** That location came from v2; v3 keeps the env files in `/etc/studia`.
- **Copy `_lixeira/` too.** When the data is copied from Windows (A.4), copy `_lixeira/` to `/srv/studia/_lixeira/`.
  The plan's copy step names only the two subjects and the account files, so the trash (13 MB) would be left behind.
- **Ownership is convenient.** `enzo` was the first user, so it has uid 1000, the same as the container's user.
  `enzo` can read and edit `/srv/studia` without `sudo`.

### 1.2 SSH hardening must actually take effect

- **The rule:** for each setting, sshd keeps the **first** value it reads. It reads
  `/etc/ssh/sshd_config.d/*.conf` in alphabetical order.
- **The trap:** Ubuntu may ship `50-cloud-init.conf` with `PasswordAuthentication yes`. A `99-hardening.conf` is
  read after it and silently loses, so password login stays on while the server looks hardened.
- **Fix:** name the file `/etc/ssh/sshd_config.d/01-hardening.conf`.
- **Check it:**

  ```bash
  sudo sshd -T | grep -Ei 'passwordauthentication|permitrootlogin'
  ```

  Both must print `no`.
- **Order of steps:** keep the current SSH session open until a new key-only login works.
- **UFW order:** the queued plan is right. Add the `192.168.0.0/24` port 22 rule and the `tailscale0` rule **before**
  `ufw enable`.

---

## 2. Can wait, but should be done

### 2.1 Low-battery shutdown

The battery acts as a UPS, but Ubuntu Server does nothing when it runs low. In a long outage the laptop would die at
0%. SQLite in WAL mode usually survives a hard power-off, but that shouldn't be relied on.

- `sudo apt install upower`
- Set `CriticalPowerAction=PowerOff` in `/etc/UPower/UPower.conf`. It works without a desktop and acts through
  logind.

### 2.2 BIOS options to check

- **Power on with AC (auto-on).** Most Dell laptops don't have it. If this one doesn't, then after an outage that
  drains the battery, someone has to press the power button. Record this in the plan's weaknesses. The uptime
  monitor will report it when it happens.
- **Battery charge limit.** Many Dells offer "Primarily AC use" or a custom start/stop charge range. Staying at 100%
  around the clock wears the battery and can make it swell.
  - Set a range like 50–80% if the option exists.
  - From Linux, check whether `/sys/class/power_supply/BAT0/charge_control_end_threshold` exists.
- **Integrated NIC.** See 2.3.

### 2.3 Ethernet vs. Wi-Fi

Inspirons with an i5-5200U almost always have a Realtek Ethernet port, and its kernel driver (`r8169`) is built in.
Run `lspci | grep -i ether`:

- **It shows a Realtek controller, but `ip link` has no `enp…`:** it is most likely disabled in the BIOS
  ("Integrated NIC").
- **It shows nothing:** this model has no port. Wi-Fi is acceptable, because the tunnel and Tailscale only make
  outgoing connections. A USB Ethernet adapter is optional.

### 2.4 While staying on Wi-Fi

- **Turn off Wi-Fi power saving.** It causes lag spikes and drops that make the tunnel flaky. Use a small systemd
  unit that runs `iw dev wlp1s0 set power_save off` at boot.
- **Reserve `192.168.0.9`** for the laptop's MAC address on the router.

### 2.5 Docker repository

If `download.docker.com` doesn't list Ubuntu 26.04's codename yet, use the 24.04 entry (`noble`) for now. Don't fall
back to Snap Docker.

### 2.6 Hardware notes

- **Capacity:** 8 GB of RAM, an SSD and 4 threads are enough for both containers (`mem_limit` 2 GB for `studia`,
  1 GB for `studia-amigo`).
- **Calculator benchmark (A.4):** still required. A 5200U is slow at cold-starting SymPy and SciPy, and each
  calculation runs under a 5 s timeout.

---

## 3. Plan v3: fixes still to be written in

These come from [the v3 review](2026-11-29-review-server-plan-v3.md) and are not yet in
`docs/superpowers/plans/2026-11-29-servidor-linux-multiusuario-v3.md`. None of them is a laptop task. Each must be
in the plan, or in the Phase A code, before the first `docker compose up`.

1. **Dockerfile layout. This is the most important one: without the fix, the image starts with no UI and no tutor
   prompts.**
   - **The cause:** `uv sync --no-editable` installs `estudos` into site-packages. `APP_DIR_PADRAO =
     Path(__file__).resolve().parents[2]` then points at `/app/.venv/lib/python3.13`, so:
     - `config.toml` isn't found, which means no `hosts_permitidos`, so every tunnel request gets 403;
     - `frontend/dist` isn't found.
   - **The second cause:** `agente/papeis/*.md` is not package data, so the install leaves it out.
   - **Fix:**
     - run from source in the repo layout: `/app/_app/backend/estudos`;
     - install dependencies only, with `uv sync --locked --no-dev --no-install-project`;
     - set `PYTHONPATH=/app/_app/backend`;
     - also add `agente/papeis/*.md` to `package-data`.
2. **Deploy updates both instances.**
   - Run `up -d --no-deps studia studia-amigo`.
   - Use `set -e`, so a failed backup aborts the deploy.
   - Keep the last 3 `studia:<sha>` images, so `docker image prune` doesn't delete the rollback target.
3. **Trust only `cloudflared`, not the whole `/24`.** Give `cloudflared` a fixed address
   (`ipv4_address: 172.28.0.2`) and set `STUDIA_PROXIES_CONFIAVEIS: "172.28.0.2/32"`. Otherwise `studia-amigo` sits
   inside the trusted subnet and could spoof `CF-Connecting-IP` to dodge Enzo's login rate limit.
4. **Backups cover the trash.** The `backup` subcommand must snapshot **every** `*.db` under `/data`, except
   `.indice/` and `_backup_dbs/`, exactly mirroring what `rsync` skips. Today it skips `_lixeira/` while `rsync`
   copies `_lixeira/` without its databases. Trashed subjects would come back from a restore without `materia.db`.
5. **Crash test in the A.6 gate.** `restart: unless-stopped` doesn't restart a container stopped by hand, and
   `docker kill` may count as stopped by hand. Simulate a crash with
   `docker exec studia pkill -f "python -m estudos"` instead.
6. **SMART and disk alerts through a webhook.** `smartd -m root` emails a server that has no mail system, so the
   alerts go nowhere. Use `-M exec /usr/local/sbin/alerta.sh`, a script that pings Healthchecks.io or ntfy. Reuse it
   for the "free space below 15%" check.

Four clarifications from the same review should also go in:

- **`gasto_ia.db` is always on.** One code path everywhere. Its backfill is guarded by a flag in a `meta` table, not
  by "the table is empty".
- **Concurrent cap overshoot.** Either accept a small overshoot explicitly, or allow one generation at a time per
  instance while `teto_rigido` is on. In both cases, add a budget alert on the friend's Google project.
- **Host header behind the tunnel.** Verify that it arrives as `studia.enzop.dev.br`, not `studia:8790`.
- **Dev restore skips `_estado/`** by default, so the Gemini key and the account don't land on Windows.

---

## 4. Proposed next steps

1. **Laptop:** run the corrected folder block (1.1) and the SSH hardening, checked with `sshd -T` (1.2), then
   Tailscale, UFW and Docker.
2. **Plan:** Neon updates v3 with section 3, or confirms that the Phase A code may follow the v3 review directly.
3. **Code:** Claude writes Phase A.1 and A.2 (`estado_dir`, `proxies_confiaveis`, `/api/saude`, the `backup`
   subcommand, `gasto_ia.db`, the Dockerfile and compose files) on a new branch from `main`, while the host setup
   continues.
