"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import { queryKeys } from "@/lib/query/query-keys";
import {
  createGoal,
  deleteGoal,
  getDeveloperProgressSummary,
  updateGoal,
} from "@/services/goals";
import type {
  CreateGoalRequest,
  GoalProgressResponse,
  GoalsAndProgressSummaryResponse,
  UpdateGoalRequest,
} from "@/types/api/goals";

export function useGoalsProgress(slug: string | null | undefined) {
  const clean = slug?.trim().toLowerCase() || "";
  return useQuery<GoalsAndProgressSummaryResponse, ApiError>({
    queryKey: queryKeys.goals.progress(clean),
    queryFn: ({ signal }) => getDeveloperProgressSummary(clean, { signal }),
    enabled: Boolean(clean),
  });
}

export function useCreateGoalMutation(slug: string) {
  const qc = useQueryClient();
  const clean = slug.trim().toLowerCase();
  return useMutation<GoalProgressResponse, ApiError, CreateGoalRequest>({
    mutationFn: (payload) => createGoal(clean, payload),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.goals.progress(clean) });
    },
  });
}

export function useUpdateGoalMutation(slug: string) {
  const qc = useQueryClient();
  const clean = slug.trim().toLowerCase();
  return useMutation<
    GoalProgressResponse,
    ApiError,
    { goalId: string; payload: UpdateGoalRequest }
  >({
    mutationFn: ({ goalId, payload }) => updateGoal(clean, goalId, payload),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.goals.progress(clean) });
    },
  });
}

export function useDeleteGoalMutation(slug: string) {
  const qc = useQueryClient();
  const clean = slug.trim().toLowerCase();
  return useMutation<void, ApiError, string>({
    mutationFn: (goalId) => deleteGoal(clean, goalId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.goals.progress(clean) });
    },
  });
}
