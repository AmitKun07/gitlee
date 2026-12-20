import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";
import {
  filterInsights,
  formatEvidenceEntries,
  formatTrendDelta,
} from "@/lib/intelligence/transforms";
import { queryKeys } from "@/lib/query/query-keys";
import { getAnalyticsOverview } from "@/services/analytics";
import { getDevelopmentProfile, getIntelligenceInsights } from "@/services/intelligence";
import type { InsightItem, TrendComparisonItem } from "@/types/api/intelligence";

const originalFetch = globalThis.fetch;
const originalEnvBase = process.env.NEXT_PUBLIC_API_BASE_URL;

afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalEnvBase === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
  else process.env.NEXT_PUBLIC_API_BASE_URL = originalEnvBase;
});

describe("Analytics & Intelligence query keys, services, and transforms", () => {
  it("normalizes analytics and intelligence query keys deterministically", () => {
    const key1 = queryKeys.analytics.overview("Amit", {
      to_date: "2026-12-19",
      from_date: "2026-11-20",
    });
    const key2 = queryKeys.analytics.overview("amit", {
      from_date: "2026-11-20",
      to_date: "2026-12-19",
    });
    assert.deepEqual(key1, key2);

    const intKey = queryKeys.intelligence.insights("AMIT", { from_date: "2026-12-01" });
    assert.equal(intKey[1], "amit");
    assert.equal(intKey[2], "insights");
  });

  it("filters insights by category/sentiment and formats evidence & trend deltas cleanly", () => {
    const sample: InsightItem[] = [
      {
        id: "consistency.strong",
        title: "Strong cadence",
        category: "consistency",
        sentiment: "strength",
        priority: "high",
        description: "Consistent daily activity.",
        evidence: { active_day_ratio: 0.75, observed_coverage_days: 20, verified: true },
        period: "2026-12-01 to 2026-12-20",
        data_quality: "high",
        recommended_action: null,
        confidence_note: null,
      },
      {
        id: "lc.easy_heavy",
        title: "Step up difficulty",
        category: "improvement",
        sentiment: "improvement",
        priority: "medium",
        description: "Many easy problems.",
        evidence: { easy_share_pct: 75.5 },
        period: "Cumulative",
        data_quality: "high",
        recommended_action: "Add 1-2 Medium problems weekly.",
        confidence_note: null,
      },
    ];

    assert.equal(filterInsights(sample, "all", "all").length, 2);
    assert.equal(filterInsights(sample, "consistency", "all").length, 1);
    assert.equal(filterInsights(sample, "all", "improvement").length, 1);

    const evidence = formatEvidenceEntries(sample[0].evidence);
    assert.deepEqual(evidence, [
      { key: "active_day_ratio", label: "active day ratio", value: "0.75" },
      { key: "observed_coverage_days", label: "observed coverage days", value: "20" },
      { key: "verified", label: "verified", value: "Yes" },
    ]);

    const comparableTrend: TrendComparisonItem = {
      metric: "total_recorded_activity",
      label: "Total Recorded Activity",
      current_value: 120,
      previous_value: 100,
      delta: 20,
      percentage_change: 20.0,
      direction: "up",
      current_covered_days: 30,
      previous_covered_days: 30,
      comparable: true,
      note: null,
    };
    assert.equal(formatTrendDelta(comparableTrend), "+20 (+20%)");

    const incomparableTrend: TrendComparisonItem = {
      ...comparableTrend,
      previous_value: null,
      delta: null,
      percentage_change: null,
      direction: "insufficient_data",
      previous_covered_days: 0,
      comparable: false,
    };
    assert.equal(formatTrendDelta(incomparableTrend), "Insufficient prior coverage");
  });

  it("calls analytics and intelligence backend endpoints using encoded slugs", async () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://localhost:8000";
    const calls: string[] = [];
    globalThis.fetch = (async (input: RequestInfo | URL) => {
      calls.push(String(input));
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    await getAnalyticsOverview("amit", { from_date: "2026-12-01", to_date: "2026-12-19" });
    await getIntelligenceInsights("amit", { from_date: "2026-12-01", to_date: "2026-12-19" });
    await getDevelopmentProfile("amit");

    assert.equal(calls.length, 3);
    assert.match(calls[0], /\/api\/v1\/analytics\/amit\/overview\?/);
    assert.match(calls[1], /\/api\/v1\/intelligence\/amit\/insights\?/);
    assert.match(calls[2], /\/api\/v1\/intelligence\/amit\/development-profile$/);
  });
});
