"use client";

import { AlertTriangle, CheckCircle2, ExternalLink, Lightbulb } from "lucide-react";
import Link from "next/link";
import { getAnalyticsEvidenceHref } from "@/lib/ai/helpers";
import type { AIResponse } from "@/types/api/ai";

export function AIEvidenceCard({ response }: { response: AIResponse }) {
  const hasFacts = response.observed_facts.length > 0;
  const hasInterp = response.interpretations.length > 0;
  const hasRecs = response.recommendations.length > 0;
  const hasMetrics = response.supporting_metrics.length > 0;
  const hasInsights = response.supporting_insights.length > 0;
  const hasUnavailable =
    response.unavailable_information.length > 0 || response.limitations.length > 0;

  return (
    <div
      style={{
        display: "grid",
        gap: 10,
        marginTop: 10,
        paddingTop: 10,
        borderTop: "1px solid var(--border)",
      }}
    >
      {hasMetrics && (
        <div style={{ display: "grid", gap: 6 }}>
          <small className="muted" style={{ fontSize: 11, fontWeight: 600 }}>
            Supporting Gitlee Evidence
          </small>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {response.supporting_metrics.map((ref) => (
              <Link
                key={ref.metric}
                href={getAnalyticsEvidenceHref(ref.analytics_tab)}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "4px 9px",
                  borderRadius: 8,
                  background: "var(--surface)",
                  border: "1px solid var(--border)",
                  color: "var(--text)",
                  textDecoration: "none",
                  fontSize: 11,
                }}
              >
                <span className="muted">{ref.label}:</span>
                <strong>{ref.value}</strong>
                <ExternalLink size={11} style={{ color: "var(--accent)" }} />
              </Link>
            ))}
          </div>
        </div>
      )}

      {hasFacts && (
        <div style={{ display: "grid", gap: 4 }}>
          <small className="muted" style={{ fontSize: 11, fontWeight: 600 }}>
            Observed Facts
          </small>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: "var(--text-secondary)" }}>
            {response.observed_facts.map((fact, idx) => (
              <li key={idx}>{fact}</li>
            ))}
          </ul>
        </div>
      )}

      {hasInterp && (
        <div style={{ display: "grid", gap: 4 }}>
          <small className="muted" style={{ fontSize: 11, fontWeight: 600 }}>
            Interpretation
          </small>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: "var(--text-secondary)" }}>
            {response.interpretations.map((interp, idx) => (
              <li key={idx}>{interp}</li>
            ))}
          </ul>
        </div>
      )}

      {hasRecs && (
        <div
          style={{
            padding: 10,
            borderRadius: 8,
            background: "var(--surface)",
            border: "1px solid var(--border)",
            display: "grid",
            gap: 6,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, fontWeight: 600 }}>
            <Lightbulb size={14} style={{ color: "#fbbf24" }} />
            <span>Actionable Recommendations</span>
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, display: "grid", gap: 4 }}>
            {response.recommendations.map((rec, idx) => (
              <li key={idx}>{rec}</li>
            ))}
          </ul>
        </div>
      )}

      {hasInsights && (
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
          <span className="muted" style={{ fontSize: 11 }}>
            Related insights:
          </span>
          {response.supporting_insights.map((ins) => (
            <Link
              key={ins.id}
              href="/analytics?tab=intelligence"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 4,
                padding: "2px 8px",
                borderRadius: 999,
                fontSize: 11,
                background: "var(--surface-elevated)",
                border: "1px solid var(--border)",
                color: "var(--text-secondary)",
                textDecoration: "none",
              }}
            >
              <CheckCircle2 size={11} style={{ color: "#4ade80" }} />
              {ins.title}
            </Link>
          ))}
        </div>
      )}

      {hasUnavailable && (
        <div className="alert-banner alert-warn" style={{ display: "flex", gap: 8, fontSize: 11 }}>
          <AlertTriangle size={14} style={{ flexShrink: 0, marginTop: 1 }} />
          <div style={{ display: "grid", gap: 3 }}>
            <strong>Coverage &amp; Data Limitations</strong>
            {Array.from(
              new Set([...response.unavailable_information, ...response.limitations]),
            ).map((lim, idx) => (
              <span key={idx}>{lim}</span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
