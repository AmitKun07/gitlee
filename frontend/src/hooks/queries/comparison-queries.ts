"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import type { QueryHookOptions } from "@/hooks/queries/profile-queries";
import type { ApiError } from "@/lib/api/errors";
import { isValidComparisonRequest } from "@/lib/comparison/helpers";
import { queryKeys } from "@/lib/query/query-keys";
import { compareDevelopers } from "@/services/comparison";
import type { ComparisonRequest, ComparisonResponse } from "@/types/api/comparison";

export function useCompareDevelopers(
  request: ComparisonRequest,
  options?: QueryHookOptions<ComparisonResponse>,
): UseQueryResult<ComparisonResponse, ApiError> {
  const normalizedRequest: ComparisonRequest = {
    developer_a: request.developer_a.trim().toLowerCase(),
    developer_b: request.developer_b.trim().toLowerCase(),
    mode: request.mode ?? "full",
    from_date: request.from_date ?? null,
    to_date: request.to_date ?? null,
  };
  const valid = isValidComparisonRequest(normalizedRequest);

  return useQuery<ComparisonResponse, ApiError>({
    queryKey: queryKeys.comparison.detail(normalizedRequest),
    queryFn: ({ signal }) => compareDevelopers(normalizedRequest, { signal }),
    ...options,
    enabled: valid && (options?.enabled ?? true),
  });
}
