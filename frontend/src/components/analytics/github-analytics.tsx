"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { CoverageIndicator } from "@/components/analytics/coverage-indicator";
import {
  useGitHubActivity,
  useGitHubContributions,
  useGitHubProfile,
} from "@/hooks/queries/github-queries";
import { formatApiError } from "@/lib/api/errors";
import type { ActivityRangeParams, ProviderCoverageItem } from "@/types/api/activity";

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

interface GitHubAnalyticsProps {
  slug: string;
  username: string | null | undefined;
  connected: boolean;
  range: Required<ActivityRangeParams>;
  coverage: ProviderCoverageItem | undefined;
}

export function GitHubAnalytics({
  slug,
  username,
  connected,
  range,
  coverage,
}: GitHubAnalyticsProps) {
  const cleanUsername = connected && username ? username : null;
  const profileQuery = useGitHubProfile(cleanUsername);
  const contribQuery = useGitHubContributions(cleanUsername, range);
  const eventsQuery = useGitHubActivity(cleanUsername, { limit: 15 });

  if (!connected || !cleanUsername) {
    return (
      <article className="card">
        <h3>GitHub analytics</h3>
        <div className="empty">
          <p style={{ margin: 0 }}>GitHub is not connected to @{slug}.</p>
          <div style={{ marginTop: 12 }}>
            <Link href={`/profile?slug=${encodeURIComponent(slug)}`} style={{ textDecoration: "none" }}>
              <button type="button" className="btn-secondary">
                Connect GitHub on profile
              </button>
            </Link>
          </div>
        </div>
      </article>
    );
  }

  const ghProfile = profileQuery.data;
  const contribData = contribQuery.data;

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <CoverageIndicator title={`GitHub coverage (@${cleanUsername})`} item={coverage} />

      {(profileQuery.error || contribQuery.error) && (
        <div className="alert-banner alert-error" role="alert">
          GitHub analytics error: {formatApiError(profileQuery.error ?? contribQuery.error)}
        </div>
      )}

      <section className="grid">
        <article className="card">
          <div className="card-top"><span>Range contributions</span></div>
          <strong className="kpi-value">
            {contribData ? contribData.total_contributions.toLocaleString() : "—"}
          </strong>
          <small>GitHub GraphQL calendar totals</small>
        </article>
        <article className="card">
          <div className="card-top"><span>Public repos</span></div>
          <strong className="kpi-value">{ghProfile ? ghProfile.public_repos : "—"}</strong>
          <small>Persisted GitHub profile metadata</small>
        </article>
        <article className="card">
          <div className="card-top"><span>Followers</span></div>
          <strong className="kpi-value">{ghProfile ? ghProfile.followers : "—"}</strong>
          <small>Following: {ghProfile ? ghProfile.following : "—"}</small>
        </article>
        <article className="card">
          <div className="card-top"><span>Last synchronized</span></div>
          <strong className="kpi-value" style={{ fontSize: 16, margin: "24px 0 6px" }}>
            {ghProfile?.last_synced_at
              ? new Date(ghProfile.last_synced_at).toLocaleDateString()
              : "Never"}
          </strong>
          <small>@{cleanUsername}</small>
        </article>
      </section>

      {contribQuery.isLoading && !contribData ? (
        <article className="card">
          <div className="skeleton-block" style={{ height: 240 }} />
        </article>
      ) : (
        <ContributionTrendChart
          mode="github"
          title="GitHub contribution trends"
          subtitle="Aggregated strictly from GitHub contribution calendar totals (separate from repository events)."
          items={contribData?.items ?? []}
          emptyMessage={
            coverage?.history_complete === false
              ? "No GitHub contribution calendar rows synced for this window (GITHUB_TOKEN may be required on the backend)."
              : "No GitHub contributions recorded in the selected date range."
          }
        />
      )}

      <div className="grid-two">
        <article className="card">
          <h3>Recent public GitHub events</h3>
          <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
            Latest public repository events stream (not equivalent to contribution calendar totals).
          </p>

          {eventsQuery.error ? (
            <div className="alert-banner alert-error" role="alert" style={{ marginTop: 12 }}>
              Events unavailable: {formatApiError(eventsQuery.error)}
            </div>
          ) : eventsQuery.isLoading && !eventsQuery.data ? (
            <div className="skeleton-block" style={{ height: 140, marginTop: 12 }} />
          ) : eventsQuery.data && eventsQuery.data.items.length > 0 ? (
            <ul
              style={{
                listStyle: "none",
                padding: 0,
                margin: "12px 0 0",
                display: "grid",
                gap: 8,
                fontSize: 12,
              }}
            >
              {eventsQuery.data.items.map((evt) => (
                <li
                  key={evt.event_id}
                  style={{
                    padding: "8px 10px",
                    borderRadius: 8,
                    background: "var(--surface-subtle)",
                    border: "1px solid var(--border)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <strong>
                      {evt.event_type.replace(/Event$/, "")} · {evt.repo_name}
                    </strong>
                    <small>{new Date(evt.occurred_at).toLocaleString()}</small>
                  </div>
                  {(evt.branch || evt.commit_count > 0) && (
                    <div className="muted" style={{ marginTop: 4 }}>
                      {evt.branch ? `Branch: ${evt.branch} · ` : ""}
                      {evt.commit_count} commit(s)
                      {evt.commits[0]?.message ? ` — "${evt.commits[0].message}"` : ""}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <div className="empty">No recent public GitHub events persisted yet.</div>
          )}
        </article>

        <article className="card">
          <h3>Programming language distribution</h3>
          <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
            GitHub repository language breakdown requires dedicated repository metadata persistence.
          </p>
          <div className="alert-banner alert-warn" style={{ marginTop: 14 }}>
            Not yet available from backend APIs: existing GitHub endpoints expose profile metadata,
            contribution calendar totals, and recent public events, without per-language byte
            statistics. A future backend repository-languages endpoint is required before displaying
            GitHub language charts.
          </div>
        </article>
      </div>
    </div>
  );
}
