import {
  addDaysUtc,
  formatIsoDateUtc,
  parseIsoDateUtc,
  WEEKDAY_LABELS,
} from "@/lib/calendar/calendar-grid";
import type { ActivityDayItem } from "@/types/api/activity";
import type { GitHubContributionDay } from "@/types/api/github";
import type { LeetCodeStatistics, LeetCodeSubmission } from "@/types/api/leetcode";

export type AnalyticsPresetKey = "7d" | "30d" | "90d" | "6m" | "12m" | "custom";
export type TrendGranularity = "daily" | "weekly" | "monthly";

export function getAnalyticsPresetRange(
  preset: Exclude<AnalyticsPresetKey, "custom">,
  referenceDateUtc?: Date,
): { start_date: string; end_date: string } {
  const ref = referenceDateUtc ?? new Date();
  const todayUtc = new Date(
    Date.UTC(ref.getUTCFullYear(), ref.getUTCMonth(), ref.getUTCDate()),
  );
  const daysBackMap: Record<Exclude<AnalyticsPresetKey, "custom">, number> = {
    "7d": 6,
    "30d": 29,
    "90d": 89,
    "6m": 179,
    "12m": 364,
  };
  const start = addDaysUtc(todayUtc, -daysBackMap[preset]);
  return {
    start_date: formatIsoDateUtc(start),
    end_date: formatIsoDateUtc(todayUtc),
  };
}

export function getWeekBucketStart(isoDate: string): string {
  const dt = parseIsoDateUtc(isoDate);
  const weekStart = addDaysUtc(dt, -dt.getUTCDay());
  return formatIsoDateUtc(weekStart);
}

export function getMonthBucket(isoDate: string): string {
  return isoDate.slice(0, 7);
}

export interface UnifiedTrendPoint {
  bucket: string;
  github: number;
  leetcode: number;
  total: number;
}

export function buildUnifiedPlatformSeries(
  days: ActivityDayItem[],
  granularity: TrendGranularity,
): UnifiedTrendPoint[] {
  const buckets = new Map<string, UnifiedTrendPoint>();
  const sorted = [...days].sort((a, b) => a.date.localeCompare(b.date));

  for (const item of sorted) {
    const key =
      granularity === "daily"
        ? item.date
        : granularity === "weekly"
          ? getWeekBucketStart(item.date)
          : getMonthBucket(item.date);

    const existing = buckets.get(key) ?? { bucket: key, github: 0, leetcode: 0, total: 0 };
    existing.github += item.github_count;
    existing.leetcode += item.leetcode_count;
    existing.total += item.total_activity;
    buckets.set(key, existing);
  }

  return Array.from(buckets.values());
}

export interface GitHubContributionPoint {
  bucket: string;
  contributions: number;
}

export function buildGitHubContributionSeries(
  items: GitHubContributionDay[],
  granularity: TrendGranularity,
): GitHubContributionPoint[] {
  const buckets = new Map<string, number>();
  const totalsOnly = items
    .filter((entry) => entry.contribution_type === "total")
    .sort((a, b) => a.date.localeCompare(b.date));

  for (const entry of totalsOnly) {
    const key =
      granularity === "daily"
        ? entry.date
        : granularity === "weekly"
          ? getWeekBucketStart(entry.date)
          : getMonthBucket(entry.date);
    buckets.set(key, (buckets.get(key) ?? 0) + entry.contribution_count);
  }

  return Array.from(buckets.entries()).map(([bucket, contributions]) => ({
    bucket,
    contributions,
  }));
}

export interface LeetCodeSubmissionTrendPoint {
  bucket: string;
  accepted: number;
  unsuccessful: number;
  total: number;
}

export function buildLeetCodeSubmissionTrends(
  submissions: LeetCodeSubmission[],
  granularity: TrendGranularity,
): LeetCodeSubmissionTrendPoint[] {
  const buckets = new Map<string, LeetCodeSubmissionTrendPoint>();
  const sorted = [...submissions].sort((a, b) => a.submitted_at.localeCompare(b.submitted_at));

  for (const sub of sorted) {
    const isoDate = sub.submitted_at.slice(0, 10);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(isoDate)) continue;
    const key =
      granularity === "daily"
        ? isoDate
        : granularity === "weekly"
          ? getWeekBucketStart(isoDate)
          : getMonthBucket(isoDate);
    const point = buckets.get(key) ?? { bucket: key, accepted: 0, unsuccessful: 0, total: 0 };
    if (sub.status.trim().toLowerCase() === "accepted") {
      point.accepted += 1;
    } else {
      point.unsuccessful += 1;
    }
    point.total += 1;
    buckets.set(key, point);
  }

  return Array.from(buckets.values());
}

export interface DifficultyDistributionSlice {
  difficulty: "Easy" | "Medium" | "Hard";
  solved: number;
  color: string;
}

export function buildLeetCodeDifficultyData(
  stats: Pick<LeetCodeStatistics, "easy_solved" | "medium_solved" | "hard_solved"> | undefined,
): DifficultyDistributionSlice[] {
  if (!stats) return [];
  return [
    { difficulty: "Easy", solved: stats.easy_solved, color: "#16a34a" },
    { difficulty: "Medium", solved: stats.medium_solved, color: "#d97706" },
    { difficulty: "Hard", solved: stats.hard_solved, color: "#dc2626" },
  ];
}

export interface WeekdayDistributionItem {
  weekday: string;
  activeDays: number;
  totalActivity: number;
}

export function buildWeekdayDistribution(days: ActivityDayItem[]): WeekdayDistributionItem[] {
  const counts = WEEKDAY_LABELS.map((label) => ({
    weekday: label,
    activeDays: 0,
    totalActivity: 0,
  }));

  for (const item of days) {
    const dow = parseIsoDateUtc(item.date).getUTCDay();
    const entry = counts[dow];
    if (!entry) continue;
    if (item.total_activity > 0) {
      entry.activeDays += 1;
      entry.totalActivity += item.total_activity;
    }
  }
  return counts;
}

export interface IntensityDistributionItem {
  label: string;
  intensity: number;
  days: number;
}

export function buildIntensityDistribution(days: ActivityDayItem[]): IntensityDistributionItem[] {
  const labels = ["0", "1 (1–2)", "2 (3–5)", "3 (6–10)", "4 (11+)"];
  const counts = [0, 0, 0, 0, 0];
  for (const item of days) {
    const level = Math.max(0, Math.min(4, Math.trunc(item.intensity)));
    counts[level] = (counts[level] ?? 0) + 1;
  }
  return labels.map((label, idx) => ({
    label,
    intensity: idx,
    days: counts[idx] ?? 0,
  }));
}
