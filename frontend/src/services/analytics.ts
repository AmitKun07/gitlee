import { apiClient } from "@/lib/api";
import type {
  AnalyticsConsistencyResponse,
  AnalyticsGitHubResponse,
  AnalyticsLeetCodeResponse,
  AnalyticsOverviewResponse,
  AnalyticsRangeParams,
  AnalyticsTrendsResponse,
} from "@/types/api/analytics";
import type { RequestOptions } from "@/types/api/common";

export type * from "@/types/api/analytics";

export function getAnalyticsOverview(
  slug: string,
  params?: AnalyticsRangeParams,
  requestOptions?: RequestOptions,
): Promise<AnalyticsOverviewResponse> {
  return apiClient.get<AnalyticsOverviewResponse>(
    `/api/v1/analytics/${encodeURIComponent(slug)}/overview`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getAnalyticsTrends(
  slug: string,
  params?: AnalyticsRangeParams,
  requestOptions?: RequestOptions,
): Promise<AnalyticsTrendsResponse> {
  return apiClient.get<AnalyticsTrendsResponse>(
    `/api/v1/analytics/${encodeURIComponent(slug)}/trends`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getAnalyticsConsistency(
  slug: string,
  params?: AnalyticsRangeParams,
  requestOptions?: RequestOptions,
): Promise<AnalyticsConsistencyResponse> {
  return apiClient.get<AnalyticsConsistencyResponse>(
    `/api/v1/analytics/${encodeURIComponent(slug)}/consistency`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getAnalyticsGitHub(
  slug: string,
  params?: AnalyticsRangeParams,
  requestOptions?: RequestOptions,
): Promise<AnalyticsGitHubResponse> {
  return apiClient.get<AnalyticsGitHubResponse>(
    `/api/v1/analytics/${encodeURIComponent(slug)}/github`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getAnalyticsLeetCode(
  slug: string,
  params?: AnalyticsRangeParams,
  requestOptions?: RequestOptions,
): Promise<AnalyticsLeetCodeResponse> {
  return apiClient.get<AnalyticsLeetCodeResponse>(
    `/api/v1/analytics/${encodeURIComponent(slug)}/leetcode`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}
