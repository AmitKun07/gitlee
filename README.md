# Gitlee

Gitlee is a full-stack developer intelligence platform built on Next.js 15, FastAPI, PostgreSQL 17, Redis 7, Celery, and a standalone Model Context Protocol (MCP) server for AI client integration.

## Repository Structure

```text
gitlee/
├── frontend/          # Next.js 15 + TypeScript + Tailwind CSS dashboard
├── backend/           # FastAPI + SQLAlchemy 2.0 async + Alembic + Celery
├── mcp-server/        # Standalone Python MCP server (stdio transport)
├── scripts/           # Windows PowerShell setup & dev scripts
├── docs/              # Architecture, schema, API, and MCP documentation
├── .github/workflows/ # CI/CD pipeline
├── docker-compose.yml # Full stack container orchestration
└── .env.example       # Environment template
```

## Prerequisites (Windows)

- **Node.js 22+** (use `npm.cmd` and `npx.cmd` in Windows PowerShell if `npm.ps1` is blocked by execution policy)
- **Python 3.12+** (tested with Python 3.13)
- **Docker Desktop** with Docker Compose v2 (`docker compose`)

## Quick Start (Windows PowerShell)

1. **Run the setup script** (detects Node/Python/Docker, creates `.env` if missing without overwriting an existing `.env`, installs frontend packages via `npm.cmd`, and creates `.venv` environments for `backend` and `mcp-server`):

   ```powershell
   .\scripts\setup.ps1
   ```

2. **Start the full containerized stack**:

   ```powershell
   .\scripts\dev.ps1 -Mode docker
   ```

   Or run **PostgreSQL + Redis in Docker** with **local hot-reload services**:

   ```powershell
   .\scripts\dev.ps1 -Mode local
   ```

3. **Verify endpoints**:
   - Frontend Dashboard: http://localhost:3000
   - Backend Liveness: http://localhost:8000/health/live
   - Backend Readiness: http://localhost:8000/health/ready
   - Backend API Health: http://localhost:8000/api/v1/health

## Running Individual Checks on Windows

### Frontend

```powershell
cd frontend
npm.cmd install
npm.cmd run lint
npx.cmd tsc --noEmit
npm.cmd run build
```

### Backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m ruff check app tests alembic
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -v
```

### MCP Server (Standalone stdio)

```powershell
cd mcp-server
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m app.server
```

## Documentation

- [Release Notes (v1.0.0)](docs/v1.0-release-notes.md)
- [Changelog](CHANGELOG.md)
- [Architecture Overview](docs/architecture.md)
- [Anonymous Browser Session Architecture](docs/session-architecture.md)
- [Security Threat Model](docs/security-threat-model.md)
- [Deployment Guide & Checklist](docs/deployment-guide.md)
- [Production Operational Runbooks](docs/production-runbooks.md)
- [Database Schema](docs/database-schema.md)
- [API Documentation](docs/api-documentation.md)
- [Frontend Data Layer](docs/frontend-data-layer.md)
- [MCP Server & Claude Desktop Integration](docs/mcp-documentation.md)
- [MCP Tools Reference](mcp-server/README.md)
