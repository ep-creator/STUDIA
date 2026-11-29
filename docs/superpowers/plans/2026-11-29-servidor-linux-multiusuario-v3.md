# STUDIA — Dedicated Linux Home Server & Multi-User Architecture Plan (v3)

> **Document Metadata**
> - **Date:** 2026-11-29
> - **Revision:** `v3` (finalized blueprint incorporating `docs/revisoes/2026-11-29-review-server-plan.md`, `docs/revisoes/2026-11-29-review-server-plan-v2.md`, and follow-up refinements)
> - **Codebase Baseline:** Branch `redesenho/hoje` (base commit `401cf79` + current uncommitted PWA, remote auth, Android PNG page viewer, and multimodal AI tutor changes)
> - **Status:** **Planning only — no implementation or files modified yet**
> - **Target Domain:** `https://studia.enzop.dev.br` (Cloudflare Zero Trust Tunnel)

---

## 1. Executive Summary & v2 → v3 Changelog

This blueprint moves STUDIA off Enzo's personal Windows PC onto an unused Linux home PC running 24/7, patches an active LAN authentication bypass today, onboards one beta-tester friend cleanly via isolated container instances, and preserves the complete multi-user architecture for when a third user or self-service invites arrive.

### Phased Roadmap Overview
1. **Phase 0 — Urgent Live Security Patch (Today, on Windows):** Closes the live Wi-Fi login bypass (`eh_requisicao_local` loopback peer check) and prevents private file leaks/Cloudflare caching on `/arquivos/*` and `rag.py`. Zero dependency on the Linux PC.
2. **Phase A — Single-User Linux Server Lift-and-Shift:** Moves Enzo's setup to headless Ubuntu Server 26.04 LTS + Docker Compose + Cloudflare Tunnel (`studia.enzop.dev.br`), with `America/Recife` timezone, `uv.lock`, UID-1000 online SQLite backups to Cloudflare R2, off-server secrets, local Windows `_dev-dados/` restore testing, and target-PC calculator benchmarking.
3. **Phase B — Beta Tester via Separate Instance (Option B1, Strengthened):** Adds a second `studia-amigo` container from the same image with its own `/srv/studia-amigo` volume, subdomain, **separate Google project Gemini API key**, locked key route (`PUT /api/agente/chave` → `403`), hard non-bypassable monthly BRL cap (`teto_rigido = True`), and a persistent spend log (`estado_dir/gasto_ia.db`) immune to subject deletion/trashing.
4. **Phase C — Full Multi-User Architecture (`sistema.db`):** Triggered when onboarding user #3 or wanting invite-link signups and unified admin controls. Merges users into `/srv/studia/usuarios/<usuario_id>/` governed by `/srv/studia/_estado/sistema.db`.

### Complete Changelog (v2 → v3)

