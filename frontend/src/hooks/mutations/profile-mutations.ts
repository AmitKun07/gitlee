"use client";

import { useMutation, useQueryClient, type UseMutationResult } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import {
  invalidateDeveloperProfile,
  invalidateGitHubQueries,
  invalidateLeetCodeQueries,
  invalidateUnifiedActivity,
} from "@/lib/query/invalidation";
import { queryKeys } from "@/lib/query/query-keys";
import {
  createDeveloperProfile,
  linkGitHubAccount,
  linkLeetCodeAccount,
  unlinkGitHubAccount,
  unlinkLeetCodeAccount,
  updateDeveloperProfile,
} from "@/services/profiles";
import type {
  CreateDeveloperProfileInput,
  DeveloperProfile,
  UpdateDeveloperProfileInput,
} from "@/types/api/profile";

export function useCreateDeveloperProfile(): UseMutationResult<
  DeveloperProfile,
  ApiError,
  CreateDeveloperProfileInput
> {
  const queryClient = useQueryClient();
  return useMutation<DeveloperProfile, ApiError, CreateDeveloperProfileInput>({
    mutationFn: (data) => createDeveloperProfile(data),
    onSuccess: async (created) => {
      queryClient.setQueryData(queryKeys.profiles.detail(created.slug), created);
      await invalidateDeveloperProfile(queryClient, created.slug);
    },
  });
}

export interface UpdateDeveloperProfileVariables {
  slug: string;
  data: UpdateDeveloperProfileInput;
}

export function useUpdateDeveloperProfile(): UseMutationResult<
  DeveloperProfile,
  ApiError,
  UpdateDeveloperProfileVariables
> {
  const queryClient = useQueryClient();
  return useMutation<DeveloperProfile, ApiError, UpdateDeveloperProfileVariables>({
    mutationFn: ({ slug, data }) => updateDeveloperProfile(slug, data),
    onSuccess: async (updated, variables) => {
      queryClient.setQueryData(queryKeys.profiles.detail(updated.slug), updated);
      await invalidateDeveloperProfile(queryClient, updated.slug, {
        githubUsername: updated.github_profile?.username,
        leetcodeUsername: updated.leetcode_profile?.username,
      });
      if (variables.data.timezone !== undefined) {
        await invalidateUnifiedActivity(queryClient, updated.slug);
      }
    },
  });
}

export interface LinkProviderVariables {
  slug: string;
  username: string;
}

export function useLinkGitHubAccount(): UseMutationResult<
  DeveloperProfile,
  ApiError,
  LinkProviderVariables
> {
  const queryClient = useQueryClient();
  return useMutation<DeveloperProfile, ApiError, LinkProviderVariables>({
    mutationFn: ({ slug, username }) => linkGitHubAccount(slug, username),
    onSuccess: async (updated, variables) => {
      queryClient.setQueryData(queryKeys.profiles.detail(updated.slug), updated);
      const ghUsername = updated.github_profile?.username ?? variables.username;
      await invalidateGitHubQueries(queryClient, ghUsername, updated.slug);
    },
  });
}

export function useUnlinkGitHubAccount(): UseMutationResult<DeveloperProfile, ApiError, string> {
  const queryClient = useQueryClient();
  return useMutation<DeveloperProfile, ApiError, string>({
    mutationFn: (slug) => unlinkGitHubAccount(slug),
    onSuccess: async (updated, slug) => {
      const previous = queryClient.getQueryData<DeveloperProfile>(queryKeys.profiles.detail(slug));
      const oldUsername = previous?.github_profile?.username ?? "";
      queryClient.setQueryData(queryKeys.profiles.detail(updated.slug), updated);
      await invalidateGitHubQueries(queryClient, oldUsername, updated.slug);
    },
  });
}

export function useLinkLeetCodeAccount(): UseMutationResult<
  DeveloperProfile,
  ApiError,
  LinkProviderVariables
> {
  const queryClient = useQueryClient();
  return useMutation<DeveloperProfile, ApiError, LinkProviderVariables>({
    mutationFn: ({ slug, username }) => linkLeetCodeAccount(slug, username),
    onSuccess: async (updated, variables) => {
      queryClient.setQueryData(queryKeys.profiles.detail(updated.slug), updated);
      const lcUsername = updated.leetcode_profile?.username ?? variables.username;
      await invalidateLeetCodeQueries(queryClient, lcUsername, updated.slug);
    },
  });
}

export function useUnlinkLeetCodeAccount(): UseMutationResult<DeveloperProfile, ApiError, string> {
  const queryClient = useQueryClient();
  return useMutation<DeveloperProfile, ApiError, string>({
    mutationFn: (slug) => unlinkLeetCodeAccount(slug),
    onSuccess: async (updated, slug) => {
      const previous = queryClient.getQueryData<DeveloperProfile>(queryKeys.profiles.detail(slug));
      const oldUsername = previous?.leetcode_profile?.username ?? "";
      queryClient.setQueryData(queryKeys.profiles.detail(updated.slug), updated);
      await invalidateLeetCodeQueries(queryClient, oldUsername, updated.slug);
    },
  });
}
