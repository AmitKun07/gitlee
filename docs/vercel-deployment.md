# Gitlee Frontend Deployment Guide (Vercel)

This guide covers deploying the **Next.js 15 (`frontend/`)** application independently on **Vercel** while keeping the FastAPI backend on Oracle Cloud + Cloudflare.

---

## 1. Repository Readiness Summary

- **Root directory:** `frontend` (monorepo subdirectory)
- **Framework Preset:** Next.js (`15.3+`, React `19`, App Router)
- **Lockfile:** `frontend/package-lock.json` (`npm ci` supported)
- **Docker compatibility:** `frontend/next.config.ts` enables `output: "standalone"` automatically when `VERCEL !== "1"`, preserving local Docker builds while using native Vercel output on Vercel.
- **Public sharing & OG routes:** `/p/[shareId]` (`force-dynamic`) and `/p/[shareId]/opengraph-image` (`nodejs` runtime) fetch strictly from `INTERNAL_API_BASE_URL || NEXT_PUBLIC_API_BASE_URL`.
- **Sessions & Cookies:** `ApiClient` sets `credentials: "include"` on all API calls. In production (`app.<domain>` + `api.<domain>`), configure a custom domain on both Vercel and Cloudflare under the same root domain so `HttpOnly`, `SameSite=Lax`, `Secure` cookies work across subdomains.

---

## 2. Vercel Environment Variables

Configure these in **Vercel Project Settings -> Environment Variables** (`Production` and `Preview`):

| Variable | Required | Example Value (Placeholder) | Purpose |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | **Yes** | `https://api.example.com` | Primary public FastAPI backend URL used by browser & SSR requests. |
| `NEXT_PUBLIC_API_URL` | Optional (Legacy) | `https://api.example.com` | Legacy fallback; set identically only if external scripts read it. |
| `NEXT_PUBLIC_SITE_URL` | Recommended | `https://app.example.com` | Canonical URL for Open Graph, metadataBase, and `/sitemap.xml`. (`VERCEL_PROJECT_PRODUCTION_URL` is used automatically if omitted.) |

> [!CAUTION]
> **Never** place backend secrets (`DATABASE_URL`, `REDIS_URL`, `GITHUB_TOKEN`, `GITLEE_AI_API_KEY`, `GITLEE_MAINTENANCE_TOKEN`) in `NEXT_PUBLIC_*` variables. Any `NEXT_PUBLIC_*` variable is bundled into browser JavaScript.

---

## 3. Step-by-Step Vercel Deployment Instructions

1. **Import Repository into Vercel:**
   - Sign in to Vercel -> **Add New... -> Project**.
   - Import the `gitlee` Git repository.
2. **Set the Root Directory:**
   - Click **Edit** next to **Root Directory** and select `frontend`.
   - Confirm Framework Preset is auto-detected as **Next.js**.
   - Leave Install Command (`npm ci`), Build Command (`npm run build`), and Output Directory (default Next.js) unchanged.
   - Ensure Node.js Version in **Project Settings -> Build and Deployment** is **22.x** (matching `frontend/package.json` & CI).
3. **Configure Environment Variables:**
   - Add `NEXT_PUBLIC_API_BASE_URL=https://api.example.com` (for **Production** and **Preview**, or temporary staging API URL while testing).
   - Add `NEXT_PUBLIC_SITE_URL=https://app.example.com` once your domain is decided.
4. **Configure Production Branch:**
   - Set **Production Branch** to `main`.
   - Optional: enable **Ignored Build Step** or leave automatic deploys enabled on `main` pushes.
5. **Deploy:**
   - Click **Deploy** and wait for Next.js build completion.
6. **Verify Deployment URL:**
   - Open `https://<your-vercel-app>.vercel.app/` and inspect:
     - Gitlee dark shell, branding, favicon, `/manifest.webmanifest`, `/robots.txt`, `/sitemap.xml`, `/offline`.
     - Browser DevTools Console: confirms no localhost requests; `/api/v1/...` requests target your configured `NEXT_PUBLIC_API_BASE_URL`.
   - *(Note: Anonymous session persistence across page reloads requires the backend `api.<domain>` and frontend `app.<domain>` to share the same root domain or same-site topology — verify full session & sync flows after Stage 5 custom domain setup.)*
7. **Add Custom Domain Later (`app.example.com`):**
   - Go to **Vercel Project Settings -> Domains -> Add** and enter `app.example.com`.
   - Add the CNAME / A record provided by Vercel inside **Cloudflare DNS** (see `docs/cloudflare-setup.md`).
   - Wait for TLS certificate issuance in Vercel, update `NEXT_PUBLIC_SITE_URL=https://app.example.com`, update `CORS_ORIGINS=["https://app.example.com"]` on Oracle FastAPI, and trigger a Vercel **Redeploy** so `NEXT_PUBLIC_*` build-time values refresh cleanly.
