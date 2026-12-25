# Gitlee Oracle Cloud Production Deployment Guide

Complete guide for deploying the Gitlee FastAPI backend and Celery background worker onto Oracle Cloud (`gitlee-server`, Ubuntu 24.04, `VM.Standard.E2.1.Micro`), while keeping the Next.js frontend on Vercel and external persistence on Neon PostgreSQL + Upstash Redis.

---

## 1. Target Architecture

```text
Browser
   |
   v
Vercel Next.js Frontend (https://gitlee-esfm.vercel.app or custom frontend domain)
   |
   v
Permanent Backend Domain (https://<API_DOMAIN>)
   |
   v
Cloudflare DNS / WAF / Full (Strict) TLS
   |
   v
Oracle Cloud VM (gitlee-server, 140.245.207.251, Ubuntu 24.04)
Nginx (:80 -> :443 redirect, :443 Origin TLS -> 127.0.0.1:8000)
   |
   +--> gitlee-api.service (1 Uvicorn worker, Native Python .venv)
   |        |
   |        +---> Neon PostgreSQL (DATABASE_URL pooled, DIRECT_DATABASE_URL migrations)
   |        +---> Upstash Redis (TLS rediss://, Single-DB 0)
   |
   +--> gitlee-worker.service (1 Celery worker, concurrency=1, Native Python .venv)
```

---

## 2. Oracle VM Inventory & Resource Design (1 GB RAM)

| Property | Value |
| --- | --- |
| VM Name | `gitlee-server` |
| OS | Ubuntu 24.04 LTS |
| Shape | `VM.Standard.E2.1.Micro` (1 OCPU / 1 GB RAM) |
| Public IPv4 / Private IPv4 | `140.245.207.251` / `10.0.1.86` |
| SSH User | `ubuntu` |
| VCN / Subnet | `loadtest-ai-vcn` / `project-2-public-subnet` (`10.0.1.0/24`) |
| Route Table | `loadtest-ai-public-rt` (Internet Gateway) |
| Security List / NSG | `gitlee-security-list` / `project-2-nsg` |

### Why Native Virtualenv + Systemd (Instead of Docker on VM)

- Eliminates Docker Engine + Containerd daemon overhead (~100–130 MB RAM saved on 1 GB VM).
- No local PostgreSQL or local Redis server is installed (offloaded to Neon & Upstash).
- Paired with an idempotent **2 GB OS swap file** (`/swapfile`, `vm.swappiness=20`).
- `gitlee-api.service`: `UVICORN_WORKERS=1`, `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`, `MemoryHigh=320M`, `MemoryMax=420M`.
- `gitlee-worker.service`: `--concurrency=1`, `--max-tasks-per-child=50`, `MemoryHigh=260M`, `MemoryMax=360M`.
- **Celery Beat disabled (`GITLEE_CELERY_BEAT_ENABLED=false`)** because `.github/workflows/scheduled-sync.yml` and `scheduled-maintenance.yml` trigger scheduled work externally without consuming VM RAM or Upstash idle polling quota.

> **Capacity caveat:** Passing `/health` proves liveness/connectivity, not high-concurrency scalability. On `VM.Standard.E2.1.Micro` (1 GB RAM, 1 OCPU), keep traffic bounded with Nginx rate/body caps (`2m`), FastAPI Redis rate limiting, and `concurrency=1`.

---

## 3. Directory & Permissions Layout on Oracle VM

```text
/opt/gitlee/
├── backend/
│   ├── .venv/
│   └── ...
├── logs/
├── backups/
├── scripts/
└── infrastructure/

/etc/gitlee/
└── .env.production        # owner root:gitlee, permissions 640 (never committed)

/etc/nginx/sites-available/gitlee.conf
/etc/ssl/cloudflare/<API_DOMAIN>.pem
/etc/ssl/cloudflare/<API_DOMAIN>.key
/etc/systemd/system/gitlee-api.service
/etc/systemd/system/gitlee-worker.service
```

---

## 4. Connect via SSH from Windows PowerShell

```powershell
# Connect using your Oracle Cloud private key (never share or commit the key)
ssh -i "$env:USERPROFILE\.ssh\<your-oracle-key>.key" ubuntu@140.245.207.251
```

---

## 5. Step-by-Step Initial Setup on Ubuntu 24.04 VM

1. **Inspect VM isolation & existing services (before modifying anything):**
   ```bash
   free -h
   df -h
   ss -tulpn
   sudo systemctl list-units --type=service --state=running
   ```
