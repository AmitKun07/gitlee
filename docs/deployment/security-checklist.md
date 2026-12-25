# Gitlee Production Security Audit & Checklist

Verification checklist covering application, host, network, edge, and credential boundaries for Gitlee on Oracle Cloud + Vercel + Neon + Upstash.

---

## 1. Repository & Secrets Hygiene

- [x] `.gitignore` excludes `.env`, `.env.*` (only `.env.example`, `.env.test.example`, `.env.production.example` are allowed).
- [x] Example environment files contain zero live database passwords, Upstash tokens, GitHub PATs, or temporary quick-tunnel URLs.
- [x] `backend/app/core/config.py` blocks production startup if `DATABASE_URL` or `REDIS_URL` uses `localhost`, missing TLS, or template placeholder hostnames, or if `DEBUG=true` or `CORS_ORIGINS=["*"]`.
- [x] `backend/app/core/logging.py` & `app/scripts/check_environment.py` scrub bearer tokens, PostgreSQL/Redis passwords, and session tokens from logs and CLI output.
- [x] No private SSH keys or Cloudflare origin private keys stored anywhere inside the Git repository.

---

## 2. Authentication, Session Cookies & CSRF

- [x] Anonymous browser sessions stored as SHA-256 hashes server-side (`anonymous_sessions`), transmitted only in `HttpOnly`, `Secure=true`, `SameSite=Lax` cookies (`gitlee_session`).
- [x] Sliding session TTL (`168h`) and hard max lifetime (`30d`) enforced server-side.
- [x] State-changing endpoints (`POST/PATCH/PUT/DELETE`) enforce `Sec-Fetch-Site != cross-site` and strict `Origin`/`Referer` allowlist (`validate_csrf_origin`).
- [x] When frontend runs cross-site (`*.vercel.app` -> external API domain), Next.js same-origin proxy `/api/v1/[...path]` keeps `gitlee_session` first-party `HttpOnly` without weakening CORS/CSRF or exposing tokens to `localStorage`.
- [x] No login/password system exists (no password storage risk); maintenance endpoints require `X-Gitlee-Maintenance-Token` compared with constant-time `hmac.compare_digest`.

---

## 3. Provider Credentials, SSRF & Input Validation

- [x] `sanitize_github_token` prevents template placeholder tokens from breaking public REST endpoints while keeping GraphQL strict token checks intact.
- [x] `backend/app/core/url_safety.py` blocks loopback/private/link-local metadata IPs (`169.254.169.254`) and disables HTTP redirects (`follow_redirects=False`) on external HTTPX clients (`BaseHTTPClient`).
- [x] SQLAlchemy ORM parameterized queries prevent SQL injection across all repositories.
- [x] No user file upload endpoints exist; Nginx caps body size (`client_max_body_size 2m`).
- [x] FastAPI exception handlers strip internal stack traces in JSON responses (`"Internal server error"` + `request_id`).

---

## 4. Oracle Cloud VM (`140.245.207.251`) & Edge Checklist (Verify Before Live Cutover)

- [ ] **Oracle VCN Security List (`gitlee-security-list`) / NSG (`project-2-nsg`):**
  - `TCP/22` (SSH): restricted strictly to admin public IP CIDR (`x.x.x.x/32`, NOT `0.0.0.0/0`).
  - `TCP/80` & `TCP/443`: restricted to published Cloudflare IPv4/IPv6 ranges (`https://www.cloudflare.com/ips/`).
  - Ports `8000` (Uvicorn), `5432` (PostgreSQL), `6379` (Redis): **BLOCKED / NEVER OPENED** publicly.
- [ ] **Uvicorn loopback binding:** `API_HOST=127.0.0.1`, `API_PORT=8000` verified with `ss -tulpn`.
- [ ] **Service account & permissions:** `gitlee-api` and `gitlee-worker` run under non-root `gitlee` user with Systemd `ProtectSystem=strict`, `NoNewPrivileges=true`; `/etc/gitlee/.env.production` is `chmod 640 root:gitlee`.
- [ ] **Cloudflare:** `Full (strict)` TLS mode active with Origin CA certificate in `/etc/ssl/cloudflare/`; `/api/*` and `/health*` Cache Bypass rule active.
- [ ] **Other Oracle VM projects isolated:** No shared processes or existing Nginx sites modified without explicit backup.
