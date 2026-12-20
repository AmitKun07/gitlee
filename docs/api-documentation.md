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

---

## Developer Comparison Engine (Active — Phase 1C.4.4)

### `POST /api/v1/compare`

Compares two distinct Gitlee developer profiles across persisted GitHub, LeetCode, and unified daily activity data with explicit metric statuses (`available`, `partial`, `unavailable`, `not_connected`, `insufficient_data`) and fairness warnings.

**Request**:

```json
{
  "developer_a": "alice",
  "developer_b": "bob",
  "mode": "full",
  "from_date": "2026-01-01",
  "to_date": "2026-12-20"
}
```

Supported `mode` values: `github`, `leetcode`, `full`, `activity`. Default period when `from_date` / `to_date` are omitted is the trailing 90 days UTC (max range `731` days).

**Key Guarantees & Limitations**:
- Never treats missing/unconnected provider data as `0` or awards a win for unavailable metrics (`outcome: "not_comparable"`).
- GitHub contribution metrics strictly use `contribution_type == "total"` calendar records (never public events).
- LeetCode unique solved counts come from profile statistics, while period submission counts reflect bounded `recentSubmissionList` observations (`status: "partial"`).
- Responses are cached in Redis under `gitlee:v1:comparison:{slug_a}:{slug_b}:{mode}:{from_date}:{to_date}` (`TTL = 300s`) and invalidated via `SCAN` on profile edits, provider linking/unlinking, activity rebuilds, and provider syncs.

---

## Advanced Analytics & Developer Intelligence (Active — Phase 1C.5)

