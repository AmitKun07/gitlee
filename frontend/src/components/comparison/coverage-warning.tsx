"use client";

import { CoverageIndicator } from "@/components/analytics/coverage-indicator";
import type { ComparisonDataCoverage } from "@/types/api/comparison";

interface CoverageWarningProps {
  slugA: string;
  slugB: string;
  coverage: ComparisonDataCoverage;
}

export function CoverageWarning({ slugA, slugB, coverage }: CoverageWarningProps) {
  return (
    <section className="card" aria-labelledby="comparison-coverage-heading">
      <h3 id="comparison-coverage-heading">Historical coverage & fairness notes</h3>
      <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
        {coverage.timezone_alignment_note}
      </p>

      {coverage.coverage_warnings.length > 0 && (
        <ul
          className="alert-banner alert-warn"
          style={{
            marginTop: 12,
            marginBottom: 0,
            paddingLeft: 24,
            display: "grid",
            gap: 4,
          }}
        >
          {coverage.coverage_warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}

      <div className="grid-two" style={{ marginTop: 14 }}>
        <div style={{ display: "grid", gap: 8 }}>
          <small className="eyebrow">Developer A (@{slugA})</small>
          <CoverageIndicator title="GitHub coverage" item={coverage.developer_a.github} />
          <CoverageIndicator title="LeetCode coverage" item={coverage.developer_a.leetcode} />
        </div>
        <div style={{ display: "grid", gap: 8 }}>
          <small className="eyebrow">Developer B (@{slugB})</small>
          <CoverageIndicator title="GitHub coverage" item={coverage.developer_b.github} />
          <CoverageIndicator title="LeetCode coverage" item={coverage.developer_b.leetcode} />
        </div>
      </div>
    </section>
  );
}
