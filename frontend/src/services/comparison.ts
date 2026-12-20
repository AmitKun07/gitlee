import { apiClient } from "@/lib/api";
import type { RequestOptions } from "@/types/api/common";
import type { ComparisonRequest, ComparisonResponse } from "@/types/api/comparison";

export type {
  ComparedDeveloperInfo,
  ComparedDevelopersPair,
  ComparisonDataCoverage,
  ComparisonMetric,
  ComparisonMode,
  ComparisonOutcome,
  ComparisonPeriod,
  ComparisonRequest,
  ComparisonResponse,
  ComparisonSections,
  ComparisonTimeSeriesPoint,
  GitHubComparisonSection,
  LeetCodeComparisonSection,
  MetricStatus,
  UnifiedActivityComparisonSection,
} from "@/types/api/comparison";

export function compareDevelopers(
  request: ComparisonRequest,
  requestOptions?: RequestOptions,
): Promise<ComparisonResponse> {
  return apiClient.post<ComparisonResponse, ComparisonRequest>(
    "/api/v1/compare",
    request,
    requestOptions,
  );
}
