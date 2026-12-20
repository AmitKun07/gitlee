import type { ActivityCoverage } from "@/types/api/activity";

export type ComparisonMode = "github" | "leetcode" | "full" | "activity";

export type MetricStatus =
  | "available"
  | "partial"
  | "unavailable"
  | "not_connected"
  | "insufficient_data";

export type ComparisonOutcome = "developer_a" | "developer_b" | "tie" | "not_comparable";

export interface ComparisonRequest {
  developer_a: string;
  developer_b: string;
  mode?: ComparisonMode;
  from_date?: string | null;
  to_date?: string | null;
}

export interface ComparisonPeriod {
  from_date: string;
  to_date: string;
}

export interface ComparedDeveloperInfo {
  slug: string;
  display_name: string;
  timezone: string;
  avatar_url: string | null;
  github_connected: boolean;
  github_username: string | null;
  github_last_synced_at: string | null;
  leetcode_connected: boolean;
  leetcode_username: string | null;
  leetcode_last_synced_at: string | null;
}

export interface ComparedDevelopersPair {
  developer_a: ComparedDeveloperInfo;
  developer_b: ComparedDeveloperInfo;
}

export interface ComparisonMetric {
  metric: string;
  label: string;
  developer_a_value: number | null;
  developer_b_value: number | null;
  difference: number | null;
  difference_percentage: number | null;
  unit: string;
  status: MetricStatus;
  outcome: ComparisonOutcome;
  higher_is_better: boolean;
  explanation: string | null;
}

export interface ComparisonTimeSeriesPoint {
  date: string;
  developer_a: number | null;
  developer_b: number | null;
}

export interface GitHubComparisonSection {
  metrics: ComparisonMetric[];
  contribution_series: ComparisonTimeSeriesPoint[];
  notes: string[];
}

export interface LeetCodeComparisonSection {
  metrics: ComparisonMetric[];
  submission_series: ComparisonTimeSeriesPoint[];
  notes: string[];
}

export interface UnifiedActivityComparisonSection {
  metrics: ComparisonMetric[];
  daily_activity_series: ComparisonTimeSeriesPoint[];
  notes: string[];
}

export interface ComparisonSections {
  github: GitHubComparisonSection | null;
  leetcode: LeetCodeComparisonSection | null;
  activity: UnifiedActivityComparisonSection | null;
}

export interface ComparisonDataCoverage {
  developer_a: ActivityCoverage;
  developer_b: ActivityCoverage;
  timezones_differ: boolean;
  timezone_alignment_note: string;
  coverage_warnings: string[];
}

export interface ComparisonResponse {
  comparison_id: string;
  mode: ComparisonMode;
  period: ComparisonPeriod;
  developers: ComparedDevelopersPair;
  sections: ComparisonSections;
  data_coverage: ComparisonDataCoverage;
  generated_at: string;
}
