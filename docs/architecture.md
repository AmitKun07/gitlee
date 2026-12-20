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
- Compact near-black developer-tool design system (`Electric Violet #8b5cf6` primary, `Cyan #22d3ee` secondary, monospaced headers and tabular metric numerals) mounted in a collapsible `AppShell` covering 10 routes: Overview (`/`), Profile (`/profile`), GitHub (`/github`), LeetCode (`/leetcode`), Unified Activity (`/activity`), Analytics (`/analytics`), Insights (`/insights`), Compare (`/compare`), AI Coach (`/ai-coach`), and Settings (`/settings`).
- Configured with `SessionProvider` (cookie-based anonymous browser workspace bootstrap + cache reset on session replacement), TanStack Query (`QueryProvider`), Lucide React, Recharts, Zod, React Hook Form, Framer Motion, `date-fns`, and modular UI primitives (`src/components/ui/{button,card,badge,table}.tsx`).

### 2. Backend (`backend/`)
Layered architecture under `backend/app/`:
- `api/` & `api/v1/endpoints/`: HTTP routing, request/response schemas, health probes, and active domain endpoints (`profiles`, `github`, `leetcode`, `sync`, `activity`, `comparison`, `analytics`, `intelligence`, `ai`).
- `core/`: Pydantic Settings (`config.py`), structured stdout logging (`logging.py`), anonymous session cookie/CSRF helpers (`session_security.py`), deterministic comparison helpers (`comparison_metrics.py`), and centralized analytics metric definitions/calculators (`analytics_metrics.py`).
- `db/`: SQLAlchemy 2.0 async engine, `async_sessionmaker`, `DeclarativeBase`, and session DI (`get_db_session`).
- `models/`: SQLAlchemy 2.x declarative models (`AnonymousSession`, `DeveloperProfile`, `GitHubProfile`, `LeetCodeProfile`, `GitHubActivity`, `GitHubEvent`, `LeetCodeSubmission`, `DailyActivity`, `SyncJob`).
- `schemas/`: Normalized Pydantic v2 contracts and domain response schemas (`session.py`, `activity.py`, `analytics.py`, `comparison.py`, `profile.py`).
- `repositories/`: Protocol interfaces and SQLAlchemy async implementations encapsulating all database queries (`session`, `profile`, `activity`, `sync_job`, `comparison`, `analytics`).
- `services/`: Business logic (`HealthService`, `SessionService`, `ProfileService`, `ActivityService`, `SyncOrchestrationService`, `ComparisonService`, `AnalyticsService`, and `normalization.py`).
- `intelligence/`: Deterministic, rule-based Developer Intelligence Engine (`engine.py`, `service.py`, `schemas.py`, `analyzers/`, `rules/`).
- `ai/`: Optional AI Developer Coach (`providers/` `mock`/`ollama`/`openai_compatible`, `context/` builder & sanitization, `prompts/`, `tools/` allowlisted service wrappers, `conversation/` ephemeral Redis store & guardrails).
- `integrations/`: Isolated provider clients and adapters built on `BaseHTTPClient` (HTTPX pooling, explicit timeouts, retry policy, rate-limit header awareness):
  - `integrations/github/`: `GitHubClient`, `GitHubProfileAdapter`, `GitHubContributionAdapter`, `GitHubActivityAdapter`
  - `integrations/leetcode/`: `LeetCodeClient`, `LeetCodeProfileAdapter`, `LeetCodeSubmissionAdapter`, `LeetCodeStatisticsAdapter`
- `cache/`: `RedisManager`, namespaced `CacheKeys` (`gitlee:v1:*` and per-session `gitlee:v1:session:{session_id}:*`), `CacheTTL` policies, and `CacheStore`.
- `tasks/`: Celery application (`celery_app.py`) using JSON serialization and Redis broker/result backend, periodic Beat jobs (`jobs/health.py`, `jobs/session.py`), and sync task templates (`jobs/sync.py`).

### 3. MCP Server (`mcp-server/`)
- Standalone Python application built on the official `mcp` Python SDK (`FastMCP("gitlee")`).
- Communicates over `stdio` transport with all diagnostic logs sent strictly to `stderr`.
- Never connects directly to PostgreSQL; communicates exclusively with the FastAPI backend over HTTPX (`GitleeBackendClient`) using `GITLEE_API_BASE_URL`.

### 4. Infrastructure (`docker-compose.yml`)
- Orchestrates `postgres` (`postgres:17-alpine`), `redis` (`redis:7-alpine`), `backend`, `worker`, `beat`, and `frontend` over the `gitlee-net` bridge network with persistent volumes (`postgres_data`, `redis_data`) and health checks.
- The MCP server is intentionally excluded from Docker Compose so it runs natively over `stdio` for Claude Desktop and local MCP clients.
