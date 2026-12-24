# Gitlee Production Deployment Audit

**Audit Date:** 2026-12-24  
**Scope:** Full repository inspection (`frontend/`, `backend/`, `mcp-server/`, `infrastructure/`, `docs/`, Docker Compose definitions, CI/CD workflows, and `.gitignore`).  
**Target Topology:** Vercel (Next.js 15 Frontend) + Cloudflare (Edge DNS/CDN/WAF/TLS) + Oracle Cloud `VM.Standard.E2.1.Micro` (FastAPI + Nginx + Docker Compose + 1 Celery worker) + Neon (PostgreSQL 17) + Upstash (Redis 7 TLS) + GitHub Actions (CI/CD & Scheduled Automation).

---

## 1. Current Implementation & Security Baseline

| Area | Audited Finding | Impact on Target Deployment |
| --- | --- | --- |
| **Git & Secret Hygiene** | `.env` is excluded by `.gitignore` and confirmed **untracked** via `git ls-files .env` (empty output). Runtime JSON logs redact passwords/tokens in URLs (`logging.py`). | Safe baseline; add `.env.production.example` and `frontend/.env.example` with placeholders only. Never run `git add -f .env`. |
| **Frontend (`frontend/`)** | Next.js `15.3+` App Router, React `19`, React Query `v5`, TypeScript `5.7`, custom `ApiClient` with `credentials: "include"`. `next.config.ts` unconditionally sets `output: "standalone"`. `layout.tsx` and `sitemap.ts` fall back to `NEXT_PUBLIC_API_BASE_URL` or `http://localhost:3000`. | In split hosting (`app.example.com` vs `api.example.com`), fallback must prioritize `NEXT_PUBLIC_SITE_URL` / Vercel URL and forbid silent empty/localhost API fallbacks in production browser runtime. `output: "standalone"` should skip automatically when `VERCEL=1`. |
| **Database (`backend/app/db/`, `alembic/`)** | SQLAlchemy `2.x` async (`asyncpg`) with `0001`–`0008` Alembic migrations. `config.py` defaults `db_pool_size=10`, `db_max_overflow=20`, and returns `DATABASE_URL` unmodified without handling `postgres://`, `sslmode=require`, `channel_binding=require`, `-pooler` statement caching, or separate `DIRECT_DATABASE_URL` for Alembic. | Neon connection strings fail under `asyncpg` unless normalized (`postgresql+asyncpg://`, SSL context/params translated, PgBouncer prepared statements disabled on `-pooler` hosts). Oracle 1 GB VM requires tighter pool bounds (`pool_size=3`, `max_overflow=2`). |
| **Redis & Celery (`backend/app/cache/`, `app/tasks/`)** | `config.py` rewrites `REDIS_URL` to `/1` (Celery broker) and `/2` (result backend). `celery_app.py` hardcodes Beat schedule (`heartbeat`, `cleanup_expired_sessions`) and omits Upstash TLS SSL dicts. | **Critical incompatibility:** Upstash only supports logical DB `0` (`SELECT` on `/1` or `/2` fails). `rediss://` TLS parameters must pass to Celery (`broker_use_ssl` / `redis_backend_use_ssl`), and Beat must be toggleable so GitHub Actions can own schedules without duplicate runs or excess Redis command burn. |
| **Sessions, Cookies & CSRF (`session_security.py`)** | CSPRNG session tokens stored as SHA-256 hashes; `HttpOnly`, `SameSite=lax`, automatic `Secure` in prod, `Origin`/`Sec-Fetch-Site` CSRF guard, wildcard CORS forbidden in prod. Missing optional `domain` attribute on cookies; `validate_csrf_origin` didn't check `X-Forwarded-Proto`. | Same-registrable-domain topology (`app.example.com` + `api.example.com`) keeps `SameSite=Lax` + `credentials: "include"` intact. Adding optional `GITLEE_SESSION_COOKIE_DOMAIN` + `X-Forwarded-Proto` proxy support guarantees reliability behind Cloudflare + Nginx. |
| **Docker & Oracle VM** | `docker-compose.yml` starts local `postgres`, `redis`, `migrate`, `backend`, `worker` (`--concurrency=4`), `beat`, `frontend`. `docker-compose.prod.yml` previously still depended on local `postgres`/`redis` and kept `frontend` active. `infrastructure/nginx/` and `infrastructure/systemd/` had no config files. | Oracle `VM.Standard.E2.1.Micro` (1 GB RAM / 1/8 OCPU) cannot run local Postgres, Redis, Next.js build, and multi-worker Celery concurrently. Production Compose must disable local DB/Redis/frontend, limit `backend` (`uvicorn` 1 worker) + optional `1` Celery worker (`concurrency=1`), and configure swap/Nginx/Systemd. |
| **MCP Server (`mcp-server/`)** | Standalone `stdio` Python MCP server calling FastAPI over HTTPX (`GITLEE_API_BASE_URL`). Zero DB/Redis coupling. | Remains local/client-side `stdio` as intended; not deployed to Oracle VM. |
| **Health Probes (`api/health.py`)** | `/health/live` (process), `/health/ready` & `/health` (PostgreSQL `SELECT 1` + Redis `PING` returning `503` on failure, sanitized exceptions), `/api/v1/health`, `/metrics` (Prometheus). | Ready for Nginx/Docker healthchecks and external uptime checks (`/metrics` restricted in Nginx). |

