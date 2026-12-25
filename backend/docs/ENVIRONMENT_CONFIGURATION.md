# Gitlee Backend Environment Configuration Guide

This guide explains Gitlee's centralized environment switching (`development` / `production` / `test`), safeguards, diagnostics, and local vs. cloud workflows.

---

## 1. Environment Modes Overview

| Mode (`GITLEE_ENV`) | Default Dotenv File | PostgreSQL Target | Redis Target | Purpose |
| --- | --- | --- | --- | --- |
| **`development`** *(default)* | `backend/.env` *(fallback `.env`)* | Local Docker PostgreSQL 17 (`localhost:5432`) | Local Docker Redis 7 (`localhost:6379/0`) | Everyday local full-stack development without touching cloud DBs. |
| **`production`** | `backend/.env.production` *(fallback `.env.production`)* | Managed **Neon PostgreSQL 17** (`DATABASE_URL` pooled, `DIRECT_DATABASE_URL` direct) | Managed **Upstash Redis** over TLS (`rediss://`, `DB 0`) | Running production infrastructure — either locally on Windows for integration testing or on Oracle Cloud VM. |
| **`test`** | `backend/.env.test` *(fallback `.env.test`, or OS env)* | Isolated local test PostgreSQL | Isolated local test Redis | Automated `pytest` suite. Explicitly blocks Neon and Upstash URLs. |

> **Important:** `GITLEE_ENV=production` selects **production infrastructure** (Neon + Upstash + strict TLS/CORS/cookie invariants), even when FastAPI runs locally via `uvicorn --reload` on Windows.

---

## 2. How Environment Selection Works

Defined in `backend/app/core/config.py` (`resolve_environment_selection` + `Settings`):
1. `GITLEE_ENV` chooses one of `development`, `production`, or `test` (unsupported values raise a `ValueError`).
2. Only **one** environment file is loaded (never mixed indiscriminately). If `GITLEE_ENV_FILE` is set, that file must exist (`FileNotFoundError` otherwise).
3. In `GITLEE_ENV=production`, if neither `.env.production` exists nor `DATABASE_URL` + `REDIS_URL` are supplied via OS environment variables (such as inside Docker containers), startup **fails immediately** rather than falling back to `.env` or `localhost`.
4. **Precedence order:** `Settings(...) kwargs` > **OS environment variables** > **selected `.env*` file** > model defaults. OS variables always override dotenv values.
5. `get_settings()` caches the validated `Settings` object via `@lru_cache`.

---

## 3. Production Safety Protections

- **No localhost fallback in production:** Missing `DATABASE_URL` or `REDIS_URL`, or any `localhost` / `127.0.0.1` / `::1` host in `production`, aborts startup.
- **No cloud DB/Redis in test mode:** `GITLEE_ENV=test` rejects `*.neon.tech` and `*.upstash.io` URLs automatically.
- **Strict CORS & Debug:** Wildcard `CORS_ORIGINS=["*"]` and `DEBUG=true` are rejected in `production`.
- **Safe Alembic migrations:** Ordinary API startup (`app/main.py`) never executes migrations automatically. Running Alembic in `production` requires explicit opt-in **`GITLEE_ALLOW_PRODUCTION_MIGRATION=true`** (`backend/alembic/env.py`) and prefers `DIRECT_DATABASE_URL` cleanly.
- **Redacted diagnostics & logs:** Log filters (`logging.py`) and `python -m app.scripts.check_environment` scrub/omit all passwords, tokens, and full connection strings.

---

## 4. Switching Environments in Windows PowerShell

Always run commands from `X:\projects\gitlee\backend` (using `.\.venv\Scripts\python.exe`):

### Diagnostics (Run First Before Any Mode)
```powershell
cd X:\projects\gitlee\backend
.\.venv\Scripts\python.exe -m app.scripts.check_environment
```

### Mode A — Local Development (Docker PostgreSQL + Docker Redis)
```powershell
# 1. Start local Postgres 17 & Redis 7 containers (from repo root)
cd X:\projects\gitlee
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis

# 2. Switch backend to development
cd X:\projects\gitlee\backend
$env:GITLEE_ENV = "development"
Remove-Item Env:GITLEE_ENV_FILE -ErrorAction SilentlyContinue

.\.venv\Scripts\python.exe -m app.scripts.check_environment
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Mode B — Production Infrastructure Locally (FastAPI on Windows -> Neon + Upstash)
Ensure `.env.production` (or `backend/.env.production`) contains your Neon `DATABASE_URL` + `DIRECT_DATABASE_URL`, Upstash `rediss://` `REDIS_URL`, and `GITHUB_TOKEN`:

