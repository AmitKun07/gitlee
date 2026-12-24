# Gitlee Cloudflare Edge, DNS, TLS & Security Configuration

Cloudflare sits in front of the **Oracle Cloud backend origin** (`api.example.com`) and manages authoritative DNS for the custom domain so the **Vercel frontend** (`app.example.com`) and backend share a single registrable domain (`example.com`).

---

## 1. Why Single Registrable Domain Matters (Anonymous Session Security)

Gitlee uses an **`HttpOnly`, `SameSite=Lax`, `Secure` cookie** (`gitlee_session`) without login or `localStorage` tokens:
- `https://app.example.com` calling `https://api.example.com` is **same-site** (`example.com`), so browsers attach `SameSite=Lax` cookies with `credentials: "include"`, send `Sec-Fetch-Site: same-site`, and pass FastAPI's CSRF `Origin` allowlist (`CORS_ORIGINS=["https://app.example.com"]`).
- Hosting the frontend on `*.vercel.app` while hitting an unrelated domain or raw Oracle IP makes requests **cross-site**, which breaks `SameSite=Lax` session cookies.

---

## 2. DNS Records

| Type | Name | Content / Target | Proxy Status | Notes |
| --- | --- | --- | --- | --- |
| `CNAME` | `app` (`app.example.com`) | `<vercel-cname-target>` (from Vercel Domains UI) | **DNS only** (grey cloud) recommended initially during Vercel SSL issuance | Avoids Cloudflare-to-Vercel double-proxy TLS conflicts. |
| `A` | `api` (`api.example.com`) | `<ORACLE_PUBLIC_IP>` | **Proxied** (orange cloud) | Routes backend API traffic through Cloudflare WAF/CDN/TLS to Oracle Nginx (`:443`). |

> Never add Cloudflare DNS records for PostgreSQL (`5432`), Redis (`6379`), or SSH (`22`). Connect to Oracle SSH over direct VM IP only.

---

## 3. SSL / TLS Configuration

1. In Cloudflare **SSL/TLS -> Overview**, set encryption mode to **`Full (strict)`**.
   *(Requires an Origin CA certificate or valid Let's Encrypt certificate installed in `/etc/ssl/cloudflare/` on Oracle Nginx — see `docs/oracle-deployment.md`.)*
2. Generate an **Origin Certificate** under **SSL/TLS -> Origin Server -> Create Certificate** scoped to `api.example.com` (15-year validity, RSA/ECDSA). Save certificate + private key on Oracle at `/etc/ssl/cloudflare/api.example.com.pem` and `.key`.
3. Under **SSL/TLS -> Edge Certificates**:
   - Enable **Always Use HTTPS**.
   - Set Minimum TLS Version to **TLS 1.2**.
   - Enable **Automatic HTTPS Rewrites**.

---

## 4. WAF, Caching & Rate-Limiting Rules

1. **Never Cache Authenticated/Session API Traffic:**
   - Add a Cloudflare **Cache Rule** for `http.host eq "api.example.com"` and path matching `/api/*` or `/health*` -> **Bypass cache** (ensures `Set-Cookie: gitlee_session=...` headers, CSRF checks, and session isolation never get cached at the CDN!).
   - *(Optional exception: `/api/v1/public/*` already carries backend Redis caching and does not vary by session cookie.)*
2. **Edge Rate Limiting / WAF:**
   - Enable Cloudflare **Managed Free Ruleset / Bot Fight Mode**.
   - Add an edge rate-limit rule on `/api/v1/session` and `/api/v1/sync/*` (complements FastAPI's in-app Redis rate limits) and optionally block unauthenticated external bursts to `/metrics` at the edge too (`Nginx` already denies `/metrics` from outside `127.0.0.1`).

---

## 5. Protecting Oracle Origin from Direct-IP Bypass

Cloudflare proxy alone does **not** block attackers who probe your Oracle VM's public IP directly. Lock down the Oracle VCN Security List (and host firewall):
1. Set VCN Ingress `TCP/443` and `TCP/80` rules **only from published Cloudflare IPv4/IPv6 CIDR blocks** (`https://www.cloudflare.com/ips/`).
2. Restrict `TCP/22` (SSH) strictly to your administrator CIDR.
3. Verify Nginx runs with `real_ip_header CF-Connecting-IP` (uncomment Cloudflare CIDR block in `infrastructure/nginx/gitlee.conf` once verified) and `GITLEE_TRUSTED_PROXY_HEADERS=true` in `/opt/gitlee/.env`.
