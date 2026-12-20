# Gitlee MCP Server Documentation

## Overview

The `gitlee` MCP server (`mcp-server/`) is an independent Python application built with the official Python MCP SDK (`mcp.server.fastmcp.FastMCP`, tested with `mcp==1.30.0`).

- **Transport**: `stdio`
- **Server Name**: `gitlee`
- **Logging**: `stderr` only (never writes diagnostics to `stdout`)
- **Backend Communication**: Shared pooled async `httpx` client (`GitleeBackendClient`) with Pydantic v2 schema validation targeting `GITLEE_API_BASE_URL` and clean lifespan shutdown (`aclose()`). When targeting session-scoped endpoints, configure `GITLEE_SESSION_TOKEN` so `GitleeBackendClient` attaches the `X-Gitlee-Session` header.
- **Database Isolation**: Does **not** import SQLAlchemy or connect directly to PostgreSQL or Redis

## Available Tools (11 Tools)

| Tool | Required Args | Optional Args | Backend Endpoint |
| --- | --- | --- | --- |
| `gitlee_health` | — | — | `GET /api/v1/health` |
| `get_developer_profile` | `slug` | — | `GET /api/v1/profiles/{slug}` |
| `lookup_developer` | `provider`, `username` | — | `GET /api/v1/profiles/lookup/{provider}/{username}` |
| `get_github_profile` | `username` | — | `GET /api/v1/github/{username}/profile` |
| `get_github_activity` | `username` | `limit` (`1..100`, default `30`) | `GET /api/v1/github/{username}/activity` |
| `get_leetcode_profile` | `username` | — | `GET /api/v1/leetcode/{username}/profile` |
| `get_leetcode_submissions` | `username` | `limit` (`1..100`), `offset`, `difficulty`, `status`, `start_date`, `end_date` | `GET /api/v1/leetcode/{username}/submissions` |
| `get_leetcode_statistics` | `username` | — | `GET /api/v1/leetcode/{username}/statistics` |
| `get_unified_activity` | `slug` | `start_date`, `end_date` | `GET /api/v1/activity/{slug}/calendar` |
| `get_activity_summary` | `slug` | `start_date`, `end_date` | `GET /api/v1/activity/{slug}/summary` |
| `get_activity_streaks` | `slug` | — | `GET /api/v1/activity/{slug}/streaks` |

See [mcp-server/README.md](../mcp-server/README.md) for full parameter schemas, response fields, provider limitations (LeetCode `recentSubmissionList` recent window & GitHub `GITHUB_TOKEN` requirement for GraphQL contribution calendars), and deferred capabilities (`compare_developers`).

## Modular Extension Layout

Tool modules under `mcp-server/app/tools/`:

- `health.py` (`gitlee_health`)
- `profile.py` (`get_developer_profile`, `lookup_developer`)
- `github.py` (`get_github_profile`, `get_github_activity`)
- `leetcode.py` (`get_leetcode_profile`, `get_leetcode_submissions`, `get_leetcode_statistics`)
- `activity.py` (`get_unified_activity`, `get_activity_summary`, `get_activity_streaks`)
- `comparison.py` (reserved; deferred until backend comparison API exists)
- `analytics.py` (reserved)

## Running Manually on Windows

```powershell
cd mcp-server
$env:GITLEE_API_BASE_URL = "http://localhost:8000"
.\.venv\Scripts\python.exe -m app.server
```

## Claude Desktop Integration (Windows)

Add the following entry to `%APPDATA%\Claude\claude_desktop_config.json` (update `GITLEE_API_BASE_URL` if your FastAPI backend runs on another port):

```json
{
  "mcpServers": {
    "gitlee": {
      "command": "X:\\projects\\gitlee\\mcp-server\\.venv\\Scripts\\python.exe",
      "args": ["-m", "app.server"],
      "cwd": "X:\\projects\\gitlee\\mcp-server",
      "env": {
        "GITLEE_API_BASE_URL": "http://localhost:8000",
        "GITLEE_API_TIMEOUT_SECONDS": "10.0",
        "GITLEE_MCP_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

Restart Claude Desktop completely after saving the configuration, ensure PostgreSQL, Redis, and FastAPI are running (`http://localhost:8000/api/v1/health`), verify all 11 tools appear, and check `%APPDATA%\Claude\logs\mcp-server-gitlee.log` if troubleshooting is needed.
