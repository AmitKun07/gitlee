# Gitlee Deployment Guide & Production Checklist

## 1. Deployment Provider Assessment

Gitlee runs 5 runtime containers (`postgres`, `redis`, `backend`, `worker`, `beat`, `frontend` plus controlled `migrate` one-shot) and keeps `mcp-server` as an optional local `stdio` process. Do not add Kubernetes or service meshes at this scale.

| Option | PostgreSQL 17 & Redis 7 | Background Workers | Persistent Storage | Cost / Ops Complexity | Suitability |
| --- | --- | --- | --- | --- | --- |
| **Single VPS + Docker Compose (`docker-compose.prod.yml`) behind Caddy/Nginx TLS** | Managed or Docker volumes on host | Native `worker` + `beat` containers | Local NVMe / block volume + scheduled `pg_dump` offsite | Lowest predictable cost (\$10–\$25/mo), low ops | **Recommended** for initial staging/production |
| **Render / Railway Managed Platform** | Managed Postgres & Redis add-ons | Separate worker/cron services | Managed backups | Medium cost (\$25–\$60/mo), minimal OS patching | Good PaaS alternative if same-site API proxy is configured |
| **AWS ECS / Fly.io** | Managed RDS/Upstash or attached volumes | Separate process groups | Multi-AZ snapshots | Higher cost & networking complexity | Suitable once horizontal multi-region scaling is needed |

> [!NOTE]
> Verify target host CPU architecture (`amd64` vs `arm64`) before building release images, or pass `--platform linux/amd64,linux/arm64` with Docker Buildx if deploying across mixed hosts.

---

## 2. Production Domain, TLS & Same-Site Session Topology

Because Gitlee uses an **`HttpOnly`, `SameSite=lax`, `Secure` (production) anonymous session cookie** (`gitlee_session`), hosting the Next.js frontend and FastAPI API behind a **single domain / same-site TLS reverse proxy** is strongly recommended:

```text
Browser (HTTPS)
  │  https://gitlee.example.com
  ▼
Reverse Proxy (Caddy / Nginx with TLS termination)
  ├── /api/* , /health* , /metrics  ──► 127.0.0.1:8000 (gitlee-backend)
  └── /*                            ──► 127.0.0.1:3000 (gitlee-frontend)
```

### Proxy & Cookie Checklist
- Set `ENVIRONMENT=production`, `DEBUG=false`, `LOG_FORMAT=json`.
- Set `GITLEE_SESSION_COOKIE_SECURE=true` (automatic when `ENVIRONMENT=production`) and `GITLEE_SESSION_COOKIE_SAMESITE=lax`.
- Set `GITLEE_TRUSTED_PROXY_HEADERS=true` only when a trusted TLS proxy overwrites `X-Forwarded-For` / `X-Forwarded-Proto`.
- Set explicit `CORS_ORIGINS=["https://gitlee.example.com"]` (wildcards `*` fail validation at startup in production).
- Set `NEXT_PUBLIC_API_BASE_URL=https://gitlee.example.com` (and `NEXT_PUBLIC_API_URL=https://gitlee.example.com`) at frontend image build time; never place backend secrets in `NEXT_PUBLIC_*`.
- Keep PostgreSQL (`5432`) and Redis (`6379`) unpublished on the private `gitlee-net` bridge network (`docker-compose.prod.yml` exposes zero database/cache host ports).
- Restrict `/metrics` at the reverse proxy to internal/monitoring CIDRs if using Prometheus scraping.

---

## 3. Controlled Deployment & Rollback Sequence

### Controlled Rollout
1. **Validate source SHA** in CI (`.github/workflows/ci.yml`: lint, typecheck, tests, Compose validation).
2. **Build & publish immutable tags** (`ghcr.io/<owner>/gitlee-backend:<git_sha>`, `gitlee-frontend:<git_sha>`).
3. **Backup PostgreSQL** before running migrations (`pg_dump` -> timestamped archive).
4. **Verify DB readiness** (`docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d postgres redis`).
5. **Run controlled migrations** (`docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm migrate`).
6. **Deploy backend, worker, beat, and frontend** (`up -d --no-deps backend worker beat frontend`).
7. **Verify readiness & health** (`GET /health/ready`, `GET /api/v1/health`, check `GET /metrics`).
8. **Record deployed Git SHA** in release notes / ops log.

