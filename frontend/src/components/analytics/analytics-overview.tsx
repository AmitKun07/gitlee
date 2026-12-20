"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useState } from "react";
import { GitHubAnalytics } from "@/components/analytics/github-analytics";
import { LeetCodeAnalytics } from "@/components/analytics/leetcode-analytics";
import { UnifiedAnalytics } from "@/components/analytics/unified-analytics";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import {
  useActivityStreaks,
  useActivitySummary,
  useUnifiedActivityCalendar,
} from "@/hooks/queries/activity-queries";
import { useDeveloperProfile } from "@/hooks/queries/profile-queries";
import { useActiveSlug } from "@/hooks/use-active-slug";
import {
  getAnalyticsPresetRange,
  type AnalyticsPresetKey,
} from "@/lib/analytics/transforms";
import { formatApiError } from "@/lib/api/errors";
import { validateCalendarRange } from "@/lib/calendar/calendar-grid";
import type { ActivityRangeParams } from "@/types/api/activity";

type AnalyticsTab = "unified" | "github" | "leetcode" | "intelligence";

const IntelligencePanel = dynamic(
  () =>
    import("@/components/analytics/intelligence-panel").then((mod) => ({
      default: mod.IntelligencePanel,
    })),
  {
    ssr: false,
    loading: () => (
      <div className="card">
        <div className="skeleton-block" style={{ height: 220 }} />
      </div>
    ),
  },
);

const PRESET_LABELS: Array<{ key: Exclude<AnalyticsPresetKey, "custom">; label: string }> = [
  { key: "7d", label: "Last 7 days" },
  { key: "30d", label: "Last 30 days" },
  { key: "90d", label: "Last 90 days" },
  { key: "6m", label: "Last 6 months" },
  { key: "12m", label: "Last 12 months" },
];

