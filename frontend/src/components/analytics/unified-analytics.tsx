"use client";

import dynamic from "next/dynamic";
import { CoverageIndicator } from "@/components/analytics/coverage-indicator";
import { StreakCard } from "@/components/dashboard/streak-card";
import { formatApiError, type ApiError } from "@/lib/api/errors";
import type {
  ActivityStreaksResponse,
  ActivitySummaryResponse,
  UnifiedCalendarResponse,
} from "@/types/api/activity";

const ContributionTrendChart = dynamic(
  () =>
    import("@/components/analytics/contribution-trend-chart").then((mod) => ({
      default: mod.ContributionTrendChart,
    })),
  {
    ssr: false,
    loading: () => <div className="skeleton-block" style={{ height: 260 }} />,
  },
);

const ActivityConsistencyChart = dynamic(
  () =>
    import("@/components/analytics/activity-consistency-chart").then((mod) => ({
      default: mod.ActivityConsistencyChart,
    })),
  {
    ssr: false,
    loading: () => <div className="skeleton-block" style={{ height: 220 }} />,
  },
);

interface UnifiedAnalyticsProps {
  calendar: UnifiedCalendarResponse | undefined;
  summary: ActivitySummaryResponse | undefined;
  streaks: ActivityStreaksResponse | undefined;
  isLoading: boolean;
  error: ApiError | null;
}

export function UnifiedAnalytics({
  calendar,
  summary,
  streaks,
  isLoading,
  error,
}: UnifiedAnalyticsProps) {
  const metrics = summary?.summary ?? calendar?.summary;
  const coverage = summary?.coverage ?? calendar?.coverage ?? streaks?.coverage;
  const timezone = calendar?.developer.timezone ?? summary?.developer.timezone ?? "UTC";

  if (isLoading && !calendar && !summary) {
    return <div className="skeleton-block" style={{ height: 280 }} />;
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {error && (
        <div className="alert-banner alert-error" role="alert">
          Unified analytics error: {formatApiError(error)}
        </div>
      )}

      <div className="grid-two" style={{ marginTop: 0 }}>
        <CoverageIndicator title="GitHub coverage" item={coverage?.github} />
        <CoverageIndicator title="LeetCode coverage" item={coverage?.leetcode} />
      </div>

      <section className="grid">
        <article className="card">
          <div className="card-top"><span>Total recorded activity</span></div>
          <strong className="kpi-value">
            {metrics ? metrics.total_activity.toLocaleString() : "—"}
          </strong>
          <small>
            GitHub: {metrics?.github_total ?? 0} · LeetCode: {metrics?.leetcode_total ?? 0}
          </small>
        </article>
        <article className="card">
          <div className="card-top"><span>Active days</span></div>
          <strong className="kpi-value">{metrics ? metrics.active_days : "—"}</strong>
          <small>
            GH only: {metrics?.github_only_days ?? 0} · LC only: {metrics?.leetcode_only_days ?? 0} ·
            Both: {metrics?.both_days ?? 0}
          </small>
        </article>
        <article className="card">
          <div className="card-top"><span>Daily average</span></div>
          <strong className="kpi-value">
            {metrics ? metrics.average_per_active_day.toFixed(1) : "—"}
          </strong>
          <small>Per active day in selected window</small>
        </article>
        <article className="card">
          <div className="card-top"><span>Most active day</span></div>
          <strong className="kpi-value" style={{ fontSize: 18, margin: "22px 0 6px" }}>
            {metrics?.most_active_date
              ? `${metrics.most_active_date} (${metrics.most_active_count})`
              : "—"}
          </strong>
          <small>Timezone: {timezone}</small>
        </article>
      </section>

      <ContributionTrendChart
        mode="unified"
        title="Cross-platform activity over time"
        subtitle={`Combined GitHub contributions and LeetCode submissions grouped in ${timezone}.`}
        days={calendar?.days ?? []}
        emptyMessage="No unified daily activity recorded in the selected range."
      />

      <ActivityConsistencyChart days={calendar?.days ?? []} timezone={timezone} />

      <StreakCard data={streaks} isLoading={isLoading} error={null} />
    </div>
  );
}
