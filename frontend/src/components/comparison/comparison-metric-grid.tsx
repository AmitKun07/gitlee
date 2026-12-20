"use client";

import {
  formatMetricDifference,
  formatMetricStatusLabel,
  formatMetricValue,
} from "@/lib/comparison/helpers";
import type { ComparisonMetric } from "@/types/api/comparison";

interface ComparisonMetricGridProps {
  metrics: ComparisonMetric[];
  nameA: string;
  nameB: string;
}

function outcomeBadgeText(metric: ComparisonMetric, nameA: string, nameB: string): string {
  switch (metric.outcome) {
    case "developer_a":
      return metric.higher_is_better ? `Higher: ${nameA}` : `Higher standing: ${nameA}`;
    case "developer_b":
      return metric.higher_is_better ? `Higher: ${nameB}` : `Higher standing: ${nameB}`;
    case "tie":
      return "Tie";
    case "not_comparable":
    default:
      return "Not comparable";
  }
}

export function ComparisonMetricGrid({ metrics, nameA, nameB }: ComparisonMetricGridProps) {
  const comparable = metrics.filter((m) => m.status === "available" || m.status === "partial");
  const unavailable = metrics.filter((m) => m.status !== "available" && m.status !== "partial");

  const renderCard = (metric: ComparisonMetric) => {
    const isPartial = metric.status === "partial";
    const isUnavailable = metric.status !== "available" && metric.status !== "partial";

    return (
      <article
        key={metric.metric}
        className="card"
        style={{
          padding: 16,
          opacity: isUnavailable ? 0.85 : 1,
          borderStyle: isUnavailable ? "dashed" : "solid",
        }}
      >
        <div className="card-top" style={{ gap: 8, alignItems: "flex-start" }}>
          <div>
            <strong style={{ fontSize: 14, color: "var(--text)" }}>{metric.label}</strong>
            <div className="muted" style={{ fontSize: 11, marginTop: 2 }}>
              Unit: {metric.unit}
            </div>
          </div>
          <span
            className={`alert-banner ${isPartial ? "alert-warn" : ""}`}
            style={{ padding: "3px 8px", fontSize: 11, whiteSpace: "nowrap" }}
          >
            {formatMetricStatusLabel(metric.status)}
          </span>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 10,
            marginTop: 14,
            padding: "10px 12px",
            borderRadius: 8,
            background: "var(--surface-subtle)",
            border: "1px solid var(--border)",
          }}
        >
          <div>
            <small>{nameA}</small>
            <strong style={{ display: "block", fontSize: 18, marginTop: 2 }}>
              {formatMetricValue(metric.developer_a_value, metric.unit, metric.status)}
            </strong>
          </div>
          <div>
            <small>{nameB}</small>
            <strong style={{ display: "block", fontSize: 18, marginTop: 2 }}>
              {formatMetricValue(metric.developer_b_value, metric.unit, metric.status)}
            </strong>
          </div>
        </div>

        <div
          style={{
            marginTop: 10,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 8,
            fontSize: 12,
          }}
        >
          <span className="muted">Diff: {formatMetricDifference(metric)}</span>
          <strong style={{ fontSize: 12, color: "var(--text)" }}>
            {outcomeBadgeText(metric, nameA, nameB)}
          </strong>
        </div>

        {metric.explanation && (
          <small className="muted" style={{ display: "block", marginTop: 8, fontSize: 11 }}>
            {metric.explanation}
          </small>
        )}
      </article>
    );
  };

  return (
    <div style={{ display: "grid", gap: 14 }}>
      {comparable.length > 0 && (
        <div className="grid-two" style={{ marginTop: 0 }}>
          {comparable.map(renderCard)}
        </div>
      )}

      {unavailable.length > 0 && (
        <div>
          <small className="eyebrow" style={{ display: "block", marginBottom: 8 }}>
            Unavailable or disconnected metrics
          </small>
          <div className="grid-two" style={{ marginTop: 0 }}>
            {unavailable.map(renderCard)}
          </div>
        </div>
      )}
    </div>
  );
}
