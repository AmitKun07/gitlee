import { apiClient, type QueryParams } from "@/lib/api";
import type { RequestOptions } from "@/types/api/common";
import type {
  SyncGitHubOptions,
  SyncJob,
  SyncLeetCodeOptions,
} from "@/types/api/sync";

export type { SyncGitHubOptions, SyncJob, SyncJobStatus, SyncLeetCodeOptions } from "@/types/api/sync";

export function triggerGitHubSync(
  username: string,
  options?: SyncGitHubOptions,
  requestOptions?: RequestOptions,
): Promise<SyncJob> {
  return apiClient.post<SyncJob, SyncGitHubOptions>(
    `/api/v1/sync/github/${encodeURIComponent(username)}`,
    options ?? {},
    requestOptions,
  );
}

export function triggerLeetCodeSync(
  username: string,
  options?: SyncLeetCodeOptions,
  requestOptions?: RequestOptions,
): Promise<SyncJob> {
  return apiClient.post<SyncJob, SyncLeetCodeOptions>(
    `/api/v1/sync/leetcode/${encodeURIComponent(username)}`,
    options ?? {},
    requestOptions,
  );
}

export function getSyncJobStatus(jobId: string, requestOptions?: RequestOptions): Promise<SyncJob> {
  return apiClient.get<SyncJob>(`/api/v1/sync/${encodeURIComponent(jobId)}`, requestOptions);
}

export function toQueryParams(record?: Record<string, string | number | boolean | null | undefined>): QueryParams | undefined {
  if (!record) return undefined;
  return { ...record };
}
