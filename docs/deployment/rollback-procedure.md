# Gitlee Production Rollback Procedure

Safe rollback steps for the Oracle Cloud backend/worker, Vercel frontend, and Neon PostgreSQL schema without losing user session data or breaking other services.

---

## 1. Fast Code Rollback on Oracle VM (`gitlee-api` & `gitlee-worker`)

During every run of `scripts/deploy_oracle.sh`, the previous working commit SHA is recorded in `/opt/gitlee/.last_good_sha`.

```bash
# Option A: Roll back to automatic last-known-good checkpoint
sudo bash /opt/gitlee/scripts/rollback.sh

# Option B: Roll back to a specific verified commit SHA
sudo bash /opt/gitlee/scripts/rollback.sh <GOOD_COMMIT_SHA>
```

What `rollback.sh` does safely:
1. Refuses to run if `/opt/gitlee` has dirty local edits (never runs `git reset --hard`).
2. Checks out the previous good commit cleanly.
3. Re-syncs Python packages in `/opt/gitlee/backend/.venv`.
4. Restarts `gitlee-api.service` and `gitlee-worker.service`.
5. Runs `scripts/health_check.sh` across `/health`, `/health/ready`, and `/api/v1/health`.

---

## 2. Config / Systemd / Nginx Rollback

Backups of prior Nginx and Systemd unit files are saved automatically in `/opt/gitlee/backups/<timestamp>/`:

```bash
ls -la /opt/gitlee/backups/
# Restore a backed-up Nginx or Systemd config if needed:
sudo cp /opt/gitlee/backups/<timestamp>/gitlee.conf /etc/nginx/sites-available/gitlee.conf
sudo nginx -t && sudo systemctl reload nginx
```

`/etc/gitlee/.env.production` is never overwritten by deployment or rollback scripts.

---

## 3. Vercel Frontend Rollback

1. Open Vercel Project -> **Deployments**.
2. Locate the previous working Production deployment.
3. Click **Promote to Production** (or revert the Git commit and push to `main`).

---

## 4. Database Schema Rollback Policy (Neon PostgreSQL)

- **Prefer additive backward-compatible migrations** so rolling back backend code works without touching database tables.
- Never run `alembic downgrade` blindly in production:
  1. Take a snapshot/branch in Neon Console (or `pg_dump "$DIRECT_DATABASE_URL" -Fc > pre-rollback.dump`).
  2. Inspect exact SQL changes first:
     ```bash
     cd /opt/gitlee/backend
     sudo -u gitlee env GITLEE_ENV=production GITLEE_ENV_FILE=/etc/gitlee/.env.production \
       .venv/bin/alembic downgrade -1 --sql
     ```
  3. Only if explicitly approved and non-destructive, execute with `GITLEE_ALLOW_PRODUCTION_MIGRATION=true`.
