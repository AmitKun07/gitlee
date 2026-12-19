import type { ActivityRangeParams } from "@/types/api/activity";
import type { PlatformProvider } from "@/types/api/common";
import type { GitHubActivityParams, GitHubContributionsParams } from "@/types/api/github";
import type { LeetCodeSubmissionsParams } from "@/types/api/leetcode";

function normalizeId(value: string): string {
  return value.trim().toLowerCase();
}

export function normalizeQueryParams<T extends object>(params?: T): Record<string, string | number | boolean> {
  if (!params) {
    return {};
  }
  const normalized: Record<string, string | number | boolean> = {};
  const entries = Object.entries(params as Record<string, unknown>).sort(([a], [b]) =>
    a.localeCompare(b),
  );
  for (const [key, value] of entries) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
      normalized[key] = value;
    }
  }
  return normalized;
}

export const queryKeys = {
  profiles: {
    all: ["profiles"] as const,
    details: () => ["profiles", "detail"] as const,
    detail: (slug: string) => ["profiles", "detail", normalizeId(slug)] as const,
    lookups: () => ["profiles", "lookup"] as const,
    lookup: (provider: PlatformProvider | string, username: string) =>
      ["profiles", "lookup", normalizeId(provider), normalizeId(username)] as const,
  },

  github: {
    all: ["github"] as const,
    profile: (username: string) => ["github", "profile", normalizeId(username)] as const,
    contributionsBase: (username: string) =>
      ["github", "contributions", normalizeId(username)] as const,
    contributions: (username: string, params?: GitHubContributionsParams) =>
      ["github", "contributions", normalizeId(username), normalizeQueryParams(params)] as const,
    activityBase: (username: string) => ["github", "activity", normalizeId(username)] as const,
    activity: (username: string, params?: GitHubActivityParams) =>
      ["github", "activity", normalizeId(username), normalizeQueryParams(params)] as const,
  },

  leetcode: {
    all: ["leetcode"] as const,
    profile: (username: string) => ["leetcode", "profile", normalizeId(username)] as const,
    submissionsBase: (username: string) =>
      ["leetcode", "submissions", normalizeId(username)] as const,
    submissions: (username: string, params?: LeetCodeSubmissionsParams) =>
      ["leetcode", "submissions", normalizeId(username), normalizeQueryParams(params)] as const,
    statistics: (username: string) => ["leetcode", "statistics", normalizeId(username)] as const,
  },

  activity: {
    all: ["activity"] as const,
    forDeveloper: (slug: string) => ["activity", normalizeId(slug)] as const,
    calendarBase: (slug: string) => ["activity", normalizeId(slug), "calendar"] as const,
    calendar: (slug: string, params?: ActivityRangeParams) =>
      ["activity", normalizeId(slug), "calendar", normalizeQueryParams(params)] as const,
    summaryBase: (slug: string) => ["activity", normalizeId(slug), "summary"] as const,
    summary: (slug: string, params?: ActivityRangeParams) =>
      ["activity", normalizeId(slug), "summary", normalizeQueryParams(params)] as const,
    streaks: (slug: string) => ["activity", normalizeId(slug), "streaks"] as const,
  },

  sync: {
    all: ["sync"] as const,
    job: (jobId: string) => ["sync", "job", jobId.trim()] as const,
  },
};
