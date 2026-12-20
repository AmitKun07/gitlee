export type GoalType =
  | "leetcode_problems_solved"
  | "leetcode_accepted_submissions"
  | "active_days"
  | "weekly_activity"
  | "github_contributions"
  | "consistent_weeks";

export type GoalStatus = "in_progress" | "completed" | "expired" | "insufficient_coverage";

export type AchievementCategory = "consistency" | "leetcode" | "github" | "combined";

export interface CreateGoalRequest {
  goal_type: GoalType;
  title: string;
  target_value: number;
  start_date: string;
  end_date: string;
}

export interface UpdateGoalRequest {
  title?: string;
  target_value?: number;
  start_date?: string;
  end_date?: string;
}

export interface GoalProgressResponse {
  id: string;
  developer_slug: string;
  goal_type: GoalType;
  title: string;
  target_value: number;
  current_value: number;
  progress_pct: number;
  start_date: string;
  end_date: string;
  status: GoalStatus;
  coverage_sufficient: boolean;
  data_quality: "complete" | "partial" | "unavailable";
  limitation: string | null;
  deadline_approaching: boolean;
  created_at: string;
  updated_at: string;
}

export interface AchievementItemResponse {
  id: string;
  achievement_code: string;
  title: string;
  description: string;
  category: AchievementCategory;
  metric_name: string;
  metric_value: number;
  threshold_value: number;
  earned_date: string;
  evidence: Record<string, unknown>;
  data_quality: string;
  coverage_note: string;
  newly_earned: boolean;
}

export interface ProgressNotificationItem {
  kind: "goal_completed" | "goal_deadline_approaching" | "achievement_earned";
  title: string;
  detail: string;
  related_id: string;
}

export interface GoalsAndProgressSummaryResponse {
  developer_slug: string;
  goals: GoalProgressResponse[];
  achievements: AchievementItemResponse[];
  notifications: ProgressNotificationItem[];
}
