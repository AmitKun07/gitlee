# Gitlee Frontend API & TanStack Query Architecture

## Environment Configuration

Configure the FastAPI backend URL using `NEXT_PUBLIC_API_BASE_URL` (with `NEXT_PUBLIC_API_URL` supported as a fallback for existing Docker configs):

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

Never hardcode `localhost` in frontend source code or expose server-side secrets in `NEXT_PUBLIC_*` variables.

---

## Architecture Overview

```text
frontend/src/
├── types/             # Backend TypeScript mirrors (api/*) & session types (session.ts)
├── lib/api/           # Centralized HTTP client (credentials: "include"), URL builder & ApiError
├── lib/query/         # QueryClient defaults, queryKeys factory, targeted invalidation
├── lib/session/       # performSessionReplacement (cancel -> revoke -> clear -> fresh cookie)
├── lib/layout/        # Navigation routes, group labels, breadcrumbs
├── lib/theme/         # Centralized Electric Violet & Cyan chart tokens
├── providers/         # SessionProvider + QueryProvider (AppProviders)
├── services/          # Domain REST services (session, profiles, github, leetcode, activity, sync, etc.)
└── hooks/
    ├── queries/       # TanStack Query read hooks + sync job polling hook
    └── mutations/     # TanStack Query mutation hooks with targeted invalidation
```

---

## Centralized API Client & Error Handling (`@/lib/api`)

- `ApiClient` (`apiClient` singleton + `apiRequest`) wraps `fetch` for `GET`, `POST`, `PATCH`, and `DELETE`.
- **Query Params & Path Encoding**: Service functions URL-encode path parameters with `encodeURIComponent` and serialize query filters deterministically (`resolveApiUrl`).
- **Cancellation & Timeouts**: Every request merges the caller's `AbortSignal` (passed by TanStack Query) with a timeout `AbortController` (`DEFAULT_REQUEST_TIMEOUT_MS = 15000`).
- **Structured `ApiError`**: Captures `status`, `category`, `message`, `details`, `url`, and `retryAfterSeconds`.
  - Categories: `bad_request` (400), `unauthorized` (401), `forbidden` (403), `not_found` (404), `conflict` (409), `validation` (422), `rate_limit` (429), `server_error` (500+), `unavailable` (502/503/504), `network`, `timeout`, `parse_error`, `aborted`, `configuration`.
  - Helpers: `formatApiError(err)`, `isRetryableApiError(err)`, `isValidationApiError(err)`, `isProviderUnavailableError(err)`.

---

## Query Keys & Hooks (`@/lib/query`, `@/hooks`)

### Key Factory (`queryKeys`)
Identifiers (`slug`, `username`, `provider`) are lowercased/trimmed and filter objects are canonically sorted (`normalizeQueryParams`) so queries share stable cache keys.

### Query Hooks (`@/hooks/queries/*`)
- Session Hook (`@/hooks/use-session`): `useSession()` (`session`, `isLoading`, `isReplacingSession`, `refreshSession`, `startNewSession`, `updatePreferences`).
- Profiles: `useSessionProfiles()`, `useDeveloperProfile(slug)`, `useLookupDeveloper(provider, username)`
- GitHub: `useGitHubProfile(username)`, `useGitHubContributions(username, params)`, `useGitHubActivity(username, params)`
- LeetCode: `useLeetCodeProfile(username)`, `useLeetCodeSubmissions(username, params)`, `useLeetCodeStatistics(username)`
- Unified Activity: `useUnifiedActivityCalendar(slug, params)`, `useActivitySummary(slug, params)`, `useActivityStreaks(slug)`
- Comparison: `useDeveloperComparison(request)`
- Advanced Analytics & Intelligence: `useAnalyticsOverview(slug, params)`, `useAnalyticsTrends(slug, params)`, `useAnalyticsConsistency(slug, params)`, `useAnalyticsGitHub(slug, params)`, `useAnalyticsLeetCode(slug, params)`, `useIntelligenceInsights(slug, params)`, `useDevelopmentProfile(slug, params)`
- AI Developer Coach: `useAIStatus()`, `useAIConversations(slug)`, `useAIConversation(slug, conversationId)`
- Sync: `useSyncJobStatus(jobId)`, `useSyncJobPolling(...)`

All hooks automatically guard `enabled` when required identifiers are missing and pass `AbortSignal` down to `fetch`.

### Mutation Hooks (`@/hooks/mutations/*`)
- Profiles: `useCreateDeveloperProfile`, `useUpdateDeveloperProfile`, `useLinkGitHubAccount`, `useUnlinkGitHubAccount`, `useLinkLeetCodeAccount`, `useUnlinkLeetCodeAccount`
- Sync & Activity: `useTriggerGitHubSync`, `useTriggerLeetCodeSync`, `useRebuildActivity`

Mutations invalidate only affected query subtrees (e.g., linking GitHub invalidates GitHub queries, the developer profile detail, and unified activity for that slug—never the whole cache).

---

## Sync Job Polling (`useSyncJobPolling`)

1. Start a sync with `useTriggerGitHubSync()` or `useTriggerLeetCodeSync()` to receive a `SyncJob` (`status`: `"pending" | "running" | "succeeded" | "failed"`).
2. Pass `job.id`, `developerSlug`, and `githubUsername` / `leetcodeUsername` to `useSyncJobPolling`.
3. `useSyncJobPolling` polls `GET /api/v1/sync/{job_id}` every `2000ms` (`DEFAULT_SYNC_POLL_INTERVAL_MS`) and automatically stops when `status` reaches `"succeeded"` or `"failed"`, or when a non-retryable error (such as HTTP `404`) occurs.
4. Once `status === "succeeded"`, it performs targeted cache invalidation for the completed provider, linked developer profile, and unified activity calendar/summary/streaks.
