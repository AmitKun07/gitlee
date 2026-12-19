"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import type { QueryHookOptions } from "@/hooks/queries/profile-queries";
import { queryKeys } from "@/lib/query/query-keys";
import {
  getLeetCodeProfile,
  getLeetCodeStatistics,
  getLeetCodeSubmissions,
} from "@/services/leetcode";
import type {
  LeetCodeProfile,
  LeetCodeStatistics,
  LeetCodeSubmissionsParams,
  LeetCodeSubmissionsResponse,
} from "@/types/api/leetcode";

export function useLeetCodeProfile(
  username: string | null | undefined,
  options?: QueryHookOptions<LeetCodeProfile>,
): UseQueryResult<LeetCodeProfile, ApiError> {
  const cleanUsername = username?.trim() ?? "";
  return useQuery<LeetCodeProfile, ApiError>({
    queryKey: queryKeys.leetcode.profile(cleanUsername),
    queryFn: ({ signal }) => getLeetCodeProfile(cleanUsername, { signal }),
    ...options,
    enabled: Boolean(cleanUsername) && (options?.enabled ?? true),
  });
}

export function useLeetCodeSubmissions(
  username: string | null | undefined,
  params?: LeetCodeSubmissionsParams,
  options?: QueryHookOptions<LeetCodeSubmissionsResponse>,
): UseQueryResult<LeetCodeSubmissionsResponse, ApiError> {
  const cleanUsername = username?.trim() ?? "";
  return useQuery<LeetCodeSubmissionsResponse, ApiError>({
    queryKey: queryKeys.leetcode.submissions(cleanUsername, params),
    queryFn: ({ signal }) => getLeetCodeSubmissions(cleanUsername, params, { signal }),
    ...options,
    enabled: Boolean(cleanUsername) && (options?.enabled ?? true),
  });
}

export function useLeetCodeStatistics(
  username: string | null | undefined,
  options?: QueryHookOptions<LeetCodeStatistics>,
): UseQueryResult<LeetCodeStatistics, ApiError> {
  const cleanUsername = username?.trim() ?? "";
  return useQuery<LeetCodeStatistics, ApiError>({
    queryKey: queryKeys.leetcode.statistics(cleanUsername),
    queryFn: ({ signal }) => getLeetCodeStatistics(cleanUsername, { signal }),
    ...options,
    enabled: Boolean(cleanUsername) && (options?.enabled ?? true),
  });
}
