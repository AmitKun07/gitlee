import assert from "node:assert/strict";
import test from "node:test";
import { QueryClient } from "@tanstack/react-query";
import { ApiError } from "@/lib/api/errors";
import { APP_NAV_ITEMS, getRouteBreadcrumb, NAV_GROUP_LABELS } from "@/lib/layout/navigation";
import { queryKeys } from "@/lib/query/query-keys";
import {
  classifySessionBootError,
  createSingleFlightBoot,
  resolveSessionBadgeLabel,
  shouldDeferWorkspaceBoot,
  verifyAndInitializeSession,
} from "@/lib/session/boot-state";
import { performSessionReplacement } from "@/lib/session/reset";
import { CHART_COLORS } from "@/lib/theme/chart-colors";
import {
  getSessionStatus,
  initializeOrReuseSession,
  refreshSession,
  revokeSession,
  updateSessionPreferences,
} from "@/services/session";
import type { SessionRevokeResponse, SessionStatusResponse } from "@/types/session";

function makeSessionStatus(overrides: Partial<SessionStatusResponse> = {}): SessionStatusResponse {
  return {
    active: true,
    masked_id: "sess_8f...a2c1",
    created_at: "2026-12-20T00:00:00Z",
    last_seen_at: "2026-12-20T01:00:00Z",
    expires_at: "2026-12-27T01:00:00Z",
    preferences: {
      default_range_preset: "90d",
      compact_tables: true,
    },
    limits: {
      max_profiles: 10,
      max_provider_links: 20,
      ai_enabled: false,
      ai_requests_per_minute: 20,
      ai_max_input_chars: 1200,
      session_ttl_hours: 168,
      session_max_lifetime_days: 30,
    },
    data_notice:
      "Your Gitlee profiles, linked provider information, analytics, comparisons, and conversations are scoped to this browser session.",
    ...overrides,
  };
}

interface CapturedRequest {
  url: string;
  method: string;
  credentials: RequestCredentials | undefined;
  body: string | undefined;
}

