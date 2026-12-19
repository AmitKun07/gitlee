# Gitlee MCP Server

Standalone Python Model Context Protocol (MCP) server for **Gitlee**, built with the official Python MCP SDK (`mcp.server.fastmcp.FastMCP`, tested with `mcp==1.30.0`) using `stdio` transport and communicating exclusively with the Gitlee FastAPI REST API via a shared pooled `httpx.AsyncClient`.

> **Architecture Boundary**: The MCP server never connects directly to PostgreSQL or Redis, never queries GitHub or LeetCode directly, and never duplicates aggregation logic. All persistence and business logic lives in the FastAPI backend.

---

## Implemented MCP Tools (11 Tools)

### Health
- **`gitlee_health`**
  - **Purpose**: Check Gitlee FastAPI backend reachability and PostgreSQL/Redis readiness.
  - **Arguments**: None.
  - **Backend Endpoint**: `GET /api/v1/health`
  - **Output**: `reachable`, `backend_url`, `health` (`status`, `service`, `version`, `environment`, `checks`), `error`.
  - **Example**: `{}`

### Developer Profiles
- **`get_developer_profile`**
  - **Purpose**: Retrieve a unified Gitlee developer profile and linked GitHub/LeetCode summaries.
  - **Arguments**: `slug` (required, string, 1–100 lowercase alphanumeric/hyphen chars).
  - **Backend Endpoint**: `GET /api/v1/profiles/{slug}`
  - **Output**: `id`, `slug`, `display_name`, `timezone`, `avatar_url`, `bio`, `github_connected`, `leetcode_connected`, `github_profile`, `leetcode_profile`, `created_at`, `updated_at`, `ownership_note`.
  - **Limitation**: Provider links use public usernames and do not prove OAuth account ownership.
  - **Example**: `{"slug": "amit"}`

- **`lookup_developer`**
  - **Purpose**: Resolve a GitHub or LeetCode username to its linked Gitlee developer profile.
  - **Arguments**: `provider` (required: `"github"` | `"leetcode"`), `username` (required, string 1–100).
  - **Backend Endpoint**: `GET /api/v1/profiles/lookup/{provider}/{username}`
  - **Output**: `DeveloperProfileOutput`.
  - **Example**: `{"provider": "github", "username": "octocat"}`

### GitHub
- **`get_github_profile`**
  - **Purpose**: Retrieve a persisted GitHub profile.
  - **Arguments**: `username` (required, string 1–100).
  - **Backend Endpoint**: `GET /api/v1/github/{username}/profile`
  - **Output**: `username`, `display_name`, `avatar_url`, `bio`, `profile_url`, `public_repos`, `followers`, `following`, `last_synced_at`.
  - **Example**: `{"username": "octocat"}`

- **`get_github_activity`**
  - **Purpose**: Retrieve recent persisted public GitHub repository events.
  - **Arguments**: `username` (required, string 1–100), `limit` (optional, int `1..100`, default `30`).
  - **Backend Endpoint**: `GET /api/v1/github/{username}/activity`
  - **Output**: `username`, `total_events`, `items` (`event_id`, `event_type`, `repo_name`, `occurred_at`, `branch`, `commit_count`, `commits`), `note`.
  - **Limitation**: Public repository events represent recent public stream activity only—**not** the complete GitHub contribution calendar. Use `get_unified_activity` for contribution counts.
  - **Example**: `{"username": "octocat", "limit": 10}`

### LeetCode
- **`get_leetcode_profile`**
  - **Purpose**: Retrieve a persisted LeetCode profile and solved counts.
  - **Arguments**: `username` (required, string 1–100).
  - **Backend Endpoint**: `GET /api/v1/leetcode/{username}/profile`
  - **Output**: `username`, `display_name`, `avatar_url`, `bio`, `country`, `github_url`, `profile_url`, `ranking`, `total_solved`, `easy_solved`, `medium_solved`, `hard_solved`, `accepted_submissions`, `total_submissions`, `acceptance_rate`, `last_synced_at`.
  - **Example**: `{"username": "neal_wu"}`

- **`get_leetcode_submissions`**
  - **Purpose**: Retrieve filtered and paginated persisted LeetCode submissions.
  - **Arguments**: `username` (required, string 1–100), `limit` (int `1..100`, default `20`), `offset` (int `>= 0`, default `0`), `difficulty` (optional `"Easy"` | `"Medium"` | `"Hard"`), `status` (optional string, e.g., `"Accepted"`), `start_date` (optional `YYYY-MM-DD`), `end_date` (optional `YYYY-MM-DD`).
  - **Backend Endpoint**: `GET /api/v1/leetcode/{username}/submissions`
  - **Output**: `username`, `total_submissions`, `limit`, `offset`, `items` (`submission_id`, `problem_title`, `problem_slug`, `difficulty`, `status`, `language`, `submitted_at`), `limitation`.
  - **Limitation**: Persisted submissions originate from LeetCode's bounded `recentSubmissionList` GraphQL query (~20 recent submissions per sync) and do not represent complete lifetime history.
  - **Example**: `{"username": "neal_wu", "limit": 10, "offset": 0, "status": "Accepted"}`

- **`get_leetcode_statistics`**
  - **Purpose**: Retrieve persisted LeetCode solved problem statistics and acceptance metrics.
  - **Arguments**: `username` (required, string 1–100).
  - **Backend Endpoint**: `GET /api/v1/leetcode/{username}/statistics`
  - **Output**: `username`, `ranking`, `total_solved`, `easy_solved`, `medium_solved`, `hard_solved`, `accepted_submissions`, `total_submissions`, `acceptance_rate`, `last_synced_at`.
  - **Example**: `{"username": "neal_wu"}`

