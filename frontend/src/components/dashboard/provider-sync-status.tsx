"use client";

import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { useRebuildActivity, useTriggerGitHubSync, useTriggerLeetCodeSync } from "@/hooks/mutations/sync-mutations";
import { useSyncJobPolling } from "@/hooks/queries/sync-queries";
import { formatApiError } from "@/lib/api/errors";
import type { ActivityCoverage, ActivityRangeParams } from "@/types/api/activity";
import type { SyncJob } from "@/types/api/sync";

interface ProviderSyncStatusProps {
  slug: string;
  githubUsername: string | null | undefined;
  leetcodeUsername: string | null | undefined;
  coverage: ActivityCoverage | undefined;
  range: Required<ActivityRangeParams>;
}

export function ProviderSyncStatus({
  slug,
  githubUsername,
  leetcodeUsername,
  coverage,
  range,
}: ProviderSyncStatusProps) {
  const [ghJobId, setGhJobId] = useState<string | null>(null);
  const [lcJobId, setLcJobId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ kind: "info" | "error"; text: string } | null>(null);

  const ghSyncMutation = useTriggerGitHubSync();
  const lcSyncMutation = useTriggerLeetCodeSync();
  const rebuildMutation = useRebuildActivity();

  const ghPolling = useSyncJobPolling({
    jobId: ghJobId,
    developerSlug: slug,
    githubUsername,
    onSuccess: (job: SyncJob) => {
      setFeedback({
        kind: "info",
        text: `GitHub sync succeeded (${job.records_processed} records processed).`,
      });
    },
    onFailure: (job: SyncJob) => {
      setFeedback({
        kind: "error",
        text: `GitHub sync failed: ${job.error_message ?? "Unknown provider error"}`,
      });
    },
  });

  const lcPolling = useSyncJobPolling({
    jobId: lcJobId,
    developerSlug: slug,
    leetcodeUsername,
    onSuccess: (job: SyncJob) => {
      setFeedback({
        kind: "info",
        text: `LeetCode sync succeeded (${job.records_processed} records processed).`,
      });
    },
    onFailure: (job: SyncJob) => {
      setFeedback({
        kind: "error",
        text: `LeetCode sync failed: ${job.error_message ?? "Unknown provider error"}`,
      });
    },
  });

  const handleGitHubSync = async () => {
    if (!githubUsername || ghSyncMutation.isPending || ghPolling.isPolling) return;
    setFeedback(null);
    try {
      const job = await ghSyncMutation.mutateAsync({
        username: githubUsername,
        options: {
          developer_slug: slug,
          start_date: range.start_date,
          end_date: range.end_date,
          force: true,
        },
      });
      setGhJobId(job.id);
      setFeedback({ kind: "info", text: `GitHub sync queued (job ${job.id.slice(0, 8)}…).` });
    } catch (err) {
      setFeedback({ kind: "error", text: `GitHub sync error: ${formatApiError(err)}` });
    }
  };

  const handleLeetCodeSync = async () => {
    if (!leetcodeUsername || lcSyncMutation.isPending || lcPolling.isPolling) return;
    setFeedback(null);
    try {
      const job = await lcSyncMutation.mutateAsync({
        username: leetcodeUsername,
        options: {
          developer_slug: slug,
          force: true,
        },
      });
      setLcJobId(job.id);
      setFeedback({ kind: "info", text: `LeetCode sync queued (job ${job.id.slice(0, 8)}…).` });
    } catch (err) {
      setFeedback({ kind: "error", text: `LeetCode sync error: ${formatApiError(err)}` });
    }
  };

  const handleRebuild = async () => {
    if (rebuildMutation.isPending) return;
    setFeedback(null);
    try {
      const res = await rebuildMutation.mutateAsync({
        slug,
        params: {
          start_date: range.start_date,
          end_date: range.end_date,
          async_execution: false,
        },
      });
      setFeedback({
        kind: "info",
        text: `Rebuilt unified calendar (${res.days_updated} daily rows updated for ${res.timezone}).`,
      });
    } catch (err) {
      setFeedback({ kind: "error", text: `Calendar rebuild failed: ${formatApiError(err)}` });
    }
  };

  const ghBusy = ghSyncMutation.isPending || ghPolling.isPolling;
  const lcBusy = lcSyncMutation.isPending || lcPolling.isPolling;

  return (
    <section className="card" style={{ marginTop: 16 }} aria-labelledby="coverage-sync-heading">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 12,
        }}
      >
        <div>
          <h3 id="coverage-sync-heading">Data coverage & synchronization</h3>
          <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
            Historical completeness varies by provider API capability. Missing data is never filled
            with fabricated zeros.
          </p>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-secondary"
            disabled={!githubUsername || ghBusy}
            onClick={handleGitHubSync}
          >
            <RefreshCw size={14} />
            <span>{ghBusy ? "Syncing GitHub…" : "Sync GitHub"}</span>
          </button>

          <button
            type="button"
            className="btn-secondary"
            disabled={!leetcodeUsername || lcBusy}
            onClick={handleLeetCodeSync}
          >
            <RefreshCw size={14} />
            <span>{lcBusy ? "Syncing LeetCode…" : "Sync LeetCode"}</span>
          </button>

          <button
            type="button"
            className="btn-secondary"
            disabled={rebuildMutation.isPending}
            onClick={handleRebuild}
          >
            <span>{rebuildMutation.isPending ? "Rebuilding…" : "Rebuild calendar"}</span>
          </button>
        </div>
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

      {(ghPolling.error || lcPolling.error) && (
        <div role="alert" className="alert-banner alert-warn" style={{ marginTop: 10 }}>
          Sync polling status error: {formatApiError(ghPolling.error ?? lcPolling.error)}
        </div>
      )}

      <div className="grid-two" style={{ marginTop: 14 }}>
        <div className="alert-banner">
          <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600 }}>
            <span>GitHub coverage</span>
            <span>{coverage?.github.connected ? (coverage.github.synced ? "Synced" : "Not synced") : "Disconnected"}</span>
          </div>
          <div className="muted" style={{ marginTop: 4 }}>
            Window:{" "}
            {coverage?.github.coverage_start && coverage.github.coverage_end
              ? `${coverage.github.coverage_start} → ${coverage.github.coverage_end}`
              : "No contribution calendar rows persisted"}
          </div>
          <div className="muted" style={{ marginTop: 2 }}>
            {coverage?.github.limitation ??
              (coverage?.github.history_complete
                ? "GitHub contribution history is complete for the synced range."
                : "Historical GitHub contributions may be incomplete.")}
          </div>
        </div>

        <div className="alert-banner">
          <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600 }}>
            <span>LeetCode coverage</span>
            <span>{coverage?.leetcode.connected ? (coverage.leetcode.synced ? "Synced" : "Not synced") : "Disconnected"}</span>
          </div>
          <div className="muted" style={{ marginTop: 4 }}>
            Window:{" "}
            {coverage?.leetcode.coverage_start && coverage.leetcode.coverage_end
              ? `${coverage.leetcode.coverage_start} → ${coverage.leetcode.coverage_end}`
              : "No submissions persisted"}
          </div>
          <div className="muted" style={{ marginTop: 2 }}>
            {coverage?.leetcode.limitation ??
              "LeetCode submission history is limited by provider availability."}
          </div>
        </div>
      </div>
    </section>
  );
}
