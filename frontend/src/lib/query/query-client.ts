import { QueryClient } from "@tanstack/react-query";
import { isApiError, isRetryableApiError } from "@/lib/api/errors";

export const MAX_TRANSIENT_QUERY_RETRIES = 2;

export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (failureCount >= MAX_TRANSIENT_QUERY_RETRIES) {
    return false;
  }
  if (isApiError(error)) {
    return isRetryableApiError(error);
  }
  return false;
}

export function calculateRetryDelay(attemptIndex: number, error: unknown): number {
  if (isApiError(error) && error.retryAfterSeconds !== null) {
    return Math.min(Math.max(error.retryAfterSeconds * 1000, 250), 30_000);
  }
  return Math.min(1000 * 2 ** attemptIndex, 10_000);
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 60 * 1000,
        gcTime: 10 * 60 * 1000,
        retry: shouldRetryQuery,
        retryDelay: calculateRetryDelay,
        refetchOnWindowFocus: false,
        refetchOnReconnect: true,
      },
      mutations: {
        retry: false,
      },
    },
  });
}
