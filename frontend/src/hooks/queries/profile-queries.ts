"use client";

import { useQuery, type UseQueryOptions, type UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import { queryKeys } from "@/lib/query/query-keys";
import {
  getDeveloperProfile,
  listDeveloperProfiles,
  lookupDeveloperProfile,
} from "@/services/profiles";
import type { PlatformProvider } from "@/types/api/common";
import type { DeveloperProfile } from "@/types/api/profile";

export type QueryHookOptions<TData> = Omit<
  UseQueryOptions<TData, ApiError, TData>,
  "queryKey" | "queryFn"
>;

export function useSessionProfiles(
  options?: QueryHookOptions<DeveloperProfile[]>,
): UseQueryResult<DeveloperProfile[], ApiError> {
  return useQuery<DeveloperProfile[], ApiError>({
    queryKey: queryKeys.profiles.list(),
    queryFn: ({ signal }) => listDeveloperProfiles({ signal }),
    ...options,
  });
}

export function useDeveloperProfile(
  slug: string | null | undefined,
  options?: QueryHookOptions<DeveloperProfile>,
): UseQueryResult<DeveloperProfile, ApiError> {
  const cleanSlug = slug?.trim() ?? "";
  return useQuery<DeveloperProfile, ApiError>({
    queryKey: queryKeys.profiles.detail(cleanSlug),
    queryFn: ({ signal }) => getDeveloperProfile(cleanSlug, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useLookupDeveloper(
  provider: PlatformProvider | null | undefined,
  username: string | null | undefined,
  options?: QueryHookOptions<DeveloperProfile>,
): UseQueryResult<DeveloperProfile, ApiError> {
  const cleanUsername = username?.trim() ?? "";
  const validProvider = provider === "github" || provider === "leetcode";
  return useQuery<DeveloperProfile, ApiError>({
    queryKey: queryKeys.profiles.lookup(provider ?? "", cleanUsername),
    queryFn: ({ signal }) =>
      lookupDeveloperProfile(provider as PlatformProvider, cleanUsername, { signal }),
    ...options,
    enabled: validProvider && Boolean(cleanUsername) && (options?.enabled ?? true),
  });
}
