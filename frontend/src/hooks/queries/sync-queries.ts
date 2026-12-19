"use client";

import { useEffect, useRef } from "react";
import {
  useQuery,
  useQueryClient,
  type QueryClient,
  type UseQueryResult,
} from "@tanstack/react-query";
import { type ApiError, isRetryableApiError } from "@/lib/api/errors";
import type { QueryHookOptions } from "@/hooks/queries/profile-queries";
import {
  invalidateGitHubQueries,
  invalidateLeetCodeQueries,
  invalidateUnifiedActivity,
} from "@/lib/query/invalidation";
import { queryKeys } from "@/lib/query/query-keys";
import { getSyncJobStatus } from "@/services/sync";
import { TERMINAL_SYNC_STATUSES, type SyncJob } from "@/types/api/sync";

export const DEFAULT_SYNC_POLL_INTERVAL_MS = 2000;

export function isTerminalSyncStatus(status: string | null | undefined): boolean {
  if (!status) return false;
  return TERMINAL_SYNC_STATUSES.has(status);
}

export function resolveSyncPollInterval(
  job: SyncJob | undefined,
  error: ApiError | null,
  intervalMs = DEFAULT_SYNC_POLL_INTERVAL_MS,
): number | false {
  if (error && !isRetryableApiError(error)) {
    return false;
  }
  if (job && isTerminalSyncStatus(job.status)) {
    return false;
  }
  return intervalMs;
}

export async function invalidateForCompletedSyncJob(
  queryClient: QueryClient,
  job: SyncJob,
  context?: {
    developerSlug?: string | null;
    githubUsername?: string | null;
    leetcodeUsername?: string | null;
  },
): Promise<void> {
  const provider = job.provider.toLowerCase();
  if (provider === "github") {
    await invalidateGitHubQueries(
      queryClient,
      context?.githubUsername ?? "",
      context?.developerSlug,
    );
    return;
  }
  if (provider === "leetcode") {
    await invalidateLeetCodeQueries(
      queryClient,
      context?.leetcodeUsername ?? "",
      context?.developerSlug,
    );
    return;
  }
  if (context?.developerSlug) {
    await invalidateUnifiedActivity(queryClient, context.developerSlug);
  }
}

export function useSyncJobStatus(
  jobId: string | null | undefined,
  options?: QueryHookOptions<SyncJob>,
): UseQueryResult<SyncJob, ApiError> {
  const cleanJobId = jobId?.trim() ?? "";
  return useQuery<SyncJob, ApiError>({
    queryKey: queryKeys.sync.job(cleanJobId),
    queryFn: ({ signal }) => getSyncJobStatus(cleanJobId, { signal }),
    staleTime: 0,
    ...options,
    enabled: Boolean(cleanJobId) && (options?.enabled ?? true),
  });
}

export interface UseSyncJobPollingOptions {
  jobId: string | null | undefined;
  developerSlug?: string | null;
  githubUsername?: string | null;
  leetcodeUsername?: string | null;
  pollIntervalMs?: number;
  enabled?: boolean;
  onSuccess?: (job: SyncJob) => void;
  onFailure?: (job: SyncJob) => void;
}

export interface UseSyncJobPollingResult {
  job: SyncJob | undefined;
  status: SyncJob["status"] | undefined;
  isPolling: boolean;
  isSucceeded: boolean;
  isFailed: boolean;
  isLoading: boolean;
  error: ApiError | null;
  refetch: UseQueryResult<SyncJob, ApiError>["refetch"];
}

export function useSyncJobPolling({
  jobId,
  developerSlug,
  githubUsername,
  leetcodeUsername,
  pollIntervalMs = DEFAULT_SYNC_POLL_INTERVAL_MS,
  enabled = true,
  onSuccess,
  onFailure,
}: UseSyncJobPollingOptions): UseSyncJobPollingResult {
  const queryClient = useQueryClient();
  const handledJobsRef = useRef<Set<string>>(new Set());
  const cleanJobId = jobId?.trim() ?? "";

  const query = useQuery<SyncJob, ApiError>({
    queryKey: queryKeys.sync.job(cleanJobId),
    queryFn: ({ signal }) => getSyncJobStatus(cleanJobId, { signal }),
    enabled: Boolean(cleanJobId) && enabled,
    staleTime: 0,
    refetchInterval: (q) =>
      resolveSyncPollInterval(q.state.data, q.state.error, pollIntervalMs),
    refetchIntervalInBackground: false,
  });

  const job = query.data;
  const status = job?.status;
  const isSucceeded = status === "succeeded";
  const isFailed = status === "failed";
  const isPolling =
    Boolean(cleanJobId) &&
    enabled &&
    !isTerminalSyncStatus(status) &&
    !(query.error && !isRetryableApiError(query.error)) &&
    (query.isPending || query.isFetching || !job);

  useEffect(() => {
    if (!job || !isTerminalSyncStatus(job.status)) {
      return;
    }
    const handledKey = `${job.id}:${job.status}`;
    if (handledJobsRef.current.has(handledKey)) {
      return;
    }
    handledJobsRef.current.add(handledKey);

    if (job.status === "succeeded") {
      void invalidateForCompletedSyncJob(queryClient, job, {
        developerSlug,
        githubUsername,
        leetcodeUsername,
      }).finally(() => {
        onSuccess?.(job);
      });
    } else if (job.status === "failed") {
      onFailure?.(job);
    }
  }, [
    developerSlug,
    githubUsername,
    job,
    leetcodeUsername,
    onFailure,
    onSuccess,
    queryClient,
  ]);

  return {
    job,
    status,
    isPolling,
    isSucceeded,
    isFailed,
    isLoading: query.isLoading,
    error: query.error ?? null,
    refetch: query.refetch,
  };
}