### Safe Rollback
- Prefer **backward-compatible additive migrations** so an older application container revision can run against the migrated schema without destructive `alembic downgrade` after data writes.
- Roll back application images cleanly by pinning `<previous_git_sha>` and restarting `backend`, `worker`, `beat`, and `frontend`, then verifying `/health/ready` and session continuity.
- Only restore PostgreSQL from the pre-migration `pg_dump` snapshot if a migration actually corrupted data.

---

## 4. Operational Monitoring & Logging

- **Structured Logs**: Backend and Celery workers emit single-line JSON logs in `production` / `staging` (`timestamp`, `severity`, `service`, `environment`, `request_id`, `operation`, `duration_ms`, `outcome`, `error_category`) with `gitlee_session`, `Authorization`, API tokens, and DB/Redis URL credentials automatically scrubbed.
- **Correlation**: Every HTTP response returns `X-Request-ID` and `X-Correlation-ID`; outbound provider HTTPX calls propagate `X-Request-ID`.
- **Health Probes**:
  - `GET /health/live` -> process liveness
  - `GET /health/ready` & `GET /health` -> PostgreSQL + Redis readiness (`503` when degraded, sanitized error categories without connection strings); optional GitHub/LeetCode/AI providers do not block API readiness
  - `GET /api/v1/health` -> service/environment + DB/Redis health summary
- **Prometheus Metrics (`GET /metrics`)**: HTTP request totals & duration sums by parameterized route/status class, DB pool gauges (`gitlee_db_pool_size`, `checkedout`, `checkedin`, `overflow`), Redis cache hit/miss/error counters, Celery task counts/retries/durations, provider latency/error/rate-limit counters, and AI latency/token metrics.

---

## 5. Production Readiness Checklist

| Area | Status | Notes / Verification Basis |
| --- | --- | --- |
| **Security & Session Isolation** | Verified | CSPRNG tokens + SHA-256 hash DB storage; `HttpOnly` + `SameSite=lax` + prod `Secure`; CSRF `Origin`/`Sec-Fetch-Site`; SSRF guards (`url_safety.py`, `follow_redirects=False`); Redis rate limits; `test_security_hardening.py` + live E2E |
| **PostgreSQL & Alembic** | Verified | `0001`–`0006` migrations tested; session-scoped partial unique indexes; dedicated `migrate` Compose step; backup/restore tested via `pg_dump`/`psql` |
| **Redis Operations** | Verified | `--appendonly yes --maxmemory 256mb --maxmemory-policy allkeys-lru`; per-session cache namespaces; rate-limit fail-open circuit breaker |
| **Docker & Compose Separation** | Verified | Multi-stage `backend/Dockerfile` runtime without dev deps; non-root users; `STOPSIGNAL SIGTERM`; `docker-compose.yml` + `.dev.yml` + `.prod.yml` validated & built |
| **CI/CD Workflows** | Partially verified | `ci.yml` and `cd.yml` updated and validated structurally; remote GitHub Actions runner execution occurs on push/PR |
| **HTTPS / Reverse Proxy / Domain** | Partially verified | Production HSTS/headers and `Secure` cookie config verified in unit/config tests; live domain TLS reverse proxy remains an operator infrastructure step |
| **Monitoring & Structured Logs** | Verified | JSON logs, secret scrubbing, `X-Request-ID`, `/health*`, `/metrics`, and Celery signals verified in `test_observability.py` & live E2E |
| **Workers & Beat** | Verified | `acks_late=True`, `reject_on_worker_lost=True`, `prefetch=1`, `soft_time_limit=120s`, `time_limit=180s`, hourly `cleanup_expired_sessions` Beat schedule |
| **Backups & Recovery** | Verified | Local `pg_dump` backup and isolated database restore tested against live PostgreSQL 17 |
| **Provider Integrations (GitHub/LeetCode)** | Partially verified | Mocked adapter/sync pipelines verified in pytest; live LeetCode GraphQL skipped in unit suite (`test_live_leetcode_graphql_retrieval`); full GraphQL contributions require `GITHUB_TOKEN` |
| **MCP Server** | Verified | Standalone stdio transport (`GITLEE_SESSION_TOKEN` -> `X-Gitlee-Session`), 22 MCP tests passing, 11 tools, zero direct DB access |
| **AI Coach** | Partially verified | Guardrails, sanitization, mock provider & disabled-mode `503` verified; external Ollama/OpenAI live model responses depend on operator provider setup |
