"use client";

import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CHART_COLORS } from "@/lib/theme/chart-colors";
import {
  buildGitHubContributionSeries,
  buildLeetCodeSubmissionTrends,
  buildUnifiedPlatformSeries,
  type TrendGranularity,
} from "@/lib/analytics/transforms";
import type { ActivityDayItem } from "@/types/api/activity";
import type { GitHubContributionDay } from "@/types/api/github";
import type { LeetCodeSubmission } from "@/types/api/leetcode";

type TrendChartProps =
  | {
      mode: "unified";
      title: string;
      subtitle: string;
      days: ActivityDayItem[];
      emptyMessage: string;
    }
  | {
      mode: "github";
      title: string;
      subtitle: string;
      items: GitHubContributionDay[];
      emptyMessage: string;
    }
  | {
      mode: "leetcode";
      title: string;
      subtitle: string;
      submissions: LeetCodeSubmission[];
      emptyMessage: string;
    };

export function ContributionTrendChart(props: TrendChartProps) {
  const [granularity, setGranularity] = useState<TrendGranularity>("daily");

  const data = useMemo(() => {
    if (props.mode === "unified") {
      return buildUnifiedPlatformSeries(props.days, granularity);
    }
    if (props.mode === "github") {
      return buildGitHubContributionSeries(props.items, granularity);
    }
    return buildLeetCodeSubmissionTrends(props.submissions, granularity);
  }, [granularity, props]);

  return (
    <article className="card">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          flexWrap: "wrap",
          gap: 10,
          marginBottom: 12,
        }}
      >
        <div>
          <h3>{props.title}</h3>
          <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
            {props.subtitle}
          </p>
        </div>

        <div style={{ display: "flex", gap: 6 }} role="group" aria-label="Trend granularity">
          {(["daily", "weekly", "monthly"] as const).map((g) => (
            <button
              key={g}
              type="button"
              className={granularity === g ? undefined : "btn-secondary"}
              onClick={() => setGranularity(g)}
              style={{ padding: "5px 10px", fontSize: 12, textTransform: "capitalize" }}
            >
              {g}
            </button>
          ))}
        </div>
      </div>

      {data.length === 0 ? (
        <div className="empty">{props.emptyMessage}</div>
      ) : (
        <div style={{ width: "100%", height: 240 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 12, left: -14, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
              <XAxis
                dataKey="bucket"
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
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {props.mode === "unified" && (
                <>
                  <Bar
                    dataKey="github"
                    name="GitHub"
                    stackId="platform"
                    fill={CHART_COLORS.primary}
                    radius={[0, 0, 0, 0]}
                  />
                  <Bar
                    dataKey="leetcode"
                    name="LeetCode"
                    stackId="platform"
                    fill={CHART_COLORS.secondary}
                    radius={[4, 4, 0, 0]}
                  />
                </>
              )}
              {props.mode === "github" && (
                <Bar
                  dataKey="contributions"
                  name="GitHub contributions"
                  fill={CHART_COLORS.primary}
                  radius={[4, 4, 0, 0]}
                />
              )}
              {props.mode === "leetcode" && (
                <>
                  <Bar
                    dataKey="accepted"
                    name="Accepted"
                    stackId="subs"
                    fill={CHART_COLORS.success}
                    radius={[0, 0, 0, 0]}
                  />
                  <Bar
                    dataKey="unsuccessful"
                    name="Unsuccessful"
                    stackId="subs"
                    fill={CHART_COLORS.danger}
                    radius={[4, 4, 0, 0]}
                  />
                </>
              )}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </article>
  );
}
