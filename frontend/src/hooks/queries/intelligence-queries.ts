"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import type { QueryHookOptions } from "@/hooks/queries/profile-queries";
import type { ApiError } from "@/lib/api/errors";
import { queryKeys } from "@/lib/query/query-keys";
import {
  getDevelopmentProfile,
  getIntelligenceInsights,
} from "@/services/intelligence";
import type { AnalyticsRangeParams } from "@/types/api/analytics";
import type {
  DevelopmentProfileResponse,
  IntelligenceReportResponse,
} from "@/types/api/intelligence";

export function useIntelligenceInsights(
  slug: string | null | undefined,
  params?: AnalyticsRangeParams,
  options?: QueryHookOptions<IntelligenceReportResponse>,
): UseQueryResult<IntelligenceReportResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<IntelligenceReportResponse, ApiError>({
    queryKey: queryKeys.intelligence.insights(cleanSlug, params),
    queryFn: ({ signal }) => getIntelligenceInsights(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useDevelopmentProfile(
  slug: string | null | undefined,
  params?: AnalyticsRangeParams,
  options?: QueryHookOptions<DevelopmentProfileResponse>,
): UseQueryResult<DevelopmentProfileResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<DevelopmentProfileResponse, ApiError>({
    queryKey: queryKeys.intelligence.developmentProfile(cleanSlug, params),
    queryFn: ({ signal }) => getDevelopmentProfile(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}
