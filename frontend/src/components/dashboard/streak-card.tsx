"use client";

import { Flame } from "lucide-react";
import { formatApiError, type ApiError } from "@/lib/api/errors";
import type { ActivityStreaksResponse } from "@/types/api/activity";

interface StreakCardProps {
  data: ActivityStreaksResponse | undefined;
  isLoading: boolean;
  error: ApiError | null;
}

export function StreakCard({ data, isLoading, error }: StreakCardProps) {
  if (isLoading && !data) {
    return (
      <article className="card">
        <h3>Coding streaks</h3>
        <div className="skeleton-block" style={{ height: 150, marginTop: 14 }} />
      </article>
    );
  }

  if (error) {
    return (
      <article className="card">
        <h3>Coding streaks</h3>
        <div className="alert-banner alert-error" role="alert" style={{ marginTop: 12 }}>
          Unable to load streak metrics: {formatApiError(error)}
        </div>
      </article>
    );
  }

  if (!data) {
    return (
      <article className="card">
        <h3>Coding streaks</h3>
        <div className="empty">Connect a developer profile to calculate local-timezone streaks.</div>
      </article>
    );
  }

  const { streaks, coverage } = data;
  const incompleteCoverage =
    (coverage.github.connected && coverage.github.history_complete !== true) ||
    (coverage.leetcode.connected && coverage.leetcode.history_complete !== true);

  return (
    <article className="card">
      <div className="card-top">
        <h3>Coding streaks</h3>
        <Flame size={17} />
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
          gap: 12,
          marginTop: 14,
        }}
      >
        <div>
          <small>Current streak</small>
          <strong style={{ display: "block", fontSize: 24 }}>{streaks.current_streak}d</strong>
        </div>
        <div>
          <small>Longest overall</small>
          <strong style={{ display: "block", fontSize: 24 }}>{streaks.longest_streak}d</strong>
        </div>
        <div>
          <small>GitHub longest</small>
          <strong style={{ display: "block", fontSize: 18 }}>
            {streaks.github_longest_streak}d
          </strong>
        </div>
        <div>
          <small>LeetCode longest</small>
          <strong style={{ display: "block", fontSize: 18 }}>
            {streaks.leetcode_longest_streak}d
          </strong>
        </div>
      </div>

      <div style={{ marginTop: 12, fontSize: 12, color: "var(--text-muted)" }}>
        <div>
          Total active days: <strong style={{ color: "var(--text)" }}>{streaks.total_active_days}</strong> · Last active:{" "}
          <strong style={{ color: "var(--text)" }}>{streaks.last_active_date ?? "—"}</strong>
        </div>
        <div style={{ marginTop: 4 }}>
          Timezone: {streaks.timezone}
          {streaks.based_on_recorded_activity && " · Computed from recorded activity."}
        </div>
        {incompleteCoverage && (
          <div className="alert-banner alert-warn" style={{ marginTop: 10 }}>
            Provider historical coverage is incomplete; earlier unrecorded days are not counted as
            verified unbroken history.
          </div>
        )}
      </div>
    </article>
  );
}
