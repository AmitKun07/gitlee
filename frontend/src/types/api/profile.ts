import type { GitHubProfile } from "@/types/api/github";
import type { LeetCodeProfile } from "@/types/api/leetcode";

export interface DeveloperProfile {
  id: string;
  slug: string;
  display_name: string;
  timezone: string;
  avatar_url: string | null;
  bio: string | null;
  github_connected: boolean;
  leetcode_connected: boolean;
  github_profile: GitHubProfile | null;
  leetcode_profile: LeetCodeProfile | null;
  created_at: string;
  updated_at: string;
}

export interface CreateDeveloperProfileInput {
  display_name: string;
  slug?: string;
  timezone?: string;
  avatar_url?: string | null;
  bio?: string | null;
}

export interface UpdateDeveloperProfileInput {
  display_name?: string;
  timezone?: string;
  avatar_url?: string | null;
  bio?: string | null;
}

export interface LinkProviderAccountInput {
  username: string;
}
