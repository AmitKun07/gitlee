"use client";

import { useMemo, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TrendGranularity } from "@/lib/analytics/transforms";
import { aggregateComparisonSeries } from "@/lib/comparison/helpers";
import type { ComparisonTimeSeriesPoint } from "@/types/api/comparison";

interface ComparisonTrendChartProps {
  title: string;
  subtitle: string;
  points: ComparisonTimeSeriesPoint[];
  nameA: string;
  nameB: string;
  emptyMessage: string;
}

export function ComparisonTrendChart({
  title,
  subtitle,
  points,
  nameA,
  nameB,
  emptyMessage,
}: ComparisonTrendChartProps) {
  const [granularity, setGranularity] = useState<TrendGranularity>("daily");

  const data = useMemo(
    () => aggregateComparisonSeries(points, granularity),
    [granularity, points],
  );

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
          <h3>{title}</h3>
          <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
            {subtitle}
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
        <div className="empty">{emptyMessage}</div>
      ) : (
        <div style={{ width: "100%", height: 240 }}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 8, right: 12, left: -14, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
              <XAxis
                dataKey="date"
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
              <Line
                type="monotone"
                dataKey="developer_a"
                name={nameA}
                stroke="#8b5cf6"
                strokeWidth={2}
                dot={{ r: 2 }}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="developer_b"
                name={nameB}
                stroke="#22d3ee"
                strokeWidth={2}
                dot={{ r: 2 }}
                connectNulls={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </article>
  );
}
