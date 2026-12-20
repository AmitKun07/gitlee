"use client";

import { ExternalLink, GitBranch } from "lucide-react";
import { useGitHubActivity, useGitHubContributions, useGitHubProfile } from "@/hooks/queries/github-queries";
import { formatApiError } from "@/lib/api/errors";
import type { ActivityRangeParams } from "@/types/api/activity";

interface GitHubOverviewCardProps {
  username: string | null | undefined;
  connected: boolean;
  range: Required<ActivityRangeParams>;
}

export function GitHubOverviewCard({ username, connected, range }: GitHubOverviewCardProps) {
  const cleanUsername = connected && username ? username : null;
  const profileQuery = useGitHubProfile(cleanUsername);
  const contribQuery = useGitHubContributions(cleanUsername, range);
  const activityQuery = useGitHubActivity(cleanUsername, { limit: 5 });

  if (!connected || !cleanUsername) {
    return (
      <article className="card">
        <div className="card-top">
          <h3>GitHub overview</h3>
          <GitBranch size={17} />
        </div>
        <div className="empty">GitHub account is not connected to this profile.</div>
      </article>
    );
  }

  const profile = profileQuery.data;

  return (
    <article className="card">
      <div className="card-top">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {profile?.avatar_url && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={profile.avatar_url}
              alt={`${cleanUsername} avatar`}
              width={32}
              height={32}
              style={{ borderRadius: "50%", border: "1px solid var(--border)" }}
            />
          )}
          <div>
            <h3>GitHub overview</h3>
            <small>@{cleanUsername}</small>
          </div>
        </div>
        {profile?.profile_url && (
          <a
            href={profile.profile_url}
            target="_blank"
            rel="noreferrer"
            className="muted"
            aria-label={`Open GitHub profile ${cleanUsername}`}
          >
            <ExternalLink size={15} />
          </a>
        )}
      </div>

      {profileQuery.error && (
        <div className="alert-banner alert-error" role="alert" style={{ marginTop: 12 }}>
          GitHub profile error: {formatApiError(profileQuery.error)}
        </div>
      )}

      {profileQuery.isLoading && !profile ? (
        <div className="skeleton-block" style={{ height: 110, marginTop: 14 }} />
      ) : profile ? (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
            gap: 10,
            marginTop: 14,
          }}
        >
          <div>
            <small>Repositories</small>
            <strong style={{ display: "block", fontSize: 18 }}>{profile.public_repos}</strong>
          </div>
          <div>
            <small>Followers</small>
            <strong style={{ display: "block", fontSize: 18 }}>{profile.followers}</strong>
          </div>
          <div>
            <small>Following</small>
            <strong style={{ display: "block", fontSize: 18 }}>{profile.following}</strong>
          </div>
          <div>
            <small>Range contribs</small>
            <strong style={{ display: "block", fontSize: 18 }}>
              {contribQuery.data ? contribQuery.data.total_contributions : "—"}
            </strong>
          </div>
        </div>
      ) : null}

      <div style={{ marginTop: 14, fontSize: 12 }}>
        <small className="muted">
          Last synced: {profile?.last_synced_at ? new Date(profile.last_synced_at).toLocaleString() : "Never"}
        </small>
      </div>

      <div style={{ marginTop: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <strong style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            Recent public events
          </strong>
          <small style={{ fontSize: 11 }}>Public stream only</small>
        </div>

        {activityQuery.error ? (
          <div className="alert-banner alert-warn" style={{ marginTop: 8 }}>
            Events unavailable: {formatApiError(activityQuery.error)}
          </div>
        ) : activityQuery.isLoading && !activityQuery.data ? (
          <div className="skeleton-block" style={{ height: 64, marginTop: 8 }} />
        ) : activityQuery.data && activityQuery.data.items.length > 0 ? (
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
            {activityQuery.data.items.map((evt) => (
              <li
                key={evt.event_id}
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
                  <strong>{evt.event_type.replace(/Event$/, "")}</strong> · {evt.repo_name}
                </span>
                <small style={{ flexShrink: 0 }}>
                  {new Date(evt.occurred_at).toLocaleDateString()}
                </small>
              </li>
            ))}
          </ul>
        ) : (
          <div className="empty" style={{ padding: 12, marginTop: 8 }}>
            No recent public repository events synced.
          </div>
        )}
      </div>
    </article>
  );
}
