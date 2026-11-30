# Review of the Phase A deploy runbook

Reviewer: Claude (Opus 5.5), 2026-11-29. Reviews
[Neon's runbook](2026-11-29-runbook-deploy-fase-a.md), checked against the code on `servidor/fase-a-container` and
the Windows PC.

**Verdict:** the runbook follows the [pre-deploy notes](2026-11-29-pre-deploy-fase-a.md) correctly:

- the files go in `_estado/`;
- `CLOUDFLARED_TAG` is in `stack.env`;
- the data is copied with `scp -r`;
- the first start is done by hand, without `deploy.sh`;
- the crash test uses `pkill`.

One step would fail as written (§1.1). Three others need a small fix (§1.2–§1.4). There are also two additions and
two corrections to the README checklist (§2).

**What I checked:**

- **Image build:** `package-lock.json` (v3) includes `@rolldown/binding-linux-x64-gnu`, so `npm ci` and
  `vite build` inside the Linux image will find the native binding.
- **Lockfile:** `uv.lock` is universal and passes `uv lock --check`.
- **Tunnel on Windows:** `cloudflared` is a Windows service, currently `Stopped`, with startup type **`Automatic`**
  (relevant to §1.2).

---

## 1. Fixes

### 1.1 Step 6.1: remove the hostname from the old tunnel *before* adding it to the new one

**The problem:** a public hostname can belong to only one tunnel. Each one is a DNS record (`studia` CNAME →
`<tunnel-id>.cfargotunnel.com`).

- Adding `studia.enzop.dev.br` to `studia-linux` while `studia-pc` still has it fails with "a record with that host
  already exists".
- Deleting a public hostname in Zero Trust doesn't always delete its DNS record.

**Correct order:**

1. In `studia-pc` → Public Hostnames, delete `studia.enzop.dev.br`.
2. In DNS → Records, check whether the `studia` CNAME is still there. If it is, delete it.
3. In `studia-linux` → Public Hostnames, add `studia.enzop.dev.br` → `http://studia:8790`. This creates the new
   CNAME.

The site is already down since Step 1, so this order costs no extra downtime.

### 1.2 Step 1.2: disable the Windows service, and don't hide errors

The Windows `cloudflared` service has startup type **Automatic**. `Stop-Service` alone lasts only until the next
Windows reboot. If the PC restarts before Step 6.3, the old tunnel comes back on its own. `-ErrorAction
SilentlyContinue` also hides a failure, such as not running as Administrator.

In an **Administrator** PowerShell:

```powershell
Stop-Service cloudflared
Set-Service cloudflared -StartupType Disabled
Get-Service cloudflared   # must show Stopped
```

Step 6.3 then removes it for good (`cloudflared service uninstall`, as Administrator).

### 1.3 Step 3: check that the `cloudflared` tag exists before the build

The tag `2026.11.2` has not been verified. If it doesn't exist, the build finishes and then `up -d` fails while
pulling the image. Check it before Step 5:

```bash
docker pull cloudflare/cloudflared:2026.11.2
```

If the pull fails, use the latest stable tag from the project's releases page.

Also, the deploy-key note in Step 3.1 isn't needed: the repository is public (see the comment in `agente/segredos.py`),
so `git clone` over HTTPS works without authentication.

### 1.4 Step 7: R2 needs a region for restic

Restic's S3 backend may ask for a region with R2. Add this to `/etc/studia/backup.env`:

```
AWS_DEFAULT_REGION=auto
```

`_app/servidor/README.md` now includes this line in the template.

---

## 2. Additions

### 2.1 Step 8: restore drill

Step 8 lists several checklist items, but leaves out the most important one: **restore** the backup and check the
databases. A backup that has never been restored doesn't count as a backup. Add:

```bash
sudo bash -a -c 'source /etc/studia/backup.env && restic restore latest --target /tmp/restauracao'
for f in $(sudo find /tmp/restauracao -name '*.db'); do echo "$(sudo sqlite3 "$f" 'PRAGMA integrity_check;') $f"; done
sudo rm -rf /tmp/restauracao
```

Expected result:

- `ok` for both subjects, both databases in `_lixeira/`, and `_estado/gasto_ia.db`;
- the PDF count equal to `/srv/studia`.

### 2.2 Step 7.5: Healthchecks schedule

The backup runs once a day. Create the check in Healthchecks.io with period **1 day** and grace **2 hours**. With
the default (1 hour), it would report "down" every day.

### 2.3 Step 8.4: "hard reboot" vs. a laptop

`sudo reboot` is a clean restart. It does test that everything starts on its own, so keep it. But a laptop has no
true "hard" power cut: unplugging the charger just switches it to the battery.

The README checklist used to say "unplug and plug back in". I changed it to:

- `sudo reboot`, which is the real test that everything comes back;
- unplug the charger and confirm with `upower -i $(upower -e | grep BAT)` that it reads `discharging` while
  STUDIA stays up.

A long outage is covered by `CriticalPowerAction=PowerOff`. Without "power on with AC" in the BIOS, someone presses
the power button afterwards. That is already a known weakness.

---

## 3. Agreed as written

- **Step 1.3** (fresh backup with `Copy-Item`). Optionally add `-Force` to both `Copy-Item` commands, so hidden
  files are copied too.
- **Step 2.3** (Cache Rule).
- **Steps 4 and 5**, including verifying health with `exec ... /api/saude`.
- **Step 6.2** (tests from the phone on mobile data).
- **Step 6.4** (folders renamed with `_arquivado-`, which subject discovery ignores).
- **Step 8.5** (PR into `main` after the gate, then `git switch main` on the server). `git clone -b` clones every
  branch, so `main` is already available.
