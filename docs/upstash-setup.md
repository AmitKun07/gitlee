# Gitlee Cache & Broker Setup — Upstash Redis (TLS)

Gitlee uses Redis for:
1. Session-scoped JSON response caching (`CacheStore`)
2. Sliding/fixed-window API & session rate limiting (`rate_limit.py`)
3. Celery task broker & result backend (`celery_app.py`)

Upstash Redis replaces the local `redis` container in production while preserving `redis://localhost:6379/0` for local development.

---

## 1. Upstash Database Creation

1. Sign in to the [Upstash Console](https://console.upstash.com) -> **Create Database**.
2. Choose a region matching your Oracle Cloud VM (low latency for rate-limit checks and cache reads).
3. Enable **TLS** (default on Upstash -> `rediss://` endpoint).
4. Copy the TLS Redis URL (`rediss://default:<TOKEN>@<ENDPOINT>.upstash.io:6379`).
5. **Important Upstash Tier Limits:**
   - **Single logical database (`DB 0`) only:** Upstash does **not** support Redis `SELECT 1` or `SELECT 2`.
   - **Command & connection quotas:** Free/pay-as-you-go plans meter total Redis commands (`BRPOP` polling + Celery Beat ticks + cache gets).

---

## 2. How Gitlee Handles Upstash Constraints

1. **Automatic Single-DB Mode (`GITLEE_REDIS_SINGLE_DB`):**
   - `backend/app/core/config.py` auto-detects `*.upstash.io` (or respects explicit `GITLEE_REDIS_SINGLE_DB=true`).
   - Instead of rewriting Celery to `/1` (broker) and `/2` (result backend) like local Redis, Gitlee keeps broker and results on **`DB 0`**. Key prefixes stay isolated cleanly (`gitlee:v1:*` for app cache/rate limits vs `celery` / `celery-task-meta-*` for Celery).
2. **TLS Verification (`rediss://`):**
   - `RedisManager` (`backend/app/cache/redis.py`) enables `ssl_cert_reqs=ssl.CERT_REQUIRED`, `retry_on_timeout=True`, and `health_check_interval=30`.
   - `celery_app.py` configures `broker_use_ssl` and `redis_backend_use_ssl` automatically whenever `rediss://` is active, plus `socket_timeout` / `socket_connect_timeout` / `retry_on_timeout=True`.
3. **Resilient Degradation:**
   - Cache faults (`CacheStore`) degrade gracefully to cache misses without breaking API responses, and rate limiting enters a 15-second fail-open cooldown without logging Redis credentials.
4. **Celery Command Optimization & Alternative Result Backend Note:**
   - Running a persistent Celery worker + Celery Beat polls Redis continuously. In production on Oracle + Upstash free tier:
     - Set **`GITLEE_CELERY_BEAT_ENABLED=false`** and move scheduled tasks to **GitHub Actions** (`scheduled-sync.yml`, `scheduled-maintenance.yml`) so Beat does not wake every 15 minutes burning Upstash commands.
     - Set **`GITLEE_CELERY_WORKER_CONCURRENCY=1`** and only enable the `worker` Compose profile when async background syncs are actively required (or inspect Upstash command consumption in the Upstash dashboard).
     - Note: Celery stores task states/results in Redis DB `0` with `result_expires=3600` (1 hour) so result keys expire automatically. If Upstash command volume is ever exceeded during heavy sync storms, you may point `CELERY_RESULT_BACKEND` to `db+postgresql://...` (`psycopg` or async fallback note: Gitlee tracks full job state persistently inside PostgreSQL `sync_jobs` via `SyncJobRepository`, so Redis result backend only carries Celery `celery_task_id` state!).

---

## 3. Production Environment Configuration

```env
REDIS_URL=rediss://default:<UPSTASH_TOKEN>@<SUBDOMAIN>.upstash.io:6379/0
GITLEE_REDIS_SINGLE_DB=true
REDIS_SOCKET_TIMEOUT_SECONDS=5
REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS=5
```

Leave `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` unset so Gitlee derives them cleanly with DB `0` from `REDIS_URL`.

---

## 4. Verification Checklist Against Live Upstash

Once `REDIS_URL` is configured on the Oracle VM:

1. **Redis Ping & Cache Set/Get:**
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file /opt/gitlee/.env run --rm backend python -c "import asyncio; from app.cache.redis import redis_manager; from app.cache.store import CacheStore; async def main(): print('ping:', await redis_manager.ping()); cs = CacheStore(); print('set:', await cs.set_json('gitlee:v1:smoke', {'ok': True}, 60)); print('get:', await cs.get_json('gitlee:v1:smoke')); await cs.delete('gitlee:v1:smoke'); await redis_manager.close(); asyncio.run(main())"
   ```
2. **Rate Limiter Check:** verify `/api/v1/session` succeeds and sets counter `gitlee:v1:ratelimit:session_create:...` cleanly without Redis errors in JSON logs.
3. **Celery Broker + Result Check (when worker enabled):** trigger a manual sync (`POST /api/v1/sync/github/{username}`) or run `ping_task.delay("ok").get(timeout=15)` in an interactive one-shot container with worker running.