---

## 2. Hardcoded Localhost & Docker Service Reference Audit

| File | Current Reference | Required Production Behavior |
| --- | --- | --- |
| `frontend/src/app/layout.tsx` | Falls back `metadataBase` to `NEXT_PUBLIC_API_BASE_URL` then `http://localhost:3000`. | Resolve `NEXT_PUBLIC_SITE_URL` -> `VERCEL_PROJECT_PRODUCTION_URL` -> `VERCEL_URL` -> dev localhost only when `NODE_ENV !== "production"`. |
| `frontend/src/app/sitemap.ts` | Falls back `siteUrl` to `http://localhost:3000`. | Same Vercel/production site URL resolver without hardcoded localhost in production. |
| `frontend/src/lib/api/client.ts` | Only rejects missing `baseUrl` when `typeof window === "undefined"`. | Also raise explicit `configuration` error in browser production runtime when `NEXT_PUBLIC_API_BASE_URL` is unset (no silent relative call to Vercel origin). |
| `backend/app/core/config.py` | Defaults `postgres_host=localhost`, `redis_url=redis://localhost:6379/0`, `cors_origins=["http://localhost:3000", ...]`, `gitlee_ai_base_url=http://localhost:11434`. | Safe local defaults; production requires explicit `DATABASE_URL`, `REDIS_URL`, and exact `CORS_ORIGINS` (startup already rejects `*`). |
| `docker-compose.yml` | Hardcodes `POSTGRES_HOST=postgres`, `REDIS_URL=redis://redis:6379/0`, `--concurrency=4`. | Make env-overridable and override cleanly in `docker-compose.prod.yml` for external Neon/Upstash + `concurrency=1`. |

---

## 3. Deployment Risks & Resource Limitations (`VM.Standard.E2.1.Micro`)

- **Memory Ceiling (1 GB RAM):** Building Next.js or Python wheels on the Oracle VM risks OOM kills. **Mitigation:** Build Next.js on Vercel; pull pre-built GHCR backend images (or build off-host) on Oracle; add a 1–2 GB host swap file; enforce Docker memory caps and `--max-tasks-per-child=50` on Celery.
- **CPU Ceiling (1/8 OCPU / 2 threads burstable):** High `uvicorn --workers` or high Celery `--concurrency` exhausts CPU and Neon connection slots. **Mitigation:** 1 Uvicorn worker, SQLAlchemy `pool_size=3`, `max_overflow=2`, Celery `--concurrency=1`, prefetch `1`, and worker optionally toggleable via Docker profile.
- **Neon Scale-to-Zero Cold Starts:** Free/serverless Neon computes suspend after idle inactivity (~500ms–2s wakeup). **Mitigation:** Increase asyncpg connect `timeout` to `10s`, enable `pool_pre_ping=True`, `pool_recycle=300`, and route Alembic via `DIRECT_DATABASE_URL`.
- **Upstash Command & Connection Limits:** Idle Celery Beat/worker polling consumes Upstash commands continuously. **Mitigation:** Disable Beat in production (`GITLEE_CELERY_BEAT_ENABLED=false`), move recurring maintenance/sync schedules to GitHub Actions, and configure Celery `health_check_interval` & TLS.
- **Cross-Origin vs Same-Site Cookies:** Deploying frontend on Vercel (`*.vercel.app`) and API on `*.nip.io` or Oracle IP makes them **cross-site**, causing browsers to drop `SameSite=Lax` cookies. **Mitigation:** Custom domain under one registrable root domain (`app.example.com` + `api.example.com`), proxied through Cloudflare.

