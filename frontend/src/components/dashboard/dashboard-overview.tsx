"use client";

import { keepPreviousData } from "@tanstack/react-query";
import { Activity, Code2, GitBranch, Shield, Trophy } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";
import { ContributionCalendar } from "@/components/dashboard/contribution-calendar";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import { GitHubOverviewCard } from "@/components/dashboard/github-overview-card";
import { IntelligenceSummaryCard } from "@/components/dashboard/intelligence-summary-card";
import { LeetCodeOverviewCard } from "@/components/dashboard/leetcode-overview-card";
import { ProviderSyncStatus } from "@/components/dashboard/provider-sync-status";
import { StreakCard } from "@/components/dashboard/streak-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  useActivityStreaks,
  useActivitySummary,
  useUnifiedActivityCalendar,
} from "@/hooks/queries/activity-queries";
import { useDeveloperProfile, useSessionProfiles } from "@/hooks/queries/profile-queries";
import { useActiveSlug } from "@/hooks/use-active-slug";
import { useSession } from "@/hooks/use-session";
import { formatApiError } from "@/lib/api/errors";
import { getYearDateRange } from "@/lib/calendar/calendar-grid";
import { computeDashboardKpis } from "@/lib/calendar/dashboard-kpis";
import type { ActivityRangeParams } from "@/types/api/activity";

const ActivityBreakdown = dynamic(
  () =>
    import("@/components/dashboard/activity-breakdown").then((mod) => ({
      default: mod.ActivityBreakdown,
    })),
  {
    ssr: false,
    loading: () => (
      <article className="card">
        <h3>Activity breakdown</h3>
        <div className="skeleton-block" style={{ height: 190, marginTop: 14 }} />
      </article>
    ),
  },
);

const KPI_ICONS = {
  github: GitBranch,
  leetcode: Code2,
  streak: Trophy,
  activity: Activity,
} as const;

