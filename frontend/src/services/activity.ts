import { apiClient } from "@/lib/api";
import type { RequestOptions } from "@/types/api/common";
import type {
  ActivityRangeParams,
  ActivityRebuildParams,
  ActivityRebuildResponse,
  ActivityStreaksResponse,
  ActivitySummaryResponse,
  UnifiedCalendarResponse,
} from "@/types/api/activity";

export type {
  ActivityCoverage,
  ActivityDateRange,
  ActivityDayItem,
  ActivityRangeParams,
  ActivityRebuildParams,
  ActivityRebuildResponse,
  ActivityStreaksResponse,
  ActivitySummaryMetrics,
  ActivitySummaryResponse,
  DeveloperIdentitySummary,
  ProviderCoverageItem,
  StreakSummaryMetrics,
  UnifiedCalendarResponse,
} from "@/types/api/activity";
export type { ActivityType } from "@/types/api/common";

export function getActivityCalendar(
  slug: string,
  params?: ActivityRangeParams,
  requestOptions?: RequestOptions,
): Promise<UnifiedCalendarResponse> {
  return apiClient.get<UnifiedCalendarResponse>(
    `/api/v1/activity/${encodeURIComponent(slug)}/calendar`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getActivitySummary(
  slug: string,
  params?: ActivityRangeParams,
  requestOptions?: RequestOptions,
): Promise<ActivitySummaryResponse> {
  return apiClient.get<ActivitySummaryResponse>(
    `/api/v1/activity/${encodeURIComponent(slug)}/summary`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getActivityStreaks(
  slug: string,
  requestOptions?: RequestOptions,
): Promise<ActivityStreaksResponse> {
  return apiClient.get<ActivityStreaksResponse>(
    `/api/v1/activity/${encodeURIComponent(slug)}/streaks`,
    requestOptions,
  );
}

export function rebuildActivity(
  slug: string,
  params?: ActivityRebuildParams,
  requestOptions?: RequestOptions,
): Promise<ActivityRebuildResponse> {
  return apiClient.post<ActivityRebuildResponse, ActivityRebuildParams>(
    `/api/v1/activity/${encodeURIComponent(slug)}/rebuild`,
    params ?? {},
    requestOptions,
  );
}
