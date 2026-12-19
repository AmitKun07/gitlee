import { apiClient } from "@/lib/api";
import { getSyncJobStatus, triggerLeetCodeSync } from "@/services/sync";
import type { RequestOptions } from "@/types/api/common";
import type {
  LeetCodeProfile,
  LeetCodeStatistics,
  LeetCodeSubmissionsParams,
  LeetCodeSubmissionsResponse,
} from "@/types/api/leetcode";

export type {
  LeetCodeProfile,
  LeetCodeStatistics,
  LeetCodeSubmission,
  LeetCodeSubmissionsParams,
  LeetCodeSubmissionsResponse,
} from "@/types/api/leetcode";
export type { LeetCodeSubmissionsParams as LeetCodeSubmissionsQueryParams };
export type { SyncJob, SyncLeetCodeOptions } from "@/types/api/sync";

export function getLeetCodeProfile(
  username: string,
  requestOptions?: RequestOptions,
): Promise<LeetCodeProfile> {
  return apiClient.get<LeetCodeProfile>(
    `/api/v1/leetcode/${encodeURIComponent(username)}/profile`,
    requestOptions,
  );
}

export function getLeetCodeSubmissions(
  username: string,
  params?: LeetCodeSubmissionsParams,
  requestOptions?: RequestOptions,
): Promise<LeetCodeSubmissionsResponse> {
  return apiClient.get<LeetCodeSubmissionsResponse>(
    `/api/v1/leetcode/${encodeURIComponent(username)}/submissions`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getLeetCodeStatistics(
  username: string,
  requestOptions?: RequestOptions,
): Promise<LeetCodeStatistics> {
  return apiClient.get<LeetCodeStatistics>(
    `/api/v1/leetcode/${encodeURIComponent(username)}/statistics`,
    requestOptions,
  );
}

export { getSyncJobStatus as getSyncStatus, triggerLeetCodeSync };
