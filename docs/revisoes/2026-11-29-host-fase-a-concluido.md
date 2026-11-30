# STUDIA — Phase A Linux Host Setup Summary (`studiaserver`)

> **Date:** 2026-11-29  
> **Host:** `studiaserver` (Dell Inspiron laptop)  
> **Primary User:** `enzo` (`uid=1000`, `gid=1000`, member of `sudo`, `docker`)  
> **Status:** **Host provisioning, hardening, reboot, and verification complete — ready for Phase A deploy**  
> **References:**
> - Blueprint: `docs/superpowers/plans/2026-11-29-servidor-linux-multiusuario-v3.md`
> - Host notes addressed: `docs/revisoes/2026-11-29-notas-host-fase-a.md`

---

## 1. Confirmed Hardware Profile

| Component | Verified Value / Notes |
|---|---|
| **CPU** | Intel Core i5-5200U (x86_64, 64-bit, 2c/4t, 15W TDP) |
| **RAM** | 8 GB DDR3L 1600 MHz (~5% used at idle post-reboot) |
| **Storage** | ADATA SU800 256 GB SATA SSD (`232.64 GB` single `/` partition, 3.5% used; LVM disabled) |
| **Boot Mode** | UEFI (GPT) |
| **Battery** | Healthy (acts as mini-UPS). `/sys/class/power_supply/BAT0/charge_control_end_threshold` exists in sysfs but returned `Input/output error` (EC firmware does not expose custom Linux charge caps; optional BIOS "Primarily AC Use" setting can be checked later) |
| **Network** | Wi-Fi `wlp1s0` (`192.168.0.9`). `lspci \| grep -i ether` found **no PCI Ethernet controller** (Wi-Fi only unless a USB-to-Ethernet adapter is added later; DHCP reservation for `192.168.0.9` on the home router recommended) |
| **Thermals** | ~45–50 °C at idle |

---

## 2. Operating System, Kernel & Timezone

- **OS:** Ubuntu Server 26.04.1 LTS (`resolute`), headless install (no GUI, Snap Docker skipped).
- **Kernel:** Upgraded via `apt update && apt upgrade` and rebooted cleanly into **`7.0.0-44-generic`**.
- **Time zone:** Set to **`America/Recife (-03, -0300)`** via `timedatectl set-timezone America/Recife` with NTP synchronization active.
- **Installed server packages:** `unattended-upgrades`, `restic`, `rsync`, `sqlite3`, `smartmontools`, `ufw`, `git`, `ca-certificates`, `gnupg`, `upower`, `iw`, `pciutils`.

---

## 3. Networking, Security & Remote Access

- **Wi-Fi (`netplan`):**
  - Configured via `/etc/netplan/60-wifi.yaml` (`chmod 600`, DHCPv4 on `wlp1s0`).
  - Installer's conflicting `/etc/netplan/00-installer-config.yaml` was moved to `/home/enzo/`.
  - Verified online (`192.168.0.9` + `ping` OK) and surviving reboot.
- **SSH Hardening:**
  - `ed25519` public key from Enzo's Windows PC added to `/home/enzo/.ssh/authorized_keys` (`~/.ssh` `700`, `authorized_keys` `600`).
  - `/etc/ssh/sshd_config.d/01-hardening.conf` sets:
    - `PasswordAuthentication no`
    - `KbdInteractiveAuthentication no`
    - `PermitRootLogin no`
  - Verified active with `sudo sshd -T`: `permitrootlogin no` and `passwordauthentication no`.
- **Tailscale:**
  - Installed, authenticated (`studiaserver`, IP `100.82.2.64`), and verified active after reboot via `tailscale status`.
- **Firewall (`ufw`):**
  - Enabled with `default deny incoming`, `default allow outgoing`, and **only SSH allowed**:
    - `22/tcp on tailscale0` (IPv4 & IPv6)
    - `22/tcp from 192.168.0.0/24` (LAN fallback in case Tailscale is unavailable)

---

## 4. 24/7 Laptop Tuning & Unattended Upkeep