---

## 4. Environment Variables Needed (Overview)

See `.env.production.example` and `frontend/.env.example` for the complete templated list:
- **Vercel Frontend:** `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_SITE_URL` (optional legacy `NEXT_PUBLIC_API_URL`), `INTERNAL_API_BASE_URL` (optional server-only override for `/p/[shareId]`).
- **Oracle Backend / Worker:** `ENVIRONMENT=production`, `DEBUG=false`, `LOG_FORMAT=json`, `DATABASE_URL`, `DIRECT_DATABASE_URL`, `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`, `REDIS_URL`, `GITLEE_REDIS_SINGLE_DB=true`, `GITLEE_CELERY_WORKER_CONCURRENCY=1`, `GITLEE_CELERY_BEAT_ENABLED=false`, `CORS_ORIGINS`, `GITHUB_TOKEN`, `GITLEE_SESSION_COOKIE_SECURE=true`, `GITLEE_SESSION_COOKIE_SAMESITE=lax`, `GITLEE_TRUSTED_PROXY_HEADERS=true`, `GITLEE_MAINTENANCE_TOKEN`, optional `GITLEE_AI_*`.
- **GitHub Actions Secrets:** `GITLEE_MAINTENANCE_API_URL`, `GITLEE_MAINTENANCE_TOKEN`, optional `GHCR` token (`GITHUB_TOKEN`).

---

## 5. Features That Must Remain Unchanged

1. Zero user login, password, registration, or OAuth authentication — anonymous browser sessions remain the sole isolation boundary.
2. All existing Gitlee pages (`/`, `/profile`, `/github`, `/leetcode`, `/activity`, `/analytics`, `/insights`, `/compare`, `/ai-coach`, `/goals`, `/settings`, `/p/[shareId]`, `/offline`).
3. Full database schema and Alembic revisions `0001` through `0008`.
4. Existing Celery task implementations (`gitlee.tasks.*`) and MCP `stdio` server (`mcp-server/`).
5. Coverage honesty rules (missing `GITHUB_TOKEN` / missing history never fabricated as zero activity).

---

## 6. High-Level Execution & Rollout Sequence

1. **Stage 1 — Vercel Frontend:** Prepare Next.js config & API/metadata URL guards, verify locally (`lint`, `typecheck`, `test`, `build`), import repo to Vercel (`frontend/` root), deploy and verify URL.
2. **Stage 2 — Neon & Upstash:** Provision Neon Postgres 17 + Upstash Redis TLS DB `0`, validate connections & run non-destructive `alembic upgrade head` using `DIRECT_DATABASE_URL`.
3. **Stage 3 — Oracle Backend:** Configure `VM.Standard.E2.1.Micro` (swap, firewall, Docker, Nginx, Systemd `gitlee.service`), pull/start `backend` + optional 1 Celery `worker`, verify `/health/ready`.
4. **Stage 4 — Scheduled Automation:** Set `GITLEE_CELERY_BEAT_ENABLED=false` on Oracle, configure `GITLEE_MAINTENANCE_TOKEN`, enable GitHub Actions scheduled sync/cleanup/analytics workflows.
5. **Stage 5 — Cloudflare & Custom Domain E2E:** Attach `app.example.com` -> Vercel and `api.example.com` -> Cloudflare Full (strict) TLS -> Oracle Nginx; lock Oracle ingress to Cloudflare + SSH; verify `HttpOnly` session cookies and all API/PWA/OG routes end to end.
