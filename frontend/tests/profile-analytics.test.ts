import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";
import { MutationObserver } from "@tanstack/react-query";
import { ApiError } from "@/lib/api/errors";
import {
  buildGitHubContributionSeries,
  buildIntensityDistribution,
  buildLeetCodeDifficultyData,
  buildLeetCodeSubmissionTrends,
  buildUnifiedPlatformSeries,
  buildWeekdayDistribution,
  getAnalyticsPresetRange,
} from "@/lib/analytics/transforms";
import { isValidIanaTimezone, profileEditSchema, providerUsernameSchema } from "@/lib/profile/validation";
import { createQueryClient, invalidateLeetCodeQueries, queryKeys } from "@/lib/query";
import { linkLeetCodeAccount, unlinkLeetCodeAccount } from "@/services/profiles";
import type { ActivityDayItem } from "@/types/api/activity";
import type { GitHubContributionDay } from "@/types/api/github";
import type { LeetCodeSubmission } from "@/types/api/leetcode";

const originalFetch = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = originalFetch;
});

describe("Profile validation schemas and linking/unlinking cache behavior", () => {
  it("validates display_name, IANA timezones, bio, and provider usernames", () => {
    assert.equal(isValidIanaTimezone("Asia/Kolkata"), true);
    assert.equal(isValidIanaTimezone("Invalid/Zone_999"), false);

    const validProfile = profileEditSchema.safeParse({
      display_name: "Amit Kumar",
      timezone: "Asia/Kolkata",
      bio: "Backend engineer",
    });
    assert.equal(validProfile.success, true);

    const invalidProfile = profileEditSchema.safeParse({
      display_name: "   ",
      timezone: "Not/ATimezone",
    });
    assert.equal(invalidProfile.success, false);
    if (!invalidProfile.success) {
      assert.equal(invalidProfile.error.issues.length, 2);
    }

    assert.equal(providerUsernameSchema.safeParse({ username: "octo cat" }).success, false);
    assert.equal(providerUsernameSchema.safeParse({ username: "neal_wu" }).success, true);
  });

  it("propagates 409 ownership conflicts on link and invalidates caches on unlink", async () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://mock.gitlee.local";
    globalThis.fetch = async (_, init) => {
      if (init?.method === "POST") {
        return new Response(
          JSON.stringify({ detail: "LeetCode account 'neal_wu' is already linked to another developer" }),
          { status: 409 },
        );
      }
      return new Response(
        JSON.stringify({
          id: "dev-1",
          slug: "amit",
          display_name: "Amit",
          timezone: "UTC",
          avatar_url: null,
          bio: null,
          github_connected: false,
          leetcode_connected: false,
          github_profile: null,
          leetcode_profile: null,
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-19T00:00:00Z",
        }),
        { status: 200 },
      );
    };

    const queryClient = createQueryClient();
    const linkObs = new MutationObserver(queryClient, {
      mutationFn: ({ slug, username }: { slug: string; username: string }) =>
        linkLeetCodeAccount(slug, username),
    });

    await assert.rejects(
      () => linkObs.mutate({ slug: "amit", username: "neal_wu" }),
      (err: unknown) => err instanceof ApiError && err.status === 409 && err.category === "conflict",
    );

    queryClient.setQueryData(queryKeys.leetcode.statistics("neal_wu"), { total_solved: 100 });
    queryClient.setQueryData(queryKeys.activity.streaks("amit"), { streaks: {} });
    const unlinkObs = new MutationObserver(queryClient, {
      mutationFn: (slug: string) => unlinkLeetCodeAccount(slug),
      onSuccess: async (updated) => {
        await invalidateLeetCodeQueries(queryClient, "neal_wu", updated.slug);
      },
    });
    const unlinked = await unlinkObs.mutate("amit");
    assert.equal(unlinked.leetcode_connected, false);
    assert.equal(
      queryClient.getQueryState(queryKeys.leetcode.statistics("neal_wu"))?.isInvalidated,
      true,
    );
    assert.equal(queryClient.getQueryState(queryKeys.activity.streaks("amit"))?.isInvalidated, true);
    queryClient.clear();
  });
});

