# Gitlee Database Setup — Neon Managed PostgreSQL 17

Gitlee uses **SQLAlchemy 2.x async (`asyncpg`)** and **Alembic** (`0001`–`0008`). Neon PostgreSQL replaces the local `postgres` container in production while keeping `POSTGRES_*` variables intact for local development.

---

## 1. Creating the Neon Project & Region Selection

1. Sign in to the [Neon Console](https://console.neon.tech) and create a new project named **`gitlee-prod`** (PostgreSQL **17**).
2. **Select a region closest to your Oracle Cloud VM** (for example, if Oracle VM is in `ap-mumbai-1`, `us-ashburn-1`, or `eu-frankfurt-1`, select the matching AWS Neon region such as `ap-south-1`, `us-east-1`, or `eu-central-1` to minimize round-trip latency).
3. Keep the default database name (`neondb` or create `gitlee`) and create a dedicated least-privilege database role if preferred.

---

## 2. Retrieving Pooled vs Direct Connection Strings

Neon provides two connection hostnames inside **Connection Details**:

- **Pooled Connection (`-pooler.` hostname, PgBouncer transaction mode):**
  - Example: `postgresql://<USER>:<PASSWORD>@ep-example-123456-pooler.ap-south-1.aws.neon.tech/gitlee?sslmode=require&channel_binding=require`
  - **Use for runtime (`DATABASE_URL`)**: handles Oracle FastAPI / Celery burst connections cleanly.
- **Direct Connection (non-`-pooler.` hostname):**
  - Example: `postgresql://<USER>:<PASSWORD>@ep-example-123456.ap-south-1.aws.neon.tech/gitlee?sslmode=require&channel_binding=require`
  - **Use for migrations (`DIRECT_DATABASE_URL`)**: ensures Alembic transactional DDL locks and migration checks bypass PgBouncer transaction pooling.

### How Gitlee Normalizes Neon Strings Automatically
In `backend/app/core/config.py`, `normalize_asyncpg_database_url(...)`:
- Rewrites `postgres://` and `postgresql://` to `postgresql+asyncpg://`.
- Translates `sslmode=require` (or `verify-full`) into `asyncpg` TLS `connect_args` (`ssl="require"` or `ssl.create_default_context()`).
- Strips incompatible `channel_binding=require` query parameters so `asyncpg` never raises keyword errors.
- Detects `-pooler.` hostnames automatically and sets `statement_cache_size=0` (required by PgBouncer transaction pooling).

---

## 3. Production Environment Configuration

Add to `/opt/gitlee/.env` on the Oracle VM (never commit):

```env
DATABASE_URL=postgresql://<USER>:<PASSWORD>@<EP_HOST>-pooler.<REGION>.aws.neon.tech/gitlee?sslmode=require
DIRECT_DATABASE_URL=postgresql://<USER>:<PASSWORD>@<EP_HOST>.<REGION>.aws.neon.tech/gitlee?sslmode=require
DB_POOL_SIZE=3
DB_MAX_OVERFLOW=2
DB_POOL_RECYCLE_SECONDS=300
DB_POOL_TIMEOUT_SECONDS=30
DB_CONNECT_TIMEOUT_SECONDS=10
```

### Oracle VM Pool Sizing Notes
- On `VM.Standard.E2.1.Micro` (1 GB RAM), keep `DB_POOL_SIZE=3` and `DB_MAX_OVERFLOW=2` (at most 5 concurrent API pool sockets).
- Background Celery workers use `NullPool` cleanly (`sync.py`, `session.py`) so idle workers do not hold open database sockets while Neon scales to zero.
- `pool_pre_ping=True` and `DB_POOL_RECYCLE_SECONDS=300` automatically recover from Neon idle-compute suspends.

---

## 4. Running Alembic Migrations Safely

Never drop or reset production tables. Always run migrations using the direct endpoint (`DIRECT_DATABASE_URL` is read automatically by `backend/alembic/env.py`):

1. **Take a logical backup before migrating:**
   ```bash
   pg_dump "$DIRECT_DATABASE_URL" -Fc -f "gitlee-pre-migrate-$(date +%Y%m%d%H%M%S).dump"
   ```
2. **Inspect current & pending revisions:**
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file /opt/gitlee/.env run --rm backend alembic current
   docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file /opt/gitlee/.env run --rm backend alembic heads
   ```
3. **Apply additive upgrade to `head` (`0008_goals_and_achievements`):**
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file /opt/gitlee/.env run --rm migrate
   ```

---

## 5. Testing the Database Connection

Inside the Oracle VM (or CI runner with authorized `DATABASE_URL` / `DIRECT_DATABASE_URL`):

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file /opt/gitlee/.env run --rm backend python -c "import asyncio; from app.db.session import check_database_health, close_database; print(asyncio.run(check_database_health())); asyncio.run(close_database())"
```

Expected output: `(True, None)` — without exposing any credentials in logs or shell output.
