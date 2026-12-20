import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  buildCalendarGrid,
  formatActivityTypeLabel,
  getActivityCellColor,
  getYearDateRange,
  shiftCalendarPeriod,
  validateCalendarRange,
} from "@/lib/calendar/calendar-grid";
import { computeDashboardKpis } from "@/lib/calendar/dashboard-kpis";
import type { ActivityCoverage, ActivityDayItem, ActivityStreaksResponse, UnifiedCalendarResponse } from "@/types/api/activity";
import type { DeveloperProfile } from "@/types/api/profile";

function makeCoverage(overrides?: Partial<ActivityCoverage>): ActivityCoverage {
  return {
    github: {
      connected: true,
      synced: true,
      last_synced_at: "2026-12-19T10:00:00Z",
      coverage_start: "2026-12-01",
      coverage_end: "2026-12-31",
      history_complete: true,
      limitation: null,
      ...overrides?.github,
    },
    leetcode: {
      connected: true,
      synced: true,
      last_synced_at: "2026-12-19T10:05:00Z",
      coverage_start: "2026-12-18",
      coverage_end: "2026-12-19",
      history_complete: false,
      limitation: "LeetCode recentSubmissionList exposes ~20 recent submissions.",
      ...overrides?.leetcode,
    },
  };
}

describe("Unified calendar grid, platform colors, leap year, and coverage semantics", () => {
  it("maps backend activity states and intensity directly to theme color tokens", () => {
    assert.equal(getActivityCellColor("none", 0), "var(--cal-none-0)");
    assert.equal(getActivityCellColor("github", 1), "var(--cal-gh-1)");
    assert.equal(getActivityCellColor("github", 4), "var(--cal-gh-4)");
    assert.equal(getActivityCellColor("leetcode", 2), "var(--cal-lc-2)");
    assert.equal(getActivityCellColor("both", 3), "var(--cal-both-3)");
    assert.equal(formatActivityTypeLabel("both"), "GitHub + LeetCode");
    assert.equal(formatActivityTypeLabel("github"), "GitHub only");
    assert.equal(formatActivityTypeLabel("leetcode"), "LeetCode only");
    assert.equal(formatActivityTypeLabel("none"), "No recorded activity");
  });

  it("handles leap year 2024-02-29, month boundaries, and preserves backend activity_type/intensity", () => {
    const leapDays: ActivityDayItem[] = [
      {
        date: "2024-02-29",
        timezone: "Asia/Kolkata",
        github_count: 5,
        leetcode_count: 3,
        total_activity: 8,
        activity_type: "both",
        intensity: 3,
      },
      {
        date: "2024-03-01",
        timezone: "Asia/Kolkata",
        github_count: 0,
        leetcode_count: 2,
        total_activity: 2,
        activity_type: "leetcode",
        intensity: 1,
      },
    ];

    const grid = buildCalendarGrid({
      startDate: "2024-01-01",
      endDate: "2024-12-31",
      days: leapDays,
      timezone: "Asia/Kolkata",
      coverage: makeCoverage({
        github: {
          connected: true,
          synced: true,
          last_synced_at: null,
          coverage_start: "2024-01-01",
          coverage_end: "2024-12-31",
          history_complete: true,
          limitation: null,
        },
        leetcode: {
          connected: false,
          synced: false,
          last_synced_at: null,
          coverage_start: null,
          coverage_end: null,
          history_complete: false,
          limitation: null,
        },
      }),
    });

    const flatInRange = grid.weeks.flat().filter((cell) => cell.inRange);
    assert.equal(flatInRange.length, 366);
    assert.ok(grid.monthLabels.some((m) => m.label === "Feb"));
    assert.ok(grid.monthLabels.some((m) => m.label === "Mar"));

    const leapCell = flatInRange.find((c) => c.date === "2024-02-29");
    assert.ok(leapCell);
    assert.equal(leapCell.activityType, "both");
    assert.equal(leapCell.intensity, 3);
    assert.equal(leapCell.timezone, "Asia/Kolkata");
    assert.equal(leapCell.coverageStatus, "recorded");
  });

  it("distinguishes confirmed no-activity inside coverage from unconfirmed outside-coverage dates", () => {
    const grid = buildCalendarGrid({
      startDate: "2026-11-25",
      endDate: "2026-12-05",
      days: [
        {
          date: "2026-12-02",
          timezone: "UTC",
          github_count: 2,
          leetcode_count: 0,
          total_activity: 2,
          activity_type: "github",
          intensity: 1,
        },
      ],
      timezone: "UTC",
      coverage: makeCoverage(), // GitHub covered 2026-12-01..2026-12-31
    });

    const cells = grid.weeks.flat().filter((c) => c.inRange);
    const nov28 = cells.find((c) => c.date === "2026-11-28");
    const dec02 = cells.find((c) => c.date === "2026-12-02");
    const dec04 = cells.find((c) => c.date === "2026-12-04");

    assert.equal(nov28?.coverageStatus, "outside_coverage");
    assert.equal(dec02?.coverageStatus, "recorded");
    assert.equal(dec04?.coverageStatus, "no_recorded_activity");
  });

  it("validates calendar bounds and shifts periods cleanly", () => {
    assert.equal(validateCalendarRange("2026-12-20", "2026-12-01"), "Start date must be on or before end date.");
    assert.equal(
      validateCalendarRange("2024-01-01", "2026-12-31"),
      "Date range cannot exceed 731 days.",
    );
    assert.equal(validateCalendarRange("2026-01-01", "2026-12-31"), null);

    assert.deepEqual(shiftCalendarPeriod("2026-01-01", "2026-12-31", -1), getYearDateRange(2025));
    assert.deepEqual(shiftCalendarPeriod("2026-01-01", "2026-12-31", 1), getYearDateRange(2027));
  });
});