| Area | Plan v2 | Plan v3 (Adopted) | Reason |
|---|---|---|---|
| **Live security bug** | Assumed existing Windows auth only needed proxy-IP tightening | **Phase 0 urgent patch:** `eh_requisicao_local` checks `scope["client"][0]` loopback (`127.0.0.1`, `::1`, `::ffff:127.0.0.1`) | Today `--remoto` binds `0.0.0.0`; anyone on Wi-Fi can send `Host: localhost` and bypass login |
| **`/arquivos/*` protection** | Denylist blocking `.db*` and dotfiles | **Strict allowlist:** permit only `fontes/`, `conteudo/`, `figuras/`, `anexos_ia/` + `Cache-Control: private, no-store` (+ `private, no-store` on `rag.py`) | Deny-by-default guarantees any future internal file stays private; `fontes.py` already sends `private` |
| **SQLite backup exclusions** | `restic backup <staging> /srv/studia --exclude='*.db'` | **Single unified staging tree:** `rsync` non-DB files + UID-1000 `Connection.backup()` DBs into staging, then `restic backup <staging>` (no `*.db` exclude) | Restic `--exclude='*.db'` without `/` matched staging too and would have excluded every database |
| **Backup file ownership** | Host `root` script opening live `*.db` | **Container UID-1000 snapshot:** `docker compose exec -T studia python -m estudos backup --destino /data/_backup_dbs` | Stops `root` from creating root-owned `-wal`/`-shm` files when the app is stopped |
| **Container networking** | `network_mode: "service:studia"` + host loopback `ports:` | **User-defined bridge (`studia_net`, fixed subnet `172.28.0.0/24`), zero `ports:`, `cloudflared` → `http://studia:8790`, `proxies_confiaveis`** | App rebuilds no longer drop `cloudflared`; eliminates UFW bypass and loopback auth bypass |
| **Calculator limits** | Blind 512 MB `RLIMIT_AS` + default `spawn` | **`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`; measure real spawn+import time & peak VSZ in Phase A; optional Linux `forkserver`; set `RLIMIT_AS` from measurement in Phase C** | SciPy/OpenBLAS reserves >512 MB VSZ on multi-core CPUs, and cold `spawn` can eat the 5s budget on old hardware |
| **Dependency locking** | Unpinned `pyproject.toml` ranges | **Mandatory `uv.lock` (`uv sync --locked --no-dev`) + move verified-lazy `fastembed` to optional extra `embeddings`** | Guarantees server builds identical dependency versions as local tests and shrinks the Docker image |
| **Deploy, rollback & dev data** | Covered initial deploy only | **Explicit `/opt/studia-app` workflow (`studia:${GIT_SHA}`), mandatory pre-deploy backup, Windows `_dev-dados/` restore script, password-manager secrets** | Auto-running migrations (`db/migracoes`) require pre-deploy snapshots for safe rollback; gives Enzo local real-data testing |
| **Host upkeep & healthcheck** | `curl` healthcheck + generic `unattended-upgrades` | **Python `urllib.request` healthcheck (no `curl`), `Automatic-Reboot "true"` at `04:30`, LAN SSH fallback in UFW, `smartmontools` + `<15%` disk alert, `/api/saude` IANA `America/Recife` + offset** | Slimmer image, no Tailscale lockout, automatic kernel reboots after 03:30 backups, proactive disk failure warnings |
| **Docker build & Cloudflare checks** | Denylist `.dockerignore`, implicit streaming | **Allowlist `.dockerignore`, zip local subjects before A.0, add `_app/.locks.lnk` & `_dev-dados/` to `.gitignore`, verify NDJSON streaming (`no-cache, no-transform`), explicit NO to Cloudflare Access** | Stops future subjects leaking into Docker images; catches Cloudflare response buffering; avoids Access + PWA session friction |
| **Beta tester rollout** | Full `sistema.db` multi-user immediately in Phase B | **Phase B = Separate `studia-amigo` container + separate Google project Gemini key + persistent `gasto_ia.db` + `teto_rigido`; defer `sistema.db` to Phase C (user #3 / invites)** | Ships beta isolation in ~1 hour with zero cross-tenant SQL risk, separate Google billing/kill-switch, and tamper-proof spend tracking |

---

## 2. Verified Codebase & Dataset Audit

All points below were verified directly against branch `redesenho/hoje` (`401cf79` + working tree):

1. **Real Workspace Dataset (~166 MB):**
   - `Calculo 2`: ~125 MB (`fontes/` ~118 MB; largest PDF is 49 MB, Stewart vol. 2; next largest ~30 MB).
   - `Geometria Analítica`: ~41 MB.
   - All 118 DB-referenced paths match disk files cleanly (Linux case/accent safe).
   - Subject DB filename: `materia.db` (`_app/backend/estudos/workspace.py`), opened with `PRAGMA busy_timeout=5000`, `PRAGMA foreign_keys=ON`, and `PRAGMA journal_mode=WAL` (`_app/backend/estudos/db/conexao.py`).
   - Subject discovery (`workspace.py`) skips folders starting with `_` or `.` (`.indice/` is rebuildable).
2. **Live LAN Auth Bypass (`_app/backend/estudos/seguranca.py`):**
   - `eh_requisicao_local(scope)` checks `Host in {"127.0.0.1", "localhost", "::1"}` and absence of proxy headers (`x-forwarded-for`, `cf-connecting-ip`, `x-forwarded-host`), **without checking `scope.get("client")`**.
   - Meanwhile `__main__.py` with `--remoto` listens on `0.0.0.0:8790`, allowing anyone on the same LAN/Wi-Fi to bypass login with `curl -H "Host: localhost" http://<pc-ip>:8790/api/materias`.
   - Note for automated tests: Starlette/FastAPI `TestClient` sets `scope["client"]` to `("testclient", 50000)` by default unless `client=("127.0.0.1", 50000)` is passed in the test fixture. Do **not** whitelist `"testclient"` in production middleware—update local test fixtures to pass explicit loopback `client=("127.0.0.1", ...)` and add explicit LAN-peer `client=("192.168.1.50", ...)` rejection tests.
3. **`/arquivos/*` Exposure & Caching (`api/documentos.py`, `api/fontes.py`, `api/rag.py`, `cliente.ts`, `anexos.py`):**
   - `GET /arquivos/{materia_uid}/{caminho:path}` in `api/documentos.py` serves any file inside `materia.pasta` with `FileResponse(alvo)` — meaning `materia.db`, `materia.db-wal`, `.indice/indice.db`, and `.versoes/` are downloadable once authenticated, and **zero `Cache-Control` header** is sent (allowing Cloudflare Edge CDN to cache `.png`/`.jpg`/`.webp` assets).
   - Verified across `_app/frontend/src/api/cliente.ts`, `_app/backend/estudos/agente/anexos.py`, and subject folders that the frontend only legitimately loads `/arquivos/*` from four subdirectories: **`fontes/`**, **`conteudo/`**, **`figuras/`**, and **`anexos_ia/`**.
   - `api/fontes.py` already sets `Cache-Control: private, max-age=3600` on rendered PNG PDF pages (`private` stops Cloudflare CDN caching).
   - `api/rag.py` sets `_SEM_CACHE = {"Cache-Control": "no-cache"}` on exercise/question cutouts; upgrading to `private, no-store` guarantees no shared/edge caching.
4. **Mutable vs. Immutable State Under `app_dir` (`config.py`, `conta.py`, `agente/segredos.py`, `ia/embeddings.py`):**
   - `Settings.app_dir` serves both immutable build/config assets (`_app/config.toml`, `_app/frontend/dist`) and mutable runtime files (`.conta.toml`, `.segredos.toml`, `.modelos/`).
   - `conta.py` uses atomic `temp.replace(destino)` on `.conta.toml`, which fails with `OSError: [Errno 16] Device or resource busy` on Linux if `.conta.toml` were single-file bind-mounted in Docker.
   - `ia/embeddings.py` already imports `fastembed` lazily inside `FastEmbed.__init__()`, so moving `fastembed>=0.5` to an optional dependency extra (`embeddings`) works without breaking imports or tests when `embeddings = false`.
5. **AI Spend Tracking & Caps (`agente/conversas.py`, `agente/laco.py`, `api/agente.py`):**
   - `conversas.total_do_mes` queries `SELECT sum(custo_brl) FROM mensagem` across active subject `materia.db` files in `workspace`, skipping `_lixeira/` and deleted subjects—so moving a subject to trash or deleting it erases that month's tracked spend!
   - `laco.py` checks `if not confirmado:`, letting any client pass `confirmado: true` to bypass `teto_mensal_brl`.
   - `PUT /api/agente/chave` allows overwriting `.segredos.toml` cleanly, while `GET /api/agente/estado` never returns the key itself (`chave_configurada` bool only).
6. **Single-Worker Constraints & Timezone Sensitivity:**
   - Process-local locks (`_limitador` in `api/auth.py`, `_ocupadas` in `api/agente.py`, `_travas`/`_pendentes` in `rag/indexador.py`) require **`--workers 1`**.
   - 24+ `date.today()` / `datetime.now()` calls assume host/container local time is **Recife (`America/Recife`, UTC-03:00)**.
   - `calculadora.py` cold-spawns Python and imports `sympy`/`scipy` inside a 5s timeout, with OpenBLAS potentially reserving >512 MB virtual memory across multiple cores.

---

## 3. Architectural Decisions, Rationale ("Why"), and Trade-Offs ("What-If")

1. **Four-stage delivery (`Phase 0 → A → B → C`):** Fix the live LAN hole immediately (`Phase 0`), establish a rock-solid single-user Linux server + backups (`Phase A`), launch 1 beta tester via an isolated container (`Phase B`), and reserve full `sistema.db` refactoring for user #3 or invite sign-ups (`Phase C`). Avoids big-bang failures while delivering full beta isolation in ~1 hour once Phase A is live.
2. **User-defined Docker bridge network (`172.28.0.0/24`) + zero `ports:` + `proxies_confiaveis`:** Replacing `network_mode: "service:studia"` means `docker compose up -d --build studia` updates the app in seconds without tearing down `cloudflared`. Removing host `ports:` eliminates Docker's UFW bypass and eliminates host-loopback auth bypasses; `proxies_confiaveis` restricts forwarded-header trust strictly to the known Docker tunnel subnet (or `127.0.0.1,::1` on Windows/local).
3. **Ubuntu Server 26.04 LTS + Tailscale + UFW with LAN fallback + `unattended-upgrades` (04:30 reboot) + `smartmontools`:** Headless LTS gives security patches through 2031 with minimal RAM usage, zero open internet ports, unattended kernel reboots scheduled safely after the 03:30 backup, fallback LAN SSH if Tailscale ever glitches, and SMART/disk-full alerts before an old disk dies silently.
4. **No Cloudflare Access in front of the app:** For 1–2 users, STUDIA's `scrypt` login + per-IP rate limiting + hardened loopback/proxy checks are sufficient. Adding Cloudflare Access breaks background PWA `fetch()`/sync calls silently when the Access JWT expires until a full-page reload occurs.
5. **Instance-per-user (`studia-amigo`) + separate Google project Gemini key + persistent `gasto_ia.db`:** Gives true OS/RAM/lock isolation for 1 beta tester with ~200–400 MB extra RAM overhead, keeps billing/rate-limits/revocation completely separate in Google Cloud Console, and ensures trashing a subject cannot reset anyone's monthly AI budget.
6. **Container UID-1000 SQLite backup + unified staging tree → Restic → Cloudflare R2:** Running `Connection.backup()` via `docker compose exec -T studia` guarantees UID-1000 ownership (zero root-owned `-wal`/`-shm` lockouts), while staging into one directory before `restic backup` guarantees DBs are never excluded by wildcards. Restoring onto Windows `_dev-dados/` proves cross-machine disaster recovery while giving Enzo real-data local testing.
7. **Measurement-driven calculator safeguards (`OPENBLAS_NUM_THREADS=1`, benchmark first):** Setting `OPENBLAS_NUM_THREADS=1` prevents multi-core virtual memory bloat, and benchmarking spawn + import + VSZ directly on the target Linux PC in Phase A prevents shipping broken `RLIMIT_AS` caps or 5s timeouts that fail on older CPUs/HDDs.

---

## 4. Phase 0 — Urgent Live Security Patch (Windows Setup Today)

**Goal:** Close today's LAN login bypass and `/arquivos/*` leak/caching risk on your live Windows tunnel immediately, before touching Linux or containers.

### 4.1 Code Changes

1. **`_app/backend/estudos/seguranca.py`:**
   - Add loopback helper:
     ```python
     def _eh_loopback(ip_bruto: str | None) -> bool:
         if not ip_bruto:
             return False
         try:
             ip = ipaddress.ip_address(ip_bruto.split("%", 1)[0])
         except ValueError:
             return False
         if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
             return ip.ipv4_mapped.is_loopback
         return ip.is_loopback
     ```
   - Update `eh_requisicao_local(scope)`:
     - Check `client = scope.get("client")` → require `bool(client and _eh_loopback(client[0]))`.
     - Keep existing checks: `_host_sem_porta(cabecalho(scope, b"host")) in HOSTS_LOCAIS` and `not any(cabecalho(scope, h) for h in _CABECALHOS_PROXY)`.
     - **Why Windows `cloudflared` keeps requiring login:** `cloudflared` connects from `127.0.0.1`, *but* attaches `CF-Connecting-IP` / `X-Forwarded-For` and forwards `Host: studia.enzop.dev.br`, so `eh_requisicao_local` evaluates to `False` and enforces cookie auth.

2. **`_app/backend/estudos/api/documentos.py`:**
   - Define allowlisted public subject folders:
     ```python
     _PASTAS_ARQUIVOS = frozenset({"fontes", "conteudo", "figuras", "anexos_ia"})
     ```
   - In `GET /arquivos/{materia_uid}/{caminho:path}` (`arquivo()`):
     - Resolve `alvo = caminho_seguro(materia.pasta, caminho)`.
     - Compute `rel = alvo.relative_to(materia.pasta.resolve())`.
     - Require `len(rel.parts) >= 2 and rel.parts[0] in _PASTAS_ARQUIVOS`; otherwise `raise NaoEncontrado(f"Arquivo não encontrado: {caminho}")`.
     - Return `FileResponse(alvo, headers={"Cache-Control": "private, no-store"})`.

3. **`_app/backend/estudos/api/rag.py`:**
   - Update `_SEM_CACHE = {"Cache-Control": "private, no-store"}` (prevents shared/CDN caching of book/list cutout PNGs).

### 4.2 Cloudflare Dashboard Rule (Recommended Immediately)
In Cloudflare Dashboard (`enzop.dev.br` → Caching → Cache Rules), add **"STUDIA Bypass Private Routes"**:
- **When incoming requests match:** `(starts_with(http.request.uri.path, "/api/") or starts_with(http.request.uri.path, "/arquivos/"))`
- **Action:** Bypass cache.

### 4.3 Phase 0 Regression Tests (`test_auth_api.py`, `test_seguranca.py`, new or extended tests)
- Update `_cliente` in `test_auth_api.py` (and any TestClient fixture hitting auth under `acesso_remoto=True`) to pass explicit `client=("127.0.0.1", 50000)`.
- Verify all existing tests pass, plus add explicit tests:
  1. `client=("192.168.1.50", 50000)` + `Host: localhost` + no proxy headers under `acesso_remoto=True` → **`401`**.
  2. `client=("127.0.0.1", 50000)` and `client=("::ffff:127.0.0.1", 50000)` + `Host: localhost` + no proxy headers → **`200`**.
  3. `client=("127.0.0.1", 50000)` + `Host: studia.enzop.dev.br` + `CF-Connecting-IP: 198.51.100.1` (simulating live Windows `cloudflared`) → **`401`** without session cookie.
  4. `GET /arquivos/{uid}/materia.db`, `/arquivos/{uid}/materia.db-wal`, `/arquivos/{uid}/.indice/indice.db`, `/arquivos/{uid}/outro/x.txt` → **`404`**.
  5. `GET /arquivos/{uid}/fontes/...`, `anexos_ia/...`, `conteudo/...`, `figuras/...` → **`200`** with `Cache-Control: private, no-store`.
  6. `rag.py` cutout responses carry `Cache-Control: private, no-store`.

---

## 5. Phase A — Single-User Linux Server Lift-and-Shift

### Step A.0: Safety Zip, `.gitignore`, `uv.lock`, Clean Commit
1. **Before touching Git or branches:** create a `.zip` archive of `Calculo 2/` and `Geometria Analítica/` on a separate drive or backup folder outside the repo.
2. **Update `.gitignore`:** add `_app/.locks.lnk` and `_dev-dados/`.
3. **Lock dependencies & optimize optional extra:**
   - In `_app/backend/pyproject.toml`, move `"fastembed>=0.5"` from `[project].dependencies` to `[project.optional-dependencies] embeddings = ["fastembed>=0.5"]` (`Embeddings.__init__` in `ia/embeddings.py` already imports `fastembed` lazily; keeps `onnxruntime` out of the server container while `embeddings = false`).
   - Run `uv lock` inside `_app/backend` to generate `_app/backend/uv.lock` and commit it.
4. **Baseline gate & commit:**
   - Run `uv run pytest` in `_app/backend` and `npm run check`, `npm test`, `npm run build` in `_app/frontend`.
   - Commit cleanly on `redesenho/hoje` (zero secrets, zero subject data, zero `.locks.lnk`).

### Step A.1: Pre-Deploy Backend Hygiene

1. **`_app/backend/estudos/config.py`, `_app/config.toml`, `_app/backend/estudos/__main__.py`:**
   - Add fields to `Settings`:
     - `estado_dir: Path` (defaults to `app_dir` if not specified, preserving 100% local compatibility).
     - `proxies_confiaveis: tuple[str, ...] = ("127.0.0.1/32", "::1/128")`
     - `limite_upload_mb: int = 95` (update both `config.py` and `_app/config.toml`, down from `200`).
     - `teto_rigido: bool = False` (enables hard non-bypassable monthly AI cap for Phase B).
     - `chave_bloqueada: bool = False` (locks Gemini key configuration for Phase B).
   - Configuration load precedence in `carregar_settings()`:
     1. `_app/config.toml` (base defaults in image)
     2. Optional `estado_dir / "config.toml"` overlay (instance-specific overrides on `/srv/studia/_estado/config.toml` or `/srv/studia-amigo/_estado/config.toml`, e.g., `teto_mensal_brl = 10`)
     3. Environment variables:
        - `STUDIA_WORKSPACE`, `STUDIA_ESTADO_DIR`
        - `STUDIA_HOST`, `STUDIA_PORTA`, `STUDIA_ACESSO_REMOTO`
        - `STUDIA_HOSTS_PERMITIDOS` (comma-separated)
        - `STUDIA_PROXIES_CONFIAVEIS` (comma-separated IPs/CIDRs, e.g., `172.28.0.0/24`)
        - `STUDIA_LIMITE_UPLOAD_MB`
        - `STUDIA_TETO_RIGIDO`, `STUDIA_CHAVE_BLOQUEADA`
     4. CLI arguments (`--workspace`, `--estado`, `--host`, `--porta`, `--remoto`).
   - Point mutable state callers from `settings.app_dir` to `settings.estado_dir`:
     - `api/auth.py` & `seguranca.py` (`.conta.toml`)
     - `api/agente.py` & `agente/segredos.py` (`.segredos.toml`, plus env fallback `STUDIA_GEMINI_API_KEY` taking precedence over `.segredos.toml` when set)
     - `ia/embeddings.py` (`Path(settings.estado_dir) / ".modelos"`)
     - `__main__.py` (`--criar-conta`).

2. **Configurable Trusted Proxy Check (`_app/backend/estudos/api/auth.py`):**
   - Helper `_peer_confiavel(request: Request, settings: Settings) -> bool`: parses `request.client.host` (unwrapping IPv4-mapped IPv6 `::ffff:...`) and checks membership against parsed `ipaddress.ip_network` entries in `settings.proxies_confiaveis`.
   - Use `_peer_confiavel(request, settings)` in both `_ip_cliente()` (`CF-Connecting-IP` → `X-Forwarded-For`) and `_eh_https()` (`X-Forwarded-Proto`). When untrusted, ignore forwarded headers and use `request.client.host` / `request.url.scheme`.

3. **Health & Timezone Endpoint (`_app/backend/estudos/api/saude.py`, `main.py`, `seguranca.py`):**
   - Add unauthenticated `GET /api/saude` (added to public routes in `AutenticacaoMiddleware`):
     ```python
     agora = datetime.datetime.now().astimezone()
     return {
         "status": "ok",
         "data_local": agora.date().isoformat(),
         "hora_local": agora.isoformat(timespec="seconds"),
         "fuso": os.environ.get("TZ") or (agora.tzname() or "local"),
         "offset": agora.strftime("%z"),
     }
     ```
   - Unit test compares `/api/saude` `data_local` against `datetime.now(ZoneInfo("America/Recife")).date()` (works at any hour of the day when `TZ=America/Recife`).

4. **Streaming & Spend-Log Resilience (`agente/gasto.py`, `agente/conversas.py`, `agente/laco.py`, `api/agente.py`):**
   - **NDJSON streaming headers:** in `api/agente.py:mensagem()`, set `headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}` on `StreamingResponse` so Cloudflare does not buffer or gzip-delay streamed chunks.
   - **Persistent spend log (`estado_dir / "gasto_ia.db"`):**
     - Small WAL SQLite DB with table `uso_ia (id INTEGER PRIMARY KEY AUTOINCREMENT, materia_uid TEXT, modelo TEXT NOT NULL, tokens_entrada INTEGER NOT NULL, tokens_saida INTEGER NOT NULL, custo_brl REAL NOT NULL, criado_em TEXT NOT NULL)` and index `(criado_em)`.
     - On first open in an existing workspace, if `uso_ia` is empty, backfill current month's spend from active subjects in `workspace` once.
     - Every Gemini call (including partial failures with `Uso` tokens) writes to `gasto_ia.db` in addition to the subject's `mensagem` row.
     - `total_do_mes` and `estimativa` read from `gasto_ia.db` (if present/enabled via `estado_dir`), making deleting or trashing a subject unable to erase monthly spend.
   - **Hard cap & locked key (`laco.py`, `api/agente.py`, `respostas.py`):**
     - If `settings.teto_rigido` is True and `total + estimativa > settings.teto_mensal_brl`, `responder()` ignores `confirmado=True` and yields `Saida("erro", {"motivo": "teto_atingido", "total_mes": total, "teto": settings.teto_mensal_brl})`.
     - If `settings.chave_bloqueada` is True, `PUT /api/agente/chave` returns HTTP `403`, and `GET /api/agente/estado` includes `chave_bloqueada: bool` and `teto_rigido: bool` (so frontend hides the API key editor and override prompt cleanly).

5. **Safe UID-1000 Database Backup Subcommand (`estudos/backup.py`, `__main__.py`):**
   - Add `python -m estudos backup [--workspace PATH] [--estado PATH] --destino <dir>`:
     - Runs inside the container as UID 1000 (the same user owning the live databases).
     - Clears and populates `<destino>` preserving relative hierarchy:
       - Copies `estado_dir/*.db` (e.g., `gasto_ia.db`, and `sistema.db` in Phase C) via `sqlite3.Connection.backup()` into `<destino>/_estado/`.
       - Walks `workspace` for each subject folder (skipping `_lixeira`, `_backup_dbs`, dotfiles) and copies `materia.db` via `sqlite3.Connection.backup()` into `<destino>/<subject>/materia.db`.
       - Runs `PRAGMA quick_check;` on every destination DB copy and fails non-zero if any check does not return `ok`.

---

### Step A.2: Container Packaging

1. **Allowlist `.dockerignore` (root):**
   ```gitignore
   *
   !_app/config.toml
   !_app/backend/pyproject.toml
   !_app/backend/uv.lock
   !_app/backend/estudos/
   !_app/backend/estudos/**
   !_app/frontend/package.json
   !_app/frontend/package-lock.json
   !_app/frontend/index.html
   !_app/frontend/tsconfig*.json
   !_app/frontend/vite.config.*
   !_app/frontend/svelte.config.*
   !_app/frontend/public/
   !_app/frontend/public/**
   !_app/frontend/src/
   !_app/frontend/src/**
   ```
   *(Future subjects, `.env`, `_dev-dados/`, `.conta.toml`, and `.segredos.toml` can never accidentally leak into the image.)*

2. **Multi-Stage `Dockerfile` (root):**
   - **Stage 1 (`node:22-slim`):** `npm ci` + `npm run build` in `/build/_app/frontend` → outputs `dist/`.
   - **Stage 2 (`python:3.13-slim`):**
     - Copy `uv` binary from pinned `ghcr.io/astral-sh/uv:<pinned-version>`.
     - Install only `tzdata` via `apt-get` (no `curl`, no build compilers needed if wheels exist; verify wheel compatibility during A.2 test build).
     - Configure `/etc/localtime` and `/etc/timezone` for `America/Recife`.
     - Create UID/GID `1000` user `studia`.
     - Copy `_app/backend/pyproject.toml`, `_app/backend/uv.lock`, `_app/backend/estudos/`; install locked environment via `uv sync --locked --no-dev --no-editable` (or `--no-cache` venv on `/app/.venv`).
     - Copy `_app/config.toml` → `/app/_app/config.toml` and Stage 1 `dist/` → `/app/_app/frontend/dist`.
     - Set environment:
       ```dockerfile
       ENV TZ=America/Recife \
           PYTHONUNBUFFERED=1 \
           OPENBLAS_NUM_THREADS=1 \
           OMP_NUM_THREADS=1 \
           PATH="/app/.venv/bin:$PATH"
       ```
     - `USER 1000:1000`, `WORKDIR /data`.
     - `CMD ["python", "-m", "estudos", "--sem-navegador", "--remoto", "--host", "0.0.0.0", "--porta", "8790"]` (runs uvicorn single-worker).

3. **`docker-compose.yml` (stored at `/opt/studia-app/docker-compose.yml`, reading `/srv/studia/stack/.env`):**
   ```yaml
   networks:
     studia_net:
       driver: bridge
       ipam:
         config:
           - subnet: 172.28.0.0/24

   services:
     studia:
       image: studia:${GIT_SHA:-local}
       build: .
       container_name: studia
       restart: unless-stopped
       init: true
       networks:
         - studia_net
       # No ports: published to host! Reached strictly via cloudflared on studia_net.
       environment:
         TZ: America/Recife
         STUDIA_WORKSPACE: /data
         STUDIA_ESTADO_DIR: /data/_estado
         STUDIA_ACESSO_REMOTO: "1"
         STUDIA_HOST: "0.0.0.0"
         STUDIA_PORTA: "8790"
         STUDIA_PROXIES_CONFIAVEIS: "172.28.0.0/24"
       volumes:
         - /srv/studia:/data
       mem_limit: 2g   # adjust once PC RAM specs are known
       healthcheck:
         test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/api/saude', timeout=3)"]
         interval: 30s
         timeout: 5s
         retries: 3
         start_period: 15s

     cloudflared:
       image: cloudflare/cloudflared:2026.x.x   # pin exact stable release tag at deploy time
       container_name: studia-tunnel
       restart: unless-stopped
       networks:
         - studia_net
       depends_on:
         studia:
           condition: service_healthy
       command: tunnel --no-autoupdate run
       environment:
         TUNNEL_TOKEN: ${CF_TUNNEL_TOKEN}
       mem_limit: 256m
   ```
   *(Cloudflare Zero Trust routes `studia.enzop.dev.br` → `http://studia:8790`.)*

---

### Step A.3: Linux Host Setup, Hardening & Upkeep

1. **BIOS / Hardware:** Enable `AC Power Recovery = Power On`; wire via Ethernet if possible. If laptop: configure `/etc/systemd/logind.conf` (`HandleLidSwitch=ignore`, `HandleLidSwitchExternalPower=ignore`) and enable battery charge threshold if supported.
2. **OS:** Install **Ubuntu Server 26.04 LTS** (headless, OpenSSH enabled) with a static DHCP reservation on your router.
3. **Time, Packages, Docker, Tailscale & Hardening:**
   ```bash
   sudo timedatectl set-timezone America/Recife
   sudo apt update && sudo apt upgrade -y
   sudo apt install -y unattended-upgrades restic rsync sqlite3 smartmontools ca-certificates git
   ```
   - **Unattended upgrades + 04:30 kernel reboot:**
     Configure `/etc/apt/apt.conf.d/50unattended-upgrades`:
     - `Unattended-Upgrade::Automatic-Reboot "true";`
     - `Unattended-Upgrade::Automatic-Reboot-Time "04:30";` (1 hour after the 03:30 nightly backup).
   - **SMART & Disk Free Space Monitoring:**
     - Enable `smartd` (`smartmontools`) to email/alert or log critical SMART errors (`DEVICESCAN -a -m root ...` or webhook alert wrapper).
     - Add a lightweight check in the nightly backup/maintenance timer failing/alerting on Healthchecks.io if `/srv/studia` filesystem free space drops below `15%`.
   - **Docker Engine + Compose plugin** (official Docker repository).
   - **Tailscale + SSH + UFW:**
     - Install Tailscale (`sudo tailscale up`).
     - Copy Windows SSH public key to `~/.ssh/authorized_keys`, verify SSH login works, then set `PasswordAuthentication no` and `PermitRootLogin no` in `/etc/ssh/sshd_config.d/99-hardening.conf`.
     - Configure UFW with Tailscale primary **and** home LAN fallback (prevents lockout if Tailscale goes down):
       ```bash
       sudo ufw default deny incoming
       sudo ufw default allow outgoing
       sudo ufw allow in on tailscale0 to any port 22 proto tcp
       sudo ufw allow from 192.168.0.0/16 to any port 22 proto tcp   # tighten to exact router /24 subnet
       sudo ufw enable
       ```
4. **Directories:**
   - `/opt/studia-app` (git clone, owned by your admin user)
   - `/srv/studia/_estado` (owned by `1000:1000`, `chmod 700 /srv/studia/_estado`)
   - `/etc/studia/` (root-owned `0700` holding `backup.env` and `stack.env` with `chmod 600`)
   - `/var/backups/studia-staging/` (staging directory for nightly Restic backup)

---

### Step A.4: Data Migration, Tunnel Cutover & Target-PC Calculator Benchmark

1. **Migrate data cleanly:**
   - Stop Windows STUDIA & `cloudflared`; checkpoint WAL (`PRAGMA wal_checkpoint(TRUNCATE);`) on `Calculo 2/materia.db` and `Geometria Analítica/materia.db`.
   - Copy subjects → `/srv/studia/` and `.conta.toml`, `.segredos.toml` → `/srv/studia/_estado/`.
   - Fix ownership & permissions: `chown -R 1000:1000 /srv/studia`, `chmod 600 /srv/studia/_estado/.conta.toml /srv/studia/_estado/.segredos.toml`.
2. **Start Docker Compose & Cut Over Tunnel:**
   - Build image tagged with current Git SHA (`GIT_SHA=$(git rev-parse --short HEAD)`) and bring up `studia` + `cloudflared` (`--env-file /etc/studia/stack.env`).
   - Point `studia.enzop.dev.br` in Cloudflare Zero Trust (`studia-linux` tunnel) to **`http://studia:8790`**, verify live access, then uninstall/disable Windows `cloudflared`.
   - Archive/rename local Windows subject folders so you never edit stale local files; use `https://studia.enzop.dev.br` from Windows too.
3. **Measure Calculator Performance on the Real Linux PC:**
   - Run a short diagnostic inside the running `studia` container measuring:
     1. Cold `spawn` + `sympy` + `scipy.integrate` import time + simple integral wall time.
     2. Peak virtual memory (VSZ) and RSS of the worker process with `OPENBLAS_NUM_THREADS=1`.
   - **Follow-up tuning based on measurement:**
     - If cold start exceeds ~1.5 s (eating too much of `_TEMPO_SIMBOLICO_S = 5`s), switch `_em_process` on Linux (`os.name == "posix"`) to `multiprocessing.get_context("forkserver")` with `contexto.set_forkserver_preload(["sympy", "scipy.integrate"])`.
     - Record measured peak VSZ so Phase C sets `RLIMIT_AS` safely (e.g., `max(measured_vsz * 1.5, ...)`), never guessing 512 MB.

---

### Step A.5: Deploy/Rollback Workflow, Backups, Off-Server Secrets & Dev Restore

1. **Store Off-Server Secrets FIRST (Mandatory Before First Backup):**
   - Save the **Restic repository password** and **Cloudflare R2 API keys** in your password manager (and/or encrypted off-machine copy). Without these, R2 backups are unrecoverable if the Linux PC's disk dies.

2. **Nightly Backup Pipeline (`/usr/local/sbin/studia-backup.sh` + `studia-backup.timer` at `03:30`):**
   For each active instance (`studia` → `/srv/studia`; later also `studia-amigo` → `/srv/studia-amigo`):
   1. **UID-1000 DB Snapshot inside container:**
      `docker compose --env-file /etc/studia/stack.env -f /opt/studia-app/docker-compose.yml exec -T studia python -m estudos backup --destino /data/_backup_dbs`
      *(Safely snapshots `materia.db`, `gasto_ia.db`, and later `sistema.db` via `Connection.backup()` as UID 1000 — zero root locks.)*
   2. **Build one unified staging tree on host:**
      ```bash
      rsync -a --delete \
        --exclude='*.db' --exclude='*.db-wal' --exclude='*.db-shm' \
        --exclude='/_backup_dbs/' --exclude='**/.indice/' \
        --exclude='**/.versoes/_upload/' --exclude='/_estado/.modelos/' \
        /srv/studia/ /var/backups/studia-staging/studia/
      rsync -a /srv/studia/_backup_dbs/ /var/backups/studia-staging/studia/
      ```
   3. **Snapshot to Cloudflare R2 (NO `*.db` exclude!):**
      ```bash
      restic backup /var/backups/studia-staging
      restic forget --prune --keep-daily 14 --keep-weekly 8 --keep-monthly 6
      ```
   4. **Disk free check + cleanup + dead-man's switch:**
      - Clean `/srv/studia/_backup_dbs` and `/var/backups/studia-staging`.
      - Check `df` free percentage on `/srv/studia` >= 15%.
      - Ping Healthchecks.io only if every step above succeeded cleanly.

3. **Standard Update & Rollback Runbook (`/opt/studia-app/scripts/deploy.sh`):**
   - **Update:**
     1. Run `sudo /usr/local/sbin/studia-backup.sh` first (mandatory because `db/migracoes` auto-run on subject open!).
     2. `cd /opt/studia-app && git pull --ff-only`
     3. `export GIT_SHA=$(git rev-parse --short HEAD)`
     4. `docker compose --env-file /etc/studia/stack.env build studia`
     5. `docker compose --env-file /etc/studia/stack.env up -d --no-deps studia` *(tunnel container stays untouched)*
     6. Wait up to 30s and confirm healthy (`docker compose exec -T studia python -c ...`).
   - **Rollback:**
     - *If no new SQLite migration touched the DBs:* `GIT_SHA=<prev_sha> docker compose --env-file /etc/studia/stack.env up -d --no-deps studia` (uses the previously built tagged image).
     - *If a SQLite migration already modified DB schema:* stop `studia`, restore the pre-deploy Restic snapshot into `/srv/studia`, then start `GIT_SHA=<prev_sha> docker compose up -d --no-deps studia`.

4. **Windows Local Dev Workflow (`scripts/restaurar-dev-local.ps1`):**
   - One-command script on Windows using `restic` + password/R2 creds from your password manager/local `.env` to restore the latest R2 snapshot into gitignored `_dev-dados/` and run `PRAGMA integrity_check` on every `.db`.
   - Run `python -m estudos --workspace ../../_dev-dados` locally when iterating on UI changes with real subjects.
   - `_dev-dados/` is strictly read-only/throwaway — **never pushed back to Linux**.
   - Running this script during Phase A doubles as a full cross-machine disaster recovery drill.

### Step A.6: Phase A Verification Gate (Definition of Done)
- [ ] `GET https://studia.enzop.dev.br/api/saude` returns `200`, `fuso: "America/Recife"`, and `data_local` matching `datetime.now(ZoneInfo("America/Recife")).date()`.
- [ ] `docker compose up -d --build --no-deps studia` finishes cleanly and the site responds within 30 seconds **without restarting `cloudflared`**.
- [ ] `docker kill studia` triggers automatic recovery via `restart: unless-stopped`.
- [ ] Unauthenticated `/api/*` and `/arquivos/*` return `401`; `/arquivos/{uid}/materia.db` and `.indice/indice.db` return `404`; PDFs/images return `Cache-Control: private, no-store` and Cloudflare bypasses cache.
- [ ] AI tutor reply streams gradually (token/chunk by chunk) on Android mobile over Cloudflare (`no-cache, no-transform` active if needed).
- [ ] Deleting/trashing a dummy test subject leaves its recorded `custo_brl` intact in `estado_dir/gasto_ia.db`.
- [ ] Calculator spawn time & peak VSZ measured and documented on the real Linux PC.
- [ ] Hard reboot of the Linux PC brings STUDIA back online automatically within 2 minutes.
- [ ] Nightly Restic backup finishes, includes `materia.db` + `gasto_ia.db`, and restores cleanly to Windows `_dev-dados/` with all DBs passing `PRAGMA integrity_check = ok`.
- [ ] Uptime monitor + nightly backup dead-man's switch active; Restic password + R2 keys saved in password manager.

---

## 6. Phase B — Beta Tester via Isolated Instance (Option B1, Strengthened)

**Goal:** Onboard 1 beta-tester friend safely in ~1 hour on top of the stable Phase A server, with OS-level process/filesystem isolation and zero multi-tenant SQL risk.

### 6.1 Separate Google Cloud Project & Gemini API Key
1. In Google AI Studio / Google Cloud Console, create a **separate project** for the beta tester and generate a dedicated API key (`FRIEND_GEMINI_API_KEY`).
   - Gives independent quota/spend graphs in Google Console.
   - Allows disabling/revoking the friend's key without interrupting Enzo's studies.
   - Isolates blast radius if the key is ever rotated or exhausted.

### 6.2 Container & Config Setup (`studia-amigo`)
1. Host directory & config on Linux:
   ```bash
   sudo mkdir -p /srv/studia-amigo/_estado
   sudo chown -R 1000:1000 /srv/studia-amigo
   sudo chmod 700 /srv/studia-amigo/_estado
   ```
   Create `/srv/studia-amigo/_estado/config.toml`:
   ```toml
   [agente]
   teto_mensal_brl = 10
   ```
2. Add `FRIEND_GEMINI_API_KEY=...` to `/etc/studia/stack.env` (`chmod 600`).
3. Add second service `studia-amigo` to `docker-compose.yml` sharing the exact `studia:${GIT_SHA}` image and `studia_net` bridge:
   ```yaml
   studia-amigo:
     image: studia:${GIT_SHA:-local}
     container_name: studia-amigo
     restart: unless-stopped
     init: true
     networks:
       - studia_net
     environment:
       TZ: America/Recife
       STUDIA_WORKSPACE: /data
       STUDIA_ESTADO_DIR: /data/_estado
       STUDIA_ACESSO_REMOTO: "1"
       STUDIA_HOST: "0.0.0.0"
       STUDIA_PORTA: "8790"
       STUDIA_PROXIES_CONFIAVEIS: "172.28.0.0/24"
       STUDIA_HOSTS_PERMITIDOS: "amigo.enzop.dev.br"
       STUDIA_TETO_RIGIDO: "1"
       STUDIA_CHAVE_BLOQUEADA: "1"
       STUDIA_GEMINI_API_KEY: ${FRIEND_GEMINI_API_KEY}
     volumes:
       - /srv/studia-amigo:/data
     mem_limit: 1g
     healthcheck:
       test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/api/saude', timeout=3)"]
       interval: 30s
       timeout: 5s
       retries: 3
       start_period: 15s
   ```
4. Add Cloudflare Zero Trust public hostname route `amigo.enzop.dev.br` → `http://studia-amigo:8790` (covered automatically by the existing `/api/` + `/arquivos/` Cache Rule on `enzop.dev.br`).
5. Create the friend's initial account via CLI:
   `docker compose --env-file /etc/studia/stack.env exec -it studia-amigo python -m estudos --criar-conta`
   *(He can change his password anytime from settings via `PUT /api/auth/senha`.)*
6. Extend `/usr/local/sbin/studia-backup.sh` to snapshot both `studia` (`/srv/studia`) and `studia-amigo` (`/srv/studia-amigo`) into `/var/backups/studia-staging/{studia,studia-amigo}` inside the same nightly Restic snapshot.

### 6.3 Phase B Frontend & Security Polish
- `PainelIA.svelte` / `GavetaIA.svelte`:
  - Read `chave_bloqueada` and `teto_rigido` from `GET /api/agente/estado`: hide the API key input when `chave_bloqueada === true`, and show a clean hard-limit message without a "confirmar para continuar" button on `erro.motivo === "teto_atingido"`.
- Revoking the friend's access:
  - Temporary lock / session wipe: remove/rotate `segredo_sessao` or change/disable user in `/srv/studia-amigo/_estado/.conta.toml` and restart `studia-amigo` (zero impact on Enzo).

### 6.4 Phase B Verification Gate
- [ ] `PUT https://amigo.enzop.dev.br/api/agente/chave` returns `403` and frontend hides the key configuration field.
- [ ] Attempting to pass `confirmado: true` when `total_mes + estimativa > 10.0` is rejected (`motivo: "teto_atingido"`).
- [ ] Moving/deleting a subject in `studia-amigo` does **not** reduce `total_mes` returned by `GET /api/agente/estado`.
- [ ] Enzo's subjects, `.conta.toml`, `.segredos.toml`, `_ocupadas`, and `LimitadorLogin` are completely unaffected by traffic on `studia-amigo`.
- [ ] Nightly Restic backup captures `/srv/studia-amigo` DBs and files.

---

## 7. Phase C — Full Multi-User Architecture (Triggered at User #3 or Self-Service Invites)

Phase C promotes STUDIA into a single-deployment multi-tenant service **only when needed** (a third user joins, RAM constraints make per-user containers impractical, or invite-link self-onboarding is wanted).

### 7.1 Target Design (Preserved from Plan v2, Reconciled with v3)
- **Central `/srv/studia/_estado/sistema.db` (WAL, `foreign_keys=ON`, `busy_timeout=5000`):**
  - `usuarios` (`id`, `usuario`, `nome`, `hash_senha`, `papel` `'admin'|'usuario'`, `ativo`, `cota_disco_mb`, `teto_ia_brl`, `teto_ia_rigido`, `modo_ia` `'patrocinado'|'propria'|'bloqueado'`, `criado_em`, `atualizado_em`)
  - `sessoes` (`id`, `usuario_id`, `token_hash` SHA-256 of 32-byte random cookie, `criada_em`, `expira_em`, `ultimo_uso_em` throttled every 15m, `revogada_em`, `ip_criacao`, `user_agent`)
  - `convites` (`id`, `token_hash`, `criado_por`, `papel`, `cota_disco_mb`, `teto_ia_brl`, `teto_ia_rigido`, `nota`, `criado_em`, `expira_em`, `usado_por`, `usado_em`)
  - `uso_ia` (replaces/subsumes `gasto_ia.db`, indexed by `(usuario_id, criado_em)`)
  - `auditoria` (`id`, `usuario_id`, `evento`, `ip`, `detalhe_json`, `criado_em`)
- **Workspace isolation (`modo_servidor = True`):**
  - Disables `eh_requisicao_local()` auth bypass unconditionally and disables open `/api/auth/registrar` (`403`).
  - `workspace_dep` resolves `/data/usuarios/<usuario.id>/`; `materia_dep` inherits `workspace_dep`.
  - `_ocupadas` lock key expanded to `(usuario.id, materia.uid, pedido.alvo, pedido.papel)`.
- **Quotas & Calculator Limits:**
  - Disk quota checker excludes `.indice/`, `.versoes/_upload/`, and `_backup_dbs/`.
  - Calculator `threading.Semaphore(2)` + POSIX `RLIMIT_CPU` + `RLIMIT_AS` set using the **real measured peak VSZ from Phase A.4** (plus Linux `forkserver` preload if enabled in A.4).
- **One-Shot Migration Script:**
  - Snapshots Restic first, stops both `studia` and `studia-amigo`, checkpoints all WALs, imports both `.conta.toml` users (`scrypt` hashes intact), merges `gasto_ia.db` rows into `sistema.db.uso_ia`, moves subjects into `/srv/studia/usuarios/<id>/`, enables `STUDIA_MODO_SERVIDOR=1`, removes `studia-amigo` service, and runs the full cross-tenant isolation pytest suite (`404` across tenants, `403` on non-admin routes, `401` immediately on revoked sessions, hard AI cap verified).

---

## 8. Capabilities, Strengths, Weaknesses & Risk Register

| Aspect | Summary |
|---|---|
| **Capabilities** | 24/7 HTTPS PWA across phone, tablet, desktop; full library, PDF page PNGs, FTS5 search, SymPy calculator, multimodal Gemini tutor; Recife-exact dates; automated encrypted off-site backups + Windows local test restore; isolated beta instance with separate Google billing & hard cap |
| **Strengths** | Zero recurring hosting cost; no exposed home router ports; zero cross-tenant SQL bug surface in Phase B; atomic upgrade/rollback with SHA-tagged Docker images and pre-deploy backups; trivial future move to a VPS |
| **Honest Weaknesses** | Home ISP/power lacks data-center SLA; `--workers 1` limits heavy concurrent PDF imports at larger scale (~20+ active users); manual updates to `cotacao_dolar` and Gemini price tables (`gemini-3.8-flash` doubles `2027-01-01` per `_app/config.toml`); no email self-reset password flow |
| **Scale Triggers** | Move to VPS (~US$ 5–8/mo) if home outages annoy or >5 daily users depend on uptime. Move to Phase C (`sistema.db`) at user #3 or invite self-signup. Revisit PostgreSQL + multi-worker only above ~20–30 concurrent active users |

### Risk Register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wi-Fi LAN auth bypass on live Windows setup | High (live today) | High | **Phase 0** loopback check on `scope["client"][0]` + regression tests |
| Cloudflare caching private user images | High (if unconfigured) | High | **Phase 0** allowlist + `Cache-Control: private, no-store` + Cloudflare Cache Rule |
| Missing DBs or root-locked WALs in backups | Medium (design bug in v2) | Critical | UID-1000 `Connection.backup()` via `docker exec` + unified staging tree + `_dev-dados/` restore drill |
| App rebuild disconnects tunnel | High (design bug in v2) | Medium | Fixed `studia_net` bridge + `proxies_confiaveis` + zero `ports:` |
| Calculator OOM or slow cold start on old PC | Medium–High | Medium | `OPENBLAS_NUM_THREADS=1` + Phase A real-hardware benchmark before any `RLIMIT_AS` |
| Unrecoverable R2 backup if server SSD dies | Low | Critical | Save Restic password & R2 keys in password manager + test restore from Windows |
| Tailscale glitch locks out SSH | Low | Medium | UFW allows SSH from both `tailscale0` and home LAN subnet |

---

## 9. Immediate Next Steps & Remaining Input Needed

1. **Ready right now (zero blockers):** With your go-ahead, I can implement and test **Phase 0** (loopback peer check in `seguranca.py`, allowlisted `/arquivos/*` + `Cache-Control: private, no-store`, `rag.py` header, and full pytest verification) directly on your branch so your live Windows setup is secured today.
2. **Only remaining blocker for Phase A (`Step A.2`–`A.4`):** Your unused PC's hardware specs:
   - **CPU & RAM**
   - **Storage (SSD vs. HDD and size)**
   - **Form factor (Desktop vs. Laptop)**
   - **Network (Ethernet cable vs. Wi-Fi)**
