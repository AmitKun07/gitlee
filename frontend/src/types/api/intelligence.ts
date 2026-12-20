import type { ActivityCoverage, DeveloperIdentitySummary } from "@/types/api/activity";
import type { AnalyticsPeriod } from "@/types/api/analytics";

export type InsightCategory =
  | "consistency"
  | "github_activity"
  | "leetcode_activity"
  | "problem_solving"
  | "development_trend"
  | "platform_balance"
  | "improvement";

export type InsightSentiment = "strength" | "observation" | "improvement";
export type InsightPriority = "high" | "medium" | "low";
export type DataQualityLevel = "high" | "partial" | "limited";
export type TrendDirection = "up" | "down" | "stable" | "insufficient_data";
export type DimensionStatus = "available" | "partial" | "unavailable" | "not_connected";

export interface InsightItem {
  id: string;
  title: string;
  category: InsightCategory;
  sentiment: InsightSentiment;
  priority: InsightPriority;
  description: string;
  evidence: Record<string, unknown>;
  period: string;
  data_quality: DataQualityLevel;
  recommended_action: string | null;
  confidence_note: string | null;
}

export interface TrendComparisonItem {
  metric: string;
  label: string;
  current_value: number | null;
  previous_value: number | null;
  delta: number | null;
  percentage_change: number | null;
  direction: TrendDirection;
  current_covered_days: number;
  previous_covered_days: number;
  comparable: boolean;
  note: string | null;
}

export interface DevelopmentDimension {
  key: string;
  label: string;
  status: DimensionStatus;
  summary: string;
  metrics: Record<string, string | number | null>;
  caveat: string | null;
}

export interface IntelligenceReportResponse {
  developer: DeveloperIdentitySummary;
  period: AnalyticsPeriod;
  coverage: ActivityCoverage;
  insights: InsightItem[];
  trend_comparisons: TrendComparisonItem[];
  limitations: string[];
  ai_ready_context: Record<string, unknown>;
  generated_at: string;
}

export interface DevelopmentProfileResponse {
  developer: DeveloperIdentitySummary;
  period: AnalyticsPeriod;
  coverage: ActivityCoverage;
  dimensions: DevelopmentDimension[];
  strengths: InsightItem[];
  improvements: InsightItem[];
  patterns: string[];
  limitations: string[];
  ai_ready_context: Record<string, unknown>;
  generated_at: string;
}