2. **Bootstrap swap, OS packages, non-root `gitlee` user, and `/opt/gitlee`:**
   ```bash
   git clone https://github.com/AmitKun07/gitlee.git /tmp/gitlee-bootstrap
   sudo bash /tmp/gitlee-bootstrap/scripts/setup_oracle_vm.sh
   rm -rf /tmp/gitlee-bootstrap
   ```
3. **Configure `/etc/gitlee/.env.production`:**
   ```bash
   sudo nano /etc/gitlee/.env.production
   ```
   Fill in your Neon `DATABASE_URL` (`-pooler.`) & `DIRECT_DATABASE_URL`, Upstash `REDIS_URL` (`rediss://`), `CORS_ORIGINS`, `GITHUB_TOKEN`, `GITLEE_MAINTENANCE_TOKEN`, `API_HOST=127.0.0.1`, `API_PORT=8000`, `GITLEE_TRUSTED_PROXY_HEADERS=true`, and `GITLEE_SESSION_COOKIE_SECURE=true`.
   Verify file permissions remain strict (`640 root:gitlee`):
   ```bash
   sudo chown root:gitlee /etc/gitlee/.env.production
   sudo chmod 640 /etc/gitlee/.env.production
   ```
4. **Verify Alembic status & apply approved migrations safely:**
   ```bash
   cd /opt/gitlee/backend
   sudo -u gitlee env GITLEE_ENV=production GITLEE_ENV_FILE=/etc/gitlee/.env.production .venv/bin/alembic current
   # Only run after reviewing pending migrations and taking a Neon backup:
   # sudo bash /opt/gitlee/scripts/deploy_oracle.sh --run-migrations  # with GITLEE_ALLOW_PRODUCTION_MIGRATION=true
   ```
5. **Install Cloudflare Origin Certificate & Nginx reverse proxy:**
   - Generate an Origin CA certificate in Cloudflare (`api.example.com` -> your permanent `<API_DOMAIN>`), and install `.pem` + `.key` (`chmod 600` on `.key`) under `/etc/ssl/cloudflare/`.
   - Install `infrastructure/nginx/gitlee.conf` (replacing `api.example.com` with your real `<API_DOMAIN>`):
     ```bash
     sudo cp /opt/gitlee/infrastructure/nginx/gitlee.conf /etc/nginx/sites-available/gitlee.conf
     sudo sed -i 's/api.example.com/<API_DOMAIN>/g' /etc/nginx/sites-available/gitlee.conf
     sudo ln -sf /etc/nginx/sites-available/gitlee.conf /etc/nginx/sites-enabled/gitlee.conf
     sudo nginx -t && sudo systemctl enable --now nginx && sudo systemctl reload nginx
     ```
6. **Deploy Systemd services and verify:**
   ```bash
   sudo bash /opt/gitlee/scripts/deploy_oracle.sh
   bash /opt/gitlee/scripts/health_check.sh "https://<API_DOMAIN>"
   ```

---

## 6. DNS, Cloudflare SSL & Vercel Variables

1. **Cloudflare DNS:** Create proxied `A` record `<API_DOMAIN>` -> `140.245.207.251`. Set Cloudflare SSL/TLS to **Full (strict)** once Nginx Origin CA cert is active. Add a Cloudflare Cache Rule to **Bypass cache** for `/api/*` and `/health*`.
2. **Vercel Production Environment Variables (`frontend` project):**
   - `NEXT_PUBLIC_API_BASE_URL=https://<API_DOMAIN>`
   - `NEXT_PUBLIC_SITE_URL=https://<FRONTEND_DOMAIN>`
   - `NEXT_PUBLIC_USE_API_PROXY=true` (recommended when frontend `*.vercel.app` and backend `<API_DOMAIN>` are on different registrable domains so `HttpOnly` `SameSite=Lax` cookies stay first-party; set `false` only when both share one parent domain such as `app.domain.com` + `api.domain.com`).
   - Optional server-only proxy upstream override: `API_PROXY_TARGET=https://<API_DOMAIN>`.
   - Trigger a Vercel redeploy after saving variables.

---

## 7. CI/CD Automation (`.github/workflows/ci.yml` & `cd.yml`)

- `ci.yml` validates frontend (`lint`, `typecheck`, `test`, `build`), backend (`ruff`, `alembic upgrade head`, `pytest`), `mcp-server`, Docker Compose configs, deployment script bash syntax (`bash -n`), and template secret scans.
- `cd.yml` runs pre-deploy CI checks first and then deploys cleanly over SSH (`workflow_dispatch`) using GitHub secrets `ORACLE_SSH_HOST`, `ORACLE_SSH_USER`, `ORACLE_SSH_KEY`, and optional `ORACLE_SSH_PORT`.
