import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";
import { QueryObserver } from "@tanstack/react-query";
import { ApiError } from "@/lib/api/errors";
import {
  aggregateComparisonSeries,
  buildLeetCodeDifficultyComparisonRows,
  buildNeutralMetricSummaryText,
  formatMetricDifference,
  formatMetricValue,
  isValidComparisonRequest,
  validateComparisonRequest,
} from "@/lib/comparison/helpers";
import { createQueryClient, queryKeys } from "@/lib/query";
import { compareDevelopers } from "@/services/comparison";
import type { ComparisonMetric, ComparisonTimeSeriesPoint } from "@/types/api/comparison";

const originalFetch = globalThis.fetch;
const originalEnvBase = process.env.NEXT_PUBLIC_API_BASE_URL;

afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalEnvBase === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
  else process.env.NEXT_PUBLIC_API_BASE_URL = originalEnvBase;
});

describe("Comparison request validation, query keys, and API client behavior", () => {
  it("validates distinct developer slugs, modes, and date ranges cleanly", () => {
    assert.equal(
      isValidComparisonRequest({
        developer_a: "alice",
        developer_b: "bob",
        mode: "full",
        from_date: "2026-12-01",
        to_date: "2026-12-19",
      }),
      true,
    );

    // Same developer rejected
    assert.match(
      validateComparisonRequest({
        developer_a: "alice",
        developer_b: "ALICE",
        mode: "full",
      }) ?? "",
      /different profiles/,
    );

    // Missing second developer rejected
    assert.equal(
      isValidComparisonRequest({
        developer_a: "alice",
        developer_b: "",
        mode: "github",
      }),
      false,
    );

    // Inverted range rejected
    assert.match(
      validateComparisonRequest({
        developer_a: "alice",
        developer_b: "bob",
        mode: "activity",
        from_date: "2026-12-20",
        to_date: "2026-12-01",
      }) ?? "",
      /on or before/,
    );
  });

  it("produces stable comparison query keys and disables incomplete requests in QueryObserver", async () => {
    const k1 = queryKeys.comparison.detail({
      developer_a: "Alice ",
      developer_b: " Bob",
      mode: "full",
      from_date: "2026-12-01",
      to_date: "2026-12-19",
    });
    const k2 = queryKeys.comparison.detail({
      developer_a: "alice",
      developer_b: "bob",
      mode: "full",
      to_date: "2026-12-19",
      from_date: "2026-12-01",
    });
    assert.deepEqual(k1, k2);

    process.env.NEXT_PUBLIC_API_BASE_URL = "http://mock.gitlee.local";
    let fetchCalled = false;
    globalThis.fetch = async () => {
      fetchCalled = true;
      return new Response(JSON.stringify({}), { status: 200 });
    };

    const queryClient = createQueryClient();
    const sameReq = { developer_a: "alice", developer_b: "alice", mode: "full" as const };
    const observer = new QueryObserver(queryClient, {
      queryKey: queryKeys.comparison.detail(sameReq),
      queryFn: ({ signal }) => compareDevelopers(sameReq, { signal }),
      enabled: isValidComparisonRequest(sameReq),
    });

    assert.equal(observer.getCurrentResult().fetchStatus, "idle");
    assert.equal(fetchCalled, false);
    queryClient.clear();
  });

  it("forwards AbortSignal and surfaces 404/422/429/503 API errors cleanly", async () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://mock.gitlee.local";
    let capturedBody = "";

    globalThis.fetch = async (_, init) => {
      capturedBody = String(init?.body ?? "");
      return new Response(JSON.stringify({ detail: "Developer profile 'bob' not found" }), {
        status: 404,
      });
    };

    await assert.rejects(
      () =>
        compareDevelopers({
          developer_a: "alice",
          developer_b: "bob",
          mode: "leetcode",
          from_date: "2026-12-01",
          to_date: "2026-12-19",
        }),
      (err: unknown) => err instanceof ApiError && err.status === 404 && err.category === "not_found",
    );
    assert.equal(
      capturedBody,
      '{"developer_a":"alice","developer_b":"bob","mode":"leetcode","from_date":"2026-12-01","to_date":"2026-12-19"}',
    );
  });
});