All analytics and intelligence endpoints support optional `from_date=YYYY-MM-DD` and `to_date=YYYY-MM-DD` query parameters (defaulting to the trailing 90 days in the developer's configured IANA timezone; maximum span `731` days). Returns `404 Not Found` if the slug does not exist and `422 Unprocessable Content` on invalid slugs or date ranges.

### `GET /api/v1/analytics/{slug}/overview`

Returns `AnalyticsOverviewResponse` combining the data availability matrix, unified activity totals/averages, coverage-scoped consistency ratios & inactivity gaps, weekday/monthly distributions, GitHub detail (contributions separate from public repository events), LeetCode detail (difficulty solved totals separate from recent submission breakdown), and centralized metric definitions.

### `GET /api/v1/analytics/{slug}/trends`

Returns `AnalyticsTrendsResponse` containing contiguous `daily_trend`, Monday–Sunday `weekly_trend`, `monthly_trend`, and `weekday_distribution`.

### `GET /api/v1/analytics/{slug}/consistency`

Returns `AnalyticsConsistencyResponse` containing `active_day_ratio`, `weekly_consistency_ratio`, `monthly_consistency_ratio`, consecutive active weeks, current/longest streaks, and contiguous inactivity gaps strictly bounded inside observed coverage.

### `GET /api/v1/analytics/{slug}/github`

Returns `AnalyticsGitHubResponse` with GraphQL contribution calendar totals, recent public event-type and active repository distributions, and explicit `language_distribution_available: false` (since GitHub repository languages are not persisted).

### `GET /api/v1/analytics/{slug}/leetcode`

Returns `AnalyticsLeetCodeResponse` with Easy/Medium/Hard solved totals, recorded submission acceptance in range, submission status breakdown, and recent-submission language distribution.

### `GET /api/v1/intelligence/{slug}/insights`

Returns `IntelligenceReportResponse` with prioritized rule-based `insights` (each carrying controlled categories, sentiment, traceable `evidence`, observed `period`, `data_quality`, and optional `recommended_action`), period-over-period `trend_comparisons`, `limitations`, and a structured `ai_ready_context`.

### `GET /api/v1/intelligence/{slug}/development-profile`

Returns `DevelopmentProfileResponse` exposing four transparent dimensions (`consistency`, `github_engineering`, `problem_solving`, `platform_balance`), categorized `strengths`, `improvements`, and `patterns` without computing any arbitrary composite developer score.

All responses are cached in Redis under `gitlee:v1:analytics:*` and `gitlee:v1:intelligence:*` (`TTL = 300s`) and invalidated automatically on profile updates, linking/unlinking, provider syncs, and activity calendar rebuilds.

---

## AI Developer Coach (Active — Phase 1C.6)

All AI endpoints preserve the optional feature flag `GITLEE_AI_ENABLED` (`false` by default). When disabled or unreachable, status reads succeed (`200`) while chat mutations return `503 Service Unavailable`.

- `GET /api/v1/ai/status` — Reports `enabled`, `provider`, `model`, `available`, and diagnostic `detail` (without secrets).
- `POST /api/v1/ai/chat` — Single-turn grounded Q&A (`developer_slug`, `message`, optional `from_date`/`to_date`) returning `SingleTurnChatResponse` (`response` with verified `supporting_metrics`, `supporting_insights`, `observed_facts`, `interpretations`, `recommendations`, `unavailable_information`, `limitations`).
- `POST /api/v1/ai/conversations` — Creates an ephemeral Redis-backed conversation (`201 Created`) bound to an existing `developer_slug` (24h retention).
- `GET /api/v1/ai/conversations?developer_slug={slug}` — Lists conversations scoped to `{slug}`.
- `GET /api/v1/ai/conversations/{conversation_id}?developer_slug={slug}` — Retrieves conversation detail + message turns (`404` across different slugs).
- `POST /api/v1/ai/conversations/{conversation_id}/messages` — Sends a question inside an existing conversation using bounded history and fresh sanitized developer context.
- `DELETE /api/v1/ai/conversations/{conversation_id}/messages?developer_slug={slug}` — Clears messages while preserving conversation metadata.
- `DELETE /api/v1/ai/conversations/{conversation_id}?developer_slug={slug}` — Deletes the conversation (`204 No Content`).

**Error Statuses**: `503` (AI disabled / provider unavailable), `504` (timeout), `429` (rate limit exceeded), `502` (ungrounded/invalid model JSON), `404` (missing developer or conversation outside slug scope), `422` (invalid slug, empty/oversized message, invalid date range).

---

## Anonymous Browser Sessions (Active — `GET/POST/DELETE /api/v1/session`)

All domain routes (`profiles`, `github`, `leetcode`, `sync`, `activity`, `comparison`, `analytics`, `intelligence`, and session-scoped `ai` routes) require an active anonymous browser session authenticated via the `gitlee_session` `HttpOnly` cookie or an explicit `X-Gitlee-Session` header (`401 Unauthorized` when missing/expired/revoked). Health checks and `GET /api/v1/ai/status` remain public.

- `GET /api/v1/session` — Returns active/inactive status, masked ID, timestamps, non-sensitive preferences, configured quotas, and data notice without exposing raw tokens.
- `POST /api/v1/session` — Reuses a valid active session or creates a fresh `AnonymousSession`, returning `Set-Cookie` (`HttpOnly`, `SameSite=lax`).
- `POST /api/v1/session/refresh` — Extends `expires_at` within `GITLEE_SESSION_MAX_LIFETIME_DAYS` (`30` days) and refreshes cookie max-age (`401` if no active session).
- `PATCH /api/v1/session/preferences` — Updates non-sensitive workspace preferences (`default_range_preset`, `compact_tables`).
- `DELETE /api/v1/session` — Revokes the current session, clears the cookie, and purges `gitlee:v1:session:{id}:*` keys in Redis.
- `GET /api/v1/profiles` — Lists `DeveloperProfile` records owned exclusively by the caller's active session.

See [Anonymous Session Architecture](session-architecture.md) for CSRF origin enforcement, quota limits (`429`), and isolation guarantees.

---

## Opt-In Public Sharing & Reports (`v1.0.0`)

### Session-Owned Share & Report Management (Requires Active Session Cookie)
- `GET /api/v1/profiles/{slug}/share` — Retrieve opt-in public share status and section toggles.
- `PUT /api/v1/profiles/{slug}/share` — Explicitly publish or update visible sections (`show_avatar`, `show_bio`, `show_github`, `show_leetcode`, `show_calendar`, `show_analytics`, `show_insights`).
- `POST /api/v1/profiles/{slug}/share/regenerate` — Rotate `share_token` and flush prior Redis share cache.
- `DELETE /api/v1/profiles/{slug}/share` — Immediately revoke public sharing (`404` on future public requests).
- `GET /api/v1/profiles/{slug}/export?format=json|csv|pdf` — Export session-owned report (`Cache-Control: no-store`, excludes AI chat history).

### Public Whitelisted Projections (No Session Required)
- `GET /api/v1/public/profiles/{share_token}` — Retrieve published profile projection (`404` when revoked or unknown; never exposes internal UUIDs, session IDs, AI chats, or comparisons).
- `GET /api/v1/public/profiles/{share_token}/export?format=json|csv|pdf` — Download report restricted strictly to approved published sections.

---

## Developer Goals & Deterministic Achievements (Requires Active Session Cookie)

- `GET /api/v1/profiles/{slug}/progress` — Unified active goals, deterministic achievements, and milestone/deadline notifications.
- `GET /api/v1/profiles/{slug}/goals` — List goals with live progress, `insufficient_coverage` guards, and deadline warnings.
- `POST /api/v1/profiles/{slug}/goals` — Create goal (`leetcode_problems_solved`, `leetcode_accepted_submissions`, `active_days`, `weekly_activity`, `github_contributions`, `consistent_weeks`).
- `PATCH /api/v1/profiles/{slug}/goals/{goal_id}` — Update goal title, target, or date window.
- `DELETE /api/v1/profiles/{slug}/goals/{goal_id}` — Delete goal (`204 No Content`).
- `GET /api/v1/profiles/{slug}/achievements` — Re-evaluate and return deterministic evidence-backed achievements (`404` across sessions).
