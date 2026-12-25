# Gitlee Oracle Cloud Operations Runbook

Operational commands for maintaining `gitlee-server` (`140.245.207.251`), Ubuntu 24.04, Nginx, Systemd services, Neon PostgreSQL, and Upstash Redis.

---

## 1. SSH Access from Windows PowerShell

```powershell
ssh -i "$env:USERPROFILE\.ssh\<your-oracle-key>.key" ubuntu@140.245.207.251
```

---

## 2. Routine Service Management Commands (on Oracle VM)

| Task | Command |
| --- | --- |
| Inspect service status | `sudo systemctl status gitlee-api gitlee-worker nginx` |
| Restart FastAPI backend | `sudo systemctl restart gitlee-api` |
| Restart Celery worker | `sudo systemctl restart gitlee-worker` |
| Validate & reload Nginx | `sudo nginx -t && sudo systemctl reload nginx` |
| View API logs (live / recent) | `sudo journalctl -u gitlee-api -n 100 -f` |
| View Worker logs | `sudo journalctl -u gitlee-worker -n 100 -f` |
| View Nginx access & error logs | `sudo tail -n 100 /var/log/nginx/access.log /var/log/nginx/error.log` |
| Check RAM & Swap usage | `free -h && swapon --show && ps aux --sort=-%mem \| head -n 15` |
| Check disk usage | `df -h` |
| Run full health check | `bash /opt/gitlee/scripts/health_check.sh https://<API_DOMAIN>` |

---

## 3. Database & Redis Verification (No Secrets Printed)

```bash
cd /opt/gitlee/backend
sudo -u gitlee env GITLEE_ENV=production GITLEE_ENV_FILE=/etc/gitlee/.env.production \
  .venv/bin/python -m app.scripts.check_environment

sudo -u gitlee env GITLEE_ENV=production GITLEE_ENV_FILE=/etc/gitlee/.env.production \
  .venv/bin/python -c "import asyncio; from app.db.session import check_database_health, close_database; from app.cache.redis import redis_manager; async def main(): print('DB:', await check_database_health()); print('Redis:', await redis_manager.ping()); await redis_manager.close(); await close_database(); asyncio.run(main())"
```

---

## 4. Deploying a New Release

```bash
sudo bash /opt/gitlee/scripts/deploy_oracle.sh --ref origin/main
```

If an approved schema migration is included (after taking a Neon backup via `pg_dump` or Neon branch):

```bash
sudo GITLEE_ALLOW_PRODUCTION_MIGRATION=true bash /opt/gitlee/scripts/deploy_oracle.sh --ref origin/main --run-migrations
```

---

## 5. Rotating Credentials & Updating DNS / SSL / Vercel

1. **Rotate DB/Redis/GitHub/Maintenance credentials:**
   - Update `/etc/gitlee/.env.production` cleanly (`sudo chmod 640`), then restart `sudo systemctl restart gitlee-api gitlee-worker`.
   - If `GITLEE_MAINTENANCE_TOKEN` changed, update GitHub repository Secret `GITLEE_MAINTENANCE_TOKEN` simultaneously.
2. **Renew/Update Origin TLS Certificate:**
   - Place updated `.pem` and `.key` in `/etc/ssl/cloudflare/` (`chmod 600` on `.key`), verify `sudo nginx -t`, then `sudo systemctl reload nginx`.
3. **Update DNS / Vercel Env Vars:**
   - Update Cloudflare `A` record `<API_DOMAIN>` -> `140.245.207.251` (proxied).
   - Update `NEXT_PUBLIC_API_BASE_URL` (and `API_PROXY_TARGET` if set) in Vercel Project Settings -> Production, then trigger a Production Redeploy.

---

## 6. Failure Mode & Auto-Recovery Behavior

| Failure Event | System Behavior & Recovery |
| --- | --- |
| **Oracle VM reboots** | `nginx`, `gitlee-api`, and `gitlee-worker` are enabled via Systemd (`multi-user.target`) and `/swapfile` mounts automatically via `/etc/fstab`. |
| **FastAPI process crashes** | Systemd restarts `gitlee-api` after `5s` (`Restart=on-failure`, burst limit 5 per 120s). |
| **Worker crashes** | Systemd restarts `gitlee-worker` after `10s`; unacknowledged tasks (`task_acks_late=True`, `task_reject_on_worker_lost=True`) re-queue cleanly. |
| **Upstash Redis temporary outage** | Rate limiter fails open with 15s cooldown; cache operations degrade cleanly; `/health/ready` returns `503` until `PING` recovers. |
| **Neon PostgreSQL compute cold start / outage** | `DB_CONNECT_TIMEOUT_SECONDS=10` and `pool_pre_ping=True` absorb idle wakeups; `/health/ready` reports `503` during extended outage without crashing Uvicorn. |
| **Nginx restarts** | Reloads zero-downtime via `systemctl reload nginx` after `nginx -t` validation. |
| **Cloudflare edge unavailable** | Origin health remains observable on VM loopback (`127.0.0.1:8000/api/v1/health`); once Cloudflare recovers, traffic resumes without VM intervention. |
