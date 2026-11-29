# STUDIA — Dedicated Linux Home Server & Multi-User Architecture Plan (v2)

> **Document Metadata**
> - **Date:** 2026-11-29
> - **Revision:** `v2` (incorporates peer review in `docs/revisoes/2026-11-29-review-server-plan.md` + deeper filesystem/proxy/cache/timezone checks)
> - **Codebase Baseline:** Branch `redesenho/hoje` (base commit `401cf79` + uncommitted PWA, remote auth, Android PNG page viewer, and multimodal AI tutor changes)
> - **Status:** **Planning only — no implementation or files modified yet**
> - **Target Domain:** `https://studia.enzop.dev.br` (Cloudflare Zero Trust Tunnel)

---

## 1. Executive Summary & Plan v1 → v2 Reconciliation

This plan moves STUDIA off Enzo's personal Windows PC onto an unused home PC running headless Linux 24/7, and then evolves STUDIA from a single-user local tool into an invite-only multi-user study server capable of safely hosting a beta-tester friend with strict data isolation, revocable sessions, and non-bypassable AI spend limits.

### Summary of Changes from v1 → v2

| Topic | Plan v1 | Plan v2 (Adopted) | Reason |
|---|---|---|---|
| **Execution order** | Multi-user refactor first, Linux deploy second | **Phase A: single-user Linux lift-and-shift first; Phase B: multi-user second** | Isolates OS/Docker/tunnel/backup issues from database/auth refactoring; gets STUDIA off Windows within days |
| **Time zone** | Not specified | **Host `America/Recife` + Container `TZ=America/Recife` + explicit `tzdata` package + `/api/saude` check** | Docker defaults to UTC; 24+ `date.today()`/`datetime.now()` calls would roll over "Hoje", deadlines, and monthly spend at 21:00 BRT |
| **Mutable state vs. code** | Implicit paths under `_app/` | **Explicit `Settings.estado_dir` split from `Settings.app_dir` + single `/srv/studia:/data` Docker mount** | Prevents Docker `OSError: EBUSY` on atomic `.replace()` of `.conta.toml`, and keeps container rootfs clean |
| **Proxy IP & Docker network** | `CF-Connecting-IP` read when `acesso_remoto` is on | **Trust proxy headers only from peer `127.0.0.1` / `::1`; run `cloudflared` with `network_mode: "service:studia"`** | Stops IP spoofing on login rate limiter; ensures Docker TCP peer is `127.0.0.1` instead of a `172.x.x.x` bridge IP |
| **Cloudflare edge caching** | Not addressed | **Explicit `Cache-Control: private, no-store` on `/arquivos/*` and cutouts + block `.db*`/dotfiles + Cloudflare Cache Rule** | Cloudflare caches `.png`/`.jpg`/`.webp` by default; `GET /arquivos/{uid}/{path}` currently sends no `Cache-Control` |
| **Upload size limit** | Chunked uploads proposed | **`limite_upload_mb = 95` with clear error; defer chunked uploads** | Largest real PDF today is 49 MB (Stewart vol. 2); 95 MB fits safely under Cloudflare Free's 100 MB request cap |
| **Linux OS & container pin** | Ubuntu 24.04 LTS + `:latest` tunnel image | **Ubuntu Server 26.04 LTS + pinned `cloudflare/cloudflared:<version>`** | 26.04 LTS (April 2026) adds 2 years of LTS support; pinned image prevents surprise tunnel regressions |
| **Windows usage post-cutover** | Dual usage implied | **Single source of truth (`https://studia.enzop.dev.br` on Windows too)** | Prevents split-brain SQLite data; local mode stays strictly for dev and automated tests |
| **Beta tester AI mode** | Open BYOK vs. sponsored | **Sponsored mode (Enzo's paid/standard Gemini key) with hard non-bypassable cap (e.g., R$ 10/month)** | Avoids free-tier Google AI Studio prompt training terms while preventing runaway costs |

---

## 2. Verified Codebase & Dataset Audit

Every claim in this plan was verified directly against the current repository and dataset on `redesenho/hoje`:

### 2.1 Real Workspace Dataset Baseline
- **Total data size:** ~166 MB across two subjects:
  - `Calculo 2`: ~125 MB (`fontes/` is ~118 MB; largest PDF is 49 MB, Stewart vol. 2; next largest ~30 MB).
  - `Geometria Analítica`: ~41 MB.
- **Path portability:** All 118 stored paths in `fonte` and `documento` match files on disk cleanly (no backslashes, no case/accent mismatches), making migration to a case-sensitive Linux filesystem safe.
- **Database architecture:** Each subject folder holds `materia.db` (`ARQUIVO_DB = "materia.db"` in `_app/backend/estudos/workspace.py`), opened with `PRAGMA busy_timeout=5000`, `PRAGMA foreign_keys=ON`, and `PRAGMA journal_mode=WAL` (`_app/backend/estudos/db/conexao.py`).
- **Derived search index:** `<materia>/.indice/indice.db` (`_app/backend/estudos/rag/indice.py`) stores FTS5 (`trecho_fts`) and optional float32 embedding blobs. It is 100% rebuildable from `materia.db` and `fontes/`.

### 2.2 Global / Single-User Coupling Points in Current Code

1. **Global workspace path resolution:**
   - `_app/backend/estudos/api/deps.py`: `materia_dep` calls `abrir_materia(settings.workspace, materia_uid)`.
   - `_app/backend/estudos/api/materias.py`: `listar`, `criar`, `apagar` operate directly on `settings.workspace`.
   - `_app/backend/estudos/api/documentos.py`: `GET /arquivos/{materia_uid}/{caminho:path}` depends on `materia_dep`, and serves `FileResponse(alvo)` with **no `Cache-Control` header** and **no check blocking `materia.db*` or dotfiles**.
2. **Global mutable files mixed inside `settings.app_dir` (`_app/`):**
   - `_app/backend/estudos/conta.py`: stores `.conta.toml` in `app_dir` and saves via `temp.replace(destino)`.
   - `_app/backend/estudos/agente/segredos.py`: stores `.segredos.toml` in `app_dir`.
   - `_app/backend/estudos/ia/embeddings.py`: downloads/loads local FastEmbed models in `Path(settings.app_dir) / ".modelos"`.
   - Meanwhile immutable config and built frontend assets (`_app/config.toml`, `_app/frontend/dist`) also live under `app_dir`.
3. **Global & bypassable AI spend controls:**
   - `_app/backend/estudos/api/agente.py`: `PUT /api/agente/chave` allows any authenticated session to overwrite the global Gemini key; `GET /api/agente/estado` calls `conversas.total_do_mes(settings.workspace, ...)`.
   - `_app/backend/estudos/agente/conversas.py`: `total_do_mes` sums `SELECT sum(custo_brl) FROM mensagem` across all subject `materia.db` files in `workspace`. Deleting/trashing a subject or starting fresh erases spend history if tracked only inside subject DBs.
   - `_app/backend/estudos/agente/laco.py`: `if not confirmado:` allows any client passing `confirmado: true` to bypass `teto_mensal_brl`.
4. **In-process single-worker state (requires `--workers 1`):**
   - `_limitador = conta.LimitadorLogin()` in `_app/backend/estudos/api/auth.py` (in-memory sliding window dict).
   - `_ocupadas: set[tuple[str, str, str]]` in `_app/backend/estudos/api/agente.py` (keyed by `(materia.uid, alvo, papel)` — must include `usuario_id` once multi-user).
   - `_travas`, `_trava_das_travas`, `_pendentes` in `_app/backend/estudos/rag/indexador.py` (keyed by resolved `Path`, naturally separate across per-user directories, but still single-process).
   - `_instancias`, `_falhas`, `_avisos` in `_app/backend/estudos/ia/embeddings.py` (process-wide cache).
5. **Broad proxy header trust & local bypass:**
   - `_app/backend/estudos/api/auth.py`: `_ip_cliente` trusts `CF-Connecting-IP` and `X-Forwarded-For` whenever `settings.acesso_remoto` is true, regardless of `request.client.host`.
   - `_app/backend/estudos/seguranca.py`: `eh_requisicao_local` skips auth if `Host` is `127.0.0.1`/`localhost`/`::1` and proxy headers are absent. On a shared multi-user server (`modo_servidor = True`), a client or local shell must NOT bypass user identity, because every request needs a concrete authenticated user workspace.
6. **Upload limit above Cloudflare Free ceiling:**
   - `_app/config.toml` and `_app/backend/estudos/config.py` set `limite_upload_mb = 200`. Cloudflare Free rejects single HTTP requests over 100 MB (typically returning 413 before hitting FastAPI).
7. **Timezone-naive `date.today()` / `datetime.now()` calls:**
   - Verified across `api/hoje.py`, `api/materias.py`, `api/agente.py`, `agente/anexos.py`, `agente/contexto.py`, `agente/conversas.py`, `importacao/pipeline.py`, `rag/indexador.py`, `repos/*`, `workspace.py`, and `conta.py`.
8. **SymPy/SciPy calculator subprocess (`_app/backend/estudos/agente/calculadora.py`):**
   - Spawns a worker via `multiprocessing.get_context("spawn")` with a 5s wall-clock timeout, no concurrency limit, and no POSIX virtual memory (`RLIMIT_AS`) or CPU (`RLIMIT_CPU`) cap. Under multi-user load or adversarial expressions, memory spikes inside spawned Python workers can trigger the Linux OOM killer on the container.

---

## 3. Architectural Decisions, Rationale ("Why"), and Trade-Offs ("What-If")

### 3.1 Phase A (Single-User Linux) Before Phase B (Multi-User)
- **Decision:** Deploy the existing single-user application onto Linux with Docker, Cloudflare Tunnel, `TZ=America/Recife`, and automated backups *before* refactoring into multi-user.
- **Why:** Separates infrastructure risks (BIOS power recovery, Linux permissions, Docker networking, Cloudflare cache/tunnel behavior, backup/restore) from application risks (`sistema.db`, workspace isolation, quota enforcement). Gives you a stable 24/7 server immediately.
- **What-If (Multi-user first on Windows or big-bang deploy):** Any bug on day 1 could be caused by Docker mounts, Cloudflare headers, Linux permissions, or the new `sistema.db` middleware—dramatically slowing debugging.

### 3.2 Operating System & Host Hardening: Ubuntu Server 26.04 LTS + Tailscale + UFW
- **Decision:** Headless **Ubuntu Server 26.04 LTS** (no desktop GUI), Ethernet to router, BIOS `AC Power Recovery = Power On`, `unattended-upgrades`, `ufw` blocking all incoming traffic except SSH over `tailscale0`, SSH key-only authentication.
- **Why:** Zero GUI RAM overhead, predictable Linux LTS security patches through 2031, zero open router/firewall ports exposed to the internet (Cloudflare Tunnel is outbound-only for HTTP; Tailscale provides private WireGuard admin SSH from anywhere even behind CGNAT).
- **What-If Alternatives:**
  - *Keep running on Windows 11:* Unexpected Windows Update reboots, sleep states, GUI overhead, no clean Linux container isolation.
  - *Port-forward port 80/443/22 on the home router:* Exposes your home residential IP to internet scanners, DDoS, and brute-force traffic, and breaks completely if your ISP uses CGNAT.
  - *Debian Stable:* Equally viable, slightly older packages; Ubuntu 26.04 LTS offers newer kernel/Docker support with minimal friction.

### 3.3 Packaging: Docker Compose vs. Native `systemd` + `uv`
- **Decision:** **Docker Compose** running two pinned services: `studia` (multi-stage Node 22 build + Python 3.13 slim runtime) and `cloudflared` (pinned release tag), storing all persistent state in `/srv/studia`.
- **Why:** Reproducible environment (Node + Python + `tzdata` + dependencies locked together), automatic crash restarts (`restart: unless-stopped`), memory capping (`mem_limit`), trivial rollback to a prior image tag, and **zero lock-in** to the home PC—migrating to a rented VPS later requires copying `/srv/studia` and running `docker compose up -d`.
- **What-If (`systemd` + `uv` natively on host):** Marginally simpler for a single host without containers (saves ~100 MB image layer overhead), slightly faster local rebuilds, but couples app runtime directly to host OS libraries and makes moving to a VPS or running multiple services harder.

### 3.4 `cloudflared` Networking: `network_mode: "service:studia"`
- **Decision:** Share the `studia` container's network namespace with `cloudflared` (`network_mode: "service:studia"`), routing Cloudflare Tunnel to `http://127.0.0.1:8790`.
- **Why:**
  1. FastAPI sees `request.client.host == "127.0.0.1"`—so tightening `CF-Connecting-IP` trust to peers `127.0.0.1`/`::1` works identically in both local CLI mode and Docker. Under a standard Docker bridge network, FastAPI would see `172.18.0.x` and reject/ignore `CF-Connecting-IP`, causing all remote users to share one login rate-limit bucket.
  2. Port `8790` never needs to be exposed on the host LAN interface (`0.0.0.0:8790`); only `127.0.0.1:8790` is optionally bound on host loopback for local CLI healthchecks via Tailscale SSH.
- **What-If (`cloudflared` as a host `systemd` service):** Also yields `127.0.0.1`, and works fine, but splits tunnel lifecycle and updates outside `docker-compose.yml`.

### 3.5 `estado_dir` Separation & Single Data Volume (`/srv/studia:/data`)
- **Decision:** Separate `Settings.estado_dir` (mutable server state: `.conta.toml`, `.segredos.toml`, `.modelos/`, and in Phase B `sistema.db`) from `Settings.app_dir` (read-only code/config/frontend build in the container image). Mount `/srv/studia` on the host to `/data` in the container, setting `STUDIA_WORKSPACE=/data` and `STUDIA_ESTADO_DIR=/data/_estado`.
- **Why:**
  1. `_app/backend/estudos/workspace.py` already ignores directories starting with `_` or `.` (`if pasta.is_dir() and pasta.name[0] not in "_."`), so `/data/_estado` is completely invisible as a subject folder without special-casing subject discovery.
  2. `conta.py` atomically replaces `.conta.toml` using `temp.replace(destino)`. On Linux Docker, single-file bind mounts (`./.conta.toml:/app/.conta.toml`) throw `OSError: [Errno 16] Device or resource busy` on `rename()`/`replace()`. Mounting the parent directory `/srv/studia:/data` solves atomic writes cleanly.
  3. Defaults `estado_dir = app_dir` when unset, preserving 100% backward compatibility with local desktop runs and existing tests.

### 3.6 Multi-User Storage: Central `sistema.db` + Per-User SQLite Workspaces
- **Decision:** One central `/data/_estado/sistema.db` (users, revocable sessions, single-use invites, AI spend ledger, audit log) + isolated per-user directories `/data/usuarios/<usuario_id>/<Materia>/materia.db`. Keep `--workers 1`.
- **Why:**
  1. Preserves STUDIA's strongest architectural property: each subject is a self-contained, exportable folder with its own `materia.db`, PDFs, markdown notes, and FTS5 `.indice/`.
  2. Eliminates cross-tenant query bugs inside existing SQL (`repos/*`, `progresso.py`, `resumo.py`, `rag/busca.py`): User B physically cannot read User A's `materia.db` because workspace resolution scopes filesystem traversal to `/data/usuarios/<usuario_id>/`.
  3. Avoids SQLite write-lock contention across users—User A importing a textbook only writes to User A's `materia.db`, never blocking User B's study session.
- **What-If Alternatives:**
  - *Add `usuario_id` column to every table in one giant SQLite DB:* High risk of missing a `WHERE usuario_id = ?` filter across dozens of repositories and raw SQL queries, harder backups/exports per user, and one user's import locks everyone's writes.
  - *Migrate everything to PostgreSQL now:* Major rewrite of SQL, FTS5 (`trecho_fts`), WAL/savepoint transactions (`db/conexao.py`), undo history triggers, and per-subject portability—overkill for 2–10 users.
  - **Scaling Threshold:** Revisit PostgreSQL + multi-worker architecture only if STUDIA exceeds **~20–30 concurrent active users** or requires multi-process horizontal scaling beyond one CPU/worker.

### 3.7 Session Tokens: Revocable DB-Backed Opaque Tokens vs. Stateless HMAC Cookies
- **Decision:** In Phase B (`sistema.db`), replace stateless HMAC cookies with 256-bit cryptographically random opaque tokens (`secrets.token_urlsafe(32)`), storing only their `SHA-256` hash in `sistema.db.sessoes`.
- **Why:** Stateless HMAC cookies (Phase A's `conta.py`) cannot be individually revoked if a phone/laptop is lost, when changing a password, or when disabling a beta tester's account (`conta.py` can only rotate the global `segredo_sessao`, which logs everyone out). Stored session hashes make per-session logout, "log out all devices", account suspension, and audit visibility trivial.

### 3.8 Sponsored AI with Hard Cap vs. Free-Tier BYOK
- **Decision:** Beta tester uses STUDIA in **sponsored mode** backed by Enzo's standard/paid Gemini API key (configured only by `admin`), governed by a **non-bypassable** monthly BRL cap in `sistema.db.uso_ia` (e.g., R$ 10,00/month, ignoring `confirmado=True` when `teto_ia_rigido = 1`).
- **Why:** Google AI Studio free-tier keys can allow Google to use prompts/content for product improvement/training, and asking a friend to provision an API key creates onboarding friction. Meanwhile, enforcing the cap inside `sistema.db` prevents spending resets if a user deletes a subject (`conversas.total_do_mes` only summed surviving subjects).

### 3.9 Backups: Consistent Online SQLite Backup + Restic + Cloudflare R2
- **Decision:** Automated nightly job using Python's `sqlite3.Connection.backup()` API to snapshot every `materia.db` and `sistema.db` consistently into staging, then encrypted incremental `restic` backups pushed to **Cloudflare R2** (10 GB free tier covers decades at ~166 MB). Skip `.indice/` (rebuildable).
- **Why:** Simply copying or `tar`/`rsync`-ing live WAL-mode SQLite files (`*.db`, `*.db-wal`, `*.db-shm`) while FastAPI or background RAG indexing is running risks corrupt/torn database snapshots. `sqlite3.Connection.backup()` produces a transactionally consistent, self-contained SQLite file safely without stopping the server.

---

## 4. Phase A — Single-User Lift-and-Shift on Linux

**Objective:** Move `https://studia.enzop.dev.br` onto the unused Linux PC with your existing account and subjects, proper Recife timezone handling, tightened proxy/cache security, automated R2 backups, and zero reliance on your Windows PC.

### Step A.0: Git Hygiene & Baseline Verification (Windows PC)
1. Commit the current working tree on `redesenho/hoje` cleanly (ensuring `.gitignore` excludes `_app/.locks.lnk`, `_app/.conta.toml`, `_app/.segredos.toml`, and local subject folders; never commit untracked shortcuts or secrets).
2. Run full baseline checks before touching Phase A files:
   - Backend: `uv run pytest` (inside `_app/backend`)
   - Frontend: `npm run check`, `npm test`, `npm run build` (inside `_app/frontend`)

### Step A.1: Pre-Deploy Backend Hygiene (Minimal App Changes, No Schema Changes)

All changes below preserve local Windows desktop usage (`settings.estado_dir == settings.app_dir` by default):

1. **Split `estado_dir` & Env Overrides (`_app/backend/estudos/config.py`, `_app/config.toml`, `_app/backend/estudos/__main__.py`):**
   - Add `estado_dir: Path | None = None` (or resolved `Path` defaulting to `app_dir`) to `Settings`.
   - Update `limite_upload_mb` default from `200` to `95` in both `config.py` and `_app/config.toml`.
   - Support optional `config.toml` inside `estado_dir` (if present, overlays `_app/config.toml`), followed by environment variable overrides for containerized runs:
     - `STUDIA_WORKSPACE` → `workspace`
     - `STUDIA_ESTADO_DIR` → `estado_dir`
     - `STUDIA_HOST` → `host`
     - `STUDIA_PORTA` → `porta`
     - `STUDIA_ACESSO_REMOTO` (`"1"`/`"true"`) → `acesso_remoto`
     - `STUDIA_HOSTS_PERMITIDOS` (comma-separated) → `hosts_permitidos`
     - `STUDIA_LIMITE_UPLOAD_MB` → `limite_upload_mb`
   - Support CLI flags `--workspace` and `--estado` in `__main__.py`.
   - Point mutable state callers from `settings.app_dir` to `settings.estado_dir`:
     - `_app/backend/estudos/api/auth.py` (`tem_conta`, `criar_conta`, `autenticar`, `emitir_token`, `validar_token`, `alterar_senha`)
     - `_app/backend/estudos/seguranca.py` (`AutenticacaoMiddleware`)
     - `_app/backend/estudos/api/agente.py` (`ler_chave`, `gravar_chave`)
     - `_app/backend/estudos/ia/embeddings.py` (`Path(settings.estado_dir) / ".modelos"`)
     - `_app/backend/estudos/__main__.py` (`--criar-conta`)

2. **Tighten Proxy Header Trust (`_app/backend/estudos/api/auth.py`):**
   - Update `_ip_cliente(request, settings)` and `_eh_https(request, settings)` so `CF-Connecting-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` are **only** honored when:
     - `settings.acesso_remoto` is `True`, **AND**
     - `request.client is not None and request.client.host in ("127.0.0.1", "::1")`.
   - Otherwise fall back to `request.client.host` and `request.url.scheme == "https"`.
   - This prevents arbitrary LAN/external clients from spoofing `CF-Connecting-IP` to bypass login rate limiting (`LimitadorLogin`).

3. **Health & Timezone Endpoint (`_app/backend/estudos/api/saude.py`, `main.py`, `seguranca.py`):**
   - Add `GET /api/saude` returning:
     ```json
     {
       "status": "ok",
       "data_local": "2026-11-29",
       "hora_local": "2026-11-29T13:05:00-03:00",
       "fuso": "BRT (-03:00)"
     }
     ```
     using `datetime.datetime.now().astimezone()`.
   - Add `/api/saude` to public bypass routes in `AutenticacaoMiddleware` so Docker `HEALTHCHECK` and external uptime monitors receive HTTP 200 without leaking any user data.
   - Add a clear error message check when uploads exceed 95 MB mentioning the limit cleanly.

4. **Prevent Private File Leakage & Cloudflare Edge Caching (`_app/backend/estudos/api/documentos.py`, `api/rag.py`):**
   - In `GET /arquivos/{materia_uid}/{caminho:path}` (`api/documentos.py`):
     - Reject any relative path containing a dotfile/dotdir segment (`part.startswith(".")`, e.g., `.indice/`, `.versoes/`) or database files (`materia.db`, `materia.db-wal`, `materia.db-shm`) with HTTP `404`.
     - Return `FileResponse(alvo, headers={"Cache-Control": "private, no-store"})` so Cloudflare Edge CDN and shared proxies never cache user uploads, annotated figures, or AI photo attachments.
   - In `_app/backend/estudos/api/rag.py`: change `_SEM_CACHE` from `{"Cache-Control": "no-cache"}` to `{"Cache-Control": "private, no-store"}`.

5. **Unit Tests for Phase A Hygiene:**
   - Test `estado_dir` separation (`_conta.toml` and `.segredos.toml` read/written in `estado_dir`, not `app_dir`).
   - Test proxy IP spoofing rejection (non-loopback peer sending `CF-Connecting-IP` is ignored).
   - Test `GET /api/saude` works unauthenticated even when `acesso_remoto=True` and matches system local date.
   - Test `/arquivos/{uid}/materia.db`, `/arquivos/{uid}/materia.db-wal`, `/arquivos/{uid}/.indice/indice.db` return 404, and valid files carry `Cache-Control: private, no-store`.

---

### Step A.2: Container Packaging (`Dockerfile`, `.dockerignore`, `docker-compose.yml`)

Create container files at the repository root (note: check `app_web.py` path resolution — `Settings.app_dir` inside the container will be `/app/_app`, so `settings.app_dir / "frontend" / "dist"` resolves automatically to `/app/_app/frontend/dist`):

1. **`.dockerignore` (root):**
   Exclude `.git`, `.venv`, `_app/backend/.venv`, `_app/frontend/node_modules`, `_app/frontend/dist`, `_app/.conta.toml`, `_app/.segredos.toml`, `_app/.modelos`, `**/__pycache__`, `*.db*`, `Calculo 2/`, `Geometria Analítica/`, `_lixeira/`, `.env`, `docs/`.
2. **`Dockerfile` (multi-stage build):**
   - **Stage 1 (`node:22-slim`):** Copy `_app/frontend/package*.json`, run `npm ci`, copy `_app/frontend/`, run `npm run build` → outputs `dist/`.
   - **Stage 2 (`python:3.13-slim`):**
     - Install system dependencies: `tzdata` (critical so `TZ=America/Recife` actually switches glibc timezone instead of silently staying UTC) and `curl` (for Docker healthcheck). Clean apt lists.
     - Set `ENV TZ=America/Recife` and configure `/etc/localtime` + `/etc/timezone`.
     - Create non-root user/group `studia` with UID/GID `1000`.
     - Copy `_app/backend/pyproject.toml` and `_app/backend/estudos/`, install cleanly via `pip install --no-cache-dir /app/_app/backend` (or `uv sync --locked --no-dev` if lockfile is added; recommend generating/committing `uv.lock` or pinning exact requirements for reproducible builds).
     - Copy `_app/config.toml` → `/app/_app/config.toml` and Stage 1 `dist/` → `/app/_app/frontend/dist`.
     - `USER studia`
     - `WORKDIR /data`
     - `EXPOSE 8790`
     - `CMD ["python", "-m", "uvicorn", "estudos.__main__:...", ...]` — more specifically, expose a small ASGI factory `estudos.asgi:app` or run `python -m estudos --sem-navegador --remoto --host 0.0.0.0 --porta 8790` (note: `uvicorn` invoked from `estudos.__main__` runs with `workers=1` by default; ensure explicit single-worker execution and proper `SIGTERM` signal handling).
3. **`docker-compose.yml`:**
   ```yaml
   services:
     studia:
       build: .
       container_name: studia
       restart: unless-stopped
       init: true
       ports:
         - "127.0.0.1:8790:8790"
       environment:
         TZ: America/Recife
         STUDIA_WORKSPACE: /data
         STUDIA_ESTADO_DIR: /data/_estado
         STUDIA_ACESSO_REMOTO: "1"
         STUDIA_HOST: "0.0.0.0"
         STUDIA_PORTA: "8790"
       volumes:
         - /srv/studia:/data
       mem_limit: 2g
       healthcheck:
         test: ["CMD", "curl", "-fsS", "http://127.0.0.1:8790/api/saude"]
         interval: 30s
         timeout: 5s
         retries: 3
         start_period: 15s

     cloudflared:
       # Pin exact release tag instead of :latest (verify latest stable tag at deploy time)
       image: cloudflare/cloudflared:2026.x.x
       container_name: studia-tunnel
       restart: unless-stopped
       network_mode: "service:studia"
       depends_on:
         studia:
           condition: service_healthy
       command: tunnel --no-autoupdate run
       environment:
         TUNNEL_TOKEN: ${CF_TUNNEL_TOKEN}
       mem_limit: 256m
   ```
   *(Store `CF_TUNNEL_TOKEN=...` in `/srv/studia/stack/.env` with `chmod 600`, completely outside the Git repo).*

---

### Step A.3: Linux Host Setup & Hardening Runbook

1. **BIOS / Hardware Configuration:**
   - Enable **AC Power Recovery = Power On** (auto-boots after electrical outage).
   - Disable Wake-on-LAN unless needed; prefer **Ethernet** directly to the router.
   - *If the unused PC turns out to be a laptop:* configure `/etc/systemd/logind.conf` (`HandleLidSwitch=ignore`, `HandleLidSwitchExternalPower=ignore`) and enable battery charge threshold (e.g., 60–80%) if hardware/kernel supports it so 24/7 AC doesn't swell the battery.
2. **OS Installation:**
   - Install **Ubuntu Server 26.04 LTS** (minimal/headless, OpenSSH server enabled, no desktop environment).
   - Reserve a static DHCP lease for the PC's MAC address on your home router (or configure static Netplan IP).
3. **Host Configuration & Security:**
   ```bash
   # 1. Timezone & NTP
   sudo timedatectl set-timezone America/Recife
   timedatectl status

   # 2. Automatic security updates
   sudo apt update && sudo apt upgrade -y
   sudo apt install -y unattended-upgrades restic sqlite3 curl ca-certificates git
   sudo dpkg-reconfigure -plow unattended-upgrades

   # 3. Install Docker Engine + Compose plugin (official Docker apt repo)
   # ... install docker-ce, docker-ce-cli, containerd.io, docker-compose-plugin
   sudo usermod -aG docker "$USER"

   # 4. Install Tailscale for private remote admin SSH
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up

   # 5. Copy your Windows SSH public key (~/.ssh/authorized_keys), test key login, then disable passwords:
   # /etc/ssh/sshd_config.d/99-hardening.conf:
   #   PasswordAuthentication no
   #   PermitRootLogin no
   sudo systemctl reload ssh

   # 6. Firewall: deny all incoming; allow SSH over Tailscale (keep LAN SSH rule only if desired as fallback)
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   sudo ufw allow in on tailscale0 to any port 22 proto tcp
   sudo ufw enable

   # 7. Data directory owned by container UID 1000
   sudo mkdir -p /srv/studia/_estado /srv/studia/stack /var/backups/studia-staging
   sudo chown -R 1000:1000 /srv/studia
   sudo chmod 700 /srv/studia/_estado
   ```

---

### Step A.4: Safe Data Migration & Cloudflare Tunnel Cutover

1. **Freeze Windows writes & checkpoint SQLite WAL cleanly:**
   - Stop STUDIA and `cloudflared` on Windows.
   - Run a short Python one-liner on Windows to execute `PRAGMA wal_checkpoint(TRUNCATE);` on `Calculo 2/materia.db` and `Geometria Analítica/materia.db` so zero unmerged WAL frames exist.
2. **Transfer data to Linux (`/srv/studia/`):**
   - Copy `Calculo 2/` and `Geometria Analítica/` (excluding `.indice/` if desired, or keep it—backend auto-checks index validity) into `/srv/studia/`.
   - Copy `_app/.conta.toml` and `_app/.segredos.toml` into `/srv/studia/_estado/`.
   - Ensure ownership `chown -R 1000:1000 /srv/studia` and `chmod 600 /srv/studia/_estado/.conta.toml /srv/studia/_estado/.segredos.toml`.
3. **Configure Cloudflare Cache Rule (Critical Security Step):**
   - In Cloudflare Dashboard (`enzop.dev.br` → Caching → Cache Rules), create rule **"STUDIA Bypass Private Routes"**:
     - Expression: `(starts_with(http.request.uri.path, "/api/") or starts_with(http.request.uri.path, "/arquivos/"))`
     - Action: **Bypass cache** (Edge TTL / Browser TTL bypassed).
4. **Cut over Cloudflare Zero Trust Tunnel (`studia.enzop.dev.br`):**
   - Option 1 (cleanest): Create a new tunnel `studia-linux` in Cloudflare Zero Trust, put its token in `/srv/studia/stack/.env`, bring up Docker Compose on Linux, verify local health (`curl http://127.0.0.1:8790/api/saude`), then switch the public hostname `studia.enzop.dev.br` (`http://127.0.0.1:8790`) from `studia-pc` to `studia-linux` and disable/uninstall `cloudflared` on Windows.
5. **Decommission Windows local copy to prevent split-brain:**
   - On Windows, rename local `Calculo 2/` and `Geometria Analítica/` (or move into an archive folder) and stop using `abrir-remoto.bat`. Use `https://studia.enzop.dev.br` (installed PWA or browser) from Windows too.

---

### Step A.5: Automated Backups, Restore Drill & Monitoring

1. **Cloudflare R2 Bucket + Restic Initialization:**
   - Create private R2 bucket `studia-backups` in Cloudflare Dashboard + scoped R2 API token (Object Read & Write on `studia-backups` only).
   - Store R2 + Restic password env vars in `/etc/studia/backup.env` (`chmod 600`, owned by `root`).
   - Run `restic init` once against `s3:https://<CLOUDFLARE_ACCOUNT_ID>.r2.cloudflarestorage.com/studia-backups`.
2. **Nightly Backup Script (`/usr/local/sbin/studia-backup.py`):**
   - Runs as a host job via `systemd`:
     1. Clears `/var/backups/studia-staging`.
     2. Walks `/srv/studia` skipping `.indice/` and `.versoes/_upload/`: for every `*.db` (`materia.db` now, plus `_estado/sistema.db` in Phase B), opens source read-only (`mode=ro`) and runs `src.backup(dst)` into `/var/backups/studia-staging/<relative_path>`, then runs `PRAGMA quick_check` on the staged copy.
     3. Executes `restic backup /var/backups/studia-staging /srv/studia --exclude='*.db' --exclude='*.db-wal' --exclude='*.db-shm' --exclude='**/.indice/**' --exclude='**/.versoes/_upload/**' --exclude='_estado/.modelos/**'`.
     4. Executes `restic forget --prune --keep-daily 14 --keep-weekly 8 --keep-monthly 6`.
     5. Cleans staging directory and pings a Healthchecks.io "dead-man's switch" URL only if exit code is 0.
3. **`systemd` Timer (`studia-backup.timer`):**
   - Scheduled nightly at `03:30:00` (`America/Recife`) with `Persistent=true` (runs on boot if the PC was offline at 03:30).
4. **Mandatory Restore Drill (Before Declaring Phase A Done):**
   - Restore latest snapshot to `/tmp/studia-restore-test`.
   - Verify `sqlite3 <restored>/.../materia.db "PRAGMA integrity_check;"` returns `ok` on every subject DB.
   - Verify PDF file counts match `/srv/studia`.
   - Delete `/tmp/studia-restore-test`.
5. **External Monitoring:**
   - Free monitor (UptimeRobot or Healthchecks.io) checking `https://studia.enzop.dev.br/api/saude` every 5 minutes + alerting if nightly backup ping misses a 26-hour window.

### Step A.6: Phase A Verification Gate (Definition of Done)
- [ ] `curl -s https://studia.enzop.dev.br/api/saude` returns `200`, `data_local` equals Recife local date, and `fuso` reflects `-03:00` (test especially around 21:30–23:59 local time!).
- [ ] Unauthenticated `GET /api/materias` and `GET /arquivos/...` return `401`.
- [ ] Login from Android PWA & Windows Chrome sets `studia_sessao` with `HttpOnly; Secure; SameSite=Lax`.
- [ ] `GET /arquivos/<uid>/materia.db` and `GET /arquivos/<uid>/.indice/indice.db` return `404`; PDFs and AI attachments return `Cache-Control: private, no-store` and show Cloudflare `cf-cache-status: DYNAMIC` or `BYPASS`.
- [ ] Upload PDF (<95 MB), render PNG PDF page on Android, and run multimodal AI tutor turn (if Gemini key configured).
- [ ] 11 failed logins from one external client block *only* that client IP (`429`), not other IPs.
- [ ] Hard reboot / power-cycle Linux PC → within 2 minutes `https://studia.enzop.dev.br` comes back automatically with zero manual commands.
- [ ] Restic backup + restore drill passes `PRAGMA integrity_check`.

---

## 5. Phase B — Multi-User Architecture & Beta Tester Invite

**Prerequisite:** Phase A running stably on Linux with verified backups for at least a few days.

### Step B.1: Target On-Disk Data Layout & Central `sistema.db` Schema

#### On-Disk Layout (`/srv/studia` → `/data`)
```text
/srv/studia/
├── _estado/
│   ├── sistema.db               # Central auth, sessions, invites, AI ledger, audit
│   ├── .segredos.toml           # Platform Gemini API key (admin-only writable, 600)
│   ├── .conta.toml.migrado      # Preserved backup after one-shot migration
│   └── .modelos/                # Shared read-only FastEmbed models (if enabled)
└── usuarios/
    ├── <enzo_uuid>/
    │   ├── Calculo 2/
    │   │   ├── materia.db
    │   │   ├── fontes/...
    │   │   ├── anexos_ia/...
    │   │   └── .indice/
    │   ├── Geometria Analítica/
    │   └── _lixeira/
    └── <friend_uuid>/
        └── ...
```

#### `sistema.db` SQL Schema (`_app/backend/estudos/sistema/migracoes/0001_inicial.sql`)
Opened with `WAL`, `foreign_keys=ON`, `busy_timeout=5000` using a versioned migration helper analogous to `db/conexao.py`:

```sql
CREATE TABLE IF NOT EXISTS usuarios (
    id              TEXT PRIMARY KEY,              -- uuid4().hex
    usuario         TEXT NOT NULL UNIQUE,          -- ^[a-z0-9._-]{2,32}$
    nome            TEXT NOT NULL,
    hash_senha      TEXT NOT NULL,                 -- scrypt$N$r$p$salt$dk
    papel           TEXT NOT NULL CHECK (papel IN ('admin', 'usuario')),
    ativo           INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
    cota_disco_mb   INTEGER NOT NULL DEFAULT 1024,
    teto_ia_brl     REAL NOT NULL DEFAULT 10.0,
    teto_ia_rigido  INTEGER NOT NULL DEFAULT 1 CHECK (teto_ia_rigido IN (0, 1)),
    modo_ia         TEXT NOT NULL DEFAULT 'patrocinado'
                    CHECK (modo_ia IN ('patrocinado', 'propria', 'bloqueado')),
    criado_em       TEXT NOT NULL,
    atualizado_em   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessoes (
    id              TEXT PRIMARY KEY,              -- uuid4().hex
    usuario_id      TEXT NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    token_hash      TEXT NOT NULL UNIQUE,          -- sha256 hex of raw cookie token
    criada_em       TEXT NOT NULL,
    expira_em       TEXT NOT NULL,
    ultimo_uso_em   TEXT NOT NULL,
    revogada_em     TEXT,
    ip_criacao      TEXT,
    user_agent      TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessoes_usuario ON sessoes (usuario_id);
CREATE INDEX IF NOT EXISTS idx_sessoes_expira  ON sessoes (expira_em);

CREATE TABLE IF NOT EXISTS convites (
    id              TEXT PRIMARY KEY,
    token_hash      TEXT NOT NULL UNIQUE,          -- sha256 hex of invite token
    criado_por      TEXT NOT NULL REFERENCES usuarios(id),
    papel           TEXT NOT NULL DEFAULT 'usuario' CHECK (papel IN ('admin', 'usuario')),
    cota_disco_mb   INTEGER NOT NULL DEFAULT 1024,
    teto_ia_brl     REAL NOT NULL DEFAULT 10.0,
    teto_ia_rigido  INTEGER NOT NULL DEFAULT 1 CHECK (teto_ia_rigido IN (0, 1)),
    nota            TEXT,
    criado_em       TEXT NOT NULL,
    expira_em       TEXT NOT NULL,
    usado_por       TEXT REFERENCES usuarios(id),
    usado_em        TEXT
);

CREATE TABLE IF NOT EXISTS uso_ia (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id      TEXT NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    materia_uid     TEXT,
    modelo          TEXT NOT NULL,
    tokens_entrada  INTEGER NOT NULL DEFAULT 0,
    tokens_saida    INTEGER NOT NULL DEFAULT 0,
    custo_brl       REAL NOT NULL DEFAULT 0.0,
    criado_em       TEXT NOT NULL                 -- Recife ISO timestamp YYYY-MM-DDTHH:MM:SS
);
CREATE INDEX IF NOT EXISTS idx_uso_ia_usuario_data ON uso_ia (usuario_id, criado_em);

CREATE TABLE IF NOT EXISTS auditoria (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id      TEXT,
    evento          TEXT NOT NULL,                 -- login_ok, login_falha, convite_criado, convite_usado, ...
    ip              TEXT,
    detalhe_json    TEXT NOT NULL DEFAULT '{}',
    criado_em       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_auditoria_data ON auditoria (criado_em);
```

---

### Step B.2: Server Mode (`modo_servidor`), Revocable Auth & Invites

1. **Add `modo_servidor: bool = False` to `Settings` (`STUDIA_MODO_SERVIDOR=1` in Docker):**

| Behavior | `modo_servidor = False` (Local Dev / Existing Tests) | `modo_servidor = True` (Production Server) |
|---|---|---|
| Identity source | Single local user or `.conta.toml` when `acesso_remoto=True` | **Mandatory authenticated session** in `sistema.db` |
| `eh_requisicao_local()` auth bypass | Enabled (unless `acesso_remoto=True` + remote peer) | **Disabled unconditionally** — even `127.0.0.1` without proxy headers requires login |
| Open `/api/auth/registrar` | Allowed from localhost if no account yet | **Disabled (403)** — new accounts require single-use invite token |
| Workspace root | `settings.workspace` | `settings.workspace / "usuarios" / usuario.id` |
| AI ledger & cap | `conversas.total_do_mes`, `confirmado=True` allowed | `sistema.db.uso_ia`; `teto_ia_rigido=1` blocks `confirmado=True` bypass |

2. **Session Lifecycle & Security:**
   - Cookie `studia_sessao` holds 32 random URL-safe bytes; only `sha256(token)` is stored in `sessoes`.
   - `AutenticacaoMiddleware` (on `/api/*` and `/arquivos/*`, skipping `/api/saude`, `/api/auth/estado`, `/api/auth/entrar`, `/api/auth/sair`, `/api/auth/convite/*`, `/api/auth/registrar-convite`) resolves the session row (`revogada_em IS NULL AND expira_em > agora AND usuarios.ativo = 1`) and attaches `UsuarioAtual` to `request.scope.setdefault("state", {})["usuario"]`.
   - Throttle `ultimo_uso_em` writes (update only if older than 15 minutes) to avoid turning every `GET` into a SQLite write transaction.
   - `POST /api/auth/sair`: revokes current session row and clears cookie.
   - `POST /api/auth/sair-todas`: revokes all active sessions for `usuario.id`.
   - `PUT /api/auth/senha`: verifies current password, updates `hash_senha`, revokes all *other* active sessions of the user, logs audit event.

3. **Invite & Admin Flows:**
   - `GET /api/auth/convite/{token}`: returns invite metadata (`valid: bool`, `expira_em`, `nota`) without consuming it.
   - `POST /api/auth/registrar-convite`: validates `{token, usuario, nome, senha}` inside `BEGIN IMMEDIATE` transaction—checks `usado_em IS NULL AND expira_em > agora`, inserts into `usuarios`, updates `convites.usado_por`/`usado_em`, creates `/data/usuarios/<usuario_id>`, inserts session, writes audit log, sets cookie.
   - Admin routes (`Depends(exigir_admin)`, checking `usuario.papel == "admin"`):
     - `POST /api/admin/convites` (creates single-use invite URL + token, never stores raw token)
     - `GET /api/admin/convites`
     - `DELETE /api/admin/convites/{id}`
     - `GET /api/admin/usuarios` (includes monthly AI spend from `uso_ia` and live disk usage MB)
     - `PATCH /api/admin/usuarios/{id}` (`ativo`, `teto_ia_brl`, `teto_ia_rigido`, `cota_disco_mb`, `modo_ia`)
     - `POST /api/admin/usuarios/{id}/revogar-sessoes`
     - `GET /api/admin/auditoria`
   - Equivalent CLI commands (`python -m estudos admin criar-convite`, `listar-usuarios`, `revogar-sessoes`, `resetar-senha`) so Enzo can also manage everything directly over Tailscale SSH.

---

### Step B.3: Request-Scoped Workspace & Concurrency Isolation

1. **`_app/backend/estudos/api/deps.py`:**
   - Add `usuario_dep(request: Request) -> UsuarioAtual` (reads `request.state.usuario` in server mode; returns single-user synthetic object in local dev mode).
   - Add `workspace_dep(settings: Settings = Depends(obter_settings), usuario: UsuarioAtual = Depends(usuario_dep)) -> Path`:
     - If `settings.modo_servidor`: return `settings.workspace / "usuarios" / usuario.id` (created on user provisioning; raise 403/404 if missing).
     - Else: return `settings.workspace`.
   - Update `materia_dep(materia_uid: str, workspace: Path = Depends(workspace_dep)) -> MateriaRef`.
     - **Effect:** Every subject-scoped endpoint (`painel`, `hoje`, `marcacoes`, `historico`, `unidades`, `topicos`, `listas`, `cronograma`, `formulas`, `documentos`, `importacoes`, `rag`, `fontes`, `agente`, AND `GET /arquivos/{materia_uid}/{caminho:path}`) automatically resolves only within the authenticated user's own folder. Cross-user `materia_uid` requests reliably return `404`.
2. **`_app/backend/estudos/api/materias.py`:**
   - Update `listar`, `criar`, `apagar` to depend on `workspace_dep` instead of `settings.workspace`.
3. **`_app/backend/estudos/api/agente.py`:**
   - Key `_ocupadas` lock set by `(usuario.id, materia.uid, pedido.alvo, pedido.papel)` so two users querying the same subject UID name/slot never block each other.

---

### Step B.4: Hard Per-User AI Spend Cap & Accounting

1. **`_app/backend/estudos/agente/laco.py` & `api/agente.py`:**
   - Before calling Gemini:
     - If `usuario.modo_ia == "bloqueado"`: immediately yield `Saida("erro", {"motivo": "bloqueado", "detalhe": "Acesso ao assistente desativado para esta conta."})`.
     - Query `sistema.db.uso_ia` for `SUM(custo_brl)` for `usuario.id` in the current Recife calendar month (`>= YYYY-MM-01T00:00:00`).
     - Compute `estimativa`: max of recent responses by that user (fallback `_ESTIMATIVA_PADRAO`).
     - If `total_mes + estimativa > usuario.teto_ia_brl`:
       - If `usuario.teto_ia_rigido`: yield `Saida("erro", {"motivo": "teto_atingido", "total_mes": total_mes, "teto": usuario.teto_ia_brl})` and **return unconditionally** (`confirmado=True` is ignored).
       - Else (admin soft cap): keep existing `Saida("confirmar", ...)` behavior when `not confirmado`.
   - After Gemini call finishes (including partial/error responses with token usage):
     - Record usage row in `sistema.db.uso_ia` (with Recife timestamp) **and** continue writing the message row in the subject's `materia.db` as today.
   - Concurrency nuance: acquire a lightweight per-user lock around the pre-flight spend check + optional single-active-generation-per-user or accept bounded single-turn overshoot (documented explicitly: at most 1 in-flight conversation per user or bounded per-turn cost). Simplest beta rule: optionally enforce max 1 concurrent Gemini generation per non-admin user (`chave_usuario` or existing `_ocupadas`) + pre-flight check.
2. **Protect platform API key:**
   - `PUT /api/agente/chave` requires `Depends(exigir_admin)` (non-admin receives `403`).
   - `GET /api/agente/estado` returns `EstadoAgente` plus `teto_rigido: bool`, `modo_ia: str`, `pode_configurar_chave: bool` computed for the authenticated user from `sistema.db.uso_ia`.

---

### Step B.5: Disk Quotas & Subprocess Resource Hardening

1. **Per-User Disk Quota (`estudos/sistema/cotas.py`):**
   - `uso_disco_bytes(workspace_usuario: Path) -> int`: recursively sums file sizes under `workspace_usuario`, excluding `.indice/` (derived cache) and `.versoes/_upload/` (transient temp).
   - Checked before saving uploaded files in `api/importacoes.py:enviar` and `api/agente.py:anexar`.
   - If `uso_atual + tamanho_recebido > usuario.cota_disco_mb * 1024 * 1024`: clean up temp file and raise `ArquivoGrande(f"Limite de espaço da conta atingido ({uso_mb:.0f} / {cota_mb} MB).")` (HTTP 413).
2. **Calculator Subprocess Hardening (`_app/backend/estudos/agente/calculadora.py`):**
   - Bound concurrent SymPy/SciPy subprocesses with `_SEM_CALC = threading.Semaphore(2)` so simultaneous users cannot spawn unbounded Python workers.
   - Inside `_trabalho()` on POSIX (`os.name == "posix"`), apply:
     - `resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))` (512 MB virtual memory cap)
     - `resource.setrlimit(resource.RLIMIT_CPU, (6, 6))` (6s CPU time cap in addition to the 5s wall-clock join timeout)
   - Verify the existing `tests/test_agente_calculadora.py` suite passes with these limits enabled in Linux/Docker.

---

### Step B.6: Minimal Frontend Updates (Adhering to `DESIGN.md`)

1. **`src/api/tipos.ts` / `tipos.gerados.ts`:** Regenerate via `npm run tipos` so `EstadoAuth` includes `papel`, `modo_servidor` and `EstadoAgente` includes `teto_rigido`, `modo_ia`, `pode_configurar_chave`.
2. **Invite Acceptance Flow (`TelaLogin.svelte`, `src/estado/auth.svelte.ts`):**
   - Detect `?convite=<token>` query param, call `GET /api/auth/convite/{token}`, display invite registration form (username, display name, password + confirmation), submit to `POST /api/auth/registrar-convite`, then redirect to clean `/` URL and load user subjects.
3. **AI Drawer & Account Settings (`PainelIA.svelte`, `GavetaIA.svelte`, `ConfigurarConta.svelte`):**
   - Hide Gemini API key configuration when `!estado.pode_configurar_chave`.
   - When `erro` event has `motivo === "teto_atingido"`, show a calm, clear message stating monthly cap reached without offering a "confirm to override" button.
   - Add "Sair de todos os dispositivos" button calling `POST /api/auth/sair-todas` in `ConfigurarConta.svelte`.
4. **Admin Management:**
   - Launch Phase B with **CLI-first** admin tools (`docker exec -it studia python -m estudos admin ...`) so zero complex admin UI blocks inviting your friend; optionally add a minimal admin panel drawer later if needed.

---

### Step B.7: Safe One-Shot Migration to Multi-User (`migrar_para_multiusuario.py`)

Execute carefully on the Linux server:
1. Run manual Restic backup + inspect snapshot list to ensure a fresh pre-migration restore point exists.
2. Stop only the app container (`docker compose stop studia`, keeping host intact).
3. Checkpoint WAL on every `materia.db` under `/srv/studia`.
4. Run idempotent migration script inside container/Python:
   - Initializes `/data/_estado/sistema.db` with `0001_inicial.sql`.
   - Reads Enzo's existing user & `scrypt` hash from `/data/_estado/.conta.toml` and creates `usuarios` row with `papel='admin'`, `cota_disco_mb=10240` (10 GB), `teto_ia_brl=20.0`, `teto_ia_rigido=0`, `modo_ia='patrocinado'`.
   - Moves `/data/Calculo 2` and `/data/Geometria Analítica` (and `/data/_lixeira` if present) atomically (`Path.rename`) into `/data/usuarios/<enzo_uuid>/`.
   - Backfills current Recife month's existing `custo_brl` entries from Enzo's `materia.db` files into `sistema.db.uso_ia`.
   - Renames `.conta.toml` → `.conta.toml.migrado` (aborting cleanly if `sistema.db` already has users so re-runs cannot corrupt state).
5. Enable `STUDIA_MODO_SERVIDOR: "1"` in `docker-compose.yml`, build & start `studia`.
6. Log in at `https://studia.enzop.dev.br` as Enzo and verify all subjects, PDFs, lists, markings, and chat history are intact.
7. Generate single-use invite for your friend (`teto_ia_brl = 10.0`, `teto_ia_rigido = 1`, `cota_disco_mb = 1024`, expires 48h) and send him the HTTPS invite link.

---

### Step B.8: Multi-User Security & Isolation Test Suite (Definition of Done)

Automated pytest verification required before inviting the beta tester:
1. **Cross-Tenant Isolation:** User B attempting any `GET`/`POST`/`PUT`/`PATCH`/`DELETE` using User A's `materia_uid` (including `/api/materias/{uid}/*`, `/api/materias/{uid}/busca`, `/api/materias/{uid}/agente/*`, `/api/materias/{uid}/fontes/{id}/pagina/1`, `/arquivos/{uid}/*`) receives `404`.
2. **Hard AI Cap:** User with `teto_ia_rigido = 1` and `uso_ia` near `teto_ia_brl` is blocked even when sending `confirmado: true`; deleting all subjects does **not** reset monthly spend in `uso_ia`.
3. **Revocable Sessions:** `POST /api/auth/sair`, `POST /api/auth/sair-todas`, `PUT /api/auth/senha` (on other sessions), admin session revocation, and `ativo = 0` immediately cause `401` on previously valid cookies.
4. **Single-Use Invites:** Valid invite creates account + user workspace; reusing the same token returns `404`/`409`; expired invite returns `410`/`422`; open `/api/auth/registrar` returns `403` when `modo_servidor = True`.
5. **Privilege Boundaries:** Standard `usuario` receives `403` on `PUT /api/agente/chave` and every `/api/admin/*` endpoint.
6. **Zero Local Bypass in Server Mode:** `modo_servidor = True` rejects unauthenticated `/api/materias` even when `Host: 127.0.0.1` and zero proxy headers.
7. **Disk Quota:** Upload pushing user over `cota_disco_mb` fails with `413` and leaves no partial file behind.
8. **Calculator Subprocess:** `tests/test_agente_calculadora.py` passes cleanly under Linux `RLIMIT_AS` / `RLIMIT_CPU` guards.

---

## 6. Capabilities, Strengths, Weaknesses & Risk Register

### System Capabilities
- **After Phase A:** 24/7 private remote access from Android PWA, tablet, and desktop via `https://studia.enzop.dev.br`; full PDF library, exercise/study tracking, FTS5 search, PNG page viewer, and multimodal AI tutor; Recife-accurate daily plans; encrypted off-site nightly R2 backups.
- **After Phase B:** Everything in Phase A plus invite-only beta accounts, complete filesystem & SQLite per-user isolation, per-user disk quotas, non-bypassable monthly AI budgets, per-device revocable sessions, and an audit trail.

### Strengths vs. Weaknesses

| Strengths | Honest Weaknesses & Constraints |
|---|---|
| Zero recurring hosting cost (reuses idle PC + Cloudflare Tunnel + 10 GB free R2 tier) | **Home residential SLA:** Subject to home power outages and ISP drops (mitigated by BIOS auto-power-on + optional small UPS) |
| Strong tenant isolation by construction (separate directories & SQLite files per user) | **Single-worker process (`--workers 1`):** Heavy concurrent PDF uploads/PyMuPDF page renders share one Python process |
| Zero exposed home router ports (outbound Cloudflare Tunnel + WireGuard Tailscale SSH) | **Manual exchange rate & pricing config:** `cotacao_dolar` and `[agente.precos]` in `_app/config.toml` must be updated manually (note: `gemini-3.8-flash` doubles on `2027-01-01`) |
| Easy future portability: move `/srv/studia` + `docker-compose.yml` to any VPS in under an hour | **No self-service email password reset:** Beta tester must ask admin to reset/re-invite if they forget their password |
| Safe SQLite backups via online `Connection.backup()` API | **Unverified host hardware:** Old HDDs or weak Wi-Fi on the unused PC would noticeably degrade PDF/search latency |

### Risk Register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wrong UTC date after 21:00 BRT | High (if omitted) | High | Host `America/Recife` + Docker `tzdata` & `TZ=America/Recife` + `/api/saude` check |
| Cloudflare caches `/arquivos/*` images | High (default rule) | High (privacy) | `Cache-Control: private, no-store` header + Cloudflare Cache Rule bypass |
| Beta user blows through Gemini budget | Medium | Medium | Hard `teto_ia_rigido=1` cap in `sistema.db.uso_ia`, ignoring `confirmado=True` |
| Corrupt SQLite backup during write | Medium | High | Stage backups via `sqlite3.Connection.backup()` + restore drill verification |
| Disk exhaustion by large PDF uploads | Low–Medium | Medium | `limite_upload_mb = 95` + per-user `cota_disco_mb` + exclude `.indice/` from quotas |
| SymPy expression OOM-kills container | Low | Medium | Semaphore (max 2) + Linux `RLIMIT_AS=512MB` & `RLIMIT_CPU=6s` |
| Split-brain data between Windows & Linux | Medium (human) | High | Archive local Windows subject folders after Phase A cutover; always use HTTPS URL |

### Objective Triggers to Scale Beyond This Architecture
1. **Move off home PC → Rented VPS (~US$ 5–8/month):** Trigger when home power/ISP downtime becomes annoying during exam weeks or when more than ~5 daily users rely on availability. (Reuse identical Docker Compose stack.)
2. **Move off single-worker SQLite → PostgreSQL + Redis/worker queue:** Trigger only if active concurrent users exceed ~20–30 or heavy concurrent PDF indexing causes noticeable queuing.

---

## 7. Open Blocker Before Starting Phase A

Only **one input** blocks Phase A execution:
1. **Unused PC hardware specifications:**
   - **CPU & RAM** (e.g., i5 4th gen, 8 GB RAM)
   - **Storage type & capacity** (SSD vs. HDD — SSD is strongly recommended for SQLite WAL & PyMuPDF responsiveness)
   - **Form factor** (Desktop vs. Laptop — affects lid-switch & battery rules)
   - **Network connectivity** (Ethernet cable to router vs. Wi-Fi only)

*(Optional preference check before Phase A edits start: confirm whether you want the current uncommitted PWA/auth/multimodal working tree committed first as a clean checkpoint before adding the Phase A changes.)*
