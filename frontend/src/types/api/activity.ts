import type { ActivityType } from "@/types/api/common";

export interface DeveloperIdentitySummary {
  slug: string;
  display_name: string;
  timezone: string;
}

export interface ActivityDateRange {
  start_date: string | null;
  end_date: string | null;
}

export interface ActivityDayItem {
  date: string;
  timezone: string;
  github_count: number;
  leetcode_count: number;
  total_activity: number;
  activity_type: ActivityType;
  intensity: number;
}

export interface ProviderCoverageItem {
  connected: boolean;
  synced: boolean;
  last_synced_at: string | null;
  coverage_start: string | null;
  coverage_end: string | null;
  history_complete: boolean | null;
  limitation: string | null;
}

export interface ActivityCoverage {
  github: ProviderCoverageItem;
  leetcode: ProviderCoverageItem;
}

export interface ActivitySummaryMetrics {
  github_total: number;
  leetcode_total: number;
  total_activity: number;
  active_days: number;
  github_only_days: number;
  leetcode_only_days: number;
  both_days: number;
  average_per_active_day: number;
  most_active_date: string | null;
  most_active_count: number;
}

export interface StreakSummaryMetrics {
  current_streak: number;
  longest_streak: number;
  github_longest_streak: number;
  leetcode_longest_streak: number;
  total_active_days: number;
  last_active_date: string | null;
  timezone: string;
  based_on_recorded_activity: boolean;
}

export interface UnifiedCalendarResponse {
  developer: DeveloperIdentitySummary;
  range: ActivityDateRange;
  summary: ActivitySummaryMetrics;
  days: ActivityDayItem[];
  coverage: ActivityCoverage;
}

export interface ActivitySummaryResponse {
  developer: DeveloperIdentitySummary;
  range: ActivityDateRange;
  summary: ActivitySummaryMetrics;
  streaks: StreakSummaryMetrics;
  coverage: ActivityCoverage;
}

export interface ActivityStreaksResponse {
  developer: DeveloperIdentitySummary;
  streaks: StreakSummaryMetrics;
  coverage: ActivityCoverage;
}

export interface ActivityRangeParams {
  start_date?: string;
  end_date?: string;
}

export interface ActivityRebuildParams {
  start_date?: string | null;
  end_date?: string | null;
  async_execution?: boolean;
}

export interface ActivityRebuildResponse {
  developer_slug: string;
  status: string;
  timezone: string;
  range: ActivityDateRange;
  days_updated: number;
  task_id: string | null;
  error: string | null;
}