describe("Dashboard overview metrics and partial-provider handling", () => {
  it("computes accurate KPI values and gracefully degrades on missing providers or partial failures", () => {
    const emptyKpis = computeDashboardKpis({
      profile: undefined,
      calendar: undefined,
      streaks: undefined,
    });
    assert.deepEqual(
      emptyKpis.map((k) => k.value),
      ["—", "—", "—", "—"],
    );

    const profile: DeveloperProfile = {
      id: "dev-1",
      slug: "amit",
      display_name: "Amit Kumar",
      timezone: "Asia/Kolkata",
      avatar_url: null,
      bio: null,
      github_connected: true,
      leetcode_connected: true,
      github_profile: {
        id: "gh-1",
        username: "amit-gh",
        display_name: "Amit",
        avatar_url: null,
        bio: null,
        profile_url: "https://github.com/amit-gh",
        public_repos: 12,
        followers: 10,
        following: 4,
        last_synced_at: "2026-12-19T10:00:00Z",
      },
      leetcode_profile: {
        id: "lc-1",
        username: "amit-lc",
        display_name: "Amit",
        avatar_url: null,
        bio: null,
        country: "India",
        github_url: null,
        profile_url: "https://leetcode.com/u/amit-lc/",
        ranking: 1234,
        total_solved: 140,
        easy_solved: 60,
        medium_solved: 60,
        hard_solved: 20,
        accepted_submissions: 180,
        total_submissions: 220,
        acceptance_rate: 81.8,
        last_synced_at: "2026-12-19T10:05:00Z",
      },
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-19T10:05:00Z",
    };

    const calendar: UnifiedCalendarResponse = {
      developer: { slug: "amit", display_name: "Amit Kumar", timezone: "Asia/Kolkata" },
      range: { start_date: "2026-01-01", end_date: "2026-12-31" },
      summary: {
        github_total: 45,
        leetcode_total: 12,
        total_activity: 57,
        active_days: 15,
        github_only_days: 10,
        leetcode_only_days: 2,
        both_days: 3,
        average_per_active_day: 3.8,
        most_active_date: "2026-12-19",
        most_active_count: 9,
      },
      days: [],
      coverage: makeCoverage(),
    };

    const streaks: ActivityStreaksResponse = {
      developer: { slug: "amit", display_name: "Amit Kumar", timezone: "Asia/Kolkata" },
      streaks: {
        current_streak: 4,
        longest_streak: 9,
        github_longest_streak: 8,
        leetcode_longest_streak: 3,
        total_active_days: 15,
        last_active_date: "2026-12-19",
        timezone: "Asia/Kolkata",
        based_on_recorded_activity: true,
      },
      coverage: makeCoverage(),
    };

    const fullKpis = computeDashboardKpis({ profile, calendar, streaks });
    assert.deepEqual(
      fullKpis.map((k) => [k.key, k.value]),
      [
        ["github", "45"],
        ["leetcode", "140"],
        ["streak", "4d"],
        ["activity", "57"],
      ],
    );

    // Partial failure (streaks unavailable while profile & calendar succeeded)
    const partialKpis = computeDashboardKpis({ profile, calendar, streaks: undefined });
    assert.equal(partialKpis.find((k) => k.key === "github")?.value, "45");
    assert.equal(partialKpis.find((k) => k.key === "streak")?.value, "—");
  });
});
