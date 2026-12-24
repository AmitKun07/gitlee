# Gitlee Oracle Cloud Resource Budget (`VM.Standard.E2.1.Micro`)

**Target Hardware:** Oracle Always Free `VM.Standard.E2.1.Micro`  
- **CPU:** 1/8 OCPU (2 hardware threads burstable)  
- **Memory:** 1 GB RAM (must be paired with a **2 GB OS swap file**)  
- **Architecture:** Typically `x86_64` (`amd64`) — verify `uname -m` on the VM before pushing multi-arch or single-arch Docker images.

---

## 1. Memory Allocation Plan (~1,024 MB RAM + 2,048 MB Swap)

| Component | Configured Cap (`mem_limit`) | Expected RSS | Notes |
| --- | --- | --- | --- |
| **Host OS + Systemd + Journald** | — | ~160–220 MB | Ubuntu Minimal or Oracle Linux minimal recommended. |
| **Docker Engine + Containerd** | — | ~100–130 MB | Prune unused image layers cleanly after deployments (`docker image prune -f`). |
| **Nginx Reverse Proxy** | — | ~15–25 MB | Lightweight host TLS termination & `/api/` proxy. |
| **`gitlee-backend` (FastAPI / Uvicorn, 1 worker)** | `320m` (swap `640m`) | ~140–210 MB | Single worker process (`UVICORN_WORKERS=1`) + `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`. |
| **`gitlee-worker` (Celery, concurrency=1)** | `256m` (swap `512m`) | ~110–170 MB | Runs 1 forked task child (`--concurrency=1 --max-tasks-per-child=50`) + `NullPool`. |
| **`gitlee-beat` (Disabled in prod)** | `0 MB` (`profiles: ["beat"]`) | `0 MB` | Replaced by GitHub Actions scheduled workflows; saves ~100 MB RAM + Upstash polling commands. |
| **Local `postgres`, `redis`, `frontend`** | `0 MB` (`profiles: ["local-only"]`) | `0 MB` | Offloaded to Neon PostgreSQL, Upstash Redis, and Vercel. |
| **Headroom / Page Cache / Bursts** | — | ~200–300 MB | Protected by 2 GB swap file (`swapon`) to absorb occasional PDF report or Python GC spikes. |

---

## 2. Tuned Concurrency & Connection Defaults

| Setting | Local Dev | Oracle Prod | Why |
| --- | --- | --- | --- |
| `UVICORN_WORKERS` | `1` | `1` | Multiple Python workers duplicate ~150 MB memory footprint on 1/8 OCPU. |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `10` / `20` | `3` / `2` | Caps active API connections to Neon `-pooler` without exhausting memory or connections. |
| `GITLEE_CELERY_WORKER_CONCURRENCY` | `1` | `1` | Single-threaded execution avoids OOM during concurrent sync/calendar rebuilds. |
| `worker_prefetch_multiplier` | `1` | `1` | Prevents worker from hoarding unexecuted Redis tasks. |
| `--max-tasks-per-child` | `50` | `50` | Recycles Celery child memory cleanly after 50 sync/rebuild jobs. |
| `GITLEE_CELERY_BEAT_ENABLED` | `true` | `false` | Eliminates duplicate schedules and idle Upstash Redis command burn. |

---

## 3. Safe Worker Toggle Fallback (If Memory Pressure Occurs)

FastAPI runs independently from Celery:
- **Disable worker safely without breaking API startup or reads/exports/AI/analytics:**
  - Remove `worker` from `COMPOSE_PROFILES` in `/opt/gitlee/.env` (set `COMPOSE_PROFILES=`) and restart `systemctl reload gitlee` (or `docker compose ... up -d --remove-orphans`).
  - Manual sync triggers (`POST /api/v1/sync/...`) continue creating pending `SyncJob` rows and enqueuing to Upstash without crashing FastAPI; scheduled GitHub Actions workflows or on-demand CLI/worker runs can drain queued tasks whenever needed.
- **Never build Docker images directly on the `1 GB` VM:** Always build images in GitHub Actions (`.github/workflows/cd.yml`) or on a workstation and `docker pull` onto Oracle.
