"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import type { QueryHookOptions } from "@/hooks/queries/profile-queries";
import { queryKeys } from "@/lib/query/query-keys";
import {
  getActivityCalendar,
  getActivityStreaks,
  getActivitySummary,
} from "@/services/activity";
import type {
  ActivityRangeParams,
  ActivityStreaksResponse,
  ActivitySummaryResponse,
  UnifiedCalendarResponse,
} from "@/types/api/activity";

export function useUnifiedActivityCalendar(
  slug: string | null | undefined,
  params?: ActivityRangeParams,
  options?: QueryHookOptions<UnifiedCalendarResponse>,
): UseQueryResult<UnifiedCalendarResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<UnifiedCalendarResponse, ApiError>({
    queryKey: queryKeys.activity.calendar(cleanSlug, params),
    queryFn: ({ signal }) => getActivityCalendar(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useActivitySummary(
  slug: string | null | undefined,
  params?: ActivityRangeParams,
  options?: QueryHookOptions<ActivitySummaryResponse>,
): UseQueryResult<ActivitySummaryResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<ActivitySummaryResponse, ApiError>({
    queryKey: queryKeys.activity.summary(cleanSlug, params),
    queryFn: ({ signal }) => getActivitySummary(cleanSlug, params, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useActivityStreaks(
  slug: string | null | undefined,
  options?: QueryHookOptions<ActivityStreaksResponse>,
): UseQueryResult<ActivityStreaksResponse, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<ActivityStreaksResponse, ApiError>({
    queryKey: queryKeys.activity.streaks(cleanSlug),
    queryFn: ({ signal }) => getActivityStreaks(cleanSlug, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}
