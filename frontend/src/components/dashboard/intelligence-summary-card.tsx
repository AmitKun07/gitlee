"use client";

import { ArrowRight, Sparkles } from "lucide-react";
import Link from "next/link";
import { useIntelligenceInsights } from "@/hooks/queries/intelligence-queries";
import { formatApiError } from "@/lib/api/errors";
import {
  INSIGHT_CATEGORY_LABELS,
  INSIGHT_SENTIMENT_LABELS,
} from "@/lib/intelligence/transforms";
import type { AnalyticsRangeParams } from "@/types/api/analytics";

interface IntelligenceSummaryCardProps {
  slug: string;
  range?: { start_date: string; end_date: string };
}

export function IntelligenceSummaryCard({ slug, range }: IntelligenceSummaryCardProps) {
  const apiRange: AnalyticsRangeParams | undefined = range
    ? { from_date: range.start_date, to_date: range.end_date }
    : undefined;

  const query = useIntelligenceInsights(slug, apiRange);

  return (
    <section
      className="card"
      style={{ marginTop: 16, display: "grid", gap: 12 }}
      aria-label="Developer intelligence highlights"
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 10,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Sparkles size={17} style={{ color: "#8b5cf6" }} />
          <div>
            <h3>Intelligence Summary</h3>
            <small className="muted">
              Evidence-backed observations from persisted activity
            </small>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
          <Link
            href="/ai-coach"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 5,
              fontSize: 12,
              padding: "5px 10px",
              borderRadius: 7,
              background: "var(--surface-elevated)",
              border: "1px solid var(--border)",
              color: "var(--text)",
              textDecoration: "none",
              fontWeight: 500,
            }}
          >
            Ask AI Coach
          </Link>
          <Link
            href="/analytics?tab=intelligence"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 5,
              fontSize: 12,
              color: "var(--accent)",
              textDecoration: "none",
              fontWeight: 500,
            }}
          >
            Explore full intelligence
            <ArrowRight size={14} />
          </Link>
        </div>
      </div>

      {query.isLoading ? (
        <div className="grid" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
          {[1, 2, 3].map((idx) => (
            <div key={idx} className="skeleton-block" style={{ height: 84 }} />
          ))}
        </div>
      ) : query.error ? (
        <div className="alert-banner alert-warn" role="alert">
          Unable to load intelligence summary: {formatApiError(query.error)}
        </div>
      ) : !query.data || query.data.insights.length === 0 ? (
        <div className="empty" style={{ marginTop: 4 }}>
          Sync GitHub or LeetCode activity to generate intelligence insights.
        </div>
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))",
            gap: 12,
          }}
        >
          {query.data.insights.slice(0, 3).map((item) => (
            <article
              key={item.id}
              style={{
                padding: 14,
                borderRadius: 10,
                background: "var(--surface-subtle)",
                border: "1px solid var(--border)",
                display: "grid",
                gap: 6,
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  fontSize: 11,
                }}
              >
                <span className="muted">{INSIGHT_CATEGORY_LABELS[item.category]}</span>
                <span style={{ fontWeight: 600 }}>{INSIGHT_SENTIMENT_LABELS[item.sentiment]}</span>
              </div>
              <strong style={{ fontSize: 13 }}>{item.title}</strong>
              <p style={{ margin: 0, fontSize: 12, lineHeight: 1.45 }}>{item.description}</p>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
