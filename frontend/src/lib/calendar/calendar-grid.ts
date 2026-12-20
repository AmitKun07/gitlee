import type { ActivityCoverage, ActivityDayItem } from "@/types/api/activity";
import type { ActivityType } from "@/types/api/common";

export const MAX_CALENDAR_RANGE_DAYS = 731;

export type CalendarCellCoverageStatus =
  | "recorded"
  | "no_recorded_activity"
  | "outside_coverage";

export interface CalendarCell {
  date: string;
  inRange: boolean;
  dayOfWeek: number;
  recorded: ActivityDayItem | null;
  activityType: ActivityType;
  intensity: number;
  githubCount: number;
  leetcodeCount: number;
  totalActivity: number;
  timezone: string;
  coverageStatus: CalendarCellCoverageStatus;
}

export interface CalendarMonthLabel {
  weekIndex: number;
  label: string;
}

export interface CalendarGridModel {
  weeks: CalendarCell[][];
  monthLabels: CalendarMonthLabel[];
  startDate: string;
  endDate: string;
  totalDays: number;
}

const MONTH_NAMES = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;

export const WEEKDAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;

export function parseIsoDateUtc(isoDate: string): Date {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  if (!match) {
    throw new Error(`Invalid ISO date string: ${isoDate}`);
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const dt = new Date(Date.UTC(year, month - 1, day));
  if (
    dt.getUTCFullYear() !== year ||
    dt.getUTCMonth() !== month - 1 ||
    dt.getUTCDate() !== day
  ) {
    throw new Error(`Calendar date does not exist: ${isoDate}`);
  }
  return dt;
}

export function formatIsoDateUtc(date: Date): string {
  const year = date.getUTCFullYear();
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function addDaysUtc(date: Date, deltaDays: number): Date {
  const next = new Date(date.getTime());
  next.setUTCDate(next.getUTCDate() + deltaDays);
  return next;
}

export function diffDaysUtc(startDate: string, endDate: string): number {
  const start = parseIsoDateUtc(startDate);
  const end = parseIsoDateUtc(endDate);
  return Math.round((end.getTime() - start.getTime()) / 86_400_000);
}

export function validateCalendarRange(startDate: string, endDate: string): string | null {
  try {
    const start = parseIsoDateUtc(startDate);
    const end = parseIsoDateUtc(endDate);
    if (start.getTime() > end.getTime()) {
      return "Start date must be on or before end date.";
    }
    const span = Math.round((end.getTime() - start.getTime()) / 86_400_000);
    if (span > MAX_CALENDAR_RANGE_DAYS) {
      return `Date range cannot exceed ${MAX_CALENDAR_RANGE_DAYS} days.`;
    }
    return null;
  } catch (err) {
    return err instanceof Error ? err.message : "Invalid date range.";
  }
}

export function getYearDateRange(year: number): { startDate: string; endDate: string } {
  return {
    startDate: `${year}-01-01`,
    endDate: `${year}-12-31`,
  };
}

export function shiftCalendarPeriod(
  startDate: string,
  endDate: string,
  direction: -1 | 1,
): { startDate: string; endDate: string } {
  const startMatch = /^(\d{4})-01-01$/.exec(startDate);
  const endMatch = /^(\d{4})-12-31$/.exec(endDate);
  if (startMatch && endMatch && startMatch[1] === endMatch[1]) {
    const nextYear = Number(startMatch[1]) + direction;
    return getYearDateRange(nextYear);
  }
  const spanDays = Math.max(0, diffDaysUtc(startDate, endDate)) + 1;
  const start = parseIsoDateUtc(startDate);
  const end = parseIsoDateUtc(endDate);
  return {
    startDate: formatIsoDateUtc(addDaysUtc(start, direction * spanDays)),
    endDate: formatIsoDateUtc(addDaysUtc(end, direction * spanDays)),
  };
}

export function isDateWithinCoverage(isoDate: string, coverage?: ActivityCoverage): boolean {
  if (!coverage) {
    return false;
  }
  const providers = [coverage.github, coverage.leetcode];
  return providers.some((provider) => {
    if (!provider.connected || !provider.synced) {
      return false;
    }
    if (provider.coverage_start && provider.coverage_end) {
      return isoDate >= provider.coverage_start && isoDate <= provider.coverage_end;
    }
    return Boolean(provider.history_complete);
  });
}

export function getActivityCellColor(activityType: ActivityType, intensity: number): string {
  const level = Math.max(0, Math.min(4, Math.trunc(intensity)));
  if (activityType === "none" || level === 0) {
    return "var(--cal-none-0)";
  }
  const prefix =
    activityType === "github" ? "gh" : activityType === "leetcode" ? "lc" : "both";
  return `var(--cal-${prefix}-${level})`;
}

export function formatActivityTypeLabel(activityType: ActivityType): string {
  switch (activityType) {
    case "github":
      return "GitHub only";
    case "leetcode":
      return "LeetCode only";
    case "both":
      return "GitHub + LeetCode";
    case "none":
    default:
      return "No recorded activity";
  }
}

export function buildCalendarGrid(options: {
  startDate: string;
  endDate: string;
  days: ActivityDayItem[];
  timezone?: string;
  coverage?: ActivityCoverage;
}): CalendarGridModel {
  const { startDate, endDate, days, timezone = "UTC", coverage } = options;
  const start = parseIsoDateUtc(startDate);
  const end = parseIsoDateUtc(endDate);

  const byDate = new Map<string, ActivityDayItem>();
  for (const item of days) {
    byDate.set(item.date, item);
  }

  const gridStart = addDaysUtc(start, -start.getUTCDay());
  const gridEnd = addDaysUtc(end, 6 - end.getUTCDay());

  const weeks: CalendarCell[][] = [];
  const monthLabels: CalendarMonthLabel[] = [];
  const seenMonths = new Set<string>();
  let totalDays = 0;

  let cursor = new Date(gridStart.getTime());
  let currentWeek: CalendarCell[] = [];

  while (cursor.getTime() <= gridEnd.getTime()) {
    const iso = formatIsoDateUtc(cursor);
    const inRange = cursor.getTime() >= start.getTime() && cursor.getTime() <= end.getTime();
    if (inRange) {
      totalDays += 1;
      const monthKey = `${cursor.getUTCFullYear()}-${cursor.getUTCMonth()}`;
      if (!seenMonths.has(monthKey) && (cursor.getUTCDate() <= 7 || weeks.length === 0)) {
        seenMonths.add(monthKey);
        monthLabels.push({
          weekIndex: weeks.length,
          label: MONTH_NAMES[cursor.getUTCMonth()] ?? "",
        });
      }
    }

    const recorded = byDate.get(iso) ?? null;
    let coverageStatus: CalendarCellCoverageStatus = "outside_coverage";
    if (recorded) {
      coverageStatus = "recorded";
    } else if (inRange && isDateWithinCoverage(iso, coverage)) {
      coverageStatus = "no_recorded_activity";
    }

    currentWeek.push({
      date: iso,
      inRange,
      dayOfWeek: cursor.getUTCDay(),
      recorded,
      activityType: recorded ? recorded.activity_type : "none",
      intensity: recorded ? recorded.intensity : 0,
      githubCount: recorded ? recorded.github_count : 0,
      leetcodeCount: recorded ? recorded.leetcode_count : 0,
      totalActivity: recorded ? recorded.total_activity : 0,
      timezone: recorded ? recorded.timezone : timezone,
      coverageStatus,
    });

    if (currentWeek.length === 7) {
      weeks.push(currentWeek);
      currentWeek = [];
    }
    cursor = addDaysUtc(cursor, 1);
  }

  if (currentWeek.length > 0) {
    weeks.push(currentWeek);
  }

  // Deduplicate adjacent month labels if very close at week 0
  if (monthLabels.length >= 2 && monthLabels[1]!.weekIndex - monthLabels[0]!.weekIndex <= 1) {
    const firstIsPartialMonth = parseIsoDateUtc(startDate).getUTCDate() > 15;
    if (firstIsPartialMonth) {
      monthLabels.shift();
    }
  }

  return {
    weeks,
    monthLabels,
    startDate,
    endDate,
    totalDays,
  };
}
