"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { CoverageIndicator } from "@/components/analytics/coverage-indicator";
import { SubmissionHistory } from "@/components/analytics/submission-history";
import {
  useLeetCodeProfile,
  useLeetCodeStatistics,
  useLeetCodeSubmissions,
} from "@/hooks/queries/leetcode-queries";
import { formatApiError } from "@/lib/api/errors";
import type { ActivityRangeParams, ProviderCoverageItem } from "@/types/api/activity";

const ContributionTrendChart = dynamic(
  () =>
    import("@/components/analytics/contribution-trend-chart").then((mod) => ({
      default: mod.ContributionTrendChart,
    })),
  {
    ssr: false,
    loading: () => <div className="skeleton-block" style={{ height: 240 }} />,
  },
);

const DifficultyDistributionChart = dynamic(
  () =>
    import("@/components/analytics/difficulty-distribution-chart").then((mod) => ({
      default: mod.DifficultyDistributionChart,
    })),
  {
    ssr: false,
    loading: () => <div className="skeleton-block" style={{ height: 240 }} />,
  },
);

interface LeetCodeAnalyticsProps {
  slug: string;
  username: string | null | undefined;
  connected: boolean;
  range: Required<ActivityRangeParams>;
  coverage: ProviderCoverageItem | undefined;
}

export function LeetCodeAnalytics({
  slug,
  username,
  connected,
  range,
  coverage,
}: LeetCodeAnalyticsProps) {
  const cleanUsername = connected && username ? username : null;
  const profileQuery = useLeetCodeProfile(cleanUsername);
  const statsQuery = useLeetCodeStatistics(cleanUsername);
  const trendSubmissionsQuery = useLeetCodeSubmissions(cleanUsername, {
    limit: 100,
    offset: 0,
    start_date: range.start_date,
    end_date: range.end_date,
  });

  if (!connected || !cleanUsername) {
    return (
      <article className="card">
        <h3>LeetCode analytics</h3>
        <div className="empty">
          <p style={{ margin: 0 }}>LeetCode is not connected to @{slug}.</p>
          <div style={{ marginTop: 12 }}>
            <Link href={`/profile?slug=${encodeURIComponent(slug)}`} style={{ textDecoration: "none" }}>
              <button type="button" className="btn-secondary">
                Connect LeetCode on profile
              </button>
            </Link>
          </div>
        </div>
      </article>
    );
  }

  const profile = profileQuery.data;
  const stats = statsQuery.data;
  const lastSynced = stats?.last_synced_at ?? profile?.last_synced_at;
  const ranking = stats?.ranking ?? profile?.ranking;
  const totalSolved = stats?.total_solved ?? profile?.total_solved;
  const acceptanceRate = stats?.acceptance_rate ?? profile?.acceptance_rate;

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <CoverageIndicator title={`LeetCode coverage (@${cleanUsername})`} item={coverage} />

      {(profileQuery.error || statsQuery.error) && (
        <div className="alert-banner alert-error" role="alert">
          LeetCode analytics error: {formatApiError(profileQuery.error ?? statsQuery.error)}
        </div>
      )}

      <section className="grid">
        <article className="card">
          <div className="card-top"><span>Total solved</span></div>
          <strong className="kpi-value">{totalSolved !== undefined ? totalSolved : "—"}</strong>
          <small>
            E: {stats?.easy_solved ?? profile?.easy_solved ?? "—"} · M:{" "}
            {stats?.medium_solved ?? profile?.medium_solved ?? "—"} · H:{" "}
            {stats?.hard_solved ?? profile?.hard_solved ?? "—"}
          </small>
        </article>
        <article className="card">
          <div className="card-top"><span>Ranking</span></div>
          <strong className="kpi-value">
            {ranking !== null && ranking !== undefined ? `#${ranking.toLocaleString()}` : "—"}
          </strong>
          <small>Global LeetCode ranking</small>
        </article>
        <article className="card">
          <div className="card-top"><span>Acceptance rate</span></div>
          <strong className="kpi-value">
            {acceptanceRate !== null && acceptanceRate !== undefined
              ? `${acceptanceRate.toFixed(1)}%`
              : "—"}
          </strong>
          <small>
            {stats?.accepted_submissions ?? "—"} / {stats?.total_submissions ?? "—"} submissions
          </small>
        </article>
        <article className="card">
          <div className="card-top"><span>Last synchronized</span></div>
          <strong className="kpi-value" style={{ fontSize: 16, margin: "24px 0 6px" }}>
            {lastSynced ? new Date(lastSynced).toLocaleDateString() : "Never"}
          </strong>
          <small>@{cleanUsername}</small>
        </article>
      </section>

      <div className="grid-two">
        <DifficultyDistributionChart
          statistics={stats}
          isLoading={statsQuery.isLoading}
        />

        <ContributionTrendChart
          mode="leetcode"
          title="Recent submission trends"
          subtitle="Accepted vs unsuccessful attempts across synced submissions (bounded ~20 window per sync, not complete history)."
          submissions={trendSubmissionsQuery.data?.items ?? []}
          emptyMessage="No persisted LeetCode submissions in the selected date range."
        />
      </div>

      <SubmissionHistory
        username={cleanUsername}
        startDate={range.start_date}
        endDate={range.end_date}
      />
    </div>
  );
}
