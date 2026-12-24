export const DEFAULT_REQUEST_TIMEOUT_MS = 15_000;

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
  const resolvedBase = (options?.baseUrl ?? getApiBaseUrl()).replace(/\/+$/, "");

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
