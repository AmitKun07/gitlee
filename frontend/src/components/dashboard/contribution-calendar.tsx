"use client";

import { ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import { useMemo, useState } from "react";
import { CalendarTooltip } from "@/components/dashboard/calendar-tooltip";
import { formatApiError } from "@/lib/api/errors";
import {
  buildCalendarGrid,
  getActivityCellColor,
  getYearDateRange,
  shiftCalendarPeriod,
  validateCalendarRange,
  WEEKDAY_LABELS,
  type CalendarCell,
} from "@/lib/calendar/calendar-grid";
import type { ApiError } from "@/lib/api/errors";
import type { ActivityRangeParams, UnifiedCalendarResponse } from "@/types/api/activity";

interface ContributionCalendarProps {
  calendar: UnifiedCalendarResponse | undefined;
  isLoading: boolean;
  isFetching: boolean;
  error: ApiError | null;
  range: Required<ActivityRangeParams>;
  onRangeChange: (nextRange: Required<ActivityRangeParams>) => void;
  availableYears: number[];
}

const LEGEND_PLATFORMS = [
  { label: "None", color: "var(--cal-none-0)" },
  { label: "GitHub only", color: "var(--cal-gh-3)" },
  { label: "LeetCode only", color: "var(--cal-lc-3)" },
  { label: "Both platforms", color: "var(--cal-both-3)" },
] as const;

export function ContributionCalendar({
  calendar,
  isLoading,
  isFetching,
  error,
  range,
  onRangeChange,
  availableYears,
}: ContributionCalendarProps) {
  const [selectedCell, setSelectedCell] = useState<CalendarCell | null>(null);
  const [draftStart, setDraftStart] = useState(range.start_date);
  const [draftEnd, setDraftEnd] = useState(range.end_date);
  const [rangeError, setRangeError] = useState<string | null>(null);

  // Sync draft inputs whenever external range props change cleanly
  const [prevRangeKey, setPrevRangeKey] = useState(`${range.start_date}:${range.end_date}`);
  const nextRangeKey = `${range.start_date}:${range.end_date}`;
  if (prevRangeKey !== nextRangeKey) {
    setPrevRangeKey(nextRangeKey);
    setDraftStart(range.start_date);
    setDraftEnd(range.end_date);
    setRangeError(null);
  }

  const grid = useMemo(
    () =>
      buildCalendarGrid({
        startDate: range.start_date,
        endDate: range.end_date,
        days: calendar?.days ?? [],
        timezone: calendar?.developer.timezone ?? "UTC",
        coverage: calendar?.coverage,
      }),
    [calendar, range.end_date, range.start_date],
  );

  const activeYearMatch =
    /^(\d{4})-01-01$/.exec(range.start_date)?.[1] === /^(\d{4})-12-31$/.exec(range.end_date)?.[1]
      ? Number(range.start_date.slice(0, 4))
      : null;

  const handleApplyRange = (nextStart: string, nextEnd: string) => {
    const validation = validateCalendarRange(nextStart, nextEnd);
    if (validation) {
      setRangeError(validation);
      return;
    }
    setRangeError(null);
    setSelectedCell(null);
    onRangeChange({ start_date: nextStart, end_date: nextEnd });
  };

  const handleShift = (direction: -1 | 1) => {
    const shifted = shiftCalendarPeriod(range.start_date, range.end_date, direction);
    handleApplyRange(shifted.startDate, shifted.endDate);
  };

  return (
    <article className="card wide" aria-labelledby="unified-calendar-heading">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          flexWrap: "wrap",
          gap: 12,
          marginBottom: 14,
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <h3 id="unified-calendar-heading">Unified activity calendar</h3>
            {isFetching && !isLoading && (
              <span
                className="muted"
                style={{ fontSize: 12, display: "inline-flex", alignItems: "center", gap: 4 }}
              >
                <RefreshCw size={12} /> Refreshing...
              </span>
            )}
          </div>
          <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
            {calendar ? (
              <>
                {calendar.summary.total_activity} recorded activities ({calendar.summary.active_days}{" "}
                active days) · Timezone:{" "}
                <strong style={{ color: "var(--text)" }}>{calendar.developer.timezone}</strong>
              </>
            ) : (
              "Daily GitHub contributions and LeetCode submissions in your configured timezone."
            )}
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-secondary"
            aria-label="Previous period"
            onClick={() => handleShift(-1)}
          >
            <ChevronLeft size={14} />
          </button>

          <select
            aria-label="Select calendar year"
            value={activeYearMatch ?? "custom"}
            onChange={(e) => {
              if (e.target.value === "custom") return;
              const { startDate, endDate } = getYearDateRange(Number(e.target.value));
              handleApplyRange(startDate, endDate);
            }}
            style={{ padding: "7px 10px" }}
          >
            {availableYears.map((yr) => (
              <option key={yr} value={yr}>
                {yr}
              </option>
            ))}
            {activeYearMatch === null && <option value="custom">Custom range</option>}
          </select>

          <button
            type="button"
            className="btn-secondary"
            aria-label="Next period"
            onClick={() => handleShift(1)}
          >
            <ChevronRight size={14} />
          </button>
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleApplyRange(draftStart, draftEnd);
        }}
        style={{
          display: "flex",
          alignItems: "flex-end",
          gap: 10,
          flexWrap: "wrap",
          marginBottom: 14,
        }}
      >
        <label style={{ fontSize: 12 }}>
          <span>Start date</span>
          <input
            type="date"
            aria-label="Calendar start date"
            value={draftStart}
            onChange={(e) => setDraftStart(e.target.value)}
            style={{ padding: "6px 10px" }}
          />
        </label>
        <label style={{ fontSize: 12 }}>
          <span>End date</span>
          <input
            type="date"
            aria-label="Calendar end date"
            value={draftEnd}
            onChange={(e) => setDraftEnd(e.target.value)}
            style={{ padding: "6px 10px" }}
          />
        </label>
        <button type="submit" className="btn-secondary" style={{ padding: "7px 12px" }}>
          Apply range
        </button>
      </form>

      {rangeError && (
        <div className="alert-banner alert-warn" role="alert" style={{ marginBottom: 12 }}>
          {rangeError}
        </div>
      )}

      {error && (
        <div className="alert-banner alert-error" role="alert" style={{ marginBottom: 12 }}>
          Failed to load unified calendar: {formatApiError(error)}
        </div>
      )}

      {isLoading && !calendar ? (
        <div
          className="skeleton-block"
          style={{ height: 148, width: "100%" }}
          aria-label="Loading unified contribution calendar"
        />
      ) : (
        <div style={{ overflowX: "auto", paddingBottom: 4 }}>
          <div style={{ display: "inline-block", minWidth: 680 }}>
            {/* Month labels row */}
            <div
              style={{
                display: "grid",
                gridTemplateColumns: `32px repeat(${grid.weeks.length}, 13px)`,
                gap: 3,
                marginBottom: 6,
                fontSize: 11,
                color: "var(--text-muted)",
              }}
            >
              <span />
              {grid.weeks.map((_, weekIdx) => {
                const label = grid.monthLabels.find((m) => m.weekIndex === weekIdx);
                return (
                  <span key={`month-${weekIdx}`} style={{ whiteSpace: "nowrap" }}>
                    {label ? label.label : ""}
                  </span>
                );
              })}
            </div>

            {/* Heatmap matrix: weekday labels + week columns */}
            <div style={{ display: "flex", gap: 6 }}>
              <div
                style={{
                  display: "grid",
                  gridTemplateRows: "repeat(7, 13px)",
                  gap: 3,
                  width: 26,
                  fontSize: 10,
                  color: "var(--text-muted)",
                  alignItems: "center",
                }}
              >
                {WEEKDAY_LABELS.map((day, idx) => (
                  <span key={day}>{idx % 2 === 1 ? day : ""}</span>
                ))}
              </div>

              <div style={{ display: "flex", gap: 3 }}>
                {grid.weeks.map((week, wIdx) => (
                  <div
                    key={`week-${wIdx}`}
                    style={{ display: "grid", gridTemplateRows: "repeat(7, 13px)", gap: 3 }}
                  >
                    {week.map((cell) => {
                      if (!cell.inRange) {
                        return (
                          <div
                            key={cell.date}
                            style={{ width: 13, height: 13, opacity: 0, pointerEvents: "none" }}
                            aria-hidden="true"
                          />
                        );
                      }
                      const bg = getActivityCellColor(cell.activityType, cell.intensity);
                      const isSelected = selectedCell?.date === cell.date;
                      const isOutside = cell.coverageStatus === "outside_coverage";

                      return (
                        <button
                          key={cell.date}
                          type="button"
                          onMouseEnter={() => setSelectedCell(cell)}
                          onFocus={() => setSelectedCell(cell)}
                          onClick={() => setSelectedCell(cell)}
                          aria-label={`${cell.date}: ${cell.totalActivity} activities (${cell.activityType}, intensity ${cell.intensity})`}
                          style={{
                            width: 13,
                            height: 13,
                            padding: 0,
                            borderRadius: 3,
                            background: bg,
                            border: isSelected
                              ? "2px solid var(--text)"
                              : isOutside
                                ? "1px dashed var(--border-dashed)"
                                : "1px solid transparent",
                          }}
                        />
                      );
                    })}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Legend */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 12,
          marginTop: 12,
          fontSize: 11,
          color: "var(--text-muted)",
        }}
      >
        <div style={{ display: "flex", gap: 14, flexWrap: "wrap", alignItems: "center" }}>
          {LEGEND_PLATFORMS.map((item) => (
            <span
              key={item.label}
              style={{ display: "inline-flex", alignItems: "center", gap: 5 }}
            >
              <span
                style={{
                  width: 11,
                  height: 11,
                  borderRadius: 3,
                  background: item.color,
                  display: "inline-block",
                }}
              />
              {item.label}
            </span>
          ))}
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span
              style={{
                width: 11,
                height: 11,
                borderRadius: 3,
                background: "var(--cal-none-0)",
                border: "1px dashed var(--border-dashed)",
                display: "inline-block",
              }}
            />
            Outside coverage
          </span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <span>Less</span>
          {[0, 1, 2, 3, 4].map((level) => (
            <span
              key={`intensity-${level}`}
              title={`Intensity ${level}`}
              style={{
                width: 11,
                height: 11,
                borderRadius: 3,
                background:
                  level === 0
                    ? "var(--cal-none-0)"
                    : `var(--cal-both-${level})`,
                display: "inline-block",
              }}
            />
          ))}
          <span>More</span>
        </div>
      </div>

      <CalendarTooltip cell={selectedCell} />
    </article>
  );
}