```powershell
cd X:\projects\gitlee\backend
$env:GITLEE_ENV = "production"
Remove-Item Env:GITLEE_ENV_FILE -ErrorAction SilentlyContinue

# 1. Inspect hostnames, TLS, and single-DB flags safely
.\.venv\Scripts\python.exe -m app.scripts.check_environment

# 2. Verify live Neon + Upstash connections
.\.venv\Scripts\python.exe -c "import asyncio; from app.db.session import check_database_health, close_database; from app.cache.redis import redis_manager; async def main(): print('DB:', await check_database_health()); print('Redis:', await redis_manager.ping()); await redis_manager.close(); await close_database(); asyncio.run(main())"

# 3. Run Alembic migrations safely against Neon DIRECT_DATABASE_URL (explicit opt-in)
$env:GITLEE_ALLOW_PRODUCTION_MIGRATION = "true"
.\.venv\Scripts\python.exe -m alembic upgrade head
Remove-Item Env:GITLEE_ALLOW_PRODUCTION_MIGRATION

# 4. Run FastAPI locally (if testing against http://localhost:3000, allow non-HTTPS cookie locally)
$env:GITLEE_SESSION_COOKIE_SECURE = "false"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Optional single-process Celery worker on Windows:
```powershell
cd X:\projects\gitlee\backend
$env:GITLEE_ENV = "production"
.\.venv\Scripts\celery.exe -A app.tasks.celery_app worker --loglevel=info --concurrency=1 --pool=solo
```

### Mode C — Isolated Test Suite
```powershell
cd X:\projects\gitlee\backend
$env:GITLEE_ENV = "test"
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 5. Diagnosing Common Connection Failures

| Symptom | Likely Cause | Fix |
| --- | --- | --- |
| `asyncpg` `sslmode` or `channel_binding` error | Raw Neon URL not normalized | Always resolve URL through `Settings` (`normalize_asyncpg_database_url`); check `python -m app.scripts.check_environment` shows `TLS=True` and `Pooled=True` for `-pooler.` hosts. |
| `DB: (False, 'Database unavailable (TimeoutError)')` | Neon idle compute cold start (>3s) | Default `DB_CONNECT_TIMEOUT_SECONDS=10` handles cold starts; retry health check once Neon compute wakes. |
| `ERR SELECT is not allowed` in Redis / Celery | Upstash called with DB `/1` or `/2` | Set `GITLEE_REDIS_SINGLE_DB=true` (auto-detected for `*.upstash.io`) and leave `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` blank. |
| Alembic fails with `Refusing to run Alembic migrations in production` | Missing opt-in confirmation | Verify backup + target host in `check_environment`, then set `GITLEE_ALLOW_PRODUCTION_MIGRATION=true`. |
| `403 Cross-origin state-changing request rejected` | `CORS_ORIGINS` missing frontend origin | Add your exact frontend origin (e.g. Vercel preview URL, `https://app.example.com`, or `http://localhost:3000`) to `CORS_ORIGINS`. |

---

## 6. Oracle Cloud & Vercel Public Tunnel Integration

- **Oracle Cloud (`VM.Standard.E2.1.Micro`):** Copy `.env.production.example` -> `/opt/gitlee/.env`, configure `GITLEE_ENV=production` (injected via `docker-compose.prod.yml`), keep `GITLEE_CELERY_BEAT_ENABLED=false`, `GITLEE_CELERY_WORKER_CONCURRENCY=1`, and follow `docs/oracle-deployment.md` + `docs/cloudflare-setup.md`.
- **Connecting Vercel Frontend to Local FastAPI via Tunnel (Staging Test Before Oracle):**
  1. Start local FastAPI on port `8000` (`GITLEE_ENV=production`).
  2. Expose port `8000` over HTTPS using Cloudflare Quick Tunnel (`cloudflared tunnel --url http://127.0.0.1:8000`) or ngrok.
  3. Set Vercel `NEXT_PUBLIC_API_BASE_URL` to that `https://...` tunnel URL and trigger a Vercel redeploy.
  4. Add your Vercel origin (`https://<your-app>.vercel.app`) to `CORS_ORIGINS` in local `.env.production` or OS env, and set `GITLEE_TRUSTED_PROXY_HEADERS=true`. *(Note: because `vercel.app` and `trycloudflare.com` are different registrable domains, `SameSite=Lax` cookies require same-root-domain production DNS or `GITLEE_SESSION_COOKIE_SAMESITE=none` + `GITLEE_SESSION_COOKIE_SECURE=true` during temporary cross-domain tunnel testing.)*
