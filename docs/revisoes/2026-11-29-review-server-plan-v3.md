# Review of the STUDIA home-server plan, v3

Reviewer: Claude (Opus 5.5), 2026-11-29. Reviews
[the v3 plan](../superpowers/plans/2026-11-29-servidor-linux-multiusuario-v3.md), checked against branch
`redesenho/hoje` and the real subject data.

**Verdict:** v3 takes in every point from the
[v2 review](2026-11-29-review-server-plan-v2.md) correctly. **Phase 0 is ready to implement as written.** Phases A
and B still have:

- six problems that would stop the build or the beta (section 2);
- four clarifications (section 3).

## 1. What I confirmed

- **The test setup holds.** Starlette 1.9.0 is installed and its `TestClient` accepts `client=`. Only
  `test_auth_api.py` runs in remote mode, so the fixture change in 4.3 stays small.
- **The `/arquivos` allowlist is safe.**
  - The real databases store paths that start only with `fontes/` (62) and `conteudo/` (56 documents, 39 history
    rows).
  - The frontend builds `/arquivos` URLs only from those paths and from attachments under `anexos_ia/`.
  - Nothing legitimate falls outside the four allowed folders.
- **The two instances don't share sessions.** The session cookie is set without `domain`, so it belongs only to its
  own host: `studia.` and `amigo.` keep separate logins.
- **The Origin check is what protects one subdomain from the other.** `amigo.enzop.dev.br` and
  `studia.enzop.dev.br` count as the *same site*, so `SameSite=Lax` alone wouldn't block a write sent from one to
  the other. The write check in `OrigemLocalMiddleware`, which requires the Origin host to equal the Host, does
  block it.
  - Keep that check.
  - Add a test in Phase B: a POST to `studia.` with `Origin: https://amigo.enzop.dev.br` → 403.

## 2. Must fix

### 2.1 The Dockerfile's `--no-editable` install breaks the app in two ways

`uv sync --locked --no-dev --no-editable` installs `estudos` as a regular package in
`/app/.venv/lib/python3.13/site-packages/`. Two things then break:

1. **Wrong app folder.** `__main__.py` computes `APP_DIR_PADRAO = Path(__file__).resolve().parents[2]`. Inside the
   venv that resolves to `/app/.venv/lib/python3.13`, not `/app/_app`. As a result:
   - `config.toml` isn't found, so the app silently runs on defaults (no `hosts_permitidos`, so every tunnel
     request gets 403);
   - `frontend/dist` isn't found, so there is no UI.
2. **Missing assistant prompts.** `[tool.setuptools.package-data]` lists only `db/migracoes/*.sql`. The files in
   `agente/papeis/*.md` (the tutor and the other roles, read by `papeis.py` through `__file__`) and
   `avaliacao/gabaritos/` are left out of the install. The assistant fails on its first turn.

**Fix:**

- Run the code from source, in the same layout as the repo:
  - copy `estudos/` to `/app/_app/backend/estudos/`;
  - install only the dependencies with `uv sync --locked --no-dev --no-install-project`;
  - set `PYTHONPATH=/app/_app/backend`.

  `parents[2]` is then `/app/_app` again.
- Also add `agente/papeis/*.md` to `package-data`, so a future non-editable install can't break the same way.
- **Add to the A.6 gate:**
  - `/` serves the UI through the tunnel;
  - one assistant turn completes inside the container.

### 2.2 The deploy only updates `studia`, and `studia-amigo` stays on the old code

Step A.5.3 runs `up -d --no-deps studia`. Once Phase B exists, `studia-amigo` keeps running the old image until
someone remembers to update it. **Fix:**

- recreate both: `up -d --no-deps studia studia-amigo`;
- abort the deploy if the backup step fails (`set -e`);
- keep the last 3 `studia:<sha>` images. A `docker image prune` would delete the rollback target.

### 2.3 Trusting `172.28.0.0/24` also trusts the friend's container

Both instances sit on `studia_net`. `studia-amigo` can reach `http://studia:8790` directly, and its address is
inside the trusted subnet. If anything in that container were compromised, it could send any `CF-Connecting-IP`
and dodge Enzo's login rate limit. It can't skip the login itself, because that check now requires a loopback
peer. **Fix:**

- give `cloudflared` a fixed address (`ipv4_address: 172.28.0.2`);
- trust only that address: `STUDIA_PROXIES_CONFIAVEIS: "172.28.0.2/32"`.

### 2.4 Trashed subjects would be restored without their database

The `backup` subcommand skips `_lixeira`, while `rsync` copies `_lixeira` but leaves out every `*.db`. A trashed
subject would therefore come back from a restore as files with no `materia.db`, and could not be recovered.

**Fix:** make the two rules mirror each other exactly. The subcommand snapshots **every** `*.db` under `/data`,
except in `.indice/` and `_backup_dbs/`, which are the same paths `rsync` skips. That one rule also covers
`_lixeira` and `_estado`, and anything added later.

### 2.5 `docker kill` may not test what the gate claims

`restart: unless-stopped` does not restart a container that was stopped by hand. Depending on the Docker version,
`docker kill` can count as a stop by hand, so the gate item "`docker kill studia` → recovers on its own" can fail
even when the setup is right.

**Fix:** simulate a real crash by killing the app process inside the container, for example
`docker exec studia pkill -f "python -m estudos"`. The container should come back by itself.

### 2.6 SMART alerts would never arrive

`smartd -m root` sends an email, but the server has no mail system, so the alert goes nowhere. **Fix:** use
`-M exec /usr/local/sbin/alerta.sh`, a script that pings Healthchecks.io or ntfy. The disk-space check from the
backup job can use the same script.

## 3. Clarify before building

- **`gasto_ia.db` is always on.** The plan says it is used "if present/enabled via `estado_dir`", which means two
  ways to compute the monthly total. Use one: always `gasto_ia.db`, in both instances and on Windows.
  - **Backfill trigger:** record that the backfill ran with a flag in a `meta` table. As written, it runs whenever
    `uso_ia` is empty, which is also the state of a fresh install with no spending.
- **The hard cap can be passed by a few turns.** `_ocupadas` blocks only the same question, so two tabs can each
  pass the pre-check at the same moment. With a R$ 10 cap and turns of a few cents, this is harmless.
  - **Decide:** accept this overshoot explicitly, or allow one generation at a time per instance while
    `teto_rigido` is on.
  - **Backstop:** a budget alert on the friend's Google project. It warns but does not cut off.
- **Check the Host header behind the tunnel.** `host_permitido` must see `studia.enzop.dev.br`, not `studia:8790`.
  `cloudflared` passes the public hostname through by default, but test this explicitly in A.6. If it doesn't, every
  request returns 403 "requisição não permitida".
- **Dev restore without secrets.** By default, `restaurar-dev-local.ps1` should skip `_estado/` (the Gemini key,
  the account, `gasto_ia.db`). Otherwise local experiments spend money on the real key with no record on the
  server. The script can take a flag to include it when actually needed.

## 4. Small notes (fix while implementing)

- In Phase B, send `X-Content-Type-Options: nosniff` on `/arquivos/*`, since a second person can upload files.
- The overlay `estado_dir/config.toml` must not be read a second time when `estado_dir == app_dir` (the local
  default). Today that's harmless, but it is a trap.
- The first test build in A.2 will show whether the frontend allowlist is missing any file. `npm run build` is only
  `vite build`, so `scripts/` really isn't needed.

## 5. Still blocking

Nothing for Phase 0. Phase A still needs the PC's specs, plus fixes 2.1–2.6 in the plan.
