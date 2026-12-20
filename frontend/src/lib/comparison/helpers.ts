import { getMonthBucket, getWeekBucketStart, type TrendGranularity } from "@/lib/analytics/transforms";
import { validateCalendarRange } from "@/lib/calendar/calendar-grid";
import { SLUG_REGEX } from "@/lib/profile/validation";
import type {
  ComparisonMetric,
  ComparisonMode,
  ComparisonRequest,
  ComparisonTimeSeriesPoint,
  MetricStatus,
} from "@/types/api/comparison";

export const VALID_COMPARISON_MODES: ReadonlySet<ComparisonMode> = new Set([
  "full",
  "github",
  "leetcode",
  "activity",
]);

export const COMPARISON_MODE_DESCRIPTIONS: Record<
  ComparisonMode,
  { label: string; description: string }
> = {
  full: {
    label: "Full Comparison",
    description:
      "Compare GitHub, LeetCode, and Unified Activity metrics side by side without collapsing them into an invented overall score.",
  },
  github: {
    label: "GitHub Only",
    description:
      "Compare linked GitHub repository metadata, followers, and recorded GraphQL contribution calendar totals.",
  },
  leetcode: {
    label: "LeetCode Only",
    description:
      "Compare unique problems solved by difficulty, ranking, acceptance rate, and bounded recent submissions.",
  },
  activity: {
    label: "Unified Activity",
    description:
      "Compare combined GitHub + LeetCode active days, platform overlap, daily averages, and local-timezone streaks.",
  },
};

export function validateComparisonRequest(request: ComparisonRequest): string | null {
  const devA = request.developer_a.trim().toLowerCase();
  const devB = request.developer_b.trim().toLowerCase();

  if (!devA || !SLUG_REGEX.test(devA)) {
    return "Select a valid first developer (Developer A).";
  }
  if (!devB || !SLUG_REGEX.test(devB)) {
    return "Select a valid second developer (Developer B).";
  }
  if (devA === devB) {
    return "Developer A and Developer B must be two different profiles.";
  }
  const mode = request.mode ?? "full";
  if (!VALID_COMPARISON_MODES.has(mode)) {
    return `Unsupported comparison mode '${mode}'.`;
  }
  if (request.from_date && request.to_date) {
    return validateCalendarRange(request.from_date, request.to_date);
  }
  return null;
}

export function isValidComparisonRequest(request: ComparisonRequest): boolean {
  return validateComparisonRequest(request) === null;
}

export function formatMetricStatusLabel(status: MetricStatus): string {
  switch (status) {
    case "available":
      return "Available";
    case "partial":
      return "Partial history";
    case "unavailable":
      return "Unavailable";
    case "not_connected":
      return "Not connected";
    case "insufficient_data":
      return "Insufficient data";
  }
}

export function formatMetricValue(
  value: number | null,
  unit: string,
  status: MetricStatus,
): string {
  if (value === null) {
    if (status === "not_connected") return "Not connected";
    if (status === "insufficient_data") return "Insufficient data";
    return "Unavailable";
  }
  if (unit === "rank") {
    return `#${value.toLocaleString()}`;
  }
  if (unit === "%") {
    return `${value.toFixed(1)}%`;
  }
  return Number.isInteger(value) ? value.toLocaleString() : value.toFixed(2);
}

export function formatMetricDifference(metric: ComparisonMetric): string {
  if (metric.difference === null) {
    return "Not comparable";
  }
  const sign = metric.difference > 0 ? "+" : "";
  const formattedDiff = Number.isInteger(metric.difference)
    ? metric.difference.toLocaleString()
    : metric.difference.toFixed(2);
  const pct =
    metric.difference_percentage !== null
      ? ` (${metric.difference_percentage > 0 ? "+" : ""}${metric.difference_percentage.toFixed(1)}%)`
      : "";
  return `${sign}${formattedDiff} ${metric.unit}${pct}`;
}

export function buildNeutralMetricSummaryText(
  metric: ComparisonMetric,
  nameA: string,
  nameB: string,
): string {
  if (metric.outcome === "not_comparable") {
    return `${metric.label}: cannot be compared (${formatMetricStatusLabel(metric.status).toLowerCase()}).`;
  }
  if (metric.outcome === "tie") {
    return `${metric.label}: ${nameA} and ${nameB} are tied at ${formatMetricValue(metric.developer_a_value, metric.unit, metric.status)}.`;
  }
  const higherName = metric.outcome === "developer_a" ? nameA : nameB;
  const qualifier = metric.status === "partial" ? " (based on partial/bounded history)" : "";
  if (metric.metric === "ranking") {
    return `${metric.label}: ${higherName} holds the higher standing (${formatMetricValue(metric.developer_a_value, metric.unit, metric.status)} vs ${formatMetricValue(metric.developer_b_value, metric.unit, metric.status)}).`;
  }
  return `${metric.label}: ${higherName} has the higher recorded value${qualifier}.`;
}

export function aggregateComparisonSeries(
  points: ComparisonTimeSeriesPoint[],
  granularity: TrendGranularity,
): ComparisonTimeSeriesPoint[] {
  if (granularity === "daily") {
    return points;
  }

  const buckets = new Map<
    string,
    { sumA: number; hasA: boolean; sumB: number; hasB: boolean }
  >();

  for (const pt of points) {
    const key =
      granularity === "weekly" ? getWeekBucketStart(pt.date) : getMonthBucket(pt.date);
    const agg = buckets.get(key) ?? { sumA: 0, hasA: false, sumB: 0, hasB: false };
    if (pt.developer_a !== null) {
      agg.sumA += pt.developer_a;
      agg.hasA = true;
    }
    if (pt.developer_b !== null) {
      agg.sumB += pt.developer_b;
      agg.hasB = true;
    }
    buckets.set(key, agg);
  }

  return Array.from(buckets.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([bucketDate, agg]) => ({
      date: bucketDate,
      developer_a: agg.hasA ? agg.sumA : null,
      developer_b: agg.hasB ? agg.sumB : null,
    }));
}

export interface DifficultyComparisonRow {
  difficulty: string;
  developerA: number | null;
  developerB: number | null;
}

export function buildLeetCodeDifficultyComparisonRows(
  metrics: ComparisonMetric[],
): DifficultyComparisonRow[] {
  const keys = [
    { key: "easy_solved", label: "Easy" },
    { key: "medium_solved", label: "Medium" },
    { key: "hard_solved", label: "Hard" },
  ] as const;

  return keys.map(({ key, label }) => {
    const m = metrics.find((item) => item.metric === key);
    return {
      difficulty: label,
      developerA: m?.developer_a_value ?? null,
      developerB: m?.developer_b_value ?? null,
    };
  });
}