export function AnalyticsOverview() {
  const { activeSlug, selectSlug } = useActiveSlug();
  const [slugInput, setSlugInput] = useState("");
  const [prevSlug, setPrevSlug] = useState("");
  const [tab, setTab] = useState<AnalyticsTab>("unified");
  const [preset, setPreset] = useState<AnalyticsPresetKey>("90d");
  const [range, setRange] = useState<Required<ActivityRangeParams>>(() =>
    getAnalyticsPresetRange("90d"),
  );
  const [draftStart, setDraftStart] = useState(range.start_date);
  const [draftEnd, setDraftEnd] = useState(range.end_date);
  const [rangeError, setRangeError] = useState<string | null>(null);

  if (activeSlug !== prevSlug) {
    setPrevSlug(activeSlug);
    setSlugInput(activeSlug);
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlTab = params.get("tab");
    if (
      urlTab === "github" ||
      urlTab === "leetcode" ||
      urlTab === "unified" ||
      urlTab === "intelligence"
    ) {
      setTab(urlTab);
    }
  }, []);

  const switchTab = (nextTab: AnalyticsTab) => {
    setTab(nextTab);
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      url.searchParams.set("tab", nextTab);
      window.history.replaceState({}, "", url.toString());
    }
  };

  const applyPreset = (key: Exclude<AnalyticsPresetKey, "custom">) => {
    const next = getAnalyticsPresetRange(key);
    setPreset(key);
    setRange(next);
    setDraftStart(next.start_date);
    setDraftEnd(next.end_date);
    setRangeError(null);
  };

  const applyCustomRange = (e: React.FormEvent) => {
    e.preventDefault();
    const validation = validateCalendarRange(draftStart, draftEnd);
    if (validation) {
      setRangeError(validation);
      return;
    }
    setRangeError(null);
    setPreset("custom");
    setRange({ start_date: draftStart, end_date: draftEnd });
  };

  const profileQuery = useDeveloperProfile(activeSlug);
  const hasProfile = Boolean(profileQuery.data);
  const resolvedSlug = profileQuery.data?.slug ?? null;

  const calendarQuery = useUnifiedActivityCalendar(resolvedSlug, range, { enabled: hasProfile });
  const summaryQuery = useActivitySummary(resolvedSlug, range, { enabled: hasProfile });
  const streaksQuery = useActivityStreaks(resolvedSlug, { enabled: hasProfile });

  const profileError = activeSlug && profileQuery.error ? formatApiError(profileQuery.error) : null;
  const coverage = calendarQuery.data?.coverage ?? summaryQuery.data?.coverage ?? streaksQuery.data?.coverage;

  return (
    <div className="content">
      <div className="title">
        <div>
          <p className="eyebrow">TRENDS & INSIGHTS</p>
          <h1>
            {profileQuery.data ? `Analytics · ${profileQuery.data.display_name}` : "Analytics"}
          </h1>
          <p>
            Deep-dive trends across GitHub contributions, LeetCode problem solving, and unified
            consistency.
          </p>
        </div>

        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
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
              placeholder="Developer slug (e.g. amit)"
              aria-label="Analytics developer slug"
              style={{ width: 170 }}
            />
            <button type="submit" className="btn-secondary">
              Load
            </button>
          </form>

          {profileQuery.data && (
            <Link
              href={`/profile?slug=${encodeURIComponent(profileQuery.data.slug)}`}
              style={{ textDecoration: "none" }}
            >
              <button type="button" className="btn-secondary">
                Edit profile
              </button>
            </Link>
          )}
        </div>
      </div>

      {profileQuery.isLoading && activeSlug && (
        <div className="skeleton-block" style={{ height: 220 }} />
      )}

      {(!activeSlug || profileError) && !profileQuery.isLoading && (
        <DashboardEmptyState onSelectSlug={selectSlug} initialSlugError={profileError} />
      )}

      {profileQuery.data && (
        <div style={{ display: "grid", gap: 16 }}>
          {/* Filter and sub-navigation bar */}
          <section className="card" aria-label="Analytics controls">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: 12,
              }}
            >
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }} role="tablist">
                {(
                  [
                    ["unified", "Unified overview"],
                    ["intelligence", "Intelligence & insights"],
                    ["github", "GitHub analytics"],
                    ["leetcode", "LeetCode analytics"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={tab === key}
                    className={tab === key ? undefined : "btn-secondary"}
                    onClick={() => switchTab(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {PRESET_LABELS.map((p) => (
                  <button
                    key={p.key}
                    type="button"
                    className={preset === p.key ? undefined : "btn-secondary"}
                    onClick={() => applyPreset(p.key)}
                    style={{ padding: "6px 10px", fontSize: 12 }}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <form
              onSubmit={applyCustomRange}
              style={{
                display: "flex",
                gap: 10,
                alignItems: "flex-end",
                flexWrap: "wrap",
                marginTop: 12,
                paddingTop: 12,
                borderTop: "1px solid var(--border)",
              }}
            >
              <label style={{ fontSize: 12 }}>
                <span>Start date</span>
                <input
                  type="date"
                  value={draftStart}
                  onChange={(e) => setDraftStart(e.target.value)}
                  style={{ padding: "6px 10px" }}
                />
              </label>
              <label style={{ fontSize: 12 }}>
                <span>End date</span>
                <input
                  type="date"
                  value={draftEnd}
                  onChange={(e) => setDraftEnd(e.target.value)}
                  style={{ padding: "6px 10px" }}
                />
              </label>
              <button type="submit" className="btn-secondary" style={{ padding: "7px 12px" }}>
                Apply custom range
              </button>
              <span className="muted" style={{ fontSize: 11 }}>
                Max span 731 days · Larger ranges only show persisted provider data.
              </span>
            </form>

            {rangeError && (
              <div className="alert-banner alert-warn" role="alert" style={{ marginTop: 10 }}>
                {rangeError}
              </div>
            )}
          </section>

          {tab === "unified" && (
            <UnifiedAnalytics
              calendar={calendarQuery.data}
              summary={summaryQuery.data}
              streaks={streaksQuery.data}
              isLoading={calendarQuery.isLoading || summaryQuery.isLoading}
              error={calendarQuery.error ?? summaryQuery.error ?? null}
            />
          )}

          {tab === "github" && (
            <GitHubAnalytics
              slug={profileQuery.data.slug}
              username={profileQuery.data.github_profile?.username}
              connected={profileQuery.data.github_connected}
              range={range}
              coverage={coverage?.github}
            />
          )}

          {tab === "leetcode" && (
            <LeetCodeAnalytics
              slug={profileQuery.data.slug}
              username={profileQuery.data.leetcode_profile?.username}
              connected={profileQuery.data.leetcode_connected}
              range={range}
              coverage={coverage?.leetcode}
            />
          )}

          {tab === "intelligence" && (
            <IntelligencePanel slug={profileQuery.data.slug} range={range} />
          )}
        </div>
      )}
    </div>
  );
}
