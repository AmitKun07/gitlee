"use client";

import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { buildLeetCodeDifficultyData } from "@/lib/analytics/transforms";
import type { LeetCodeStatistics } from "@/types/api/leetcode";

interface DifficultyDistributionChartProps {
  statistics: LeetCodeStatistics | undefined;
  isLoading: boolean;
}

export function DifficultyDistributionChart({
  statistics,
  isLoading,
}: DifficultyDistributionChartProps) {
  if (isLoading && !statistics) {
    return (
      <article className="card">
        <h3>Solved problem distribution</h3>
        <div className="skeleton-block" style={{ height: 210, marginTop: 12 }} />
      </article>
    );
  }

  const slices = buildLeetCodeDifficultyData(statistics);
  const nonZeroSlices = slices.filter((s) => s.solved > 0);

  return (
    <article className="card">
      <h3>Solved problem distribution</h3>
      <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
        Unique solved problem counts by difficulty (distinct from total submission attempts).
      </p>

      {!statistics || nonZeroSlices.length === 0 ? (
        <div className="empty">No solved problem statistics available yet.</div>
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            alignItems: "center",
            gap: 12,
            marginTop: 10,
          }}
        >
          <div style={{ width: "100%", height: 190 }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={nonZeroSlices}
                  dataKey="solved"
                  nameKey="difficulty"
                  innerRadius={42}
                  outerRadius={72}
                  paddingAngle={2}
                >
                  {nonZeroSlices.map((entry) => (
                    <Cell key={entry.difficulty} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                    color: "var(--text)",
                    fontSize: 12,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>

          <div style={{ display: "grid", gap: 8, fontSize: 13 }}>
            {slices.map((s) => (
              <div
                key={s.difficulty}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  padding: "7px 10px",
                  borderRadius: 8,
                  background: "var(--surface-subtle)",
                  border: "1px solid var(--border)",
                }}
              >
                <span style={{ color: s.color, fontWeight: 600 }}>{s.difficulty}</span>
                <strong>{s.solved}</strong>
              </div>
            ))}
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                padding: "7px 10px",
                fontSize: 12,
                color: "var(--text-muted)",
              }}
            >
              <span>Total solved</span>
              <strong style={{ color: "var(--text)" }}>{statistics.total_solved}</strong>
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
