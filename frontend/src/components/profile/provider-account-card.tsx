"use client";

import { Code2, ExternalLink, GitBranch, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import {
  useLinkGitHubAccount,
  useLinkLeetCodeAccount,
  useUnlinkGitHubAccount,
  useUnlinkLeetCodeAccount,
} from "@/hooks/mutations/profile-mutations";
import { useTriggerGitHubSync, useTriggerLeetCodeSync } from "@/hooks/mutations/sync-mutations";
import { useSyncJobPolling } from "@/hooks/queries/sync-queries";
import { formatApiError } from "@/lib/api/errors";
import { providerUsernameSchema } from "@/lib/profile/validation";
import type { PlatformProvider } from "@/types/api/common";
import type { DeveloperProfile } from "@/types/api/profile";

interface ProviderAccountCardProps {
  provider: PlatformProvider;
  profile: DeveloperProfile;
}

export function ProviderAccountCard({ provider, profile }: ProviderAccountCardProps) {
  const isGitHub = provider === "github";
  const label = isGitHub ? "GitHub" : "LeetCode";
  const connected = isGitHub ? profile.github_connected : profile.leetcode_connected;
  const gh = profile.github_profile;
  const lc = profile.leetcode_profile;
  const connectedUsername = isGitHub ? gh?.username : lc?.username;

  const [usernameInput, setUsernameInput] = useState("");
  const [confirmUnlink, setConfirmUnlink] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ kind: "info" | "error"; text: string } | null>(null);

  const linkMutation = useLinkGitHubAccount();
  const linkLcMutation = useLinkLeetCodeAccount();
  const unlinkMutation = useUnlinkGitHubAccount();
  const unlinkLcMutation = useUnlinkLeetCodeAccount();
  const syncGhMutation = useTriggerGitHubSync();
  const syncLcMutation = useTriggerLeetCodeSync();

  const polling = useSyncJobPolling({
    jobId,
    developerSlug: profile.slug,
    githubUsername: isGitHub ? connectedUsername : undefined,
    leetcodeUsername: !isGitHub ? connectedUsername : undefined,
    onSuccess: (job) => {
      setFeedback({
        kind: "info",
        text: `${label} sync finished (${job.records_processed} records processed).`,
      });
    },
    onFailure: (job) => {
      setFeedback({
        kind: "error",
        text: `${label} sync failed: ${job.error_message ?? "Unknown provider error"}`,
      });
    },
  });

  const isLinking = isGitHub ? linkMutation.isPending : linkLcMutation.isPending;
  const isUnlinking = isGitHub ? unlinkMutation.isPending : unlinkLcMutation.isPending;
  const isSyncing =
    (isGitHub ? syncGhMutation.isPending : syncLcMutation.isPending) || polling.isPolling;

  const handleLink = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    const parsed = providerUsernameSchema.safeParse({ username: usernameInput });
    if (!parsed.success) {
      setFeedback({
        kind: "error",
        text: parsed.error.issues[0]?.message ?? `Invalid ${label} username.`,
      });
      return;
    }

    try {
      if (isGitHub) {
        await linkMutation.mutateAsync({ slug: profile.slug, username: parsed.data.username });
      } else {
        await linkLcMutation.mutateAsync({ slug: profile.slug, username: parsed.data.username });
      }
      setUsernameInput("");
      setFeedback({
        kind: "info",
        text: `${label} account @${parsed.data.username} linked and unified activity updated.`,
      });
    } catch (err) {
      setFeedback({ kind: "error", text: formatApiError(err) });
    }
  };

  const handleUnlink = async () => {
    setFeedback(null);
    try {
      if (isGitHub) {
        await unlinkMutation.mutateAsync(profile.slug);
      } else {
        await unlinkLcMutation.mutateAsync(profile.slug);
      }
      setConfirmUnlink(false);
      setJobId(null);
      setFeedback({
        kind: "info",
        text: `${label} unlinked. Historical ${label} records were preserved in the database and excluded from your unified calendar.`,
      });
    } catch (err) {
      setFeedback({ kind: "error", text: formatApiError(err) });
    }
  };

  const handleSync = async () => {
    if (!connectedUsername || isSyncing) return;
    setFeedback(null);
    try {
      const job = isGitHub
        ? await syncGhMutation.mutateAsync({
            username: connectedUsername,
            options: { developer_slug: profile.slug, force: true },
          })
        : await syncLcMutation.mutateAsync({
            username: connectedUsername,
            options: { developer_slug: profile.slug, force: true },
          });
      setJobId(job.id);
      setFeedback({ kind: "info", text: `${label} sync queued (job ${job.id.slice(0, 8)}…).` });
    } catch (err) {
      setFeedback({ kind: "error", text: formatApiError(err) });
    }
  };

  const Icon = isGitHub ? GitBranch : Code2;
  const externalUrl = isGitHub ? gh?.profile_url : lc?.profile_url;
  const lastSynced = isGitHub ? gh?.last_synced_at : lc?.last_synced_at;

  return (
    <article className="card" aria-label={`${label} account settings`}>
      <div className="card-top">
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Icon size={17} />
          <h3>{label} account</h3>
        </div>
        <span
          className="alert-banner"
          style={{
            padding: "3px 8px",
            fontSize: 11,
            color: connected ? "var(--status-ok)" : "var(--text-muted)",
          }}
        >
          {connected ? "Connected" : "Disconnected"}
        </span>
      </div>

      {feedback && (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={`alert-banner ${feedback.kind === "error" ? "alert-error" : ""}`}
          style={{ marginTop: 12 }}
        >
          {feedback.text}
        </div>
      )}

      {connected && connectedUsername ? (
        <div style={{ marginTop: 14, display: "grid", gap: 12 }}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 8,
            }}
          >
            <div>
              <strong style={{ fontSize: 16 }}>@{connectedUsername}</strong>
              <div className="muted" style={{ fontSize: 12 }}>
                Last synced: {lastSynced ? new Date(lastSynced).toLocaleString() : "Never"}
              </div>
            </div>
            {externalUrl && (
              <a
                href={externalUrl}
                target="_blank"
                rel="noreferrer"
                className="muted"
                style={{ fontSize: 12, display: "inline-flex", alignItems: "center", gap: 4 }}
              >
                <span>Open profile</span>
                <ExternalLink size={13} />
              </a>
            )}
          </div>

          {isGitHub && gh && (
            <div style={{ display: "flex", gap: 16, fontSize: 12, color: "var(--text-secondary)" }}>
              <span>Repos: <strong>{gh.public_repos}</strong></span>
              <span>Followers: <strong>{gh.followers}</strong></span>
              <span>Following: <strong>{gh.following}</strong></span>
            </div>
          )}

          {!isGitHub && lc && (
            <div style={{ display: "flex", gap: 16, flexWrap: "wrap", fontSize: 12, color: "var(--text-secondary)" }}>
              <span>Solved: <strong>{lc.total_solved}</strong></span>
              <span>E/M/H: <strong>{lc.easy_solved}/{lc.medium_solved}/{lc.hard_solved}</strong></span>
              {lc.ranking !== null && <span>Rank: <strong>#{lc.ranking.toLocaleString()}</strong></span>}
            </div>
          )}

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn-secondary"
              disabled={isSyncing}
              onClick={handleSync}
            >
              <RefreshCw size={13} />
              <span>{isSyncing ? `Syncing ${label}…` : `Sync ${label}`}</span>
            </button>

            <Link
              href={`/analytics?slug=${encodeURIComponent(profile.slug)}&tab=${provider}`}
              style={{ textDecoration: "none" }}
            >
              <button type="button" className="btn-secondary">
                View {label} analytics
              </button>
            </Link>

            {!confirmUnlink ? (
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setConfirmUnlink(true)}
                style={{ color: "var(--status-error)" }}
              >
                Unlink
              </button>
            ) : (
              <div
                className="alert-banner alert-warn"
                style={{ width: "100%", display: "grid", gap: 8 }}
              >
                <span>
                  Confirm unlink @{connectedUsername}? Your unified calendar will exclude {label}
                  , while historical {label} database rows remain preserved.
                </span>
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    disabled={isUnlinking}
                    onClick={handleUnlink}
                    style={{ background: "var(--status-error)" }}
                  >
                    {isUnlinking ? "Unlinking…" : `Confirm unlink ${label}`}
                  </button>
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => setConfirmUnlink(false)}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <form onSubmit={handleLink} style={{ marginTop: 14, display: "grid", gap: 10 }}>
          <p className="muted" style={{ fontSize: 12, margin: 0 }}>
            Connect a public {label} username to link its synced profile and activity history to{" "}
            <strong>@{profile.slug}</strong>.
          </p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input
              value={usernameInput}
              onChange={(e) => setUsernameInput(e.target.value)}
              placeholder={`${label} username`}
              aria-label={`${label} username to link`}
              style={{ flex: 1, minWidth: 180 }}
            />
            <button type="submit" disabled={isLinking}>
              {isLinking ? "Linking…" : `Link ${label}`}
            </button>
          </div>
        </form>
      )}
    </article>
  );
}
