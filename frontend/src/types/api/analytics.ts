import type { ActivityCoverage, DeveloperIdentitySummary } from "@/types/api/activity";
import type { ActivityType } from "@/types/api/common";

export type MetricCategory = "activity" | "consistency" | "github" | "leetcode";
export type MetricInterpretation = "higher_is_better" | "lower_is_better" | "contextual";
export type AvailabilityStatus = "available" | "partial" | "unavailable" | "not_connected";

export interface AnalyticsRangeParams {
  from_date?: string;
  to_date?: string;
}

export interface AnalyticsPeriod {
  from_date: string;
  to_date: string;
  days: number;
  timezone: string;
}

export interface AnalyticsMetricDefinition {
  key: string;
  label: string;
  category: MetricCategory;
  formula: string;
  source: string;
  unit: string;
  coverage_requirement: string;
  missing_data_handling: string;
  interpretation: MetricInterpretation;
}

export interface DataAvailabilityItem {
  domain: string;
  available_source: string;
  status: AvailabilityStatus;
  historical_coverage: string;
  limitation: string | null;
}

export interface WeekdayDistributionItem {
  weekday: number;
  label: string;
  github_count: number;
  leetcode_count: number;
  total_activity: number;
  active_days: number;
}

export interface MonthlyDistributionItem {
  month: string;
  github_count: number;
  leetcode_count: number;
  total_activity: number;
  active_days: number;
}

export interface DailyTrendPoint {
  date: string;
  github_count: number;
  leetcode_count: number;
  total_activity: number;
  activity_type: ActivityType;
  intensity: number;
}

export interface WeeklyTrendPoint {
  week_start: string;
  week_end: string;
  github_count: number;
  leetcode_count: number;
  total_activity: number;
  active_days: number;
}

export interface ActivityGapItem {
  start_date: string;
  end_date: string;
  days: number;
}

export interface NamedCountItem {
  name: string;
  count: number;
  percentage: number;
}

export interface DevelopmentActivityMetrics {
  total_recorded_contributions: number;
  github_contributions: number;
  leetcode_submissions: number;
  active_days: number;
  inactive_days_within_coverage: number | null;
  observed_coverage_days: number;
  daily_average_over_coverage: number | null;
  average_per_active_day: number;
  weekly_average: number | null;
  monthly_average: number | null;
  most_active_day: string | null;
  most_active_day_count: number;
  most_active_month: string | null;
  most_active_month_count: number;
  github_only_days: number;
  leetcode_only_days: number;
  both_days: number;
}

export interface ConsistencyMetrics {
  current_streak: number;
  longest_streak: number;
  github_longest_streak: number;
  leetcode_longest_streak: number;
  observed_coverage_days: number;
  active_days_in_coverage: number;
  inactive_days_in_coverage: number | null;
  active_day_ratio: number | null;
  weekly_consistency_ratio: number | null;
  monthly_consistency_ratio: number | null;
  active_weeks: number;
  observed_weeks: number;
  consecutive_active_weeks: number;
  max_consecutive_active_weeks: number;
  active_months: number;
  observed_months: number;
  longest_inactivity_gap_days: number | null;
  gaps: ActivityGapItem[];
}

export interface GitHubAnalyticsDetail {
  connected: boolean;
  username: string | null;
  last_synced_at: string | null;
  contributions_available: boolean;
  total_contributions: number | null;
  active_contribution_days: number | null;
  average_daily_contributions: number | null;
  public_repos: number | null;
  followers: number | null;
  following: number | null;
  recent_events_count: number;
  event_type_distribution: NamedCountItem[];
  repository_distribution: NamedCountItem[];
  language_distribution_available: boolean;
  language_distribution_note: string;
  weekly_contributions: WeeklyTrendPoint[];
  limitations: string[];
}

export interface LeetCodeAnalyticsDetail {
  connected: boolean;
  username: string | null;
  last_synced_at: string | null;
  ranking: number | null;
  total_solved: number | null;
  easy_solved: number | null;
  medium_solved: number | null;
  hard_solved: number | null;
  provider_accepted_submissions: number | null;
  provider_total_submissions: number | null;
  provider_acceptance_rate: number | null;
  recorded_submissions_in_range: number;
  recorded_accepted_in_range: number;
  recorded_acceptance_rate_in_range: number | null;
  active_submission_days: number;
  submissions_per_active_day: number;
  difficulty_solved_distribution: NamedCountItem[];
  recorded_status_distribution: NamedCountItem[];
  recorded_language_distribution: NamedCountItem[];
  weekly_submissions: WeeklyTrendPoint[];
  limitations: string[];
}

export interface AnalyticsOverviewResponse {
  developer: DeveloperIdentitySummary;
  period: AnalyticsPeriod;
  coverage: ActivityCoverage;
  data_availability: DataAvailabilityItem[];
  activity: DevelopmentActivityMetrics;
  consistency: ConsistencyMetrics;
  weekday_distribution: WeekdayDistributionItem[];
  monthly_distribution: MonthlyDistributionItem[];
  github: GitHubAnalyticsDetail;
  leetcode: LeetCodeAnalyticsDetail;
  metric_definitions: AnalyticsMetricDefinition[];
  generated_at: string;
}

export interface AnalyticsTrendsResponse {
  developer: DeveloperIdentitySummary;
  period: AnalyticsPeriod;
  coverage: ActivityCoverage;
  daily_trend: DailyTrendPoint[];
  weekly_trend: WeeklyTrendPoint[];
  monthly_trend: MonthlyDistributionItem[];
  weekday_distribution: WeekdayDistributionItem[];
  generated_at: string;
}

export interface AnalyticsConsistencyResponse {
  developer: DeveloperIdentitySummary;
  period: AnalyticsPeriod;
  coverage: ActivityCoverage;
  consistency: ConsistencyMetrics;
  weekly_trend: WeeklyTrendPoint[];
  monthly_trend: MonthlyDistributionItem[];
  metric_definitions: AnalyticsMetricDefinition[];
  generated_at: string;
}

export interface AnalyticsGitHubResponse {
  developer: DeveloperIdentitySummary;
  period: AnalyticsPeriod;
  coverage: ActivityCoverage;
  github: GitHubAnalyticsDetail;
  metric_definitions: AnalyticsMetricDefinition[];
  generated_at: string;
}

export interface AnalyticsLeetCodeResponse {
  developer: DeveloperIdentitySummary;
  period: AnalyticsPeriod;
  coverage: ActivityCoverage;
  leetcode: LeetCodeAnalyticsDetail;
  metric_definitions: AnalyticsMetricDefinition[];
  generated_at: string;
}
