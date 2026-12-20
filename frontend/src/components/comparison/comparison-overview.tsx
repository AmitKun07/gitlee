"use client";

import { User } from "lucide-react";
import { COMPARISON_MODE_DESCRIPTIONS } from "@/lib/comparison/helpers";
import type { ComparedDeveloperInfo, ComparisonResponse } from "@/types/api/comparison";

interface ComparisonOverviewProps {
  comparison: ComparisonResponse;
}

function DeveloperOverviewPill({
  tag,
  dev,
}: {
  tag: string;
  dev: ComparedDeveloperInfo;
}) {
  return (
    <div
      style={{
        padding: 12,
        borderRadius: 8,
        background: "var(--surface-subtle)",
        border: "1px solid var(--border)",
        display: "flex",
        gap: 12,
        alignItems: "center",
      }}
    >
      {dev.avatar_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={dev.avatar_url}
          alt={`${dev.display_name} avatar`}
          width={42}
          height={42}
          style={{ borderRadius: "50%", border: "1px solid var(--border)" }}
        />
      ) : (
        <div
          style={{
            width: 42,
            height: 42,
            borderRadius: "50%",
            background: "var(--surface-elevated)",
            border: "1px solid var(--border)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <User size={18} />
        </div>
      )}

      <div>
        <small className="eyebrow">{tag}</small>
        <div style={{ fontWeight: 600, fontSize: 15 }}>
          {dev.display_name}{" "}
          <span className="muted" style={{ fontWeight: 400, fontSize: 12 }}>
            @{dev.slug}
          </span>
        </div>
        <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
          TZ: {dev.timezone} · GitHub:{" "}
          {dev.github_connected ? `@${dev.github_username}` : "Off"} · LeetCode:{" "}
          {dev.leetcode_connected ? `@${dev.leetcode_username}` : "Off"}
        </div>
      </div>
    </div>
  );
}

export function ComparisonOverview({ comparison }: ComparisonOverviewProps) {
  return (
    <section className="card" aria-label="Comparison overview">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 10,
          marginBottom: 14,
        }}
      >
        <div>
          <h3>{COMPARISON_MODE_DESCRIPTIONS[comparison.mode].label}</h3>
          <small className="muted">
            Period: {comparison.period.from_date} → {comparison.period.to_date}
          </small>
        </div>
        <small className="muted">
          Generated: {new Date(comparison.generated_at).toLocaleString()}
        </small>
      </div>

      <div className="grid-two" style={{ marginTop: 0 }}>
        <DeveloperOverviewPill tag="Developer A" dev={comparison.developers.developer_a} />
        <DeveloperOverviewPill tag="Developer B" dev={comparison.developers.developer_b} />
      </div>
    </section>
  );
}
