import { apiClient } from "@/lib/api";
import type { RequestOptions } from "@/types/api/common";
import type {
  CreateGoalRequest,
  GoalProgressResponse,
  GoalsAndProgressSummaryResponse,
  UpdateGoalRequest,
} from "@/types/api/goals";

export type * from "@/types/api/goals";

export function getDeveloperProgressSummary(
  slug: string,
  requestOptions?: RequestOptions,
): Promise<GoalsAndProgressSummaryResponse> {
  return apiClient.get<GoalsAndProgressSummaryResponse>(
    `/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/progress`,
    requestOptions,
  );
}

export function createGoal(
  slug: string,
  payload: CreateGoalRequest,
  requestOptions?: RequestOptions,
): Promise<GoalProgressResponse> {
  return apiClient.post<GoalProgressResponse, CreateGoalRequest>(
    `/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/goals`,
    payload,
    requestOptions,
  );
}

export function updateGoal(
  slug: string,
  goalId: string,
  payload: UpdateGoalRequest,
  requestOptions?: RequestOptions,
): Promise<GoalProgressResponse> {
  return apiClient.patch<GoalProgressResponse, UpdateGoalRequest>(
    `/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/goals/${encodeURIComponent(goalId.trim())}`,
    payload,
    requestOptions,
  );
}

export function deleteGoal(
  slug: string,
  goalId: string,
  requestOptions?: RequestOptions,
): Promise<void> {
  return apiClient.delete<void>(
    `/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/goals/${encodeURIComponent(goalId.trim())}`,
    requestOptions,
  );
}
