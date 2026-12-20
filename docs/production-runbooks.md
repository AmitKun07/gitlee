# Gitlee Operational Runbooks

Use these procedures on Windows PowerShell (`docker compose`) or Linux deployment hosts (`prod` overlay).

## 1. Initial Production Environment Setup

```powershell
Copy-Item .env.example .env
# Edit .env with strong POSTGRES_PASSWORD, production CORS_ORIGINS, NEXT_PUBLIC_API_BASE_URL, and optional GITHUB_TOKEN
docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q
```

## 2. Database Migration (Controlled)

Always back up before migrating:

```powershell
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm migrate
```

To inspect current migration revision:

```powershell
docker exec gitlee-backend alembic current
```

## 3. PostgreSQL Backup & Isolated Restore

### Create Backup
```powershell
docker exec gitlee-postgres pg_dump -U gitlee -d gitlee -Fc -f /tmp/gitlee_backup.dump
docker cp gitlee-postgres:/tmp/gitlee_backup.dump .\gitlee_backup.dump
```

### Restore into Isolated Verification Database
```powershell
docker exec gitlee-postgres createdb -U gitlee gitlee_restore_check
docker cp .\gitlee_backup.dump gitlee-postgres:/tmp/gitlee_restore.dump
docker exec gitlee-postgres pg_restore -U gitlee -d gitlee_restore_check --clean --if-exists --no-owner /tmp/gitlee_restore.dump
docker exec gitlee-postgres psql -U gitlee -d gitlee_restore_check -c "SELECT version_num FROM alembic_version;"
```

## 4. Service Restarts & Graceful Shutdown

```powershell
# Restart API without disturbing Postgres/Redis
docker compose -f docker-compose.yml -f docker-compose.prod.yml restart backend

# Restart Celery worker and Beat scheduler
docker compose -f docker-compose.yml -f docker-compose.prod.yml restart worker beat
```

## 5. Redis Maintenance & Session Cleanup

- Flush expired/revoked anonymous sessions manually via Celery or inspect counts:
  ```powershell
  docker exec gitlee-backend python -c "import asyncio; from app.tasks.jobs.session import _purge_expired_sessions_async; print(asyncio.run(_purge_expired_sessions_async()))"
  ```
- Inspect Redis memory usage:
  ```powershell
  docker exec gitlee-redis redis-cli INFO memory
  ```

## 6. Log & Incident Investigation

1. Capture the failing request's `X-Request-ID` response header or `request_id` JSON error field.
2. Search container JSON logs by `request_id`:
   ```powershell
   docker compose logs --since 30m backend worker | Select-String "<request_id>"
   ```
3. Check readiness and Prometheus counters:
   ```powershell
   curl.exe -s http://127.0.0.1:8000/health/ready
   curl.exe -s http://127.0.0.1:8000/metrics
   ```

## 7. Application Rollback & Version Upgrades

1. **Upgrade**: Pull immutable tag `<new_sha>`, take backup, run `migrate`, deploy app containers, verify `/health/ready` and smoke workflow.
2. **Rollback**: Switch backend/worker/beat/frontend image tags back to `<previous_sha>`, run `up -d --no-deps backend worker beat frontend`, and re-check `/health/ready`. Avoid running `alembic downgrade` against production data unless the migration was strictly verified reversible without data loss.
