import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import manifest from "@/app/manifest";
import robots from "@/app/robots";
import sitemap from "@/app/sitemap";
import { queryKeys } from "@/lib/query/query-keys";
import { GITLEE_APP_VERSION } from "@/lib/version";
import { createGoal, getDeveloperProgressSummary } from "@/services/goals";
import {
  fetchPublicDeveloperProfile,
  getPublicExportUrl,
  getSessionExportUrl,
  publishOrUpdateShare,
  revokeShare,
} from "@/services/share";

function withMockFetch(
  handler: (url: string, init?: RequestInit) => { status: number; json?: unknown },
): { restore: () => void; calls: Array<{ url: string; method: string; credentials?: RequestCredentials }> } {
  const originalFetch = globalThis.fetch;
  const originalBase = process.env.NEXT_PUBLIC_API_BASE_URL;
  process.env.NEXT_PUBLIC_API_BASE_URL = "http://api.test.local";
  const calls: Array<{ url: string; method: string; credentials?: RequestCredentials }> = [];

  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = typeof input === "string" ? input : input.toString();
    calls.push({ url, method: init?.method ?? "GET", credentials: init?.credentials });
    const res = handler(url, init);
    return new Response(res.json !== undefined ? JSON.stringify(res.json) : "", {
      status: res.status,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;

  return {
    calls,
    restore: () => {
      globalThis.fetch = originalFetch;
      if (originalBase === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
      else process.env.NEXT_PUBLIC_API_BASE_URL = originalBase;
    },
  };
}

test("Phase 1D brand assets, PWA manifest, robots, sitemap, and offline safety", () => {
  assert.equal(GITLEE_APP_VERSION, "1.0.0");

  const publicDir = path.resolve(process.cwd(), "public");
  for (const rel of [
    "favicon.ico",
    "favicon.svg",
    "icon.svg",
    "icon-16x16.png",
    "icon-32x32.png",
    "apple-touch-icon.png",
    "icon-192.png",
    "icon-512.png",
    "sw.js",
    "og/gitlee-default.png",
    "og/gitlee-default.webp",
    "brand/gitlee-mark.svg",
    "brand/gitlee-wordmark.svg",
    "brand/gitlee-logo.svg",
  ]) {
    assert.ok(fs.existsSync(path.join(publicDir, rel)), `Missing brand asset: ${rel}`);
  }

  const m = manifest();
  assert.equal(m.short_name, "Gitlee");
  assert.equal(m.display, "standalone");
  assert.equal(m.theme_color, "#0B0F14");
  assert.ok((m.icons ?? []).length >= 4);

  const r = robots();
  const rule = Array.isArray(r.rules) ? r.rules[0] : r.rules;
  const disallowed = Array.isArray(rule.disallow) ? rule.disallow : [];
  assert.ok(disallowed.includes("/profile"));
  assert.ok(disallowed.includes("/settings"));
  assert.ok(disallowed.includes("/goals"));

  const sm = sitemap();
  assert.equal(sm.length, 1);

  const swSource = fs.readFileSync(path.join(publicDir, "sw.js"), "utf-8");
  assert.ok(swSource.includes('url.pathname.startsWith("/api/")'));
  assert.ok(swSource.includes("/offline"));
});

test("Share, Export, and Goals frontend services & query keys", async () => {
  assert.deepEqual(queryKeys.sharing.settings("Alice"), ["sharing", "settings", "alice"]);
  assert.deepEqual(queryKeys.goals.progress("Alice"), ["goals", "progress", "alice"]);

  const originalBase = process.env.NEXT_PUBLIC_API_BASE_URL;
  process.env.NEXT_PUBLIC_API_BASE_URL = "http://api.test.local";
  try {
    assert.equal(
      getSessionExportUrl("Alice", "pdf"),
      "http://api.test.local/api/v1/profiles/alice/export?format=pdf",
    );
    assert.equal(
      getPublicExportUrl("tok_123", "csv"),
      "http://api.test.local/api/v1/public/profiles/tok_123/export?format=csv",
    );
  } finally {
    if (originalBase === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
    else process.env.NEXT_PUBLIC_API_BASE_URL = originalBase;
  }

  const { calls, restore } = withMockFetch((url) => {
    if (url.includes("/public/profiles/revoked")) {
      return { status: 404 };
    }
    if (url.includes("/public/profiles/tok_abc")) {
      return {
        status: 200,
        json: {
          share_token: "tok_abc",
          display_name: "Alice Dev",
          timezone: "UTC",
          published_sections: {
            show_avatar: false,
            show_bio: false,
            show_github: true,
            show_leetcode: true,
            show_calendar: true,
            show_analytics: false,
            show_insights: false,
          },
          insights: [],
          coverage: { github_connected: true, leetcode_connected: false, notes: [] },
          generated_at: "2026-12-20T00:00:00Z",
          disclaimer: "Public snapshot",
        },
      };
    }
    return { status: 200, json: { developer_slug: "alice", is_active: true, goals: [], achievements: [], notifications: [] } };
  });

  try {
    const pub = await fetchPublicDeveloperProfile("tok_abc");
    assert.equal(pub?.display_name, "Alice Dev");

    const revoked = await fetchPublicDeveloperProfile("revoked");
    assert.equal(revoked, null);

    await publishOrUpdateShare("alice", {
      visible_sections: {
        show_avatar: false,
        show_bio: false,
        show_github: true,
        show_leetcode: false,
        show_calendar: true,
        show_analytics: false,
        show_insights: false,
      },
    });
    await revokeShare("alice");
    await getDeveloperProgressSummary("alice");
    await createGoal("alice", {
      goal_type: "active_days",
      title: "Active 10 days",
      target_value: 10,
      start_date: "2026-12-01",
      end_date: "2026-12-31",
    });

    assert.equal(calls.filter((c) => c.method === "PUT").length, 1);
    assert.equal(calls.filter((c) => c.method === "DELETE").length, 1);
    assert.equal(calls.filter((c) => c.method === "POST").length, 1);
  } finally {
    restore();
  }
});
