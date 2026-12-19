export interface LeetCodeProfile {
  id: string;
  username: string;
  display_name: string | null;
  avatar_url: string | null;
  bio: string | null;
  country: string | null;
  github_url: string | null;
  profile_url: string;
  ranking: number | null;
  total_solved: number;
  easy_solved: number;
  medium_solved: number;
  hard_solved: number;
  accepted_submissions: number | null;
  total_submissions: number | null;
  acceptance_rate: number | null;
  last_synced_at: string | null;
}

export interface LeetCodeSubmission {
  submission_id: string | null;
  problem_title: string;
  problem_slug: string | null;
  difficulty: string;
  status: string;
  language: string | null;
  submitted_at: string;
}

export interface LeetCodeSubmissionsResponse {
  username: string;
  total_submissions: number;
  limit: number;
  offset: number;
  items: LeetCodeSubmission[];
}

export interface LeetCodeSubmissionsParams {
  limit?: number;
  offset?: number;
  difficulty?: string;
  status?: string;
  start_date?: string;
  end_date?: string;
}

export interface LeetCodeStatistics {
  username: string;
  ranking: number | null;
  total_solved: number;
  easy_solved: number;
  medium_solved: number;
  hard_solved: number;
  accepted_submissions: number | null;
  total_submissions: number | null;
  acceptance_rate: number | null;
  last_synced_at: string | null;
}
