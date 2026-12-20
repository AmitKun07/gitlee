# Gitlee Anonymous Browser Session Architecture

Gitlee uses **persistent anonymous browser sessions** instead of user accounts, passwords, registration, or OAuth login. Each browser workspace is isolated by a server-issued opaque session token stored exclusively inside an `HttpOnly` cookie.

## Architecture Diagram

```text
Browser (Next.js App Router)
  │  credentials: "include" (HttpOnly cookie; no localStorage token)
  ▼
FastAPI Dependency (get_current_session)
  ├── validate_csrf_origin()        # Origin / Referer check on POST/PATCH/PUT/DELETE
  ├── extract_raw_session_token()   # Cookie (gitlee_session) or MCP header (X-Gitlee-Session)
  ├── SHA-256 hash lookup           # Matches anonymous_sessions.session_token_hash
  └── Throttled last_seen_at        # Bounded DB write + sliding expires_at cap
        │
        ├── PostgreSQL (anonymous_session_id FK + partial unique indexes)
        └── Redis Namespace (gitlee:v1:session:{session_id}:*)
```

## Security Properties

1. **No Raw Token Persistence**:
   - Raw opaque tokens (`secrets.token_urlsafe(32)`) are returned only as an `HttpOnly` cookie (`Set-Cookie`) on creation (`POST /api/v1/session`) or refresh (`POST /api/v1/session/refresh`).
   - PostgreSQL stores only the SHA-256 hex digest (`anonymous_sessions.session_token_hash`) and a non-sensitive display label (`masked_id`, e.g., `sess_...abc123`).
2. **Cookie Attributes**:
   - Name: `gitlee_session` (`GITLEE_SESSION_COOKIE_NAME`)
   - Flags: `HttpOnly=true`, `SameSite=lax` (`GITLEE_SESSION_COOKIE_SAMESITE`), `Path=/`, `Secure` controlled by `GITLEE_SESSION_COOKIE_SECURE` (`resolved_session_cookie_secure`).
   - Frontend never stores session tokens in `localStorage` or `sessionStorage`; `ApiClient` always passes `credentials: "include"`.
3. **CSRF Origin Protection (`validate_csrf_origin`)**:
   - On state-changing methods (`POST`, `PATCH`, `PUT`, `DELETE`) carrying the session cookie, `Origin` / `Referer` (when present) must match `cors_origins` or the request host, rejecting cross-origin CSRF attempts with HTTP `403`.
4. **Throttled Touch & Sliding Expiry**:
   - `last_seen_at` updates and sliding `expires_at` extensions are throttled (`GITLEE_SESSION_LAST_SEEN_THROTTLE_SECONDS`, default `300s`) and hard-capped by `GITLEE_SESSION_MAX_LIFETIME_DAYS` (`30` days from `created_at`).
5. **Quota Enforcement**:
   - Enforced per active session by `ProfileService`:
     - `GITLEE_SESSION_MAX_PROFILES` (`10`) developer profiles per session
     - `GITLEE_SESSION_MAX_PROVIDER_LINKS` (`20`) combined GitHub + LeetCode links per session
   - Exceeding a quota rejects writes cleanly with HTTP `429`.

## Database Ownership & Legacy Data Compatibility (Migration `0006_anonymous_sessions`)

- Tables scoped by nullable `anonymous_session_id` FK (`ON DELETE CASCADE`):
  - `developer_profiles`
  - `github_profiles`
  - `leetcode_profiles`
- **Session-Scoped Partial Unique Indexes**:
  - Two distinct anonymous sessions can independently create `"amit"` or link the same public GitHub/LeetCode username without colliding (`uq_*_session_*_lower` where `anonymous_session_id IS NOT NULL`).
  - Pre-session legacy rows (`anonymous_session_id IS NULL`) are preserved intact and retain uniqueness within the unowned namespace (`uq_*_legacy_*_lower`), but are never exposed across anonymous browser sessions (`404 Not Found` on cross-session reads/writes).

## Redis Isolation & Background Cleanup

- Every session-owned response key is partitioned under `gitlee:v1:session:{session_id}:*` (profiles, GitHub, LeetCode, activity calendar/summary/streaks, analytics, intelligence, comparisons, AI coach rate limits & conversations, and session touch markers).
- `DELETE /api/v1/session` revokes the session row (`revoked_at`), deletes the `HttpOnly` cookie, and scans/deletes `gitlee:v1:session:{session_id}:*`.
- Celery Beat runs `gitlee.tasks.cleanup_expired_sessions` (`cleanup_expired_sessions_task`) hourly to purge expired and revoked `anonymous_sessions` rows (cascading to session-owned rows).

## Frontend Lifecycle (`SessionProvider` & `/settings`)

- `SessionProvider` bootstraps on app mount via `POST /api/v1/session` (`initializeOrReuseSession`), persisting the active session cookie across reloads without clearing server state.
- **Start New Session (`/settings`)**: `performSessionReplacement(queryClient, { onWorkspaceSlugClear })` cancels in-flight queries, calls `DELETE /api/v1/session`, calls `queryClient.clear()`, clears workspace slug state (`gitlee:active_slug`), and issues a fresh session via `POST /api/v1/session`.
- **Single-Origin / Proxy Requirement**: Ensure frontend and API share a compatible origin policy (`cors_origins` including the browser origin with `allow_credentials=True`) so `HttpOnly` cookies attach reliably.

## Standalone MCP Client Usage

- The standalone `mcp-server` (`stdio` transport) does not store cookies in a browser. When targeting session-protected backend endpoints, pass an explicit `GITLEE_SESSION_TOKEN` environment variable so `GitleeBackendClient` attaches the `X-Gitlee-Session` header. Health checks (`GET /api/v1/health`) and `GET /api/v1/ai/status` remain accessible without a session token.
