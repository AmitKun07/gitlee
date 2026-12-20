# Changelog

## [1.0.0] - 2026-12-21

### Added
- **Brand Identity & SEO**: Dedicated SVG brand marks (`gitlee-mark.svg`, `gitlee-wordmark.svg`, `gitlee-logo.svg`), browser favicons (`favicon.ico`, `favicon.svg`, `icon-16x16.png`, `icon-32x32.png`, `apple-touch-icon.png`), PWA icons (`192x192`, `512x512`), default `1200x630` Open Graph preview (`png` + `webp`), dynamic public share Open Graph images (`/p/[shareId]/opengraph-image`), `robots.txt` (`noindex` on private session workspaces), and `sitemap.xml`.
- **Shareable Public Developer Profiles (`0007_public_shares`)**: Explicit opt-in public profile publication (`PUT/GET/DELETE /api/v1/profiles/{slug}/share`, `POST /share/regenerate`), unpredictable revocable share tokens, strict whitelist projection (`GET /api/v1/public/profiles/{share_token}`), and dedicated `/p/[shareId]` public view.
- **Exportable Reports**: Session-scoped and published-only report exports in `PDF` (pure-Python vector multi-page report), `JSON`, and `CSV` (with spreadsheet formula-injection sanitization).
- **Developer Goals & Deterministic Achievements (`0008_goals_and_achievements`)**: Measurable goal CRUD (`/api/v1/profiles/{slug}/goals`, `/progress`, `/achievements`), `/goals` frontend workspace, coverage sufficiency checks, deadline warnings, and duplicate-prevented evidence-backed milestones.
- **Progressive Web App**: Web app manifest (`/manifest.webmanifest`), static-asset-only Service Worker (`/sw.js` with strict exclusion of `/api/*` and private route HTML), `/offline` fallback screen, and subtle install affordance in `/settings`.

### Security & Operations (Phase 1C.7)
- Persistent anonymous browser session isolation (`HttpOnly`, `SameSite=lax`, prod `Secure`, CSRF `Origin` & `Sec-Fetch-Site`), SSRF protections, Redis rate limits, sanitized readiness probes, structured JSON logging with secret scrubbing, request correlation (`X-Request-ID`), Prometheus `/metrics`, multi-stage non-root Docker images, and dev/prod Compose separation.
