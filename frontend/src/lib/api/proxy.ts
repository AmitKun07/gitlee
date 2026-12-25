import { validateApiBaseUrl } from "@/lib/api/config";

const FORWARDED_REQUEST_HEADERS = [
  "accept",
  "content-type",
  "cookie",
  "x-request-id",
  "x-correlation-id",
  "x-gitlee-session",
  "x-forwarded-for",
  "user-agent",
] as const;

const FORWARDED_RESPONSE_HEADERS = [
  "content-type",
  "content-disposition",
  "cache-control",
  "retry-after",
  "x-request-id",
  "x-correlation-id",
  "x-ratelimit-limit",
  "x-ratelimit-remaining",
  "x-ratelimit-reset",
] as const;

const PROXY_TIMEOUT_MS = 45_000;

export function resolveProxyUpstreamBase(): string {
  return (
    process.env.API_PROXY_TARGET?.trim() ||
    process.env.INTERNAL_API_BASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    ""
  ).replace(/\/+$/, "");
}

function getSetCookies(headers: Headers): string[] {
  const maybeGetSetCookie = (headers as Headers & { getSetCookie?: () => string[] }).getSetCookie;
  if (typeof maybeGetSetCookie === "function") {
    return maybeGetSetCookie.call(headers);
  }
  const single = headers.get("set-cookie");
  return single ? [single] : [];
}

/**
 * Forward same-origin /api/v1/* browser requests to the configured FastAPI
 * backend while keeping HttpOnly SameSite=Lax session cookies first-party on
 * the frontend origin and enforcing origin/CSRF integrity without weakening auth.
 */
export async function proxyBackendRequest(
  request: Request,
  pathSegments: string[],
  options?: { fetchImpl?: typeof fetch; upstreamBaseUrl?: string },
): Promise<Response> {
  const rawUpstream = options?.upstreamBaseUrl ?? resolveProxyUpstreamBase();
  const validation = validateApiBaseUrl(rawUpstream);
  if (!validation.valid) {
    return Response.json(
      { detail: validation.message ?? "Upstream backend proxy target is not configured." },
      { status: 503 },
    );
  }

  const incomingUrl = new URL(request.url);
  const upstreamOriginUrl = new URL(validation.baseUrl);
  const requestHost = request.headers.get("host")?.trim().toLowerCase();
  if (requestHost && upstreamOriginUrl.host.toLowerCase() === requestHost) {
    return Response.json(
      { detail: "API proxy upstream cannot match the frontend host." },
      { status: 500 },
    );
  }

  const encodedPath = pathSegments
    .filter((segment) => segment.length > 0)
    .map((segment) => encodeURIComponent(segment))
    .join("/");
  const targetUrl = `${validation.baseUrl}/api/v1/${encodedPath}${incomingUrl.search}`;

  const upstreamHeaders = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const val = request.headers.get(name);
    if (val) {
      upstreamHeaders.set(name, val);
    }
  }

  const originHeader = request.headers.get("origin") || incomingUrl.origin;
  if (originHeader) {
    upstreamHeaders.set("origin", originHeader);
  }
  const secFetchSite = request.headers.get("sec-fetch-site");
  if (secFetchSite) {
    upstreamHeaders.set("sec-fetch-site", secFetchSite);
  }
  if (requestHost) {
    upstreamHeaders.set("x-forwarded-host", requestHost);
  }
  upstreamHeaders.set("x-forwarded-proto", incomingUrl.protocol.replace(":", ""));

  const method = request.method.toUpperCase();
  let body: BodyInit | undefined;
  if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
    const buf = await request.arrayBuffer();
    if (buf.byteLength > 0) {
      body = buf;
    }
  }

  const fetchFn = options?.fetchImpl ?? globalThis.fetch;
  let upstreamResponse: Response;
  try {
    upstreamResponse = await fetchFn(targetUrl, {
      method,
      headers: upstreamHeaders,
      body,
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(PROXY_TIMEOUT_MS),
    });
  } catch {
    return Response.json(
      { detail: "Unable to reach upstream Gitlee backend." },
      { status: 502 },
    );
  }

  const responseHeaders = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const val = upstreamResponse.headers.get(name);
    if (val !== null) {
      responseHeaders.set(name, val);
    }
  }
  for (const cookieVal of getSetCookies(upstreamResponse.headers)) {
    responseHeaders.append("set-cookie", cookieVal);
  }

  const responseBody =
    upstreamResponse.status === 204 || upstreamResponse.status === 304 || method === "HEAD"
      ? null
      : await upstreamResponse.arrayBuffer();

  return new Response(responseBody, {
    status: upstreamResponse.status,
    statusText: upstreamResponse.statusText,
    headers: responseHeaders,
  });
}