function mockFetchSequence(
  responder: (req: CapturedRequest, index: number) => { status: number; json: unknown },
): { captured: CapturedRequest[]; restore: () => void } {
  const originalFetch = globalThis.fetch;
  const originalBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
  process.env.NEXT_PUBLIC_API_BASE_URL = "http://api.test.local";
  const captured: CapturedRequest[] = [];

  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const req: CapturedRequest = {
      url: typeof input === "string" ? input : input.toString(),
      method: init?.method ?? "GET",
      credentials: init?.credentials,
      body: typeof init?.body === "string" ? init.body : undefined,
    };
    captured.push(req);
    const reply = responder(req, captured.length - 1);
    return new Response(JSON.stringify(reply.json), {
      status: reply.status,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;

  return {
    captured,
    restore: () => {
      globalThis.fetch = originalFetch;
      if (originalBaseUrl === undefined) {
        delete process.env.NEXT_PUBLIC_API_BASE_URL;
      } else {
        process.env.NEXT_PUBLIC_API_BASE_URL = originalBaseUrl;
      }
    },
  };
}

test("Session service & API client", async (t) => {
  await t.test(
    "calls session endpoints with HttpOnly cookie credentials included and parses payloads",
    async () => {
      const statusPayload = makeSessionStatus();
      const updatedPayload = makeSessionStatus({
        preferences: { default_range_preset: "30d", compact_tables: false },
      });
      const revokePayload: SessionRevokeResponse = {
        revoked: true,
        masked_id: "sess_8f...a2c1",
        detail: "Session revoked.",
      };

      const { captured, restore } = mockFetchSequence((req) => {
        if (req.url.endsWith("/api/v1/session/refresh") && req.method === "POST") {
          return { status: 200, json: statusPayload };
        }
        if (req.url.endsWith("/api/v1/session/preferences") && req.method === "PATCH") {
          return { status: 200, json: updatedPayload };
        }
        if (req.url.endsWith("/api/v1/session") && req.method === "DELETE") {
          return { status: 200, json: revokePayload };
        }
        return { status: 200, json: statusPayload };
      });

      try {
        const current = await getSessionStatus();
        assert.equal(current.masked_id, "sess_8f...a2c1");

        const init = await initializeOrReuseSession();
        assert.equal(init.active, true);

        const refreshed = await refreshSession();
        assert.equal(refreshed.limits.max_profiles, 10);

        const prefs = await updateSessionPreferences({
          default_range_preset: "30d",
          compact_tables: false,
        });
        assert.equal(prefs.preferences.default_range_preset, "30d");
        assert.equal(prefs.preferences.compact_tables, false);

        const revoked = await revokeSession();
        assert.equal(revoked.revoked, true);

        assert.equal(captured.length, 5);
        assert.deepEqual(
          captured.map((item) => item.method),
          ["GET", "POST", "POST", "PATCH", "DELETE"],
        );
        for (const item of captured) {
          assert.equal(item.credentials, "include");
        }
        assert.equal(
          captured[3]?.body,
          JSON.stringify({ default_range_preset: "30d", compact_tables: false }),
        );
      } finally {
        restore();
      }
    },
  );
});

test("performSessionReplacement clears query caches and issues a fresh anonymous session", async (t) => {
  await t.test("revokes old session, clears TanStack Query cache & workspace slug, and starts new session", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: 0 } },
    });
    queryClient.setQueryData(queryKeys.profiles.detail("amit"), { slug: "amit" });
    queryClient.setQueryData(queryKeys.profiles.list(), [{ slug: "amit" }]);

    const newSession = makeSessionStatus({ masked_id: "sess_9d...c4e2" });
    let slugCleared = false;

    const { captured, restore } = mockFetchSequence((req) => {
      if (req.method === "DELETE" && req.url.endsWith("/api/v1/session")) {
        return {
          status: 200,
          json: { revoked: true, masked_id: "sess_8f...a2c1", detail: "Revoked" },
        };
      }
      return { status: 200, json: newSession };
    });

    try {
      const result = await performSessionReplacement(queryClient, {
        onWorkspaceSlugClear: () => {
          slugCleared = true;
        },
      });

      assert.equal(result.masked_id, "sess_9d...c4e2");
      assert.equal(slugCleared, true);
      assert.equal(queryClient.getQueryData(queryKeys.profiles.detail("amit")), undefined);
      assert.equal(queryClient.getQueryData(queryKeys.profiles.list()), undefined);
      assert.deepEqual(
        captured.map((item) => item.method),
        ["DELETE", "POST", "GET"],
      );
    } finally {
      restore();
      queryClient.clear();
    }
  });

  await t.test("still clears caches and initializes a fresh session when DELETE /api/v1/session fails", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: 0 } },
    });
    queryClient.setQueryData(queryKeys.profiles.detail("stale"), { slug: "stale" });

    const freshSession = makeSessionStatus({ masked_id: "sess_ff...1111" });
    let slugCleared = false;

    const { restore } = mockFetchSequence((req) => {
      if (req.method === "DELETE") {
        return { status: 404, json: { detail: "Already expired" } };
      }
      return { status: 200, json: freshSession };
    });

    try {
      const result = await performSessionReplacement(queryClient, {
        onWorkspaceSlugClear: () => {
          slugCleared = true;
        },
      });

      assert.equal(result.masked_id, "sess_ff...1111");
      assert.equal(slugCleared, true);
      assert.equal(queryClient.getQueryData(queryKeys.profiles.detail("stale")), undefined);
    } finally {
      restore();
      queryClient.clear();
    }
  });
});

test("Gitlee navigation & design token invariants", () => {
  const expectedRoutes = [
    "/",
    "/profile",
    "/github",
    "/leetcode",
    "/activity",
    "/goals",
    "/analytics",
    "/insights",
    "/compare",
    "/ai-coach",
    "/settings",
  ];
  assert.deepEqual(
    APP_NAV_ITEMS.map((item) => item.href),
    expectedRoutes,
  );
  assert.equal(new Set(APP_NAV_ITEMS.map((item) => item.href)).size, 11);
  assert.ok("overview" in NAV_GROUP_LABELS);
  assert.ok("system" in NAV_GROUP_LABELS);
  assert.equal(getRouteBreadcrumb("/settings"), "WORKSPACE / SETTINGS");
  assert.equal(getRouteBreadcrumb("/unknown"), "WORKSPACE / GITLEE");

  assert.equal(CHART_COLORS.primary, "#8b5cf6");
  assert.equal(CHART_COLORS.secondary, "#22d3ee");
  const allTokenValues = Object.values(CHART_COLORS).map((v) => v.toLowerCase());
  for (const forbidden of ["#ea580c", "#fb923c", "#f97316", "#d97706", "#2563eb"]) {
    assert.ok(!allTokenValues.includes(forbidden), `Forbidden legacy color found: ${forbidden}`);
  }
});

