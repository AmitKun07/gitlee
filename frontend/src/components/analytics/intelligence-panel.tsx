"use client";

import {
  ChevronDown,
  ChevronRight,
  Info,
  Lightbulb,
  Minus,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { useState } from "react";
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
import {
  useAnalyticsOverview,
} from "@/hooks/queries/analytics-queries";
import {
  useDevelopmentProfile,
  useIntelligenceInsights,
} from "@/hooks/queries/intelligence-queries";
import { formatApiError } from "@/lib/api/errors";
import {
  filterInsights,
  formatEvidenceEntries,
  formatTrendDelta,
  INSIGHT_CATEGORY_LABELS,
  INSIGHT_SENTIMENT_LABELS,
} from "@/lib/intelligence/transforms";
import type { ActivityRangeParams } from "@/types/api/activity";
import type { AnalyticsRangeParams } from "@/types/api/analytics";
import type {
  InsightCategory,
  InsightItem,
  InsightSentiment,
  TrendDirection,
} from "@/types/api/intelligence";

interface IntelligencePanelProps {
  slug: string;
  range: Required<ActivityRangeParams>;
}

const SENTIMENT_STYLES: Record<
  InsightSentiment,
  { border: string; bg: string; text: string }
> = {
  strength: {
    border: "rgba(34, 197, 94, 0.38)",
    bg: "rgba(34, 197, 94, 0.1)",
    text: "#4ade80",
  },
  observation: {
    border: "rgba(34, 211, 238, 0.38)",
    bg: "rgba(34, 211, 238, 0.1)",
    text: "#22d3ee",
  },
  improvement: {
    border: "rgba(234, 179, 8, 0.38)",
    bg: "rgba(234, 179, 8, 0.1)",
    text: "#eab308",
  },
};

function TrendIcon({ direction }: { direction: TrendDirection }) {
  if (direction === "up") return <TrendingUp size={15} style={{ color: "#4ade80" }} />;
  if (direction === "down") return <TrendingDown size={15} style={{ color: "#ef4444" }} />;
  return <Minus size={15} style={{ color: "var(--text-muted)" }} />;
}

function InsightEvidenceCard({ item }: { item: InsightItem }) {
  const [expanded, setExpanded] = useState(false);
  const style = SENTIMENT_STYLES[item.sentiment];
  const evidenceEntries = formatEvidenceEntries(item.evidence);

  return (
    <article
      className="card"
      style={{
        padding: 16,
        display: "grid",
        gap: 10,
        borderColor: style.border,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          gap: 10,
          flexWrap: "wrap",
        }}
      >
        <div style={{ display: "grid", gap: 4 }}>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span
              style={{
                fontSize: 11,
                fontWeight: 600,
                padding: "2px 8px",
                borderRadius: 999,
                background: style.bg,
                color: style.text,
                border: `1px solid ${style.border}`,
              }}
            >
              {INSIGHT_SENTIMENT_LABELS[item.sentiment]}
            </span>
            <span className="muted" style={{ fontSize: 11 }}>
              {INSIGHT_CATEGORY_LABELS[item.category]} · Priority: {item.priority}
            </span>
          </div>
          <h4 style={{ margin: "2px 0 0", fontSize: 15 }}>{item.title}</h4>
        </div>

        <span
          className="muted"
          style={{
            fontSize: 11,
            padding: "2px 8px",
            borderRadius: 6,
            background: "var(--surface-elevated)",
            border: "1px solid var(--border)",
          }}
        >
          Quality: {item.data_quality}
        </span>
      </div>

      <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.5 }}>
        {item.description}
      </p>

      {item.recommended_action && (
        <div
          className="alert-banner"
          style={{
            display: "flex",
            gap: 8,
            alignItems: "flex-start",
            background: "var(--surface-subtle)",
          }}
        >
          <Lightbulb size={15} style={{ flexShrink: 0, marginTop: 2, color: "#fbbf24" }} />
          <span>{item.recommended_action}</span>
        </div>
      )}

      {item.confidence_note && (
        <small className="muted" style={{ fontSize: 11 }}>
          Caveat: {item.confidence_note}
        </small>
      )}

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 8,
        }}
      >
        <small className="muted" style={{ fontSize: 11 }}>
          Window: {item.period}
        </small>

        {evidenceEntries.length > 0 && (
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setExpanded((prev) => !prev)}
            style={{ padding: "4px 10px", fontSize: 11 }}
            aria-expanded={expanded}
          >
            {expanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
            {expanded ? "Hide evidence" : "Inspect evidence"}
          </button>
        )}
      </div>

      {expanded && evidenceEntries.length > 0 && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
            gap: 8,
            padding: 12,
            borderRadius: 8,
            background: "var(--surface-subtle)",
            border: "1px solid var(--border)",
          }}
        >
          {evidenceEntries.map((entry) => (
            <div key={entry.key}>
              <div className="muted" style={{ fontSize: 11, textTransform: "capitalize" }}>
                {entry.label}
              </div>
              <div style={{ fontSize: 13, fontWeight: 600 }}>{entry.value}</div>
            </div>
          ))}
        </div>
      )}
    </article>
  );
}

