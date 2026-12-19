export interface GitHubProfile {
  id: string;
  username: string;
  display_name: string | null;
  avatar_url: string | null;
  bio: string | null;
  profile_url: string;
  public_repos: number;
  followers: number;
  following: number;
  last_synced_at: string | null;
}

export interface GitHubContributionDay {
  date: string;
  contribution_count: number;
  contribution_type: string;
}

export interface GitHubContributionsResponse {
  username: string;
  total_contributions: number;
  items: GitHubContributionDay[];
}

export interface GitHubContributionsParams {
  start_date?: string;
  end_date?: string;
}

export interface GitHubCommitSummary {
  sha: string;
  message: string;
  url: string | null;
  author_name: string | null;
}

export interface GitHubEventItem {
  event_id: string;
  event_type: string;
  repo_name: string;
  occurred_at: string;
  branch: string | null;
  commit_count: number;
  commits: GitHubCommitSummary[];
}

export interface GitHubRecentActivityResponse {
  username: string;
  total_events: number;
  items: GitHubEventItem[];
}

export interface GitHubActivityParams {
  limit?: number;
}
