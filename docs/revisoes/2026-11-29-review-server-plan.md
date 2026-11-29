# Review of the STUDIA home-server plan

Reviewer: Claude (Opus 5.5), 2026-11-29. This reviews the plan to move STUDIA to the unused home PC (Linux,
Cloudflare Tunnel, Tailscale, backups) and to add multi-user accounts for a beta tester. Every claim below was checked
against the repository and the real subject data on branch `redesenho/hoje` (commit 401cf79).

**Verdict:** the plan is solid. Its code findings are accurate and the architecture (central `sistema.db` plus
per-user workspaces of SQLite files) is the right call. I recommend changing the order of the phases, adding one risk
the plan missed (time zone), and simplifying a few items.

## 1. Findings in the plan that I confirmed

- **Multi-user gaps are real:**
  - the Gemini key is global (`_app/.segredos.toml`);
  - `conversas.total_do_mes` sums every subject in the workspace;
  - the monthly cap can be bypassed with `confirmado=True`;
  - the busy/rate-limit/index locks live in process memory: `_ocupadas` in `api/agente.py`, `_limitador` in
    `api/auth.py`, `_trava_das_travas` in `rag/indexador.py`. The server must therefore run a single worker.
- **Proxy IP trust is too broad.** `api/auth.py` reads `CF-Connecting-IP` whenever `acesso_remoto` is on, whatever
  the TCP peer is. It should only trust it when the peer is `127.0.0.1` / `::1`.
- **The upload limit is above Cloudflare's.** `limite_upload_mb = 200` in `_app/config.toml`, but Cloudflare Free
  rejects single requests over 100 MB.
- **Paths are safe to move to Linux.** All 118 stored file paths (`fonte` and `documento` rows in *Calculo 2* and
  *Geometria Analítica*) match the files on disk exactly: no backslashes, no case or accent mismatch. This matters
  because Linux file names are case-sensitive.

## 2. Changes I recommend

### 2.1 Reorder the phases: single-user on Linux first, multi-user second

The plan puts the multi-user refactor (Phase 1, the largest and riskiest change) before anything runs on Linux.
Instead:

1. **Phase A: lift and shift, single user.**
   - Install Linux.
   - Deploy STUDIA as it is today, using its existing remote login (`acesso_remoto` plus the account in `conta.py`).
   - Move the Cloudflare tunnel.
   - Set up backups and monitoring.

   This is the plan's Phases 0, 2 and 3, minus the refactor. The result: STUDIA is online without the Windows PC
   within days, and any Linux, Docker or tunnel problem shows up alone, not mixed with application changes.
2. **Phase B: multi-user**, on a server that is already stable. This is the plan's Phases 1 and 4.

### 2.2 Time zone: missing from the plan, and it must be added

- **The risk:** the backend calls `date.today()` / `datetime.now()` in 24 places without an explicit time zone. A
  Docker container defaults to UTC. After 21:00 in Recife (UTC−3), "Hoje" would already show the next day, and the
  day's session, deadlines, "overdue" states and the monthly spend would all roll over at the wrong hour.
- **The fix:**
  - set `TZ=America/Recife` on the container (or `Environment=TZ=America/Recife` on a systemd unit);
  - run `timedatectl set-timezone America/Recife` on the host;
  - add a test or health check that the server's local date equals the Recife date.

### 2.3 Defer chunked uploads

The largest PDF today is 49 MB (Stewart, vol. 2); the next are 30 MB. For now, set `limite_upload_mb = 95` and show a
clear message when a file is over the limit. Build chunked uploads only when a real file over 95 MB shows up.

### 2.4 Use the newest Ubuntu LTS

The plan picks 24.04 LTS. Check whether 26.04 LTS (April 2026) is available; if so, install it for two more years of
support. Everything else in the OS section stands:

- headless install;
- `ufw`;
- SSH keys only;
- Tailscale for admin access;
- `unattended-upgrades`;
- power-on after AC loss.

### 2.5 Pin the `cloudflared` image

Do not use `cloudflare/cloudflared:latest`. Pin a version and update deliberately, the same way the app's Python and
Node dependencies are pinned.

### 2.6 Avoid two diverging products

Once the server is live, the Windows PC should also use STUDIA through the server URL. Keeping a local mode
(`modo_servidor = false`) for development and tests is fine, but no feature should exist in only one mode. Two login
paths and two workspace resolutions double what must be tested.

## 3. Positions on the plan's open choices

- **Docker Compose vs. native systemd + uv:** both are fine.
  - Docker Compose is the better fit if moving to a rented VPS later matters.
  - systemd is simpler for a single app on an old PC.
  - My lean is Docker Compose, as the plan recommends, with `TZ` set, the image pinned, and the data volume at
    `/srv/studia`.
- **Backups:** the current data is about 166 MB (Calculo 2: 125 MB, of which `fontes/` is 118 MB; Geometria
  Analítica: 41 MB). Cloudflare R2's free 10 GB covers years.
  - Keep the plan's method: SQLite online backup, then Restic, then R2.
  - Keep skipping `.indice/`, which is rebuilt on its own.
  - Keep the restore drill.
- **The friend's AI usage:** if the friend uses a free-tier Google AI Studio key, Google may use what they send. A
  sponsored mode with a hard per-user cap (for example R$ 10/month) is simpler for the beta. The per-user cap has to
  exist in the code either way.
- **Session storage in `sistema.db`** (hashed opaque tokens, revocable sessions, single-use invites, audit log):
  agreed, as written.

## 4. What is needed before starting

Only one of the plan's closing questions blocks Phase A: **the unused PC's specs**:

- CPU;
- RAM;
- SSD or HDD;
- laptop or desktop;
- whether it can be wired to the router by Ethernet.

The other questions (packaging, the friend's AI mode, the order of work) are settled above or can wait until Phase B.
