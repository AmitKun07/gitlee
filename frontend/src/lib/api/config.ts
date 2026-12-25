export const DEFAULT_REQUEST_TIMEOUT_MS = 15_000;

export interface ApiConfigValidation {
  valid: boolean;
  baseUrl: string;
  reason: "missing" | "invalid_url" | "unsupported_protocol" | null;
  message: string | null;
}

const SHARED_HOSTING_SUFFIXES = [
  "vercel.app",
  "trycloudflare.com",
  "netlify.app",
  "onrender.com",
  "herokuapp.com",
  "github.io",
  "pages.dev",
  "fly.dev",
] as const;

/**
 * Resolve the backend base URL from public Next.js environment variables.
 * Prefers NEXT_PUBLIC_API_BASE_URL and falls back to NEXT_PUBLIC_API_URL for
 * backward compatibility without hardcoding a localhost fallback.
 */
export function getApiBaseUrl(): string {
  const configured =
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    "";
  return configured.replace(/\/+$/, "");
}

/**
 * Determine whether two hostnames share a non-public-suffix registrable site
 * (so SameSite=Lax HttpOnly cookies can be stored and sent directly between them).
 */
export function areHostnamesSameSite(hostA: string, hostB: string): boolean {
  const a = hostA.trim().toLowerCase().split(":")[0] ?? "";
  const b = hostB.trim().toLowerCase().split(":")[0] ?? "";
  if (!a || !b) return false;
  if (a === b) return true;
  if ((a === "localhost" || a === "127.0.0.1") && (b === "localhost" || b === "127.0.0.1")) {
    return true;
  }
  for (const suffix of SHARED_HOSTING_SUFFIXES) {
    const dotSuffix = `.${suffix}`;
    if (a === suffix || a.endsWith(dotSuffix) || b === suffix || b.endsWith(dotSuffix)) {
      return false;
    }
  }
  const partsA = a.split(".").filter(Boolean);
  const partsB = b.split(".").filter(Boolean);
  if (partsA.length >= 2 && partsB.length >= 2) {
    return (
      partsA[partsA.length - 1] === partsB[partsB.length - 1] &&
      partsA[partsA.length - 2] === partsB[partsB.length - 2]
    );
  }
  return false;
}

/**
 * Decide whether browser requests should route same-origin through /api/v1/* on
 * Next.js instead of calling a cross-site origin directly (where browsers drop
 * SameSite=Lax HttpOnly cookies and backend CSRF blocks cross-site mutations).
 */
export function shouldUseSameOriginProxy(
  configuredBaseUrl: string,
  browserHostname?: string | null,
  explicitFlag: string | undefined = process.env.NEXT_PUBLIC_USE_API_PROXY,
): boolean {
  const flag = explicitFlag?.trim().toLowerCase();
  if (flag === "true") return true;
  if (flag === "false") return false;
  if (!browserHostname) return false;

  const validation = validateApiBaseUrl(configuredBaseUrl);
  if (!validation.valid) return false;

  try {
    const targetHost = new URL(validation.baseUrl).hostname;
    return !areHostnamesSameSite(browserHostname, targetHost);
  } catch {
    return false;
  }
}

export function getEffectiveBrowserBaseUrl(rawOverride?: string): string {
  const configured = (rawOverride !== undefined ? rawOverride : getApiBaseUrl()).replace(/\/+$/, "");
  if (
    rawOverride === undefined &&
    typeof window !== "undefined" &&
    shouldUseSameOriginProxy(configured, window.location.hostname)
  ) {
    return "";
  }
  return configured;
}

/**
 * Explicitly validate the configured API base URL, distinguishing missing
 * configuration from malformed or unsupported non-HTTP(S) URLs.
 */
export function validateApiBaseUrl(rawBaseUrl?: string): ApiConfigValidation {
  const raw = (rawBaseUrl !== undefined ? rawBaseUrl : getApiBaseUrl()).trim();
  if (!raw) {
    return {
      valid: false,
      baseUrl: "",
      reason: "missing",
      message: "Gitlee API base URL is not configured (set NEXT_PUBLIC_API_BASE_URL).",
    };
  }

  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    return {
      valid: false,
      baseUrl: raw,
      reason: "invalid_url",
      message: `Gitlee API base URL is invalid ('${raw}'). Expected a valid http:// or https:// URL.`,
    };
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return {
      valid: false,
      baseUrl: raw,
      reason: "unsupported_protocol",
      message: `Gitlee API base URL must use http:// or https:// (got '${parsed.protocol}').`,
    };
  }

  return {
    valid: true,
    baseUrl: raw.replace(/\/+$/, ""),
    reason: null,
    message: null,
  };
}

/**
 * Resolve the public frontend origin used for metadataBase, canonical links,
 * and sitemap generation without falling back to the backend API host or localhost
 * when deployed on Vercel or production environments.
 */
export function getSiteUrl(): string {
  const explicit = process.env.NEXT_PUBLIC_SITE_URL?.trim();
  if (explicit) {
    return explicit.replace(/\/+$/, "");
  }

  const vercelProd = process.env.VERCEL_PROJECT_PRODUCTION_URL?.trim();
  if (vercelProd) {
    const clean = vercelProd.replace(/^https?:\/\//i, "").replace(/\/+$/, "");
    return `https://${clean}`;
  }

  const vercelPreview = process.env.VERCEL_URL?.trim();
  if (vercelPreview) {
    const clean = vercelPreview.replace(/^https?:\/\//i, "").replace(/\/+$/, "");
    return `https://${clean}`;
  }

  return "http://localhost:3000";
}

export function resolveApiUrl(
  path: string,
  options?: { baseUrl?: string; params?: Record<string, string | number | boolean | null | undefined> },
): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const resolvedBase = getEffectiveBrowserBaseUrl(options?.baseUrl);

  const searchParams = new URLSearchParams();
  if (options?.params) {
    const sortedEntries = Object.entries(options.params).sort(([a], [b]) => a.localeCompare(b));
    for (const [key, value] of sortedEntries) {
      if (value === undefined || value === null) {
        continue;
      }
      const strValue = String(value);
      if (strValue.length > 0) {
        searchParams.set(key, strValue);
      }
    }
  }
  const queryString = searchParams.toString();
  const pathWithQuery = queryString ? `${normalizedPath}?${queryString}` : normalizedPath;

  if (!resolvedBase) {
    return pathWithQuery;
  }
  return `${resolvedBase}${pathWithQuery}`;
}