- **Lid-close sleep disabled:** `/etc/systemd/logind.conf.d/lid.conf` sets `HandleLidSwitch=ignore`, `HandleLidSwitchExternalPower=ignore`, `HandleLidSwitchDocked=ignore` (verified via `systemd-analyze cat-config systemd/logind.conf`).
- **Boot tuning service:** `/etc/systemd/system/laptop-server-tuning.service` enabled:
  - Runs `iw dev wlp1s0 set power_save off` on boot (verified `Power save: off` after reboot).
  - Safely attempts battery threshold sysfs write with `|| true` fallback.
- **Low-battery graceful shutdown:** `upower` enabled with `CriticalPowerAction=PowerOff` in `/etc/UPower/UPower.conf` so prolonged power outages shut down cleanly instead of hard-dropping at 0%.
- **Automatic security updates & kernel reboots:** `unattended-upgrades` enabled with `/etc/apt/apt.conf.d/51studia-reboots`:
  - `Unattended-Upgrade::Automatic-Reboot "true";`
  - `Unattended-Upgrade::Automatic-Reboot-Time "04:30";` (scheduled 1 hour after the planned `03:30` nightly backup).
- **Disk monitoring daemon:** `smartmontools` service enabled (custom webhook alert script `/usr/local/sbin/alerta.sh` still to be wired during backup/monitoring setup).

---

## 5. Container Runtime

- Installed official **Docker Engine** (`docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin`, `docker-compose-plugin`) from `download.docker.com` (never Snap Docker).
- Verified **`Docker Compose version v5.8.1`**.
- Added `enzo` to the `docker` group and verified `docker ps` succeeds without `sudo` after reboot.

---

## 6. Directory Layout & Permissions (Aligned with Plan v3 & Review §1.1)

| Path | Ownership | Permissions | Purpose |
|---|---|---|---|
| `/opt/studia-app` | `enzo:enzo` | default (`755`) | Git clone of STUDIA application repo |
| `/srv/studia` | `1000:1000` | default (`755`) | Docker `/data` volume (subjects, `_lixeira/`, `_backup_dbs/`) |
| `/srv/studia/_estado` | `1000:1000` | `700` | Mutable app state (`.conta.toml`, `.segredos.toml`, `gasto_ia.db`) |
| `/var/backups/studia-staging` | `root:root` | `700` | Unified staging directory before Restic upload to Cloudflare R2 |
| `/etc/studia` | `root:enzo` | `750` | Host secrets folder outside Git and outside container mounts |
| `/etc/studia/stack.env` | `root:enzo` | `640` | Placeholder created for `CF_TUNNEL_TOKEN` (and Phase B key) |
| `/etc/studia/backup.env` | `root:root` | `600` | Placeholder created for Restic password + Cloudflare R2 keys |

---

## 7. Remaining Host & Deploy Steps (Once Phase A.1/A.2 Code Is Ready)

1. Zip local Windows `Calculo 2/`, `Geometria Analítica/`, and `_lixeira/` to a safe backup before touching branches/data.
2. Clone repository into `/opt/studia-app`, populate `/etc/studia/stack.env` (`CF_TUNNEL_TOKEN`), and copy subjects + `_lixeira/` + `_app/.conta.toml` + `_app/.segredos.toml` into `/srv/studia/` (with `WAL` checkpoint first and `chmod 600` on secrets).
3. Build & launch `studia` + pinned `cloudflared` on `studia_net`, switch `studia.enzop.dev.br` → `http://studia:8790` on tunnel `studia-linux`, and disable Windows `cloudflared`.
4. Run target-PC calculator benchmark (`spawn` + SymPy/SciPy import duration + peak VSZ) inside the container on `studiaserver`.
5. Save Restic password + R2 keys in password manager, populate `/etc/studia/backup.env`, configure nightly `03:30` backup timer + `/usr/local/sbin/alerta.sh` (for SMART + `<15%` free disk alerts), and run the Windows `_dev-dados/` restore drill.
6. Optional convenience items: set static DHCP reservation for `192.168.0.9` in router, and install Tailscale on Enzo's Windows PC / phone for off-LAN SSH.
