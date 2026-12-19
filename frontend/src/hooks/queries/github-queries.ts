"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import type { QueryHookOptions } from "@/hooks/queries/profile-queries";
import { queryKeys } from "@/lib/query/query-keys";
import {
  getGitHubActivity,
  getGitHubContributions,
  getGitHubProfile,
} from "@/services/github";
import type {
  GitHubActivityParams,
  GitHubContributionsParams,
  GitHubContributionsResponse,
  GitHubProfile,
  GitHubRecentActivityResponse,
} from "@/types/api/github";

export function useGitHubProfile(
  username: string | null | undefined,
  options?: QueryHookOptions<GitHubProfile>,
): UseQueryResult<GitHubProfile, ApiError> {
  const cleanUsername = username?.trim() ?? "";
  return useQuery<GitHubProfile, ApiError>({
    queryKey: queryKeys.github.profile(cleanUsername),
    queryFn: ({ signal }) => getGitHubProfile(cleanUsername, { signal }),
    ...options,
    enabled: Boolean(cleanUsername) && (options?.enabled ?? true),
  });
}

export function useGitHubContributions(
  username: string | null | undefined,
  params?: GitHubContributionsParams,
  options?: QueryHookOptions<GitHubContributionsResponse>,
): UseQueryResult<GitHubContributionsResponse, ApiError> {
  const cleanUsername = username?.trim() ?? "";
  return useQuery<GitHubContributionsResponse, ApiError>({
    queryKey: queryKeys.github.contributions(cleanUsername, params),
    queryFn: ({ signal }) => getGitHubContributions(cleanUsername, params, { signal }),
    ...options,
    enabled: Boolean(cleanUsername) && (options?.enabled ?? true),
  });
}

export function useGitHubActivity(
  username: string | null | undefined,
  params?: GitHubActivityParams,
  options?: QueryHookOptions<GitHubRecentActivityResponse>,
): UseQueryResult<GitHubRecentActivityResponse, ApiError> {
  const cleanUsername = username?.trim() ?? "";
  return useQuery<GitHubRecentActivityResponse, ApiError>({
    queryKey: queryKeys.github.activity(cleanUsername, params),
    queryFn: ({ signal }) => getGitHubActivity(cleanUsername, params, { signal }),
    ...options,
    enabled: Boolean(cleanUsername) && (options?.enabled ?? true),
  });
}
