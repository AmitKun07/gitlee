import { apiClient } from "@/lib/api";
import { getSyncJobStatus, triggerGitHubSync } from "@/services/sync";
import type { RequestOptions } from "@/types/api/common";
import type {
  GitHubActivityParams,
  GitHubContributionsParams,
  GitHubContributionsResponse,
  GitHubProfile,
  GitHubRecentActivityResponse,
} from "@/types/api/github";

export type {
  GitHubActivityParams,
  GitHubCommitSummary,
  GitHubContributionDay,
  GitHubContributionsParams,
  GitHubContributionsResponse,
  GitHubEventItem,
  GitHubProfile,
  GitHubRecentActivityResponse,
} from "@/types/api/github";
export type { SyncGitHubOptions, SyncJob } from "@/types/api/sync";

export function getGitHubProfile(
  username: string,
  requestOptions?: RequestOptions,
): Promise<GitHubProfile> {
  return apiClient.get<GitHubProfile>(
    `/api/v1/github/${encodeURIComponent(username)}/profile`,
    requestOptions,
  );
}

export function getGitHubContributions(
  username: string,
  params?: GitHubContributionsParams,
  requestOptions?: RequestOptions,
): Promise<GitHubContributionsResponse> {
  return apiClient.get<GitHubContributionsResponse>(
    `/api/v1/github/${encodeURIComponent(username)}/contributions`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getGitHubActivity(
  username: string,
  limitOrParams: number | GitHubActivityParams = 30,
  requestOptions?: RequestOptions,
): Promise<GitHubRecentActivityResponse> {
  const limit =
    typeof limitOrParams === "number" ? limitOrParams : (limitOrParams.limit ?? 30);
  return apiClient.get<GitHubRecentActivityResponse>(
    `/api/v1/github/${encodeURIComponent(username)}/activity`,
    {
      ...requestOptions,
      params: { limit },
    },
  );
}

export { getSyncJobStatus, triggerGitHubSync };
