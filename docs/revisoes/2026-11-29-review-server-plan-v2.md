# Review of the STUDIA home-server plan, v2

Reviewer: Claude (Opus 5.5), 2026-11-29. Reviews Neon's plan v2, which already takes in
[the first review](2026-11-29-review-server-plan.md). I checked its claims against branch `redesenho/hoje`
(401cf79 plus the uncommitted tree).

**Verdict:** v2 took in the first review correctly, and its code audit holds up: `confirmado` bypass, global key,
`_ip_cliente`, no `Cache-Control` on `/arquivos`, `limite_upload_mb = 200`, `.conta.toml` saved with
`temp.replace`, and `_`/`.` folders ignored by subject discovery. Before it can be built "without stopping", it still
needs:

- fixes to **three bugs in the plan itself** (backup, ownership, container networking);
- a fix to **one live vulnerability** in today's code;
- a likely failure in the calculator limits;
- **five decisions** it never makes.

I also propose a much cheaper Phase B.

---

## 1. Must fix before building

### 1.1 Live today: the "local" login bypass trusts only the `Host` header

`seguranca.eh_requisicao_local` treats a request as local when `Host` is `localhost`/`127.0.0.1`/`::1` and no proxy
header is present. It never looks at the TCP peer. With `--remoto` the server listens on `0.0.0.0`
(`__main__.py`). So today, any device on the same Wi-Fi as the Windows PC can skip the login:

```
curl -H "Host: localhost" http://<pc-ip>:8790/api/materias
```

`host_permitido` accepts `localhost`, the middleware sees "local", and no cookie is asked for.

- **Fix (add to A.1):** `eh_requisicao_local` also requires `scope["client"][0]` to be a loopback address. Add a test
  for "LAN peer + `Host: localhost`" → 401.
- This is independent of the server move. Ship it now, together with the `Cache-Control` fix (1.6), as a small PR on
  the Windows setup that already has a public tunnel.

### 1.2 The backup command excludes its own database copies

Step A.5.3 runs `restic backup /var/backups/studia-staging /srv/studia --exclude='*.db' ...`. A restic pattern with
no `/` matches the file name anywhere, the staging folder included. Every snapshot would therefore contain the PDFs
and **no database**. The restore drill would catch this, but the runbook should be right to begin with.

**Fix:** build one complete staging tree, then back up only that tree.

1. Copy all non-DB files with `rsync` (same excludes as today).
2. Write each `*.db` into the same tree with `Connection.backup()`.
3. Run `restic backup <staging>`.

A restore then becomes a single step: copy the tree to `/srv/studia`.

### 1.3 A backup run as root can lock the app out of its own databases

The plan runs the backup script on the host. If it runs as root and opens a WAL database while the app is stopped
(after a reboot, or during a deploy), SQLite creates `materia.db-wal` / `-shm` owned by root. The container user
(uid 1000) then fails with "attempt to write a readonly database".

**Fix:** run the snapshot step as uid 1000. The simplest way is
`docker exec studia python -m estudos backup --destino /data/_backup`:

- it reuses the app's own `conexao` code and its list of subjects;
- `_backup` starts with `_`, so subject discovery ignores it.

The host only runs `restic` over `/srv/studia/_backup`. Add `_backup` to the quota exclusions in Phase B.

### 1.4 `network_mode: "service:studia"` breaks the tunnel on every deploy

When `cloudflared` joins `studia`'s network namespace, it is tied to that one container. Every
`docker compose up -d --build` recreates `studia`. `cloudflared` is left holding a namespace that no longer exists,
and the site stays down until `cloudflared` is recreated too. A crash restart can do the same. Since redeploying the
app is the most frequent operation, this is the wrong way round.

There is a second problem. The `ports: "127.0.0.1:8790:8790"` mapping delivers requests from the host with
`Host: 127.0.0.1` and no proxy headers, so after 1.1 they still count as local and skip the login. Docker-published
ports also bypass UFW.

**Recommended:**

- **Network:**
  - a user-defined bridge network with a fixed subnet;
  - no `ports:` at all;
  - `cloudflared` targets `http://studia:8790`.
- **Proxy trust:** replace the hard-coded loopback rule with a setting
  `proxies_confiaveis` (`STUDIA_PROXIES_CONFIAVEIS`, default `127.0.0.1,::1`). In Docker it is set to that subnet.
  `_ip_cliente` and `_eh_https` trust the forwarded headers only when the peer is in that list.
- **Health check:** it still runs inside the container against `127.0.0.1`.
- **Admin access:** `docker exec`.
- **Add to the A.6 gate:**
  - `docker compose up -d --build studia` → the site is back within 30 s;
  - `docker kill studia` → it comes back on its own.

### 1.5 The calculator limits will probably break the calculator

`calculadora.py` imports `sympy` and `scipy` inside the worker, so the imports run **after** a `RLIMIT_AS` set at the
start of `_trabalho`. NumPy/SciPy with OpenBLAS reserve virtual memory per CPU thread, and their address space easily
passes 512 MB on a multi-core machine. The import then fails, and every calculation errors out.

There is also a cost that hits Phase A, not just Phase B. Each call `spawn`s a new Python process that imports SymPy
cold, under a 5 s timeout. On an old CPU, or an HDD, that cold start can eat most of the budget.

**Fix:**

1. Set `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` in the image.
2. Measure on the target PC:
   - spawn + import time;
   - the peak VSZ of one worker.
3. Choose the cap from that measurement, not 512 MB.
4. If the cold start is slow, use a `forkserver` context with `set_forkserver_preload(["sympy", "scipy.integrate"])`
   on Linux.

Do the measurement in Phase A. Keep the semaphore and the rlimits for Phase B.

### 1.6 Minor corrections

