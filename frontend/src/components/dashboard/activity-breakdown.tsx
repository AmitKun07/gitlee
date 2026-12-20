"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CHART_COLORS } from "@/lib/theme/chart-colors";
import type { ActivitySummaryMetrics, ActivityCoverage } from "@/types/api/activity";

interface ActivityBreakdownProps {
  summary: ActivitySummaryMetrics | undefined;
  coverage: ActivityCoverage | undefined;
  isLoading: boolean;
}

export function ActivityBreakdown({ summary, coverage, isLoading }: ActivityBreakdownProps) {
  if (isLoading && !summary) {
    return (
      <article className="card">
        <h3>Activity breakdown</h3>
        <div className="skeleton-block" style={{ height: 190, marginTop: 14 }} />
      </article>
    );
  }

  if (!summary || summary.active_days === 0) {
    return (
      <article className="card">
        <h3>Activity breakdown</h3>
        <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>
          Distribution across GitHub-only, LeetCode-only, and combined days.
        </p>
        <div className="empty">No recorded activity in the selected date range yet.</div>
      </article>
    );
  }

  const dayDistributionData = [
    { name: "GitHub only", days: summary.github_only_days, color: CHART_COLORS.primary },
    { name: "LeetCode only", days: summary.leetcode_only_days, color: CHART_COLORS.secondary },
    { name: "Both", days: summary.both_days, color: CHART_COLORS.success },
  ];

  return (
    <article className="card">
      <h3>Activity breakdown</h3>
      <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
        {summary.github_total} GitHub · {summary.leetcode_total} LeetCode · Avg{" "}
        {summary.average_per_active_day.toFixed(1)}/active day
      </p>

      <div style={{ width: "100%", height: 175, marginTop: 12 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={dayDistributionData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
            <XAxis
              dataKey="name"
              tick={{ fill: "var(--text-muted)", fontSize: 11 }}
              axisLine={{ stroke: "var(--border)" }}
              tickLine={false}
            />
            <YAxis
              allowDecimals={false}
              tick={{ fill: "var(--text-muted)", fontSize: 11 }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                color: "var(--text)",
                fontSize: 12,
              }}
              formatter={(value) => [`${value ?? 0} days`, "Active days"]}
            />
            <Bar dataKey="days" radius={[6, 6, 0, 0]}>
              {dayDistributionData.map((entry) => (
                <Cell key={entry.name} fill={entry.color} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div
        style={{
          marginTop: 10,
          display: "grid",
          gap: 4,
          fontSize: 12,
          color: "var(--text-secondary)",
        }}
      >
        <div>
          Most active day:{" "}
          <strong style={{ color: "var(--text)" }}>
            {summary.most_active_date
              ? `${summary.most_active_date} (${summary.most_active_count} total)`
              : "—"}
          </strong>
        </div>
        {coverage?.leetcode.connected && coverage.leetcode.history_complete === false && (
          <small className="muted">
            Note: LeetCode counts reflect only the bounded recent submission window synced from
            LeetCode.
          </small>
        )}
      </div>
    </article>
  );
}