describe("GitHub, LeetCode, and unified analytics data transforms", () => {
  it("computes analytics date range presets cleanly", () => {
    const ref = new Date(Date.UTC(2026, 11, 19));
    assert.deepEqual(getAnalyticsPresetRange("7d", ref), {
      start_date: "2026-12-13",
      end_date: "2026-12-19",
    });
    assert.deepEqual(getAnalyticsPresetRange("30d", ref), {
      start_date: "2026-11-20",
      end_date: "2026-12-19",
    });
  });

  it("filters GitHub contributions strictly on contribution_type='total' across granularities", () => {
    const items: GitHubContributionDay[] = [
      { date: "2026-12-14", contribution_count: 3, contribution_type: "total" },
      { date: "2026-12-14", contribution_count: 99, contribution_type: "PushEvent" },
      { date: "2026-12-16", contribution_count: 5, contribution_type: "total" },
      { date: "2026-12-22", contribution_count: 2, contribution_type: "total" },
    ];

    const daily = buildGitHubContributionSeries(items, "daily");
    assert.deepEqual(daily, [
      { bucket: "2026-12-14", contributions: 3 },
      { bucket: "2026-12-16", contributions: 5 },
      { bucket: "2026-12-22", contributions: 2 },
    ]);

    const weekly = buildGitHubContributionSeries(items, "weekly");
    assert.deepEqual(weekly, [
      { bucket: "2026-12-13", contributions: 8 },
      { bucket: "2026-12-20", contributions: 2 },
    ]);

    const monthly = buildGitHubContributionSeries(items, "monthly");
    assert.deepEqual(monthly, [{ bucket: "2026-12", contributions: 10 }]);
  });

  it("builds LeetCode difficulty distribution and submission trends without inventing difficulty", () => {
    const difficulty = buildLeetCodeDifficultyData({
      easy_solved: 50,
      medium_solved: 30,
      hard_solved: 10,
    });
    assert.deepEqual(
      difficulty.map((d) => [d.difficulty, d.solved]),
      [
        ["Easy", 50],
        ["Medium", 30],
        ["Hard", 10],
      ],
    );

    const submissions: LeetCodeSubmission[] = [
      {
        submission_id: "1",
        problem_title: "Two Sum",
        problem_slug: "two-sum",
        difficulty: "unknown",
        status: "Accepted",
        language: "python3",
        submitted_at: "2026-12-19T10:00:00Z",
      },
      {
        submission_id: "2",
        problem_title: "3Sum",
        problem_slug: "3sum",
        difficulty: "Medium",
        status: "Wrong Answer",
        language: "python3",
        submitted_at: "2026-12-19T11:00:00Z",
      },
    ];

    assert.equal(submissions[0]?.difficulty, "unknown");
    assert.deepEqual(buildLeetCodeSubmissionTrends(submissions, "daily"), [
      { bucket: "2026-12-19", accepted: 1, unsuccessful: 1, total: 2 },
    ]);
  });

  it("aggregates unified weekly/monthly series, weekday consistency, and intensity tiers", () => {
    const days: ActivityDayItem[] = [
      {
        date: "2026-12-13", // Sunday
        timezone: "Asia/Kolkata",
        github_count: 2,
        leetcode_count: 1,
        total_activity: 3,
        activity_type: "both",
        intensity: 2,
      },
      {
        date: "2026-12-14", // Monday
        timezone: "Asia/Kolkata",
        github_count: 0,
        leetcode_count: 0,
        total_activity: 0,
        activity_type: "none",
        intensity: 0,
      },
      {
        date: "2026-12-20", // Next Sunday
        timezone: "Asia/Kolkata",
        github_count: 11,
        leetcode_count: 0,
        total_activity: 11,
        activity_type: "github",
        intensity: 4,
      },
    ];

    assert.deepEqual(buildUnifiedPlatformSeries(days, "weekly"), [
      { bucket: "2026-12-13", github: 2, leetcode: 1, total: 3 },
      { bucket: "2026-12-20", github: 11, leetcode: 0, total: 11 },
    ]);

    const weekdays = buildWeekdayDistribution(days);
    assert.equal(weekdays[0]?.weekday, "Sun");
    assert.equal(weekdays[0]?.activeDays, 2);
    assert.equal(weekdays[0]?.totalActivity, 14);
    assert.equal(weekdays[1]?.activeDays, 0);

    const intensity = buildIntensityDistribution(days);
    assert.equal(intensity[0]?.days, 1);
    assert.equal(intensity[2]?.days, 1);
    assert.equal(intensity[4]?.days, 1);
  });
});
