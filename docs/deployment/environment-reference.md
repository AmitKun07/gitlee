# Gitlee Environment Variable Reference

Canonical reference of actual environment variables used by `backend/app/core/config.py`, `frontend/src/lib/api/`, `mcp-server/app/config.py`, and Oracle Systemd units.

---

## 1. Environment Selection & Precedence

| Mode (`GITLEE_ENV`) | Default Env File | Database / Redis Target | Notes |
| --- | --- | --- | --- |
| `development` *(default)* | `.env` *(or `backend/.env`)* | Local Docker PostgreSQL & Redis | Safe local fallback allowed. |
| `production` | `.env.production` *(or `backend/.env.production`)* | Neon PostgreSQL + Upstash TLS Redis | Fails fast if URLs are missing, localhost, or placeholders. |
| `test` | `.env.test` *(or OS env)* | Isolated local test DB/Redis | Explicitly rejects `*.neon.tech` and `*.upstash.io`. |

- Override file explicitly via **`GITLEE_ENV_FILE`** (e.g., `/etc/gitlee/.env.production` in Systemd).
- OS environment variables always take precedence over values in `.env*` files.

---

## 2. Backend & Oracle Systemd Variables

| Variable | Purpose | Required | Development Default | Production Value (Oracle) |
| --- | --- | --- | --- | --- |
| `GITLEE_ENV` | Selects runtime mode (`development` \| `production` \| `test`) | Yes | `development` | `production` |
| `GITLEE_ENV_FILE` | Explicit path to active env file | No | Unset | `/etc/gitlee/.env.production` |
| `ENVIRONMENT` | App environment tag (`development` \| `production` \| `test`) | Yes | `development` | `production` |
| `DEBUG` | FastAPI debug tracebacks (must be `false` in prod) | Yes | `false` | `false` |
| `LOG_LEVEL` | Application log verbosity | Yes | `INFO` (or `DEBUG`) | `INFO` |
| `LOG_FORMAT` | Log serializer (`auto` \| `console` \| `json`) | Yes | `auto` | `json` |
| `API_HOST` | Loopback bind host for `uvicorn` | Yes | `127.0.0.1` | `127.0.0.1` |
| `API_PORT` | Backend HTTP port for `uvicorn` (`BACKEND_PORT` in Compose) | Yes | `8000` | `8000` |
| `UVICORN_WORKERS` | Uvicorn worker process count | Yes | `1` | `1` |
| `DATABASE_URL` | Neon pooled async PostgreSQL URI (`-pooler.`) | Yes in prod | Local Postgres | `postgresql://...pooler.../db?sslmode=require` |
| `DIRECT_DATABASE_URL` | Direct non-pooled Neon URI preferred by Alembic | Yes for migrations | Optional | `postgresql://...neon.tech/db?sslmode=require` |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | SQLAlchemy async engine pool bounds | Yes | `10` / `20` | `3` / `2` |
| `REDIS_URL` | Redis / Upstash TLS URI (`rediss://`) | Yes in prod | `redis://localhost:6379/0` | `rediss://default:...@...upstash.io:6379/0` |
| `GITLEE_REDIS_SINGLE_DB` | Forces DB 0 for cache + Celery broker/results (auto-true on `upstash.io`) | Yes on Upstash | `false` | `true` |
| `GITLEE_CELERY_WORKER_CONCURRENCY` | Celery worker concurrency (`--concurrency`) | Yes | `1` | `1` |
| `GITLEE_CELERY_BEAT_ENABLED` | In-process Celery Beat schedule toggle | Yes | `true` | `false` *(GH Actions owns cron)* |
| `CORS_ORIGINS` | Allowed browser origins (JSON list or CSV) | Yes | `["http://localhost:3000"]` | `["https://gitlee-esfm.vercel.app"]` |
| `GITLEE_TRUSTED_PROXY_HEADERS` | Trust `X-Forwarded-*` / `CF-Connecting-IP` from Nginx/Cloudflare | Yes in prod | `false` | `true` |
| `GITLEE_SESSION_COOKIE_NAME` | `HttpOnly` anonymous session cookie key | Yes | `gitlee_session` | `gitlee_session` |
| `GITLEE_SESSION_COOKIE_DOMAIN` | Optional cookie domain scope (blank = host-only) | No | Empty | Empty *(or `.yourdomain.com`)* |
| `GITLEE_SESSION_COOKIE_SECURE` | Sets `Secure` attribute on session cookie | Yes in prod | `false` | `true` |
| `GITLEE_SESSION_COOKIE_SAMESITE` | `lax` \| `strict` \| `none` | Yes | `lax` | `lax` |
| `GITLEE_SESSION_TTL_HOURS` / `MAX_LIFETIME_DAYS` | Sliding session TTL and hard lifetime cap | Yes | `168` / `30` | `168` / `30` |
| `GITLEE_MAINTENANCE_TOKEN` | Secret header `X-Gitlee-Maintenance-Token` for scheduled GH Actions jobs | Feature-dependent | Empty | Strong random 32+ byte secret |
| `GITHUB_TOKEN` | GitHub PAT (REST works unauthenticated; GraphQL contributions require token) | Feature-dependent | Optional | Real PAT *(never placeholder)* |
| `GITLEE_AI_ENABLED` | Enable AI Developer Coach | Feature-dependent | `false` | `false` *(or `true`)* |
| `GITLEE_AI_PROVIDER` | AI backend (`mock` \| `ollama` \| `openai_compatible`) | Feature-dependent | `mock` | `openai_compatible` |
| `GITLEE_AI_MODEL` | Model identifier (e.g., Gemini OpenAI-compatible or GPT model) | Feature-dependent | `qwen2.5:7b-instruct` | Configurable |
| `GITLEE_AI_BASE_URL` | Upstream LLM OpenAI-compatible base URL | Feature-dependent | `http://localhost:11434` | Provider HTTPS URL |
| `GITLEE_AI_API_KEY` | Upstream LLM API key (backend-only secret) | Feature-dependent | Empty | Configurable |
| `GITLEE_ALLOW_PRODUCTION_MIGRATION` | Explicit safety opt-in required before Alembic runs in prod | Safety gate | `false` | `true` only during migration |

