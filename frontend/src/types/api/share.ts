export type ReportFormat = "json" | "csv" | "pdf";

export interface ShareVisibilityConfig {
  show_avatar: boolean;
  show_bio: boolean;
  show_github: boolean;
  show_leetcode: boolean;
  show_calendar: boolean;
  show_analytics: boolean;
  show_insights: boolean;
}

export interface PublishShareRequest {
  visible_sections: ShareVisibilityConfig;
}

export interface ShareSettingsResponse {
  developer_slug: string;
  share_token: string | null;
  public_path: string | null;
  is_active: boolean;
  visible_sections: ShareVisibilityConfig;
  published_at: string | null;
  revoked_at: string | null;
  privacy_notice: string;
}

export interface PublicGitHubSummary {
  username: string;
  profile_url: string;
  public_repos: number;
  followers: number;
  following: number;
  last_synced_at: string | null;
}

export interface PublicLeetCodeSummary {
  username: string;
  profile_url: string;
  ranking: number | null;
  total_solved: number;
  easy_solved: number;
  medium_solved: number;
  hard_solved: number;
  acceptance_rate: number | null;
  last_synced_at: string | null;
}

export interface PublicCalendarDay {
  date: string;
  github_count: number;
  leetcode_count: number;
  total_activity: number;
  activity_type: string;
  intensity: number;
}

export interface PublicCalendarSummary {
  start_date: string;
  end_date: string;
  total_activity: number;
  active_days: number;
  current_streak: number;
  longest_streak: number;
  days: PublicCalendarDay[];
}

export interface PublicAnalyticsSummary {
  github_total: number;
  leetcode_total: number;
  total_activity: number;
  active_days: number;
  active_day_ratio: number | null;
  average_per_active_day: number;
}

export interface PublicInsightItem {
  title: string;
  category: string;
  sentiment: string;
  summary: string;
}

export interface PublicCoverageNotice {
  github_connected: boolean;
  leetcode_connected: boolean;
  github_synced_at: string | null;
  leetcode_synced_at: string | null;
  notes: string[];
}

export interface PublicDeveloperProfileResponse {
  share_token: string;
  display_name: string;
  timezone: string;
  avatar_url: string | null;
  bio: string | null;
  published_sections: ShareVisibilityConfig;
  github: PublicGitHubSummary | null;
  leetcode: PublicLeetCodeSummary | null;
  calendar: PublicCalendarSummary | null;
  analytics: PublicAnalyticsSummary | null;
  insights: PublicInsightItem[];
  coverage: PublicCoverageNotice;
  generated_at: string;
  disclaimer: string;
}
