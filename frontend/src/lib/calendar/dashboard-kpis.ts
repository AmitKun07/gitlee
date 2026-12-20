import type { ActivityStreaksResponse, UnifiedCalendarResponse } from "@/types/api/activity";
import type { DeveloperProfile } from "@/types/api/profile";

export interface DashboardKpiItem {
  title: string;
  value: string;
  detail: string;
  key: "github" | "leetcode" | "streak" | "activity";
}

export function computeDashboardKpis(options: {
  profile: DeveloperProfile | undefined;
  calendar: UnifiedCalendarResponse | undefined;
  streaks: ActivityStreaksResponse | undefined;
}): DashboardKpiItem[] {
  const { profile, calendar, streaks } = options;

  const ghValue =
    profile?.github_connected && calendar
      ? calendar.summary.github_total.toLocaleString()
      : "—";
  const ghDetail = !profile
    ? "No profile connected"
    : !profile.github_connected
      ? "Connect GitHub to see activity"
      : calendar?.coverage.github.synced
        ? `@${profile.github_profile?.username ?? ""} (${calendar.summary.github_only_days + calendar.summary.both_days} active days)`
        : "Connected · awaiting contribution sync";

  const lcSolved = profile?.leetcode_profile?.total_solved;
  const lcValue =
    profile?.leetcode_connected && lcSolved !== undefined ? lcSolved.toLocaleString() : "—";
  const lcDetail = !profile
    ? "No profile connected"
    : !profile.leetcode_connected
      ? "Connect LeetCode to see progress"
      : calendar
        ? `${calendar.summary.leetcode_total} synced submissions in range`
        : `@${profile.leetcode_profile?.username ?? ""}`;

  const streakValue = streaks ? `${streaks.streaks.current_streak}d` : "—";
  const streakDetail = streaks
    ? `Longest: ${streaks.streaks.longest_streak}d (${streaks.streaks.timezone})`
    : "No profile connected";

  const totalValue = calendar ? calendar.summary.total_activity.toLocaleString() : "—";
  const totalDetail = calendar
    ? `${calendar.summary.active_days} active days · avg ${calendar.summary.average_per_active_day.toFixed(1)}/day`
    : "Waiting for profile data";

  return [
    { key: "github", title: "GitHub contributions", value: ghValue, detail: ghDetail },
    { key: "leetcode", title: "LeetCode solved", value: lcValue, detail: lcDetail },
    { key: "streak", title: "Current streak", value: streakValue, detail: streakDetail },
    { key: "activity", title: "Recorded activity", value: totalValue, detail: totalDetail },
  ];
}
