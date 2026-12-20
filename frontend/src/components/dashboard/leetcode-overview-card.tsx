"use client";

import { Code2, ExternalLink } from "lucide-react";
import {
  useLeetCodeProfile,
  useLeetCodeStatistics,
  useLeetCodeSubmissions,
} from "@/hooks/queries/leetcode-queries";
import { formatApiError } from "@/lib/api/errors";

interface LeetCodeOverviewCardProps {
  username: string | null | undefined;
  connected: boolean;
}

export function LeetCodeOverviewCard({ username, connected }: LeetCodeOverviewCardProps) {
  const cleanUsername = connected && username ? username : null;
  const profileQuery = useLeetCodeProfile(cleanUsername);
  const statsQuery = useLeetCodeStatistics(cleanUsername);
  const submissionsQuery = useLeetCodeSubmissions(cleanUsername, { limit: 5, offset: 0 });

  if (!connected || !cleanUsername) {
    return (
      <article className="card">
        <div className="card-top">
          <h3>LeetCode overview</h3>
          <Code2 size={17} />
        </div>
        <div className="empty">LeetCode account is not connected to this profile.</div>
      </article>
    );
  }

  const profile = profileQuery.data;
  const stats = statsQuery.data;
  const totalSolved = stats?.total_solved ?? profile?.total_solved;
  const easySolved = stats?.easy_solved ?? profile?.easy_solved;
  const mediumSolved = stats?.medium_solved ?? profile?.medium_solved;
  const hardSolved = stats?.hard_solved ?? profile?.hard_solved;
  const ranking = stats?.ranking ?? profile?.ranking;
  const acceptanceRate = stats?.acceptance_rate ?? profile?.acceptance_rate;
  const lastSynced = stats?.last_synced_at ?? profile?.last_synced_at;

  return (
    <article className="card">
      <div className="card-top">
        <div>
          <h3>LeetCode overview</h3>
          <small>@{cleanUsername}</small>
        </div>
        {profile?.profile_url && (
          <a
            href={profile.profile_url}
            target="_blank"
            rel="noreferrer"
            className="muted"
            aria-label={`Open LeetCode profile ${cleanUsername}`}
          >
            <ExternalLink size={15} />
          </a>
        )}
      </div>

      {(profileQuery.error || statsQuery.error) && (
        <div className="alert-banner alert-error" role="alert" style={{ marginTop: 12 }}>
          LeetCode error: {formatApiError(profileQuery.error ?? statsQuery.error)}
        </div>
      )}

      {(profileQuery.isLoading || statsQuery.isLoading) && !profile && !stats ? (
        <div className="skeleton-block" style={{ height: 110, marginTop: 14 }} />
      ) : (
        <>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
              gap: 10,
              marginTop: 14,
            }}
          >
            <div>
              <small>Total solved</small>
              <strong style={{ display: "block", fontSize: 18 }}>
                {totalSolved ?? "—"}
              </strong>
            </div>
            <div>
              <small>Easy</small>
              <strong style={{ display: "block", fontSize: 18, color: "var(--status-ok)" }}>
                {easySolved ?? "—"}
              </strong>
            </div>
            <div>
              <small>Medium</small>
              <strong style={{ display: "block", fontSize: 18, color: "var(--status-warn)" }}>
                {mediumSolved ?? "—"}
              </strong>
            </div>
            <div>
              <small>Hard</small>
              <strong style={{ display: "block", fontSize: 18, color: "var(--status-error)" }}>
                {hardSolved ?? "—"}
              </strong>
            </div>
          </div>

          <div
            style={{
              marginTop: 10,
              display: "flex",
              gap: 14,
              flexWrap: "wrap",
              fontSize: 12,
              color: "var(--text-muted)",
            }}
          >
            <span>
              Ranking:{" "}
              <strong style={{ color: "var(--text)" }}>
                {ranking !== null && ranking !== undefined ? `#${ranking.toLocaleString()}` : "—"}
              </strong>
            </span>
            {acceptanceRate !== null && acceptanceRate !== undefined && (
              <span>
                Acceptance:{" "}
                <strong style={{ color: "var(--text)" }}>{acceptanceRate.toFixed(1)}%</strong>
              </span>
            )}
            <span>
              Last synced: {lastSynced ? new Date(lastSynced).toLocaleString() : "Never"}
            </span>
          </div>
        </>
      )}

      <div style={{ marginTop: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <strong style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            Recent synced submissions
          </strong>
          <small style={{ fontSize: 11 }}>Bounded ~20 window</small>
        </div>

        {submissionsQuery.error ? (
          <div className="alert-banner alert-warn" style={{ marginTop: 8 }}>
            Submissions unavailable: {formatApiError(submissionsQuery.error)}
          </div>
        ) : submissionsQuery.isLoading && !submissionsQuery.data ? (
          <div className="skeleton-block" style={{ height: 64, marginTop: 8 }} />
        ) : submissionsQuery.data && submissionsQuery.data.items.length > 0 ? (
          <ul
            style={{
              listStyle: "none",
              padding: 0,
              margin: "8px 0 0",
              display: "grid",
              gap: 6,
              fontSize: 12,
            }}
          >
            {submissionsQuery.data.items.map((sub, idx) => (
              <li
                key={sub.submission_id ?? `${sub.problem_title}-${sub.submitted_at}-${idx}`}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  gap: 8,
                  padding: "6px 8px",
                  borderRadius: 6,
                  background: "var(--surface-subtle)",
                  border: "1px solid var(--border)",
                }}
              >
                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  <strong>{sub.problem_title}</strong> · {sub.status} ({sub.difficulty})
                </span>
                <small style={{ flexShrink: 0 }}>
                  {new Date(sub.submitted_at).toLocaleDateString()}
                </small>
              </li>
            ))}
          </ul>
        ) : (
          <div className="empty" style={{ padding: 12, marginTop: 8 }}>
            No submissions synced yet.
          </div>
        )}
      </div>
    </article>
  );
}