export function IntelligencePanel({ slug, range }: IntelligencePanelProps) {
  const [categoryFilter, setCategoryFilter] = useState<InsightCategory | "all">("all");
  const [sentimentFilter, setSentimentFilter] = useState<InsightSentiment | "all">("all");
  const [showDefinitions, setShowDefinitions] = useState(false);

  const apiRange: AnalyticsRangeParams = {
    from_date: range.start_date,
    to_date: range.end_date,
  };

  const overviewQuery = useAnalyticsOverview(slug, apiRange);
  const insightsQuery = useIntelligenceInsights(slug, apiRange);
  const profileQuery = useDevelopmentProfile(slug, apiRange);

  const isLoading =
    overviewQuery.isLoading || insightsQuery.isLoading || profileQuery.isLoading;
  const error = overviewQuery.error ?? insightsQuery.error ?? profileQuery.error;

  if (isLoading) {
    return (
      <div style={{ display: "grid", gap: 16 }}>
        <div className="grid">
          {[1, 2, 3, 4].map((idx) => (
            <div key={idx} className="card">
              <div className="skeleton-block" style={{ height: 96 }} />
            </div>
          ))}
        </div>
        <div className="card">
          <div className="skeleton-block" style={{ height: 220 }} />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="alert-banner alert-error" role="alert">
        Unable to load intelligence analytics: {formatApiError(error)}
      </div>
    );
  }

  const overview = overviewQuery.data;
  const report = insightsQuery.data;
  const devProfile = profileQuery.data;

  if (!overview || !report || !devProfile) {
    return (
      <div className="empty">
        No analytics or intelligence report available for the selected range.
      </div>
    );
  }

  const filteredInsights = filterInsights(report.insights, categoryFilter, sentimentFilter);
  const categoriesPresent = Array.from(new Set(report.insights.map((item) => item.category)));

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {/* Transparency banner */}
      <div className="alert-banner" style={{ display: "flex", gap: 10, alignItems: "center" }}>
        <Sparkles size={16} style={{ flexShrink: 0, color: "#8b5cf6" }} />
        <span style={{ fontSize: 12 }}>
          Rule-based developer intelligence grounded in persisted Gitlee records (
          {report.period.from_date} to {report.period.to_date}, {report.period.timezone}).
          Dimensions are reported independently without a synthetic composite developer score.
        </span>
      </div>

      {/* Four Independent Development Dimensions */}
      <section className="grid" aria-label="Development dimensions">
        {devProfile.dimensions.map((dim) => (
          <article className="card" key={dim.key} style={{ display: "grid", gap: 8 }}>
            <div className="card-top">
              <span style={{ fontSize: 13, fontWeight: 600 }}>{dim.label}</span>
              <span
                className="muted"
                style={{
                  fontSize: 10,
                  padding: "2px 7px",
                  borderRadius: 999,
                  background: "var(--surface-elevated)",
                  border: "1px solid var(--border)",
                  textTransform: "uppercase",
                }}
              >
                {dim.status.replace("_", " ")}
              </span>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--text)", lineHeight: 1.45 }}>
              {dim.summary}
            </p>
            {dim.caveat && (
              <small className="muted" style={{ fontSize: 11 }}>
                {dim.caveat}
              </small>
            )}
          </article>
        ))}
      </section>

      {/* Period-over-Period Trend Comparisons & Weekday Pattern */}
      <section className="grid-two">
        <article className="card" style={{ display: "grid", gap: 12 }}>
          <div className="card-top">
            <h3>Period-over-Period Comparison</h3>
            <small className="muted">vs prior {report.period.days}-day window</small>
          </div>

          <div style={{ display: "grid", gap: 10 }}>
            {report.trend_comparisons.map((trend) => (
              <div
                key={trend.metric}
                style={{
                  padding: 12,
                  borderRadius: 8,
                  background: "var(--surface-subtle)",
                  border: "1px solid var(--border)",
                  display: "grid",
                  gap: 4,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                  }}
                >
                  <span style={{ fontSize: 13, fontWeight: 500 }}>{trend.label}</span>
                  <span
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 5,
                      fontSize: 12,
                      fontWeight: 600,
                    }}
                  >
                    <TrendIcon direction={trend.direction} />
                    {formatTrendDelta(trend)}
                  </span>
                </div>
                <div className="muted" style={{ fontSize: 11 }}>
                  Current: {trend.current_value ?? "N/A"} ({trend.current_covered_days}d covered) ·
                  Previous: {trend.previous_value ?? "N/A"} ({trend.previous_covered_days}d covered)
                </div>
                {trend.note && (
                  <div className="muted" style={{ fontSize: 11 }}>
                    {trend.note}
                  </div>
                )}
              </div>
            ))}
          </div>
        </article>

        <article className="card" style={{ display: "grid", gap: 12 }}>
          <div className="card-top">
            <h3>Weekday Activity Pattern</h3>
            <small className="muted">
              Active ratio:{" "}
              {overview.consistency.active_day_ratio !== null
                ? `${Math.round(overview.consistency.active_day_ratio * 100)}%`
                : "Unavailable"}{" "}
              · Weekly:{" "}
              {overview.consistency.weekly_consistency_ratio !== null
                ? `${Math.round(overview.consistency.weekly_consistency_ratio * 100)}%`
                : "Unavailable"}
            </small>
          </div>
          <div style={{ width: "100%", height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview.weekday_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis dataKey="label" stroke="#9ca3af" fontSize={12} />
                <YAxis stroke="#9ca3af" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    background: "#161b22",
                    border: "1px solid #30363d",
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="github_count" name="GitHub" stackId="a" fill="#8b5cf6" />
                <Bar dataKey="leetcode_count" name="LeetCode" stackId="a" fill="#22d3ee" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </article>
      </section>

      {/* Explainable Insights & Recommendations */}
      <section className="card" style={{ display: "grid", gap: 14 }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 10,
          }}
        >
          <div>
            <h3>Explainable Developer Insights</h3>
            <small className="muted">
              {filteredInsights.length} of {report.insights.length} insights shown · Click any card
              to inspect supporting evidence
            </small>
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <select
              aria-label="Filter insights by category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value as InsightCategory | "all")}
              style={{ padding: "6px 10px", fontSize: 12 }}
            >
              <option value="all">All categories</option>
              {categoriesPresent.map((cat) => (
                <option key={cat} value={cat}>
                  {INSIGHT_CATEGORY_LABELS[cat]}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter insights by type"
              value={sentimentFilter}
              onChange={(e) => setSentimentFilter(e.target.value as InsightSentiment | "all")}
              style={{ padding: "6px 10px", fontSize: 12 }}
            >
              <option value="all">All types</option>
              <option value="strength">Strengths</option>
              <option value="improvement">Improvements</option>
              <option value="observation">Patterns</option>
            </select>
          </div>
        </div>

        {filteredInsights.length === 0 ? (
          <div className="empty" style={{ marginTop: 4 }}>
            No insights match the active category/type filter.
          </div>
        ) : (
          <div className="grid-two" style={{ marginTop: 0 }}>
            {filteredInsights.map((item) => (
              <InsightEvidenceCard key={item.id} item={item} />
            ))}
          </div>
        )}
      </section>

      {/* Data Availability Matrix & Formal Metric Definitions */}
      <section className="card" style={{ display: "grid", gap: 12 }}>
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
            <h3>Data Availability & Coverage Matrix</h3>
            <small className="muted">
              Explicit boundaries for persisted sources (GitHub languages remain unpersisted)
            </small>
          </div>
          <button
            type="button"
            className="btn-secondary"
            style={{ padding: "6px 10px", fontSize: 12 }}
            onClick={() => setShowDefinitions((prev) => !prev)}
          >
            <Info size={14} />
            {showDefinitions
              ? "Hide metric formulas"
              : `Metric formulas (${overview.metric_definitions.length})`}
          </button>
        </div>

        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
            <thead>
              <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border)" }}>
                <th style={{ padding: "8px 10px" }}>Data Domain</th>
                <th style={{ padding: "8px 10px" }}>Status</th>
                <th style={{ padding: "8px 10px" }}>Observed Coverage</th>
                <th style={{ padding: "8px 10px" }}>Limitation</th>
              </tr>
            </thead>
            <tbody>
              {overview.data_availability.map((row) => (
                <tr key={row.domain} style={{ borderBottom: "1px solid var(--border)" }}>
                  <td style={{ padding: "8px 10px", fontWeight: 500 }}>{row.domain}</td>
                  <td style={{ padding: "8px 10px", textTransform: "uppercase", fontSize: 11 }}>
                    {row.status.replace("_", " ")}
                  </td>
                  <td style={{ padding: "8px 10px" }}>{row.historical_coverage}</td>
                  <td className="muted" style={{ padding: "8px 10px" }}>
                    {row.limitation ?? "None"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {showDefinitions && (
          <div
            style={{
              display: "grid",
              gap: 8,
              paddingTop: 10,
              borderTop: "1px solid var(--border)",
            }}
          >
            {overview.metric_definitions.map((defn) => (
              <div
                key={defn.key}
                style={{
                  padding: 10,
                  borderRadius: 8,
                  background: "var(--surface-subtle)",
                  border: "1px solid var(--border)",
                  fontSize: 12,
                }}
              >
                <div style={{ fontWeight: 600 }}>
                  {defn.label}{" "}
                  <span className="muted" style={{ fontWeight: 400 }}>
                    ({defn.unit} · {defn.interpretation.replace(/_/g, " ")})
                  </span>
                </div>
                <div className="muted" style={{ marginTop: 3 }}>
                  Formula: {defn.formula} · Source: {defn.source}
                </div>
                <div className="muted" style={{ marginTop: 2 }}>
                  Missing data: {defn.missing_data_handling}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
