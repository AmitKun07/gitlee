"use client";

import { useMutation, useQueryClient, type UseMutationResult } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import { invalidateUnifiedActivity } from "@/lib/query/invalidation";
import { queryKeys } from "@/lib/query/query-keys";
import { rebuildActivity } from "@/services/activity";
import { triggerGitHubSync, triggerLeetCodeSync } from "@/services/sync";
import type { ActivityRebuildParams, ActivityRebuildResponse } from "@/types/api/activity";
import type { SyncGitHubOptions, SyncJob, SyncLeetCodeOptions } from "@/types/api/sync";

export interface TriggerGitHubSyncVariables {
  username: string;
  options?: SyncGitHubOptions;
}

export function useTriggerGitHubSync(): UseMutationResult<
  SyncJob,
  ApiError,
  TriggerGitHubSyncVariables
> {
  const queryClient = useQueryClient();
  return useMutation<SyncJob, ApiError, TriggerGitHubSyncVariables>({
    mutationFn: ({ username, options }) => triggerGitHubSync(username, options),
    onSuccess: (job) => {
      queryClient.setQueryData(queryKeys.sync.job(job.id), job);
    },
  });
}

export interface TriggerLeetCodeSyncVariables {
  username: string;
  options?: SyncLeetCodeOptions;
}

export function useTriggerLeetCodeSync(): UseMutationResult<
  SyncJob,
  ApiError,
  TriggerLeetCodeSyncVariables
> {
  const queryClient = useQueryClient();
  return useMutation<SyncJob, ApiError, TriggerLeetCodeSyncVariables>({
    mutationFn: ({ username, options }) => triggerLeetCodeSync(username, options),
    onSuccess: (job) => {
      queryClient.setQueryData(queryKeys.sync.job(job.id), job);
    },
  });
}

export interface RebuildActivityVariables {
  slug: string;
  params?: ActivityRebuildParams;
}

export function useRebuildActivity(): UseMutationResult<
  ActivityRebuildResponse,
  ApiError,
  RebuildActivityVariables
> {
  const queryClient = useQueryClient();
  return useMutation<ActivityRebuildResponse, ApiError, RebuildActivityVariables>({
    mutationFn: ({ slug, params }) => rebuildActivity(slug, params),
    onSuccess: async (result, variables) => {
      if (result.status === "completed") {
        await invalidateUnifiedActivity(queryClient, variables.slug);
      }
    },
  });
}
