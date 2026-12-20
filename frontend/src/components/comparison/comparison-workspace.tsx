"use client";

import { keepPreviousData } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ComparisonHeader } from "@/components/comparison/comparison-header";
import { ComparisonOverview } from "@/components/comparison/comparison-overview";
import {
  ActivityComparisonView,
  ComparisonSummaryView,
  GitHubComparisonView,
  LeetCodeComparisonView,
} from "@/components/comparison/comparison-sections";
import { CoverageWarning } from "@/components/comparison/coverage-warning";
import { DeveloperSelector } from "@/components/comparison/developer-selector";
import { useCompareDevelopers } from "@/hooks/queries/comparison-queries";
import { getAnalyticsPresetRange, type AnalyticsPresetKey } from "@/lib/analytics/transforms";
import { formatApiError } from "@/lib/api/errors";
import { validateCalendarRange } from "@/lib/calendar/calendar-grid";
import { isValidComparisonRequest, VALID_COMPARISON_MODES } from "@/lib/comparison/helpers";
import type { ComparisonMode, ComparisonRequest } from "@/types/api/comparison";

export function ComparisonWorkspace() {
  const defaultRange = getAnalyticsPresetRange("90d");
  const [devA, setDevA] = useState<string>("");
  const [devB, setDevB] = useState<string>("");
  const [mode, setMode] = useState<ComparisonMode>("full");
  const [preset, setPreset] = useState<AnalyticsPresetKey>("90d");
  const [fromDate, setFromDate] = useState<string>(defaultRange.start_date);
  const [toDate, setToDate] = useState<string>(defaultRange.end_date);
  const [hydrated, setHydrated] = useState<boolean>(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlA = params.get("a")?.trim().toLowerCase() ?? "";
    const urlB = params.get("b")?.trim().toLowerCase() ?? "";
    const urlMode = params.get("mode")?.trim().toLowerCase() as ComparisonMode | undefined;
    const urlFrom = params.get("from")?.trim() ?? "";
    const urlTo = params.get("to")?.trim() ?? "";

    if (urlA) setDevA(urlA);
    if (urlB && urlB !== urlA) setDevB(urlB);
    if (urlMode && VALID_COMPARISON_MODES.has(urlMode)) {
      setMode(urlMode);
    }
    if (urlFrom && urlTo && validateCalendarRange(urlFrom, urlTo) === null) {
      setFromDate(urlFrom);
      setToDate(urlTo);
      setPreset("custom");
    }
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated || typeof window === "undefined") return;
    const url = new URL(window.location.href);
    if (devA) url.searchParams.set("a", devA);
    else url.searchParams.delete("a");

    if (devB) url.searchParams.set("b", devB);
    else url.searchParams.delete("b");

    url.searchParams.set("mode", mode);
    url.searchParams.set("from", fromDate);
    url.searchParams.set("to", toDate);
    window.history.replaceState({}, "", url.toString());
  }, [devA, devB, fromDate, hydrated, mode, toDate]);

  const request: ComparisonRequest = {
    developer_a: devA,
    developer_b: devB,
    mode,
    from_date: fromDate,
    to_date: toDate,
  };
  const canCompare = isValidComparisonRequest(request);

  const compareQuery = useCompareDevelopers(request, {
    enabled: hydrated && canCompare,
    placeholderData: keepPreviousData,
  });

  const comparison = compareQuery.data;

  return (
    <div className="content">
      <ComparisonHeader
        mode={mode}
        onModeChange={setMode}
        preset={preset}
        fromDate={fromDate}
        toDate={toDate}
        onPresetChange={(nextPreset, nextFrom, nextTo) => {
          setPreset(nextPreset);
          setFromDate(nextFrom);
          setToDate(nextTo);
        }}
        onCustomRangeApply={(nextFrom, nextTo) => {
          setPreset("custom");
          setFromDate(nextFrom);
          setToDate(nextTo);
        }}
        onCompareClick={() => {
          if (canCompare) {
            void compareQuery.refetch();
          }
        }}
        canCompare={canCompare}
        isComparing={compareQuery.isFetching}
      />

      <section className="grid-two" style={{ marginTop: 0, marginBottom: 16 }}>
        <DeveloperSelector
          slotLabel="Developer A"
          selectedSlug={devA}
          otherSlug={devB}
          onSelect={setDevA}
          onClear={() => setDevA("")}
        />
        <DeveloperSelector
          slotLabel="Developer B"
          selectedSlug={devB}
          otherSlug={devA}
          onSelect={setDevB}
          onClear={() => setDevB("")}
        />
      </section>

      {!canCompare && (
        <article className="card">
          <h3>Select two distinct Gitlee profiles to compare</h3>
          <div className="empty">
            Choose Developer A and Developer B above using their Gitlee slug or linked GitHub /
            LeetCode username. Comparisons never run until two distinct profiles are selected.
          </div>
        </article>
      )}

      {canCompare && compareQuery.error && (
        <div className="alert-banner alert-error" role="alert" style={{ marginBottom: 16 }}>
          Comparison error: {formatApiError(compareQuery.error)}
        </div>
      )}

      {canCompare && compareQuery.isLoading && !comparison && (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="skeleton-block" style={{ height: 140 }} />
          <div className="skeleton-block" style={{ height: 220 }} />
        </div>
      )}

      {canCompare && comparison && (
        <div style={{ display: "grid", gap: 16 }}>
          <ComparisonOverview comparison={comparison} />

          <CoverageWarning
            slugA={comparison.developers.developer_a.slug}
            slugB={comparison.developers.developer_b.slug}
            coverage={comparison.data_coverage}
          />

          {comparison.sections.github && (
            <GitHubComparisonView
              section={comparison.sections.github}
              nameA={comparison.developers.developer_a.display_name}
              nameB={comparison.developers.developer_b.display_name}
            />
          )}

          {comparison.sections.leetcode && (
            <LeetCodeComparisonView
              section={comparison.sections.leetcode}
              nameA={comparison.developers.developer_a.display_name}
              nameB={comparison.developers.developer_b.display_name}
            />
          )}

          {comparison.sections.activity && (
            <ActivityComparisonView
              section={comparison.sections.activity}
              nameA={comparison.developers.developer_a.display_name}
              nameB={comparison.developers.developer_b.display_name}
            />
          )}

          <ComparisonSummaryView comparison={comparison} />
        </div>
      )}
    </div>
  );
}
