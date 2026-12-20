"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CHART_COLORS } from "@/lib/theme/chart-colors";
import {
  buildIntensityDistribution,
  buildWeekdayDistribution,
} from "@/lib/analytics/transforms";
import type { ActivityDayItem } from "@/types/api/activity";

interface ActivityConsistencyChartProps {
  days: ActivityDayItem[];
  timezone: string;
}

export function ActivityConsistencyChart({ days, timezone }: ActivityConsistencyChartProps) {
  const weekdayData = buildWeekdayDistribution(days);
  const intensityData = buildIntensityDistribution(days);

  return (
    <div className="grid-two">
      <article className="card">
        <h3>Weekday consistency</h3>
        <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
          Active days and recorded activity grouped by weekday ({timezone}).
        </p>

        {days.length === 0 ? (
          <div className="empty">No daily activity records in selected range.</div>
        ) : (
          <div style={{ width: "100%", height: 195, marginTop: 10 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={weekdayData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis
                  dataKey="weekday"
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
                <Bar
                  dataKey="activeDays"
                  name="Active days"
                  fill={CHART_COLORS.success}
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </article>

      <article className="card">
        <h3>Contribution intensity distribution</h3>
        <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
          Days grouped by backend intensity tier (0 through 4).
        </p>

        {days.length === 0 ? (
          <div className="empty">No daily activity records in selected range.</div>
        ) : (
          <div style={{ width: "100%", height: 195, marginTop: 10 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={intensityData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis
                  dataKey="label"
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
                <Bar dataKey="days" name="Days" fill={CHART_COLORS.primary} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </article>
    </div>
  );
}
