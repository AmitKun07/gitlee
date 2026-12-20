"use client";

import {
  formatActivityTypeLabel,
  type CalendarCell,
} from "@/lib/calendar/calendar-grid";

interface CalendarTooltipProps {
  cell: CalendarCell | null;
}

export function CalendarTooltip({ cell }: CalendarTooltipProps) {
  if (!cell) {
    return (
      <div
        role="status"
        className="alert-banner"
        style={{
          marginTop: 12,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 8,
        }}
      >
        <span>Hover or select any date cell to inspect GitHub, LeetCode, and intensity details.</span>
        <span className="muted" style={{ fontSize: 11 }}>
          Intensity 0–4 comes directly from backend aggregation
        </span>
      </div>
    );
  }

  const stateLabel =
    cell.coverageStatus === "outside_coverage"
      ? "Outside observed coverage"
      : formatActivityTypeLabel(cell.activityType);

  return (
    <div
      role="status"
      data-testid="calendar-tooltip"
      className="alert-banner"
      style={{
        marginTop: 12,
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        flexWrap: "wrap",
        gap: 12,
      }}
    >
      <div>
        <strong style={{ color: "var(--text)", fontSize: 13 }}>{cell.date}</strong>{" "}
        <span className="muted" style={{ fontSize: 12 }}>
          ({cell.timezone})
        </span>
        <div style={{ fontSize: 12, marginTop: 2 }}>
          {cell.coverageStatus === "outside_coverage" ? (
            <span>No synced provider history covers this date (not confirmed zero activity).</span>
          ) : (
            <span>
              <strong>{cell.totalActivity}</strong> total · GitHub:{" "}
              <strong>{cell.githubCount}</strong> · LeetCode:{" "}
              <strong>{cell.leetcodeCount}</strong>
            </span>
          )}
        </div>
      </div>

      <div style={{ display: "flex", gap: 14, alignItems: "center", fontSize: 12 }}>
        <span>
          State: <strong style={{ color: "var(--text)" }}>{stateLabel}</strong>
        </span>
        <span>
          Intensity: <strong style={{ color: "var(--text)" }}>{cell.intensity}/4</strong>
        </span>
      </div>
    </div>
  );
}
