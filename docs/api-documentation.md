# Gitlee API Documentation

Base URL (local): `http://localhost:8000`
Interactive OpenAPI docs: `http://localhost:8000/docs`

## Health & Probe Endpoints

### `GET /health/live`

Lightweight liveness probe verifying that the FastAPI process is responsive.

### `GET /health/ready`

Readiness probe checking asynchronous connectivity to PostgreSQL (`SELECT 1`) and Redis (`PING`), returning `200 OK` when ready or `503 Service Unavailable` when degraded.

### `GET /api/v1/health`

Versioned API health summary consumed by monitoring clients and the `gitlee_health` MCP tool.

---

## Unified Developer Profiles (Active — Phase 1C.1)

A Gitlee `DeveloperProfile` is the central developer identity (`id`, `slug`, `display_name`, `timezone`, `avatar_url`, `bio`). One developer profile can independently connect zero, one, or both of:
- One GitHub account (`github_profiles`)
- One LeetCode account (`leetcode_profiles`)

> **Account Ownership & Security Notice**: In Phase 1C.1, linking a GitHub or LeetCode username verifies that the public account exists on the provider and is not already claimed by another Gitlee developer. **Username-based linking does not prove cryptographic/OAuth account ownership.** The identity model (`developer_profiles` + nullable 1-to-1 `developer_profile_id` FKs) is designed so OAuth-based verification metadata can be added to `github_profiles` / `leetcode_profiles` in a future phase without altering core relationships.

### `POST /api/v1/profiles`

Creates a unified developer profile (`201 Created`). If `slug` is omitted, a deterministic collision-safe slug is generated from `display_name`.

**Request**:

```json
{
  "display_name": "Amit Kumar",
  "slug": "amit",
  "timezone": "Asia/Kolkata",
  "bio": "Backend developer"
}
```

**Errors**: `409 Conflict` if `slug` already exists; `422 Unprocessable Content` on invalid slug or IANA timezone.

### `GET /api/v1/profiles/{slug}`

Reads persisted developer identity, connection flags (`github_connected`, `leetcode_connected`), linked provider profiles/statistics, and `last_synced_at` timestamps using Redis cache-aside (`gitlee:v1:profile:{slug}`). Never calls external provider APIs. Returns `404` if not found.

### `PATCH /api/v1/profiles/{slug}`

Updates mutable profile metadata (`display_name`, `timezone`, `avatar_url`, `bio`) and invalidates profile caches. Provider account IDs cannot be changed via this endpoint.

### `POST /api/v1/profiles/{slug}/github` & `POST /api/v1/profiles/{slug}/leetcode`

Links a public provider username (`{"username": "..."}`) to the developer profile:
- Rejects with `409 Conflict` if the developer already has a different account for that provider linked, or if the provider account is already linked to another developer.
- Returns `404` if the Gitlee slug or the external provider username does not exist.
- Returns `429` / `502` / `503` on provider rate limits or upstream outages without fabricating data.

### `DELETE /api/v1/profiles/{slug}/github` & `DELETE /api/v1/profiles/{slug}/leetcode`

Unlinks the provider account (`developer_profile_id = NULL`) while **preserving** historical `github_profiles`, `github_activities`, `github_events`, `leetcode_profiles`, and `leetcode_submissions` records. Invalidates `gitlee:v1:profile:*` caches.

### `GET /api/v1/profiles/lookup/{provider}/{username}`

Resolves a linked `github` or `leetcode` username to its Gitlee `DeveloperProfileResponse` (`404` if unlinked).

---

## GitHub Endpoints (Active — Phase 1B.1)

- `GET /api/v1/github/{username}/profile`
- `GET /api/v1/github/{username}/contributions?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`
- `GET /api/v1/github/{username}/activity?limit=30`

---

## LeetCode Endpoints (Active — Phase 1B.2)

- `GET /api/v1/leetcode/{username}/profile`
- `GET /api/v1/leetcode/{username}/submissions?limit=50&offset=0&difficulty=...&status=...&start_date=...&end_date=...`
- `GET /api/v1/leetcode/{username}/statistics`

---

## Synchronization Endpoints (Active)

- `POST /api/v1/sync/github/{username}` (`202 Accepted`, automatically resolves linked Gitlee profile if `developer_slug` is omitted)
- `POST /api/v1/sync/leetcode/{username}` (`202 Accepted`, automatically resolves linked Gitlee profile if `developer_slug` is omitted)
- `GET /api/v1/sync/{job_id}`

---

## Unified Activity Engine (Active — Phase 1C.2)

Unified activity endpoints aggregate persisted GitHub contribution totals (`github_activities` where `contribution_type == "total"`) and persisted LeetCode submissions (`leetcode_submissions`, counting all recorded submissions converted from UTC into the developer's configured IANA timezone) into `daily_activities` keyed by `(developer_profile_id, activity_date)`.

- **Activity types**: `none` (0/0), `github` (>0/0), `leetcode` (0/>0), `both` (>0/>0)
- **Intensity levels**: `0` (0), `1` (1–2), `2` (3–5), `3` (6–10), `4` (11+)
- **Coverage honesty**: LeetCode's public `recentSubmissionList` query returns a bounded recent window (~20 records); `coverage.leetcode.history_complete` is always `false` with an explicit limitation notice. Historical `daily_activities` are never fabricated from aggregate LeetCode solved counts or GitHub public events.
- **Automatic recalculation & cache invalidation**: Unified activity is automatically recalculated and `gitlee:v1:activity:*:{slug}:*` caches are invalidated via Redis `SCAN` after GitHub/LeetCode syncs, provider link/unlink operations, and developer timezone updates.

### `GET /api/v1/activity/{slug}/calendar`

Query params: optional `start_date=YYYY-MM-DD`, `end_date=YYYY-MM-DD`. Returns `UnifiedCalendarResponse` (`developer`, `range`, `summary`, `days`, `coverage`).

### `GET /api/v1/activity/{slug}/summary`

Query params: optional `start_date=YYYY-MM-DD`, `end_date=YYYY-MM-DD`. Returns `ActivitySummaryResponse` (`developer`, `range`, `summary`, `streaks`, `coverage`).

### `GET /api/v1/activity/{slug}/streaks`

Returns `ActivityStreaksResponse` (`current_streak`, `longest_streak`, `github_longest_streak`, `leetcode_longest_streak`, `total_active_days`, `last_active_date`, `timezone`, `based_on_recorded_activity`, `coverage`).

### `POST /api/v1/activity/{slug}/rebuild`

Rebuilds persisted `daily_activities` synchronously (HTTP `200`) or asynchronously via Celery task `gitlee.tasks.rebuild_developer_activity` when `{"async_execution": true}` is passed (HTTP `202`). Optional bounded `start_date` and `end_date` (max 731 days) allow partial-range recalculation.
