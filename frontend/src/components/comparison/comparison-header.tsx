"use client";

import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { ComparisonModeSelector } from "@/components/comparison/comparison-mode-selector";
import { getAnalyticsPresetRange, type AnalyticsPresetKey } from "@/lib/analytics/transforms";
import { validateCalendarRange } from "@/lib/calendar/calendar-grid";
import type { ComparisonMode } from "@/types/api/comparison";

interface ComparisonHeaderProps {
  mode: ComparisonMode;
  onModeChange: (nextMode: ComparisonMode) => void;
  preset: AnalyticsPresetKey;
  fromDate: string;
  toDate: string;
  onPresetChange: (preset: Exclude<AnalyticsPresetKey, "custom">, nextFrom: string, nextTo: string) => void;
  onCustomRangeApply: (nextFrom: string, nextTo: string) => void;
  onCompareClick: () => void;
  canCompare: boolean;
  isComparing: boolean;
}

const PRESETS: Array<{ key: Exclude<AnalyticsPresetKey, "custom">; label: string }> = [
  { key: "7d", label: "Last 7 days" },
  { key: "30d", label: "Last 30 days" },
  { key: "90d", label: "Last 90 days" },
  { key: "6m", label: "Last 6 months" },
  { key: "12m", label: "Last 12 months" },
];

export function ComparisonHeader({
  mode,
  onModeChange,
  preset,
  fromDate,
  toDate,
  onPresetChange,
  onCustomRangeApply,
  onCompareClick,
  canCompare,
  isComparing,
}: ComparisonHeaderProps) {
  const [draftFrom, setDraftFrom] = useState(fromDate);
  const [draftTo, setDraftTo] = useState(toDate);
  const [rangeError, setRangeError] = useState<string | null>(null);
  const [prevKey, setPrevKey] = useState(`${fromDate}:${toDate}`);

  const nextKey = `${fromDate}:${toDate}`;
  if (prevKey !== nextKey) {
    setPrevKey(nextKey);
    setDraftFrom(fromDate);
    setDraftTo(toDate);
    setRangeError(null);
  }

  const handleCustomSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const err = validateCalendarRange(draftFrom, draftTo);
    if (err) {
      setRangeError(err);
      return;
    }
    setRangeError(null);
    onCustomRangeApply(draftFrom, draftTo);
  };

  return (
    <section className="card" style={{ marginBottom: 16 }}>
      <div
        className="title"
        style={{ marginBottom: 16 }}
      >
        <div>
          <p className="eyebrow">SIDE BY SIDE</p>
          <h1>Developer comparison</h1>
          <p>
            Compare two Gitlee profiles neutrally using persisted GitHub, LeetCode, and unified
            daily activity data with explicit historical coverage warnings.
          </p>
        </div>

        <button
          type="button"
          disabled={!canCompare || isComparing}
          onClick={onCompareClick}
        >
          <RefreshCw size={14} />
          <span>{isComparing ? "Comparing…" : "Compare developers"}</span>
        </button>
      </div>

      <ComparisonModeSelector mode={mode} onChange={onModeChange} />

      <div
        style={{
          marginTop: 14,
          paddingTop: 14,
          borderTop: "1px solid var(--border)",
          display: "grid",
          gap: 12,
        }}
      >
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {PRESETS.map((p) => (
            <button
              key={p.key}
              type="button"
              className={preset === p.key ? undefined : "btn-secondary"}
              style={{ padding: "6px 10px", fontSize: 12 }}
              onClick={() => {
                const { start_date, end_date } = getAnalyticsPresetRange(p.key);
                setRangeError(null);
                onPresetChange(p.key, start_date, end_date);
              }}
            >
              {p.label}
            </button>
          ))}
        </div>

        <form
          onSubmit={handleCustomSubmit}
          style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}
        >
          <label style={{ fontSize: 12 }}>
            <span>From date</span>
            <input
              type="date"
              aria-label="Comparison from date"
              value={draftFrom}
              onChange={(e) => setDraftFrom(e.target.value)}
              style={{ padding: "6px 10px" }}
            />
          </label>
          <label style={{ fontSize: 12 }}>
            <span>To date</span>
            <input
              type="date"
              aria-label="Comparison to date"
              value={draftTo}
              onChange={(e) => setDraftTo(e.target.value)}
              style={{ padding: "6px 10px" }}
            />
          </label>
          <button type="submit" className="btn-secondary" style={{ padding: "7px 12px" }}>
            Apply dates
          </button>
          <span className="muted" style={{ fontSize: 11 }}>
            Max range: 731 days · Dates remain evaluated per each developer&apos;s timezone
          </span>
        </form>

        {rangeError && (
          <div className="alert-banner alert-warn" role="alert">
            {rangeError}
          </div>
        )}
      </div>
    </section>
  );
}
