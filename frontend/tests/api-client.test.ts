import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";
import {
  ApiClient,
  ApiError,
  areHostnamesSameSite,
  formatApiError,
  getApiBaseUrl,
  getSiteUrl,
  isProviderUnavailableError,
  isRetryableApiError,
  isValidationApiError,
  resolveApiUrl,
  shouldUseSameOriginProxy,
  validateApiBaseUrl,
} from "@/lib/api";
import { proxyBackendRequest } from "@/lib/api/proxy";

const originalEnvBase = process.env.NEXT_PUBLIC_API_BASE_URL;
const originalEnvLegacy = process.env.NEXT_PUBLIC_API_URL;
const originalEnvSite = process.env.NEXT_PUBLIC_SITE_URL;
const originalVercelProd = process.env.VERCEL_PROJECT_PRODUCTION_URL;

afterEach(() => {
  if (originalEnvBase === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
  else process.env.NEXT_PUBLIC_API_BASE_URL = originalEnvBase;

  if (originalEnvLegacy === undefined) delete process.env.NEXT_PUBLIC_API_URL;
  else process.env.NEXT_PUBLIC_API_URL = originalEnvLegacy;

  if (originalEnvSite === undefined) delete process.env.NEXT_PUBLIC_SITE_URL;
  else process.env.NEXT_PUBLIC_SITE_URL = originalEnvSite;

  if (originalVercelProd === undefined) delete process.env.VERCEL_PROJECT_PRODUCTION_URL;
  else process.env.VERCEL_PROJECT_PRODUCTION_URL = originalVercelProd;
});

describe("API config and URL helpers", () => {
  it("prefers NEXT_PUBLIC_API_BASE_URL over NEXT_PUBLIC_API_URL", () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "https://api.gitlee.dev/";
    process.env.NEXT_PUBLIC_API_URL = "http://legacy.gitlee.dev";
    assert.equal(getApiBaseUrl(), "https://api.gitlee.dev");
  });

  it("resolves NEXT_PUBLIC_SITE_URL before VERCEL_PROJECT_PRODUCTION_URL", () => {
    delete process.env.NEXT_PUBLIC_SITE_URL;
    process.env.VERCEL_PROJECT_PRODUCTION_URL = "app.example.com";
    assert.equal(getSiteUrl(), "https://app.example.com");

    process.env.NEXT_PUBLIC_SITE_URL = "https://custom.example.com/";
    assert.equal(getSiteUrl(), "https://custom.example.com");
  });

  it("explicitly validates missing, malformed, and unsupported protocol API URLs", async () => {
    assert.equal(validateApiBaseUrl("").reason, "missing");
    assert.equal(validateApiBaseUrl("not-a-valid-url").reason, "invalid_url");
    assert.equal(validateApiBaseUrl("ftp://api.example.com").reason, "unsupported_protocol");
    assert.equal(validateApiBaseUrl("https://api.example.com/").baseUrl, "https://api.example.com");

    const invalidClient = new ApiClient({
      baseUrl: "not-a-valid-url",
      fetchImpl: async () => {
        throw new Error("fetch should not be called for invalid configuration");
      },
    });
    await assert.rejects(
      () => invalidClient.post("/api/v1/session"),
      (err: unknown) => err instanceof ApiError && err.category === "configuration",
    );

    const missingClient = new ApiClient({
      baseUrl: "",
      fetchImpl: async () => {
        throw new Error("fetch should not be called when base URL is missing on SSR/prod");
      },
    });
    await assert.rejects(
      () => missingClient.post("/api/v1/session"),
      (err: unknown) => err instanceof ApiError && err.category === "configuration",
    );
  });

  it("serializes and sorts query parameters cleanly without empty values", () => {
    const url = resolveApiUrl("/api/v1/leetcode/neal%20wu/submissions", {
      baseUrl: "http://api.example.test",
      params: {
        status: "Accepted",
        limit: 10,
        offset: 0,
        difficulty: undefined,
        empty: "",
      },
    });
    assert.equal(
      url,
      "http://api.example.test/api/v1/leetcode/neal%20wu/submissions?limit=10&offset=0&status=Accepted",
    );
  });
});