export function DashboardOverview() {
  const currentYear = new Date().getUTCFullYear();
  const availableYears = [currentYear, currentYear - 1, currentYear - 2];

  const { activeSlug, selectSlug: persistSlug } = useActiveSlug();
  const [slugInput, setSlugInput] = useState<string>("");
  const [prevActiveSlug, setPrevActiveSlug] = useState<string>("");
  const [showOnboarding, setShowOnboarding] = useState<boolean>(false);
  const [range, setRange] = useState<Required<ActivityRangeParams>>(() => {
    const { startDate, endDate } = getYearDateRange(currentYear);
    return { start_date: startDate, end_date: endDate };
  });

  if (activeSlug !== prevActiveSlug) {
    setPrevActiveSlug(activeSlug);
    setSlugInput(activeSlug);
  }

  const selectSlug = (slug: string) => {
    persistSlug(slug);
    setShowOnboarding(false);
  };

  const { session, status: sessionStatus } = useSession();
  const isSessionReady = sessionStatus === "ready" && Boolean(session);
  const sessionProfilesQuery = useSessionProfiles({ enabled: isSessionReady });
  const profileQuery = useDeveloperProfile(activeSlug, { enabled: isSessionReady });
  const hasProfile = Boolean(profileQuery.data);
  const resolvedSlug = profileQuery.data?.slug ?? null;
  const sessionProfiles = sessionProfilesQuery.data ?? [];

  const calendarQuery = useUnifiedActivityCalendar(resolvedSlug, range, {
    enabled: hasProfile,
    placeholderData: keepPreviousData,
  });
  const summaryQuery = useActivitySummary(resolvedSlug, range, { enabled: hasProfile });
  const streaksQuery = useActivityStreaks(resolvedSlug, { enabled: hasProfile });

  const kpis = computeDashboardKpis({
    profile: profileQuery.data,
    calendar: calendarQuery.data,
    streaks: streaksQuery.data,
  });

  const handleQuickSwitch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!slugInput.trim()) return;
    selectSlug(slugInput);
  };

  const profileNotFoundOrError = activeSlug && profileQuery.error ? formatApiError(profileQuery.error) : null;

  return (
    <div className="content">
      <div className="title">
        <div>
          <p className="eyebrow">YOUR DEVELOPER OVERVIEW</p>
          <h1>
            {profileQuery.data
              ? `Good to see you, ${profileQuery.data.display_name}`
              : "Good to see you"}
          </h1>
          <p>
            {profileQuery.data
              ? `Unified profile @${profileQuery.data.slug} · Timezone: ${profileQuery.data.timezone}`
              : "Connect your profiles to bring your GitHub and LeetCode activity together."}
          </p>
        </div>

        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          {session && session.masked_id && (
            <Link href="/settings" style={{ textDecoration: "none" }}>
              <Badge tone="violet">
                <Shield size={11} />
                {session.masked_id}
              </Badge>
            </Link>
          )}
          <form onSubmit={handleQuickSwitch} style={{ display: "flex", gap: 6 }}>
            <input
              value={slugInput}
              onChange={(e) => setSlugInput(e.target.value)}
              placeholder="Switch slug (e.g. amit)"
              aria-label="Developer slug switcher"
              style={{ width: 170 }}
            />
            <Button type="submit" variant="secondary">
              Load
            </Button>
          </form>

          <Button
            type="button"
            variant="primary"
            onClick={() => setShowOnboarding((prev) => !prev)}
          >
            {showOnboarding ? "Close form" : "+ Add profile"}
          </Button>
        </div>
      </div>

      {sessionProfiles.length > 0 && (
        <div
          className="surface-bar"
          aria-label="Session developer profiles"
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            flexWrap: "wrap",
            marginBottom: 14,
            padding: "8px 12px",
            borderRadius: "var(--radius)",
            border: "1px solid var(--border)",
            background: "var(--panel)",
          }}
        >
          <span className="eyebrow" style={{ marginRight: 4 }}>
            SESSION PROFILES ({sessionProfiles.length})
          </span>
          {sessionProfiles.map((item) => {
            const isActive = item.slug === resolvedSlug || item.slug === activeSlug;
            return (
              <Button
                key={item.id}
                type="button"
                variant={isActive ? "primary" : "outline"}
                onClick={() => selectSlug(item.slug)}
              >
                @{item.slug}
              </Button>
            );
          })}
        </div>
      )}

      {/* KPI Cards */}
      <section className="grid" aria-label="Dashboard summary metrics">
        {kpis.map((item) => {
          const Icon = KPI_ICONS[item.key];
          return (
            <article className="card" key={item.key}>
              <div className="card-top">
                <span>{item.title}</span>
                <Icon size={18} />
              </div>
              {profileQuery.isLoading && activeSlug ? (
                <div className="skeleton-block" style={{ height: 36, margin: "18px 0 4px" }} />
              ) : (
                <strong className="kpi-value">{item.value}</strong>
              )}
              <small>{item.detail}</small>
            </article>
          );
        })}
      </section>

      {(!activeSlug || profileNotFoundOrError || showOnboarding) && (
        <DashboardEmptyState
          onSelectSlug={selectSlug}
          initialSlugError={profileNotFoundOrError}
        />
      )}

      {profileQuery.data && (
        <>
          <section className="grid lower">
            <ContributionCalendar
              calendar={calendarQuery.data}
              isLoading={calendarQuery.isLoading}
              isFetching={calendarQuery.isFetching}
              error={calendarQuery.error ?? null}
              range={range}
              onRangeChange={setRange}
              availableYears={availableYears}
            />

            <div style={{ display: "grid", gap: 16 }}>
              <ActivityBreakdown
                summary={summaryQuery.data?.summary ?? calendarQuery.data?.summary}
                coverage={summaryQuery.data?.coverage ?? calendarQuery.data?.coverage}
                isLoading={summaryQuery.isLoading && calendarQuery.isLoading}
              />
              <StreakCard
                data={streaksQuery.data}
                isLoading={streaksQuery.isLoading}
                error={streaksQuery.error ?? null}
              />
            </div>
          </section>

          <section className="grid-two" aria-label="Provider overview cards">
            <GitHubOverviewCard
              username={profileQuery.data.github_profile?.username}
              connected={profileQuery.data.github_connected}
              range={range}
            />
            <LeetCodeOverviewCard
              username={profileQuery.data.leetcode_profile?.username}
              connected={profileQuery.data.leetcode_connected}
            />
          </section>

          <ProviderSyncStatus
            slug={profileQuery.data.slug}
            githubUsername={profileQuery.data.github_profile?.username}
            leetcodeUsername={profileQuery.data.leetcode_profile?.username}
            coverage={calendarQuery.data?.coverage ?? streaksQuery.data?.coverage}
            range={range}
          />

          <IntelligenceSummaryCard slug={profileQuery.data.slug} />
        </>
      )}
    </div>
  );
}