> **Repository scope note:** Gitlee uses non-OAuth anonymous browser sessions and stores no file uploads on disk; `UPLOAD_DIR`, `MAX_FILE_SIZE`, `GITHUB_CLIENT_ID`, and `GITHUB_CLIENT_SECRET` are not used by the codebase.

---

## 3. Vercel Frontend Variables (`frontend/`)

| Variable | Visibility | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Public (browser + SSR) | Permanent HTTPS API domain (e.g., `https://<API_DOMAIN>`). Never set temporary tunnel URLs in prod. |
| `NEXT_PUBLIC_API_URL` | Public fallback | Legacy alias if `NEXT_PUBLIC_API_BASE_URL` is omitted. |
| `NEXT_PUBLIC_SITE_URL` | Public (metadata/canonical) | Frontend origin (e.g., `https://gitlee-esfm.vercel.app`). |
| `NEXT_PUBLIC_USE_API_PROXY` | Public (`true` \| `false`) | Routes browser API calls same-origin through `/api/v1/*` when cross-site from Vercel to backend domain so `HttpOnly; SameSite=Lax` cookies persist. |
| `API_PROXY_TARGET` | Server-only | Optional upstream URL override for Next.js `/api/v1/[...path]` proxy. |
| `INTERNAL_API_BASE_URL` | Server-only | Optional SSR/server fetch override (`p/[shareId]`, OpenGraph). |

---

## 4. Standalone MCP Server Variables (`mcp-server/`)

| Variable | Purpose | Default |
| --- | --- | --- |
| `GITLEE_API_BASE_URL` | FastAPI backend URL contacted over HTTPX by MCP stdio tools | `http://localhost:8000` |
| `GITLEE_API_TIMEOUT_SECONDS` | HTTPX client timeout (`0 < t <= 120`) | `10.0` |
| `GITLEE_MCP_LOG_LEVEL` | MCP logger level | `INFO` |
| `GITLEE_SESSION_TOKEN` | Optional session token forwarded for scoped requests | Unset |