- **Page images:** `fontes.py` already sends `private, max-age=3600` on page PNGs. `private` keeps Cloudflare from
  caching them, so they need no change. Only `/arquivos/*` and the two images in `rag.py` need fixing.
- **Health check without `curl`:** `python:3.13-slim` has no `curl`. Use a Python one-liner (`urllib.request`) and
  skip one package.
- **`/api/saude`:** return the IANA name (`America/Recife`) and the offset. The test should compare `data_local` with
  `datetime.now(ZoneInfo("America/Recife")).date()`, so it doesn't need to run "around 21:30".

## 2. Decisions the plan leaves open (each one would stop the build)

### 2.1 Deploy and update workflow

The plan covers the first deploy only. It must also say:

- **Where the code lives:** a git clone in `/opt/studia-app`, separate from the data in `/srv/studia`.
- **How an update goes:**
  1. `git pull`;
  2. `docker compose build`;
  3. `up -d`.
- **Rollback:** tag the image with the commit (`image: studia:${GIT_SHA}`). Without a tag, "roll back to the previous
  image" does not exist.
- **Database migrations:** they run on their own when a subject is opened (`db/migracoes`, now at 0007). After a
  migration, rolling back the code is no longer trivial. Every deploy should therefore start with the backup snapshot
  from 1.3.

### 2.2 A lock file is mandatory, not a suggestion

`pyproject.toml` uses only `>=` ranges, and there is no `uv.lock`. The image built on the server would install
different versions from the ones the tests ran with on Windows.

- In A.0, generate and commit `uv.lock`; build with `uv sync --locked --no-dev`.
- **Optional decision:** `fastembed` is a required dependency (it pulls in onnxruntime) while `embeddings = false`.
  Moving it to an extra would shrink the image noticeably. This is worth doing only if its import is already lazy.

### 2.3 How Enzo develops with real data after the cutover

The plan makes the server the only source of truth, and it is right to. But Enzo judges every change on the screen
with his real subjects. Once Windows has no data, that habit has nothing to run on.

**Decide now:** a command that restores the latest restic snapshot into a local dev workspace (for example
`_dev-dados/`, ignored by Git).

- That copy is read-only and never goes back to the server.
- The restore drill (A.5.4) can be this same command, run on Windows. That also proves the backup can be restored
  from another machine.

### 2.4 Secrets that must exist outside the server

If the PC's disk dies, the backup cannot be opened without the restic password and the R2 keys.

- Add a runbook step: save both in a password manager before the first backup.
- Do the restore drill from Windows at least once (see 2.3).

### 2.5 Host details the runbook is missing

- **Reboots:** `unattended-upgrades` installs kernels but does not reboot. Set `Automatic-Reboot "true"` at 04:30,
  after the 03:30 backup. Docker brings everything back up.
- **Lockout:** if Tailscale goes down, UFW locks you out. Keep a rule allowing SSH from the LAN subnet as a fallback.
- **Old disk:** install `smartmontools` and alert on SMART errors and free space below 15%.

## 3. Additions to existing steps

- **A.0, first step:** zip `Calculo 2/` and `Geometria Analítica/` to another drive **before** any commit or branch
  switch. A checkout has already deleted *Calculo 2* once.
- **A.0:** `_app/.locks.lnk` is not in `.gitignore`; add it.
- **A.2:** write `.dockerignore` as an allowlist (`*`, then `!_app/backend/estudos`, `!_app/backend/pyproject.toml`,
  `!_app/backend/uv.lock`, `!_app/frontend`, `!_app/config.toml`). The plan's denylist names the current subjects,
  so a future subject folder would end up inside the image.
- **A.6, check streaming:** the assistant streams `application/x-ndjson`. Through Cloudflare, the reply may be
  compressed or buffered and arrive all at once. Add to the gate: "the reply appears gradually on the phone". If it
  does not, send `Cache-Control: no-cache, no-transform` on the stream.
- **Cloudflare Access (decide explicitly):** a free Zero Trust login in front of the app's own login. My lean is no
  for now. The app's login (rate limit, scrypt, plus the fixes above) is enough for one user, and Access is awkward in
  a PWA: when its session expires, background requests fail until the page is reloaded.

## 4. Phase B: a cheaper first step

The plan's Phase B is sound (`sistema.db`, per-user folders, revocable sessions), but it is a lot of work for **one**
beta tester. There is an alternative to decide on: **one instance per user**.

- **Setup:** a second `studia-amigo` container from the same image, with its own volume (`/srv/studia-amigo`), its own
  subdomain and its own `.conta.toml`.
- **Code needed:**
  - a `teto_rigido` setting, so that `confirmado` is ignored;
  - make sure `GET /api/agente/estado` never returns the key. Today it only returns `chave_configurada`, so this
    already holds.
- **What it gives:**
  - isolation by process: `_ocupadas`, `_limitador` and the indexing locks stop being shared;
  - a memory limit per user;
  - no risk of a cross-user SQL bug;
  - the friend's sessions can be cut by rotating `segredo_sessao` in their instance, which logs out only them.
- **Costs:**
  - roughly 200–400 MB of RAM per instance;
  - no single admin screen;
  - adding a user means editing the compose file and adding a hostname in Cloudflare.
- **When to move to the full Phase B:** a third user, or when self-service invites are needed. What the friend
  actually uses in the meantime will show which parts of the full Phase B matter.

My lean: the instance per user for the beta, with the full Phase B kept as written for when that trigger is reached.
It is Enzo's call, since accounts on the server are the long-term goal.

## 5. Still blocking

Still only the PC's specs (CPU, RAM, SSD/HDD, laptop or desktop, Ethernet). They now also decide the calculator cap
and the forkserver question in 1.5. Fixes 1.1 and 1.6 (the `/arquivos` cache) need nothing and can ship now.