### Unified Activity & Streaks
- **`get_unified_activity`**
  - **Purpose**: Retrieve combined GitHub + LeetCode daily contribution calendar for a Gitlee developer.
  - **Arguments**: `slug` (required, string 1–100), `start_date` (optional `YYYY-MM-DD`), `end_date` (optional `YYYY-MM-DD`, max 731 days span).
  - **Backend Endpoint**: `GET /api/v1/activity/{slug}/calendar`
  - **Output**: `developer`, `range`, `summary`, `days` (`date`, `timezone`, `github_count`, `leetcode_count`, `total_activity`, `activity_type`: `none|github|leetcode|both`, `intensity`: `0..4`), `coverage`.
  - **Limitations**: GitHub contribution calendars require `GITHUB_TOKEN` during backend sync; LeetCode daily submission coverage reflects only the persisted bounded recent-submission window (`coverage.leetcode.history_complete = false`).
  - **Example**: `{"slug": "amit", "start_date": "2026-01-01", "end_date": "2026-12-31"}`

- **`get_activity_summary`**
  - **Purpose**: Retrieve cross-platform activity totals, platform-only vs both-platform day counts, averages, peak day, streaks, and coverage metadata.
  - **Arguments**: `slug` (required, string 1–100), `start_date` (optional `YYYY-MM-DD`), `end_date` (optional `YYYY-MM-DD`).
  - **Backend Endpoint**: `GET /api/v1/activity/{slug}/summary`
  - **Output**: `developer`, `range`, `summary`, `streaks`, `coverage`.
  - **Example**: `{"slug": "amit"}`

- **`get_activity_streaks`**
  - **Purpose**: Retrieve local-timezone current and longest coding streaks alongside coverage metadata.
  - **Arguments**: `slug` (required, string 1–100).
  - **Backend Endpoint**: `GET /api/v1/activity/{slug}/streaks`
  - **Output**: `developer`, `streaks` (`current_streak`, `longest_streak`, `github_longest_streak`, `leetcode_longest_streak`, `total_active_days`, `last_active_date`, `timezone`, `based_on_recorded_activity`), `coverage`.
  - **Example**: `{"slug": "amit"}`

---

## Deferred Capabilities

- **`compare_developers`**: Not currently implemented because the Gitlee FastAPI backend does not yet expose a developer comparison domain service or API endpoint. Implementing a comparison service/endpoint in FastAPI is recommended before exposing a comparison MCP tool.

---

## Running Gitlee & the MCP Server on Windows

### 1. Start PostgreSQL 17 & Redis 7
```powershell
docker compose up -d postgres redis
```

### 2. Start the FastAPI Backend
By default (`.env.example` / `scripts/dev.ps1` / `docker-compose.yml`), the FastAPI backend listens on port `8000` (`http://localhost:8000`):
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```
(Or run `.\scripts\dev.ps1 -Mode local` from the repository root.)

### 3. Run the Standalone stdio MCP Server Manually
```powershell
cd mcp-server
$env:GITLEE_API_BASE_URL = "http://localhost:8000"
.\.venv\Scripts\python.exe -m app.server
```

---

## Claude Desktop Configuration (Windows)

Edit `%APPDATA%\Claude\claude_desktop_config.json` (adjust `GITLEE_API_BASE_URL` if your FastAPI backend runs on a non-default port):

```json
{
  "mcpServers": {
    "gitlee": {
      "command": "X:\\projects\\gitlee\\mcp-server\\.venv\\Scripts\\python.exe",
      "args": [
        "-m",
        "app.server"
      ],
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

### Applying & Verifying Changes in Claude Desktop
1. Save `claude_desktop_config.json`.
2. Completely quit and reopen Claude Desktop so it spawns the updated stdio server process.
3. Open Claude Desktop's **Tools / Connectors** list and verify that `gitlee` exposes all 11 Gitlee tools (`gitlee_health`, `get_developer_profile`, `lookup_developer`, `get_github_profile`, `get_github_activity`, `get_leetcode_profile`, `get_leetcode_submissions`, `get_leetcode_statistics`, `get_unified_activity`, `get_activity_summary`, `get_activity_streaks`).
4. Ask Claude Desktop to run `gitlee_health` first to verify connectivity.

---

## Troubleshooting & Logs

- **Connection errors (`Backend unavailable`)**: Confirm PostgreSQL, Redis, and FastAPI are running (`curl http://localhost:8000/api/v1/health`), and verify `GITLEE_API_BASE_URL` matches the FastAPI port.
- **Not found errors (`Not found`)**: Ensure the Gitlee developer profile has been created (`POST /api/v1/profiles`) and provider data has been synced (`POST /api/v1/sync/github/{username}` or `POST /api/v1/sync/leetcode/{username}`).
- **Timeout errors (`Backend timeout`)**: Increase `GITLEE_API_TIMEOUT_SECONDS` in the Claude Desktop `env` block.
- **Inspecting logs**:
  - The MCP server logs strictly to `stderr` so `stdout` stays clean for MCP JSON-RPC framing.
  - On Windows, Claude Desktop MCP logs are written under `%APPDATA%\Claude\logs\mcp-server-gitlee.log`.
  - Set `"GITLEE_MCP_LOG_LEVEL": "DEBUG"` for verbose request diagnostics.