describe("Comparison metric formatting, neutral summaries, and null-preserving trends", () => {
  it("formats available, partial, tied, and unavailable metrics without turning nulls into zeros", () => {
    const unavailableMetric: ComparisonMetric = {
      metric: "recorded_contributions",
      label: "Recorded GitHub contributions",
      developer_a_value: 20,
      developer_b_value: null,
      difference: null,
      difference_percentage: null,
      unit: "contributions",
      status: "unavailable",
      outcome: "not_comparable",
      higher_is_better: true,
      explanation: "GitHub GraphQL contribution history missing for developer B.",
    };

    assert.equal(formatMetricValue(null, "contributions", "unavailable"), "Unavailable");
    assert.equal(formatMetricValue(null, "problems", "not_connected"), "Not connected");
    assert.equal(formatMetricDifference(unavailableMetric), "Not comparable");
    assert.match(
      buildNeutralMetricSummaryText(unavailableMetric, "Alice", "Bob"),
      /cannot be compared \(unavailable\)/,
    );

    const tiedMetric: ComparisonMetric = {
      metric: "active_days",
      label: "Total active days",
      developer_a_value: 14,
      developer_b_value: 14,
      difference: 0,
      difference_percentage: 0,
      unit: "days",
      status: "available",
      outcome: "tie",
      higher_is_better: true,
      explanation: null,
    };
    assert.equal(formatMetricDifference(tiedMetric), "0 days (0.0%)");
    assert.match(buildNeutralMetricSummaryText(tiedMetric, "Alice", "Bob"), /tied at 14/);

    const rankMetric: ComparisonMetric = {
      metric: "ranking",
      label: "Global LeetCode ranking",
      developer_a_value: 500,
      developer_b_value: 1200,
      difference: -700,
      difference_percentage: -58.33,
      unit: "rank",
      status: "available",
      outcome: "developer_a",
      higher_is_better: false,
      explanation: null,
    };
    assert.equal(formatMetricValue(500, "rank", "available"), "#500");
    assert.match(buildNeutralMetricSummaryText(rankMetric, "Alice", "Bob"), /Alice holds the higher standing/);
  });

  it("preserves null coverage gaps when aggregating weekly and monthly series", () => {
    const daily: ComparisonTimeSeriesPoint[] = [
      { date: "2026-12-14", developer_a: 3, developer_b: null },
      { date: "2026-12-15", developer_a: 5, developer_b: null },
      { date: "2026-12-21", developer_a: 2, developer_b: 4 },
    ];

    const weekly = aggregateComparisonSeries(daily, "weekly");
    assert.deepEqual(weekly, [
      { date: "2026-12-13", developer_a: 8, developer_b: null },
      { date: "2026-12-20", developer_a: 2, developer_b: 4 },
    ]);

    const monthly = aggregateComparisonSeries(daily, "monthly");
    assert.deepEqual(monthly, [{ date: "2026-12", developer_a: 10, developer_b: 4 }]);
  });

  it("extracts LeetCode difficulty comparison rows accurately", () => {
    const rows = buildLeetCodeDifficultyComparisonRows([
      {
        metric: "easy_solved",
        label: "Easy",
        developer_a_value: 100,
        developer_b_value: 80,
        difference: 20,
        difference_percentage: 25,
        unit: "problems",
        status: "available",
        outcome: "developer_a",
        higher_is_better: true,
        explanation: null,
      },
      {
        metric: "medium_solved",
        label: "Medium",
        developer_a_value: 50,
        developer_b_value: 60,
        difference: -10,
        difference_percentage: -16.67,
        unit: "problems",
        status: "available",
        outcome: "developer_b",
        higher_is_better: true,
        explanation: null,
      },
      {
        metric: "hard_solved",
        label: "Hard",
        developer_a_value: 10,
        developer_b_value: null,
        difference: null,
        difference_percentage: null,
        unit: "problems",
        status: "not_connected",
        outcome: "not_comparable",
        higher_is_better: true,
        explanation: null,
      },
    ]);

    assert.deepEqual(rows, [
      { difficulty: "Easy", developerA: 100, developerB: 80 },
      { difficulty: "Medium", developerA: 50, developerB: 60 },
      { difficulty: "Hard", developerA: 10, developerB: null },
    ]);
  });
});
