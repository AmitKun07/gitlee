# Gitlee Security Threat Model

This document captures the baseline security architecture, trust boundaries, existing controls, and residual risks for Gitlee's anonymous browser-session platform.

> [!NOTE]
> This threat model reflects static code inspection and automated security/isolation testing completed during Phase 1C.7. It does not claim external third-party penetration testing or formal compliance certification.

## Architecture Trust Boundaries

```text
Internet / Browser (Untrusted Client)
  │  HTTPS (Prod) + HttpOnly Cookie (gitlee_session) + CORS + Origin/Sec-Fetch-Site
  ▼
FastAPI Edge (API Tier)
  ├── Security headers & global exception sanitization
  ├── Redis fixed-window rate limits (session creation, session API, sync triggers)
  ├── Session dependency (SHA-256 cookie hash lookup + expiry/revocation + throttled touch)
  └── Pydantic v2 input validation (slugs, date spans <= 731d, bio length, safe avatar URLs)
        │
        ├── PostgreSQL 17 (anonymous_session_id scoping + partial unique indexes)
        ├── Redis 7 (gitlee:v1:session:{session_id}:* namespace isolation)
        ├── Celery Workers (idempotent jobs, time limits, session_scope_id enforcement)
        └── Outbound HTTPX Clients (SSRF host/IP guard, follow_redirects=False, timeouts)

Standalone MCP Server (stdio local/desktop process)
  └── GitleeBackendClient (explicit GITLEE_SESSION_TOKEN -> X-Gitlee-Session header; no DB access)
```

## Threat Matrix

| Asset | Threat | Attack Surface | Existing Mitigation | Residual Risk & Next Control |
| --- | --- | --- | --- | --- |
| **Anonymous Session Token** | Token theft via XSS / client storage | Browser JS, `localStorage`, error responses, logs | Token stored solely in `HttpOnly`, `SameSite=lax`, `Secure` (prod) cookie; SHA-256 hash stored in DB; raw tokens redacted from JSON logs | If XSS existed on the domain, JS could still make credentialed fetches; strict CSP & React/safe-markdown escaping reduce XSS surface |
| **Session Continuity** | Session fixation / replay after logout | Pre-set cookies, stolen cookies after `Start New Session` | Server always generates CSPRNG `secrets.token_urlsafe(32)` tokens; unknown/invalid cookies never bound; `DELETE /api/v1/session` revokes DB row and purges Redis session keys immediately | Until expired/revoked, a stolen cookie on another host remains usable up to `ttl_hours` / `max_lifetime_days` |
| **Cross-Session Workspace Data** | Unauthorized read/write of another browser's profiles, analytics, comparisons, or AI chats | Direct URL access (`/api/v1/profiles/{slug}`, `/analytics/*`, `/comparison`, `/ai/conversations/{id}`) | Mandatory `get_current_session` dependency on all domain routes; repository SQL `WHERE anonymous_session_id = ...`; Redis keys namespaced by `gitlee:v1:session:{id}:*` | New endpoints added in future milestones must continue injecting `current_session.id` into repositories and cache keys |
| **State-Changing Browser Actions** | CSRF from malicious third-party sites | Auto-attached cookies on `POST`/`PATCH`/`DELETE` | `SameSite=lax`, explicit CORS origin list (`*` blocked in production), `validate_csrf_origin` checking `Sec-Fetch-Site: cross-site`, `Origin`, and `Referer` | Non-browser clients omitting `Origin`/`Referer` and `Sec-Fetch-Site` remain permitted for scripted/API tests; require reverse-proxy edge TLS |
| **External HTTP Integrations** | SSRF to cloud metadata / private internal hosts or redirect loops | `github_api_base_url`, `leetcode_graphql_url`, `gitlee_ai_base_url`, `avatar_url` | `app/core/url_safety.py` blocks `169.254.0.0/16`, link-local, metadata hostnames, embedded credentials, non-HTTP schemes, and private provider IPs (with DNS check when resolvable); `BaseHTTPClient` enforces `follow_redirects=False` | Private AI URLs remain opt-in (`gitlee_allow_private_ai_hosts=true` for local/Docker Ollama) while still blocking cloud metadata; operator env config must remain trusted |
| **API & Compute Availability** | DoS via mass session creation, sync floods, or huge payloads | Unauthenticated `POST /api/v1/session`, `POST /api/v1/sync/*`, `POST /api/v1/ai/chat`, `POST /api/v1/comparison` | Per-IP-hash session init rate limit, per-session API & sync rate limits (`429 + Retry-After`), AI rate limits, max profiles (`10`) & links (`20`) quotas, date span cap (`731` days), Celery task `soft_time_limit`/`time_limit` | Without edge reverse-proxy/WAF rate limiting, high-volume unauthenticated TLS floods still hit FastAPI workers |
| **AI Developer Coach** | Prompt injection or system prompt leakage from bio/problem titles/chat | `github`/`leetcode` profile bios, recent submission titles, chat messages | `GITLEE_AI_ENABLED=false` by default; `context/sanitizer.py` strips instruction overrides & secret patterns; system prompt constrains model to read-only pre-computed JSON context (`no SQL / no shell`); strict Pydantic JSON validation | LLM outputs are probabilistic and could still misphrase observed trends when enabled, though validated schemas block arbitrary markup/HTML |
| **Operational Secrets & Errors** | Leakage of `DATABASE_URL`, `REDIS_URL`, `GITHUB_TOKEN`, `GITLEE_AI_API_KEY`, or stack traces | `/health/ready`, unhandled exceptions, structured logs | Sanitized DB/Redis readiness errors; unhandled `Exception` handler hides tracebacks/paths; secret redaction filter in structured logging | Operators must keep `.env` excluded from Git and Docker image build contexts |
| **MCP Server Access** | Unauthorized cross-session access if MCP bypassed auth | `mcp-server/` stdio client -> FastAPI backend | `mcp-server` has zero PostgreSQL/Redis access and uses explicit `GITLEE_SESSION_TOKEN` -> `X-Gitlee-Session` header instead of bypassing auth | Local desktop config (`claude_desktop_config.json`) holds the operator's token on local disk with OS user file permissions |
