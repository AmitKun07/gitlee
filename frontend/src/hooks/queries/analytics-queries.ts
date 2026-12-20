"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import type { QueryHookOptions } from "@/hooks/queries/profile-queries";
import type { ApiError } from "@/lib/api/errors";
import { queryKeys } from "@/lib/query/query-keys";
import {
  getAnalyticsConsistency,
  getAnalyticsGitHub,
  getAnalyticsLeetCode,
  getAnalyticsOverview,
  getAnalyticsTrends,
} from "@/services/analytics";
import type {
  AnalyticsConsistencyResponse,
  AnalyticsGitHubResponse,
  AnalyticsLeetCodeResponse,
  AnalyticsOverviewResponse,
  AnalyticsRangeParams,
  AnalyticsTrendsResponse,
} from "@/types/api/analytics";

export function useAnalyticsOverview(
  slug: string | null | undefined,
  params?: AnalyticsRangeParams,
  options?: QueryHookOptions<AnalyticsOverviewResponse>,
): UseQueryResult<AnalyticsOverviewResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<AnalyticsOverviewResponse, ApiError>({
    queryKey: queryKeys.analytics.overview(cleanSlug, params),
    queryFn: ({ signal }) => getAnalyticsOverview(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useAnalyticsTrends(
  slug: string | null | undefined,
  params?: AnalyticsRangeParams,
  options?: QueryHookOptions<AnalyticsTrendsResponse>,
): UseQueryResult<AnalyticsTrendsResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<AnalyticsTrendsResponse, ApiError>({
    queryKey: queryKeys.analytics.trends(cleanSlug, params),
    queryFn: ({ signal }) => getAnalyticsTrends(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useAnalyticsConsistency(
  slug: string | null | undefined,
  params?: AnalyticsRangeParams,
  options?: QueryHookOptions<AnalyticsConsistencyResponse>,
): UseQueryResult<AnalyticsConsistencyResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<AnalyticsConsistencyResponse, ApiError>({
    queryKey: queryKeys.analytics.consistency(cleanSlug, params),
    queryFn: ({ signal }) => getAnalyticsConsistency(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useAnalyticsGitHub(
  slug: string | null | undefined,
  params?: AnalyticsRangeParams,
  options?: QueryHookOptions<AnalyticsGitHubResponse>,
): UseQueryResult<AnalyticsGitHubResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<AnalyticsGitHubResponse, ApiError>({
    queryKey: queryKeys.analytics.github(cleanSlug, params),
    queryFn: ({ signal }) => getAnalyticsGitHub(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useAnalyticsLeetCode(
  slug: string | null | undefined,
  params?: AnalyticsRangeParams,
  options?: QueryHookOptions<AnalyticsLeetCodeResponse>,
): UseQueryResult<AnalyticsLeetCodeResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<AnalyticsLeetCodeResponse, ApiError>({
    queryKey: queryKeys.analytics.leetcode(cleanSlug, params),
    queryFn: ({ signal }) => getAnalyticsLeetCode(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}
