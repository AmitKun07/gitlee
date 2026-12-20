# Gitlee AI Developer Coach & Conversational Intelligence

Phase 1C.6 adds an optional, provider-independent AI Developer Coach built strictly on top of Phase 1C.5's `AnalyticsService`, `IntelligenceService`, and sanitized `GroundedDeveloperContext`.

---

## 1. Architecture Overview

```text
Next.js (/ai-coach)
   |  REST JSON + TanStack Query
   v
FastAPI (/api/v1/ai/*)
   |
   +--> AIConversationService + Guardrails + Rate Limit (Redis INCR)
   +--> GroundedContextBuilder (AnalyticsService + IntelligenceService + gitlee:v1:ai:context:*)
   +--> Controlled Internal Tools (app/ai/tools/* — no SQL, no raw HTTP, no code exec)
   +--> ConversationRepository (Ephemeral Redis store gitlee:v1:ai:conv:*, 24h TTL)
   +--> AIProviderProtocol (mock | ollama | openai_compatible via BaseHTTPClient)
```

- **AI Remains Optional**: Disabled by default (`GITLEE_AI_ENABLED=false`). Dashboards, analytics, comparison, and deterministic intelligence continue operating independently.
- **No Unvalidated Model Output**: Every provider output must match `AIModelOutputPayload` before `validate_and_hydrate_response` attaches backend-verified `EvidenceReference` and `SupportingInsightRef` objects.

---

## 2. Supported AI Providers & Configuration

Configure via backend environment variables (see `.env.example`; never hardcode keys or expose them in frontend `NEXT_PUBLIC_*` variables):

| Variable | Default | Purpose |
|---|---|---|
| `GITLEE_AI_ENABLED` | `false` | Master feature flag (`false` returns `503` on chat endpoints) |
| `GITLEE_AI_PROVIDER` | `mock` | One of `mock`, `ollama`, `openai_compatible` |
| `GITLEE_AI_MODEL` | `qwen2.5:7b-instruct` | Target model identifier sent to provider |
| `GITLEE_AI_BASE_URL` | `http://localhost:11434` | Provider HTTP base URL |
| `GITLEE_AI_API_KEY` | *(empty)* | Optional `SecretStr` Bearer key for `openai_compatible` |
| `GITLEE_AI_TIMEOUT_SECONDS` | `60.0` | Explicit HTTP timeout mapped to `504` on expiry |
| `GITLEE_AI_MAX_CONTEXT_TOKENS` | `12000` | Token budget cap enforced before provider invocation |
| `GITLEE_AI_MAX_INPUT_CHARS` | `2000` | Maximum characters accepted per user question |
| `GITLEE_AI_RATE_LIMIT_REQUESTS_PER_MINUTE` | `30` | Per-developer sliding minute limit (`429` when exceeded) |

### Local Ollama Setup (Optional)
1. Install Ollama and pull a JSON-capable instruct model locally (e.g., `ollama pull qwen2.5:7b-instruct`).
2. Set `GITLEE_AI_ENABLED=true`, `GITLEE_AI_PROVIDER=ollama`, `GITLEE_AI_BASE_URL=http://localhost:11434`, and `GITLEE_AI_MODEL=qwen2.5:7b-instruct`.
3. `GET /api/v1/ai/status` queries `/api/tags` to verify reachability and whether the selected model is actually installed.

### OpenAI-Compatible Setup (Optional)
1. Set `GITLEE_AI_ENABLED=true`, `GITLEE_AI_PROVIDER=openai_compatible`, `GITLEE_AI_BASE_URL`, `GITLEE_AI_MODEL`, and `GITLEE_AI_API_KEY`.
2. Calls `POST /v1/chat/completions` with `response_format: {"type": "json_object"}`.

---

## 3. Grounded Context & Prompt-Injection Protection

- `GroundedContextBuilder` reads sanitized summaries only from `AnalyticsService` and `IntelligenceService` (reusing Redis analytics/intelligence caches and caching the snapshot under `gitlee:v1:ai:context:{slug}:{from}:{to}` for 300s).
- `sanitize_untrusted_text` strips ASCII control characters, neutralizes delimiter spoofing (`</gitlee_developer_context_json>`, `<system>`, `<|...|>`), neutralizes instruction-override phrases in untrusted text, and truncates long provider strings.
- `strip_sensitive_fields` recursively drops any sensitive key markers (`token`, `secret`, `password`, `api_key`, `authorization`, `database_url`, `redis_url`, `email`).
- `enforce_context_budget` trims secondary lists (`insights`, `top_repositories`, `trend_comparisons`) cleanly to stay under `GITLEE_AI_MAX_CONTEXT_TOKENS` and marks `truncated=true`.

---

## 4. Conversation Storage, Security & Limitations

- **Workspace Scoping & Ephemeral Storage**: Because Gitlee currently identifies developers by public workspace slugs without cryptographic user authentication, conversations are stored ephemerally in Redis (`gitlee:v1:ai:conv:*`, 24-hour TTL) scoped by `developer_slug` rather than permanent PostgreSQL tables. Cross-slug reads/writes/deletes are rejected with `404 Not Found`. Multi-user authentication in a future phase is required before strong cross-user authorization guarantees apply.
- **Non-Streaming Validated Responses**: Structured JSON responses are validated atomically via Pydantic before saving assistant turns, preventing incomplete or unverified streamed output from corrupting conversation state.
- **Hallucination Guardrails**: Missing coverage (`observed_coverage_days == 0`), unavailable GitHub GraphQL calendars, missing GitHub repository language breakdowns, and bounded LeetCode `recentSubmissionList` history are always propagated into `limitations` and `unavailable_information`.