describe("ApiClient HTTP methods and error handling", () => {
  it("executes GET, POST, PATCH, DELETE requests with headers and JSON payloads", async () => {
    const calls: Array<{ url: string; method: string; body?: string; contentType?: string | null }> =
      [];

    const client = new ApiClient({
      baseUrl: "http://mock.gitlee.local",
      fetchImpl: async (input, init) => {
        const headers = new Headers(init?.headers);
        calls.push({
          url: String(input),
          method: init?.method ?? "GET",
          body: typeof init?.body === "string" ? init.body : undefined,
          contentType: headers.get("Content-Type"),
        });
        if (init?.method === "DELETE") {
          return new Response(null, { status: 204 });
        }
        return new Response(JSON.stringify({ ok: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      },
    });

    assert.deepEqual(
      await client.get<{ ok: boolean }>("/api/v1/profiles/amit", { params: { expand: true } }),
      { ok: true },
    );
    await client.post("/api/v1/profiles", { display_name: "Amit" });
    await client.patch("/api/v1/profiles/amit", { timezone: "Asia/Kolkata" });
    const empty = await client.delete<void>("/api/v1/profiles/amit/github");

    assert.equal(empty, undefined);
    assert.equal(calls[0]?.url, "http://mock.gitlee.local/api/v1/profiles/amit?expand=true");
    assert.equal(calls[1]?.method, "POST");
    assert.equal(calls[1]?.contentType, "application/json");
    assert.equal(calls[1]?.body, '{"display_name":"Amit"}');
    assert.equal(calls[2]?.method, "PATCH");
    assert.equal(calls[3]?.method, "DELETE");
  });

  it("handles HTTP errors (404, 409, 422 validation list, 429 Retry-After, 503)", async () => {
    const responses = [
      new Response(JSON.stringify({ detail: "Developer profile 'x' not found" }), { status: 404 }),
      new Response(JSON.stringify({ detail: "Slug already exists" }), { status: 409 }),
      new Response(
        JSON.stringify({
          detail: [{ loc: ["body", "timezone"], msg: "Invalid timezone", type: "value_error" }],
        }),
        { status: 422 },
      ),
      new Response(JSON.stringify({ detail: "Slow down" }), {
        status: 429,
        headers: { "Retry-After": "12" },
      }),
      new Response("Service Unavailable", { status: 503 }),
    ];

    let idx = 0;
    const client = new ApiClient({
      baseUrl: "http://mock.gitlee.local",
      fetchImpl: async () => responses[idx++]!,
    });

    await assert.rejects(
      () => client.get("/api/v1/profiles/x"),
      (err: unknown) =>
        err instanceof ApiError &&
        err.status === 404 &&
        err.category === "not_found" &&
        err.message.includes("not found") &&
        !isRetryableApiError(err),
    );

    await assert.rejects(
      () => client.post("/api/v1/profiles", {}),
      (err: unknown) => err instanceof ApiError && err.status === 409 && err.category === "conflict",
    );

    await assert.rejects(
      () => client.patch("/api/v1/profiles/amit", {}),
      (err: unknown) =>
        err instanceof ApiError &&
        err.status === 422 &&
        err.category === "validation" &&
        err.message.includes("timezone: Invalid timezone") &&
        isValidationApiError(err) &&
        !isRetryableApiError(err),
    );

    await assert.rejects(
      () => client.get("/api/v1/github/octocat/profile"),
      (err: unknown) =>
        err instanceof ApiError &&
        err.status === 429 &&
        err.category === "rate_limit" &&
        err.retryAfterSeconds === 12 &&
        isRetryableApiError(err) &&
        formatApiError(err).includes("retry after 12s"),
    );

    await assert.rejects(
      () => client.get("/api/v1/leetcode/neal_wu/profile"),
      (err: unknown) =>
        err instanceof ApiError &&
        err.status === 503 &&
        err.category === "unavailable" &&
        isProviderUnavailableError(err) &&
        isRetryableApiError(err),
    );
  });

  it("handles invalid JSON, network failures, timeouts, and AbortSignal cancellation", async () => {
    const badJsonClient = new ApiClient({
      baseUrl: "http://mock.gitlee.local",
      fetchImpl: async () => new Response("<html>not json</html>", { status: 200 }),
    });
    await assert.rejects(
      () => badJsonClient.get("/api/v1/health"),
      (err: unknown) => err instanceof ApiError && err.category === "parse_error",
    );

    const networkClient = new ApiClient({
      baseUrl: "http://mock.gitlee.local",
      fetchImpl: async () => {
        throw new TypeError("Failed to fetch");
      },
    });
    await assert.rejects(
      () => networkClient.get("/api/v1/health"),
      (err: unknown) =>
        err instanceof ApiError &&
        err.category === "network" &&
        isRetryableApiError(err),
    );

    const slowClient = new ApiClient({
      baseUrl: "http://mock.gitlee.local",
      timeoutMs: 25,
      fetchImpl: async (_, init) =>
        new Promise<Response>((_, reject) => {
          init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
        }),
    });
    await assert.rejects(
      () => slowClient.get("/api/v1/health"),
      (err: unknown) =>
        err instanceof ApiError &&
        err.category === "timeout" &&
        isRetryableApiError(err),
    );

    const controller = new AbortController();
    const cancelClient = new ApiClient({
      baseUrl: "http://mock.gitlee.local",
      fetchImpl: async (_, init) =>
        new Promise<Response>((_, reject) => {
          init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
        }),
    });
    const pending = cancelClient.get("/api/v1/health", { signal: controller.signal });
    controller.abort();
    await assert.rejects(
      () => pending,
      (err: unknown) => err instanceof ApiError && err.category === "aborted" && !isRetryableApiError(err),
    );
  });
});

describe("Cross-site Vercel proxy detection and session cookie forwarding", () => {
  it("detects same-site vs cross-site hosting suffixes accurately", () => {
    assert.equal(areHostnamesSameSite("app.example.com", "api.example.com"), true);
    assert.equal(areHostnamesSameSite("localhost", "127.0.0.1"), true);
    assert.equal(
      areHostnamesSameSite(
        "gitlee-esfm.vercel.app",
        "organisations-witness-talented-learning.trycloudflare.com",
      ),
      false,
    );
    assert.equal(areHostnamesSameSite("app-a.vercel.app", "app-b.vercel.app"), false);

    assert.equal(
      shouldUseSameOriginProxy(
        "https://organisations-witness-talented-learning.trycloudflare.com",
        "gitlee-esfm.vercel.app",
        undefined,
      ),
      true,
    );
    assert.equal(
      shouldUseSameOriginProxy("https://api.example.com", "app.example.com", undefined),
      false,
    );
    assert.equal(
      shouldUseSameOriginProxy(
        "https://organisations-witness-talented-learning.trycloudflare.com",
        "gitlee-esfm.vercel.app",
        "false",
      ),
      false,
    );
  });

  it("routes browser calls same-origin when cross-site and preserves Set-Cookie/Cookie in proxy", async () => {
    const originalWindow = (globalThis as { window?: unknown }).window;
    const originalBase = process.env.NEXT_PUBLIC_API_BASE_URL;
    process.env.NEXT_PUBLIC_API_BASE_URL =
      "https://organisations-witness-talented-learning.trycloudflare.com";
    (globalThis as { window?: unknown }).window = {
      location: { hostname: "gitlee-esfm.vercel.app" },
    };

    const browserUrls: string[] = [];
    const browserCreds: Array<RequestCredentials | undefined> = [];
    const client = new ApiClient({
      fetchImpl: async (input, init) => {
        browserUrls.push(String(input));
        browserCreds.push(init?.credentials);
        return new Response(JSON.stringify({ active: true }), { status: 201 });
      },
    });

    try {
      await client.post("/api/v1/session");
      assert.equal(browserUrls[0], "/api/v1/session");
      assert.equal(browserCreds[0], "include");
    } finally {
      if (originalWindow === undefined) delete (globalThis as { window?: unknown }).window;
      else (globalThis as { window?: unknown }).window = originalWindow;
      if (originalBase === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
      else process.env.NEXT_PUBLIC_API_BASE_URL = originalBase;
    }

    // Verify server-side proxy forwards Set-Cookie on /session and Cookie + Origin on /profiles
    const upstreamRequests: Array<{ url: string; headers: Headers; body: string }> = [];
    const mockUpstreamFetch: typeof fetch = async (input, init) => {
      const headers = new Headers(init?.headers);
      const bodyText =
        init?.body instanceof ArrayBuffer ? new TextDecoder().decode(init.body) : "";
      upstreamRequests.push({ url: String(input), headers, body: bodyText });

      if (String(input).endsWith("/api/v1/session")) {
        return new Response(JSON.stringify({ active: true, masked_id: "sess_...1234" }), {
          status: 201,
          headers: {
            "content-type": "application/json",
            "set-cookie":
              "gitlee_session=raw_tok_123; HttpOnly; Max-Age=604800; Path=/; SameSite=lax; Secure",
          },
        });
      }
      return new Response(JSON.stringify({ slug: "amit", display_name: "Amit" }), {
        status: 201,
        headers: { "content-type": "application/json" },
      });
    };

    const req1 = new Request("https://gitlee-esfm.vercel.app/api/v1/session", {
      method: "POST",
      headers: {
        host: "gitlee-esfm.vercel.app",
        origin: "https://gitlee-esfm.vercel.app",
        "sec-fetch-site": "same-origin",
      },
    });
    const res1 = await proxyBackendRequest(req1, ["session"], {
      fetchImpl: mockUpstreamFetch,
      upstreamBaseUrl: "https://organisations-witness-talented-learning.trycloudflare.com",
    });
    assert.equal(res1.status, 201);
    const forwardedCookie = res1.headers.get("set-cookie") ?? "";
    assert.ok(forwardedCookie.includes("gitlee_session=raw_tok_123"));
    assert.ok(forwardedCookie.includes("HttpOnly"));

    const req2 = new Request("https://gitlee-esfm.vercel.app/api/v1/profiles", {
      method: "POST",
      headers: {
        host: "gitlee-esfm.vercel.app",
        origin: "https://gitlee-esfm.vercel.app",
        "sec-fetch-site": "same-origin",
        "content-type": "application/json",
        cookie: "gitlee_session=raw_tok_123",
      },
      body: JSON.stringify({ display_name: "Amit", slug: "amit", timezone: "Asia/Kolkata" }),
    });
    const res2 = await proxyBackendRequest(req2, ["profiles"], {
      fetchImpl: mockUpstreamFetch,
      upstreamBaseUrl: "https://organisations-witness-talented-learning.trycloudflare.com",
    });
    assert.equal(res2.status, 201);
    assert.equal(
      upstreamRequests[1]?.url,
      "https://organisations-witness-talented-learning.trycloudflare.com/api/v1/profiles",
    );
    assert.equal(upstreamRequests[1]?.headers.get("cookie"), "gitlee_session=raw_tok_123");
    assert.equal(upstreamRequests[1]?.headers.get("origin"), "https://gitlee-esfm.vercel.app");
    assert.equal(upstreamRequests[1]?.headers.get("sec-fetch-site"), "same-origin");

    // Verify self-loop and missing-target guards
    const missingRes = await proxyBackendRequest(req1, ["session"], { upstreamBaseUrl: "" });
    assert.equal(missingRes.status, 503);
    const loopRes = await proxyBackendRequest(req1, ["session"], {
      upstreamBaseUrl: "https://gitlee-esfm.vercel.app",
    });
    assert.equal(loopRes.status, 500);
  });
});
