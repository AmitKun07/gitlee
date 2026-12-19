# Gitlee Architecture

## System Overview

Gitlee separates presentation, API orchestration, provider integration adapters, background task execution, persistence, and AI tool exposure into clean, decoupled boundaries:

```text
+-----------------------+        HTTP/JSON        +-------------------------+
|   Next.js Frontend    | ----------------------> |    FastAPI Backend      |
|  (localhost:3000)     |                         |   (localhost:8000)      |
+-----------------------+                         +------------+------------+
                                                               |
+-----------------------+   HTTPX (/api/v1/health)             |
|   MCP Server (stdio)  | -------------------------------------+
|   (Claude Desktop)    |                         +------------+------------+
+-----------------------+                         |                         |
                                                  v                         v
                                        +-----------------+       +-----------------+
                                        |  PostgreSQL 17  |       |     Redis 7     |
                                        |   (asyncpg)     |       | (Cache & Queue) |
                                        +-----------------+       +--------+--------+
                                                                           ^
                                                                           |
                                                                  +--------+--------+
                                                                  | Celery Worker & |
                                                                  |   Celery Beat   |
                                                                  +-----------------+
```

## Component Responsibilities

### 1. Frontend (`frontend/`)
- Next.js 15 App Router with React 19 and TypeScript strict mode (`strict: true`).
- Tailwind CSS v4 dark responsive dashboard shell with Overview (`/`), Compare (`/compare`), Analytics (`/analytics`), and Profile (`/profile`) routes.
- Configured with TanStack Query (`QueryProvider`), Lucide React, Recharts, Zod, React Hook Form, Framer Motion, `date-fns`, and `shadcn/ui` utilities (`components.json`, `src/lib/utils.ts`).

### 2. Backend (`backend/`)
Layered architecture under `backend/app/`:
- `api/` & `api/v1/endpoints/`: HTTP routing, request/response schemas, health probes, and Phase 1A prepared route modules (`profiles`, `github`, `leetcode`, `activity`).
- `core/`: Pydantic Settings (`config.py`) and structured stdout logging (`logging.py`).
- `db/`: SQLAlchemy 2.0 async engine, `async_sessionmaker`, `DeclarativeBase`, and session DI (`get_db_session`).
- `models/`: SQLAlchemy 2.x declarative models (`DeveloperProfile`, `GitHubProfile`, `LeetCodeProfile`, `GitHubActivity`, `LeetCodeSubmission`, `DailyActivity`, `SyncJob`).
- `schemas/`: Normalized Pydantic v2 contracts (`NormalizedDeveloperProfile`, `GitHubActivityRecord`, `LeetCodeSubmissionRecord`, `LeetCodeStatsRecord`, `DailyActivityRecord`) and API response models.
- `repositories/`: Protocol interfaces and SQLAlchemy async implementations encapsulating all database queries and idempotent PostgreSQL `ON CONFLICT` upserts.
- `services/`: Business logic (`HealthService`, `ProfileService`, `ActivityService`, `SyncOrchestrationService`, and pure `normalization.py` daily aggregation/timezone conversion).
- `integrations/`: Isolated provider clients and adapters built on `BaseHTTPClient` (HTTPX pooling, explicit timeouts, retry policy, rate-limit header awareness):
  - `integrations/github/`: `GitHubClient`, `GitHubProfileAdapter`, `GitHubContributionAdapter`, `GitHubActivityAdapter`
  - `integrations/leetcode/`: `LeetCodeClient`, `LeetCodeProfileAdapter`, `LeetCodeSubmissionAdapter`, `LeetCodeStatisticsAdapter`
- `cache/`: `RedisManager`, namespaced `CacheKeys` (`gitlee:v1:*`), `CacheTTL` policies, and `CacheStore`.
- `tasks/`: Celery application (`celery_app.py`) using JSON serialization and Redis broker/result backend, periodic Beat jobs (`jobs/health.py`), and sync task templates (`jobs/sync.py`).

### 3. MCP Server (`mcp-server/`)
- Standalone Python application built on the official `mcp` Python SDK (`FastMCP("gitlee")`).
- Communicates over `stdio` transport with all diagnostic logs sent strictly to `stderr`.
- Never connects directly to PostgreSQL; communicates exclusively with the FastAPI backend over HTTPX (`GitleeBackendClient`) using `GITLEE_API_BASE_URL`.

### 4. Infrastructure (`docker-compose.yml`)
- Orchestrates `postgres` (`postgres:17-alpine`), `redis` (`redis:7-alpine`), `backend`, `worker`, `beat`, and `frontend` over the `gitlee-net` bridge network with persistent volumes (`postgres_data`, `redis_data`) and health checks.
- The MCP server is intentionally excluded from Docker Compose so it runs natively over `stdio` for Claude Desktop and local MCP clients.