test("Graceful session boot handling: configuration, network unavailability, genuine errors, and retry recovery", async (t) => {
  await t.test("classifies missing/invalid configuration cleanly without hiding setup requirement", () => {
    const cfgErr = new ApiError({
      status: null,
      category: "configuration",
      message: "Gitlee API base URL is not configured (set NEXT_PUBLIC_API_BASE_URL).",
      url: "/api/v1/session",
    });
    const info = classifySessionBootError(cfgErr);
    assert.equal(info.status, "unconfigured");
    assert.equal(info.nonBlockingNotice, true);
    assert.equal(resolveSessionBadgeLabel(info.status), "API NOT CONFIGURED");
  });

  await t.test("classifies network failures, timeouts, and 502/503/504 as non-blocking unavailable state", () => {
    for (const category of ["network", "timeout", "unavailable"] as const) {
      const info = classifySessionBootError(
        new ApiError({
          status: category === "unavailable" ? 503 : null,
          category,
          message: "Network error: Failed to fetch",
          url: "https://api.example.com/api/v1/session",
        }),
      );
      assert.equal(info.status, "unavailable");
      assert.equal(info.nonBlockingNotice, true);
      assert.equal(info.title, "Backend services are not connected yet");
      assert.equal(resolveSessionBadgeLabel(info.status), "BACKEND OFFLINE");
    }
  });

  await t.test("preserves genuine authorization, CSRF, rate-limit, and 500 errors distinctly from offline notices", () => {
    for (const [category, status] of [
      ["unauthorized", 401],
      ["forbidden", 403],
      ["rate_limit", 429],
      ["server_error", 500],
    ] as const) {
      const info = classifySessionBootError(
        new ApiError({
          status,
          category,
          message: `HTTP ${status} failure`,
          url: "https://api.example.com/api/v1/session",
        }),
      );
      assert.equal(info.status, "error");
      assert.equal(info.nonBlockingNotice, false);
      assert.equal(info.title, "Session initialization error");
      assert.equal(resolveSessionBadgeLabel(info.status), "SESSION ERROR");
    }
  });

  await t.test("single-flight boot deduplicates concurrent calls, fails cleanly on network drop, and recovers on retry", async () => {
    const originalFetch = globalThis.fetch;
    const originalBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
    process.env.NEXT_PUBLIC_API_BASE_URL = "https://api.example.com";

    let callCount = 0;
    const seenCredentials: Array<RequestCredentials | undefined> = [];
    const recoveredSession = makeSessionStatus({ masked_id: "sess_live...99aa" });

    globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      callCount += 1;
      seenCredentials.push(init?.credentials);
      if (callCount === 1) {
        throw new TypeError("Failed to fetch");
      }
      return new Response(JSON.stringify(recoveredSession), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    try {
      const singleFlightBoot = createSingleFlightBoot(initializeOrReuseSession);

      // Concurrent mount calls share a single HTTP request (no request storm / loop)
      await assert.rejects(
        () => Promise.all([singleFlightBoot(), singleFlightBoot()]),
        (err: unknown) => err instanceof ApiError && err.category === "network",
      );
      assert.equal(callCount, 1);
      assert.equal(seenCredentials[0], "include");

      // Subsequent manual retry succeeds normally once backend comes online
      const recovered = await singleFlightBoot();
      assert.equal(callCount, 2);
      assert.equal(recovered.active, true);
      assert.equal(recovered.masked_id, "sess_live...99aa");
      assert.equal(seenCredentials[1], "include");
      assert.equal(resolveSessionBadgeLabel("ready", recovered.masked_id, recovered.active), "sess_live...99aa");
      assert.equal(shouldDeferWorkspaceBoot("initializing"), true);
      assert.equal(shouldDeferWorkspaceBoot("ready"), false);
      assert.equal(shouldDeferWorkspaceBoot("unavailable"), false);
      assert.equal(shouldDeferWorkspaceBoot("unconfigured"), false);
      assert.equal(shouldDeferWorkspaceBoot("error"), false);
    } finally {
      globalThis.fetch = originalFetch;
      if (originalBaseUrl === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
      else process.env.NEXT_PUBLIC_API_BASE_URL = originalBaseUrl;
    }
  });

  await t.test(
    "verifyAndInitializeSession rejects false-active state when browser drops HttpOnly cookie",
    async () => {
      const issued = makeSessionStatus({ active: true, masked_id: "sess_issued...11aa" });
      const activeConfirm = makeSessionStatus({ active: true, masked_id: "sess_issued...11aa" });
      const missingCookieStatus = makeSessionStatus({ active: false, masked_id: null });

      const ok = await verifyAndInitializeSession(
        async () => issued,
        async () => activeConfirm,
      );
      assert.equal(ok.active, true);
      assert.equal(ok.masked_id, "sess_issued...11aa");

      await assert.rejects(
        () =>
          verifyAndInitializeSession(
            async () => issued,
            async () => missingCookieStatus,
          ),
        (err: unknown) =>
          err instanceof ApiError &&
          err.status === 401 &&
          err.category === "unauthorized" &&
          err.message.includes("cookie was not stored"),
      );
    },
  );
});
