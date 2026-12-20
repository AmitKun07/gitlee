"use client";

import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { ContributionCalendar } from "@/components/dashboard/contribution-calendar";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import { StreakCard } from "@/components/dashboard/streak-card";
import { Button } from "@/components/ui/button";
import { useRebuildActivity } from "@/hooks/mutations/sync-mutations";
import {
  useActivityStreaks,
  useUnifiedActivityCalendar,
} from "@/hooks/queries/activity-queries";
import { useDeveloperProfile } from "@/hooks/queries/profile-queries";
import { useActiveSlug } from "@/hooks/use-active-slug";
import { formatApiError } from "@/lib/api/errors";
import { getYearDateRange } from "@/lib/calendar/calendar-grid";
import type { ActivityRangeParams } from "@/types/api/activity";

export function ActivityWorkspace() {
  const currentYear = new Date().getUTCFullYear();
  const availableYears = [currentYear, currentYear - 1, currentYear - 2];

  const { activeSlug, selectSlug } = useActiveSlug();
  const [slugInput, setSlugInput] = useState("");
  const [prevSlug, setPrevSlug] = useState("");
  const [range, setRange] = useState<Required<ActivityRangeParams>>(() => {
    const { startDate, endDate } = getYearDateRange(currentYear);
    return { start_date: startDate, end_date: endDate };
  });

  if (activeSlug !== prevSlug) {
    setPrevSlug(activeSlug);
    setSlugInput(activeSlug);
  }

  const profileQuery = useDeveloperProfile(activeSlug);
  const resolvedSlug = profileQuery.data?.slug ?? null;
  const profileError = activeSlug && profileQuery.error ? formatApiError(profileQuery.error) : null;

  const calendarQuery = useUnifiedActivityCalendar(resolvedSlug, range, {
    enabled: Boolean(resolvedSlug),
  });
  const streaksQuery = useActivityStreaks(resolvedSlug, { enabled: Boolean(resolvedSlug) });
  const rebuildMutation = useRebuildActivity();

  return (
    <div className="content" style={{ display: "grid", gap: 14 }}>
      <div className="title">
        <div>
          <p className="eyebrow">DEVELOPER // UNIFIED ACTIVITY</p>
          <h1>Unified Contribution Calendar</h1>
          <p>
            Timezone-aware daily GitHub contributions and LeetCode submissions merged into one
            timeline.
          </p>
        </div>

        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (slugInput.trim()) selectSlug(slugInput);
            }}
            style={{ display: "flex", gap: 6 }}
          >
            <input
              value={slugInput}
              onChange={(e) => setSlugInput(e.target.value)}
              placeholder="Developer slug"
              aria-label="Developer slug"
              style={{ width: 160 }}
            />
            <Button type="submit" variant="secondary">
              Load
            </Button>
          </form>

          {resolvedSlug && (
            <Button
              variant="outline"
              loading={rebuildMutation.isPending}
              onClick={() =>
                rebuildMutation.mutate({
                  slug: resolvedSlug,
                  params: { start_date: range.start_date, end_date: range.end_date },
                })
              }
            >
              <RefreshCw size={13} />
              Rebuild Calendar
            </Button>
          )}
        </div>
      </div>

      {rebuildMutation.error && (
        <div className="alert-banner alert-error" role="alert">
          Failed to rebuild unified activity: {formatApiError(rebuildMutation.error)}
        </div>
      )}

      {(!activeSlug || profileError) && !profileQuery.isLoading && (
        <DashboardEmptyState onSelectSlug={selectSlug} initialSlugError={profileError} />
      )}

      {profileQuery.data && (
        <div style={{ display: "grid", gap: 14 }}>
          <ContributionCalendar
            calendar={calendarQuery.data}
            isLoading={calendarQuery.isLoading}
            isFetching={calendarQuery.isFetching}
            error={calendarQuery.error ?? null}
            range={range}
            onRangeChange={setRange}
            availableYears={availableYears}
          />
          <StreakCard
            data={streaksQuery.data}
            isLoading={streaksQuery.isLoading}
            error={streaksQuery.error ?? null}
          />
        </div>
      )}
    </div>
  );
}
