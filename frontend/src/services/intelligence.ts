import { apiClient } from "@/lib/api";
import type { AnalyticsRangeParams } from "@/types/api/analytics";
import type { RequestOptions } from "@/types/api/common";
import type {
  DevelopmentProfileResponse,
  IntelligenceReportResponse,
} from "@/types/api/intelligence";

export type * from "@/types/api/intelligence";

export function getIntelligenceInsights(
  slug: string,
  params?: AnalyticsRangeParams,
  requestOptions?: RequestOptions,
): Promise<IntelligenceReportResponse> {
  return apiClient.get<IntelligenceReportResponse>(
    `/api/v1/intelligence/${encodeURIComponent(slug)}/insights`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}

export function getDevelopmentProfile(
  slug: string,
  params?: AnalyticsRangeParams,
  requestOptions?: RequestOptions,
): Promise<DevelopmentProfileResponse> {
  return apiClient.get<DevelopmentProfileResponse>(
    `/api/v1/intelligence/${encodeURIComponent(slug)}/development-profile`,
    {
      ...requestOptions,
      params: params ? { ...params } : undefined,
    },
  );
}
