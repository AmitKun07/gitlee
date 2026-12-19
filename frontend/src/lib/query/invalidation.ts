import type { QueryClient } from "@tanstack/react-query";
import { queryKeys } from "@/lib/query/query-keys";

export async function invalidateUnifiedActivity(
  queryClient: QueryClient,
  slug: string,
): Promise<void> {
  if (!slug.trim()) return;
  await queryClient.invalidateQueries({ queryKey: queryKeys.activity.forDeveloper(slug) });
}

export async function invalidateDeveloperProfile(
  queryClient: QueryClient,
  slug: string,
  lookups?: { githubUsername?: string | null; leetcodeUsername?: string | null },
): Promise<void> {
  const tasks: Array<Promise<void>> = [];
  if (slug.trim()) {
    tasks.push(queryClient.invalidateQueries({ queryKey: queryKeys.profiles.detail(slug) }));
  }
  if (lookups?.githubUsername?.trim()) {
    tasks.push(
      queryClient.invalidateQueries({
        queryKey: queryKeys.profiles.lookup("github", lookups.githubUsername),
      }),
    );
  }
  if (lookups?.leetcodeUsername?.trim()) {
    tasks.push(
      queryClient.invalidateQueries({
        queryKey: queryKeys.profiles.lookup("leetcode", lookups.leetcodeUsername),
      }),
    );
  }
  await Promise.all(tasks);
}

export async function invalidateGitHubQueries(
  queryClient: QueryClient,
  githubUsername: string,
  developerSlug?: string | null,
): Promise<void> {
  const tasks: Array<Promise<void>> = [];
  if (githubUsername.trim()) {
    tasks.push(
      queryClient.invalidateQueries({ queryKey: queryKeys.github.profile(githubUsername) }),
      queryClient.invalidateQueries({
        queryKey: queryKeys.github.contributionsBase(githubUsername),
      }),
      queryClient.invalidateQueries({ queryKey: queryKeys.github.activityBase(githubUsername) }),
      queryClient.invalidateQueries({
        queryKey: queryKeys.profiles.lookup("github", githubUsername),
      }),
    );
  }
  if (developerSlug?.trim()) {
    tasks.push(
      queryClient.invalidateQueries({ queryKey: queryKeys.profiles.detail(developerSlug) }),
      invalidateUnifiedActivity(queryClient, developerSlug),
    );
  }
  await Promise.all(tasks);
}

export async function invalidateLeetCodeQueries(
  queryClient: QueryClient,
  leetcodeUsername: string,
  developerSlug?: string | null,
): Promise<void> {
  const tasks: Array<Promise<void>> = [];
  if (leetcodeUsername.trim()) {
    tasks.push(
      queryClient.invalidateQueries({ queryKey: queryKeys.leetcode.profile(leetcodeUsername) }),
      queryClient.invalidateQueries({
        queryKey: queryKeys.leetcode.submissionsBase(leetcodeUsername),
      }),
      queryClient.invalidateQueries({
        queryKey: queryKeys.leetcode.statistics(leetcodeUsername),
      }),
      queryClient.invalidateQueries({
        queryKey: queryKeys.profiles.lookup("leetcode", leetcodeUsername),
      }),
    );
  }
  if (developerSlug?.trim()) {
    tasks.push(
      queryClient.invalidateQueries({ queryKey: queryKeys.profiles.detail(developerSlug) }),
      invalidateUnifiedActivity(queryClient, developerSlug),
    );
  }
  await Promise.all(tasks);
}
