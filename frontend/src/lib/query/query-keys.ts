import type { ActivityRangeParams } from "@/types/api/activity";
import type { AnalyticsRangeParams } from "@/types/api/analytics";
import type { PlatformProvider } from "@/types/api/common";
import type { ComparisonRequest } from "@/types/api/comparison";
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
    list: () => ["profiles", "list"] as const,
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

  comparison: {
    all: ["comparison"] as const,
    detail: (request: ComparisonRequest) =>
      [
        "comparison",
        "detail",
        normalizeId(request.developer_a),
        normalizeId(request.developer_b),
        normalizeId(request.mode ?? "full"),
        normalizeQueryParams({
          from_date: request.from_date ?? undefined,
          to_date: request.to_date ?? undefined,
        }),
      ] as const,
  },

  analytics: {
    all: ["analytics"] as const,
    forDeveloper: (slug: string) => ["analytics", normalizeId(slug)] as const,
    overview: (slug: string, params?: AnalyticsRangeParams) =>
      ["analytics", normalizeId(slug), "overview", normalizeQueryParams(params)] as const,
    trends: (slug: string, params?: AnalyticsRangeParams) =>
      ["analytics", normalizeId(slug), "trends", normalizeQueryParams(params)] as const,
    consistency: (slug: string, params?: AnalyticsRangeParams) =>
      ["analytics", normalizeId(slug), "consistency", normalizeQueryParams(params)] as const,
    github: (slug: string, params?: AnalyticsRangeParams) =>
      ["analytics", normalizeId(slug), "github", normalizeQueryParams(params)] as const,
    leetcode: (slug: string, params?: AnalyticsRangeParams) =>
      ["analytics", normalizeId(slug), "leetcode", normalizeQueryParams(params)] as const,
  },

  intelligence: {
    all: ["intelligence"] as const,
    forDeveloper: (slug: string) => ["intelligence", normalizeId(slug)] as const,
    insights: (slug: string, params?: AnalyticsRangeParams) =>
      ["intelligence", normalizeId(slug), "insights", normalizeQueryParams(params)] as const,
    developmentProfile: (slug: string, params?: AnalyticsRangeParams) =>
      [
        "intelligence",
        normalizeId(slug),
        "development-profile",
        normalizeQueryParams(params),
      ] as const,
  },

  ai: {
    all: ["ai"] as const,
    status: () => ["ai", "status"] as const,
    forDeveloper: (slug: string) => ["ai", "developer", normalizeId(slug)] as const,
    conversations: (slug: string) => ["ai", "developer", normalizeId(slug), "conversations"] as const,
    conversation: (slug: string, conversationId: string) =>
      ["ai", "developer", normalizeId(slug), "conversation", conversationId.trim()] as const,
  },

  sharing: {
    settings: (slug: string) => ["sharing", "settings", normalizeId(slug)] as const,
  },

  goals: {
    progress: (slug: string) => ["goals", "progress", normalizeId(slug)] as const,
  },
};
