"use client";

import dynamic from "next/dynamic";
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
import { ComparisonMetricGrid } from "@/components/comparison/comparison-metric-grid";
import {
  buildLeetCodeDifficultyComparisonRows,
  buildNeutralMetricSummaryText,
} from "@/lib/comparison/helpers";
import type {
  ComparisonMetric,
  ComparisonResponse,
  GitHubComparisonSection,
  LeetCodeComparisonSection,
  UnifiedActivityComparisonSection,
} from "@/types/api/comparison";

const ComparisonTrendChart = dynamic(
  () =>
    import("@/components/comparison/comparison-trend-chart").then((mod) => ({
      default: mod.ComparisonTrendChart,
    })),
  {
    ssr: false,
    loading: () => <div className="skeleton-block" style={{ height: 240 }} />,
  },
);

function SectionNotes({ notes }: { notes: string[] }) {
  if (notes.length === 0) return null;
  return (
    <div className="alert-banner" style={{ fontSize: 12 }}>
      {notes.map((n) => (
        <div key={n}>{n}</div>
      ))}
    </div>
  );
}

export function GitHubComparisonView({
  section,
  nameA,
  nameB,
}: {
  section: GitHubComparisonSection;
  nameA: string;
  nameB: string;
}) {
  return (
    <section style={{ display: "grid", gap: 14 }} aria-labelledby="github-cmp-heading">
      <h3 id="github-cmp-heading">GitHub comparison</h3>
      <SectionNotes notes={section.notes} />
      <ComparisonMetricGrid metrics={section.metrics} nameA={nameA} nameB={nameB} />
      <ComparisonTrendChart
        title="GitHub contribution trend comparison"
        subtitle="Daily GitHub GraphQL contribution calendar totals (public repository events are excluded)."
        points={section.contribution_series}
        nameA={nameA}
        nameB={nameB}
        emptyMessage="No overlapping or persisted GitHub contribution calendar series available for comparison."
      />
    </section>
  );
}

export function LeetCodeComparisonView({
  section,
  nameA,
  nameB,
}: {
  section: LeetCodeComparisonSection;
  nameA: string;
  nameB: string;
}) {
  const difficultyRows = buildLeetCodeDifficultyComparisonRows(section.metrics);
  const hasSolvedData = difficultyRows.some(
    (row) => row.developerA !== null || row.developerB !== null,
  );

  return (
    <section style={{ display: "grid", gap: 14 }} aria-labelledby="leetcode-cmp-heading">
      <h3 id="leetcode-cmp-heading">LeetCode comparison</h3>
      <SectionNotes notes={section.notes} />
      <ComparisonMetricGrid metrics={section.metrics} nameA={nameA} nameB={nameB} />

      <div className="grid-two" style={{ marginTop: 0 }}>
        <article className="card">
          <h3>Solved problem difficulty comparison</h3>
          <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
            Unique problems solved per difficulty (distinct from recent submission attempts).
          </p>
          {!hasSolvedData ? (
            <div className="empty">LeetCode solved statistics unavailable for both developers.</div>
          ) : (
            <div style={{ width: "100%", height: 240, marginTop: 10 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={difficultyRows} margin={{ top: 8, right: 12, left: -14, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                  <XAxis
                    dataKey="difficulty"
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
                  <Bar dataKey="developerA" name={nameA} fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="developerB" name={nameB} fill="#22d3ee" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </article>

        <ComparisonTrendChart
          title="Bounded LeetCode submission trends"
          subtitle="Persisted recentSubmissionList counts grouped in each developer's local timezone."
          points={section.submission_series}
          nameA={nameA}
          nameB={nameB}
          emptyMessage="No persisted LeetCode submissions in the selected comparison period."
        />
      </div>
    </section>
  );
}

export function ActivityComparisonView({
  section,
  nameA,
  nameB,
}: {
  section: UnifiedActivityComparisonSection;
  nameA: string;
  nameB: string;
}) {
  return (
    <section style={{ display: "grid", gap: 14 }} aria-labelledby="activity-cmp-heading">
      <h3 id="activity-cmp-heading">Unified activity & streak comparison</h3>
      <SectionNotes notes={section.notes} />
      <ComparisonMetricGrid metrics={section.metrics} nameA={nameA} nameB={nameB} />
      <ComparisonTrendChart
        title="Unified daily activity comparison"
        subtitle="Combined GitHub contributions and LeetCode submissions in each developer's configured timezone."
        points={section.daily_activity_series}
        nameA={nameA}
        nameB={nameB}
        emptyMessage="No unified daily activity recorded in the selected comparison period."
      />
    </section>
  );
}

export function ComparisonSummaryView({ comparison }: { comparison: ComparisonResponse }) {
  const nameA = comparison.developers.developer_a.display_name;
  const nameB = comparison.developers.developer_b.display_name;
  const allMetrics: ComparisonMetric[] = [
    ...(comparison.sections.github?.metrics ?? []),
    ...(comparison.sections.leetcode?.metrics ?? []),
    ...(comparison.sections.activity?.metrics ?? []),
  ];

  return (
    <section className="card" aria-labelledby="comparison-summary-heading">
      <h3 id="comparison-summary-heading">Neutral comparison summary</h3>
      <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
        Factual metric observations based strictly on backend comparison outputs. Higher counts
        reflect activity volume or profile totals rather than engineering quality or an overall
        winner.
      </p>

      {allMetrics.length === 0 ? (
        <div className="empty">No metrics returned for this comparison mode.</div>
      ) : (
        <ul
          style={{
            marginTop: 12,
            marginBottom: 0,
            paddingLeft: 18,
            display: "grid",
            gap: 6,
            fontSize: 13,
            color: "var(--text-secondary)",
          }}
        >
          {allMetrics.map((metric) => (
            <li key={`sum-${metric.metric}`}>
              {buildNeutralMetricSummaryText(metric, nameA, nameB)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
