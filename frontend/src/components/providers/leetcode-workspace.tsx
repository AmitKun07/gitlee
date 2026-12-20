"use client";

import Link from "next/link";
import { useState } from "react";
import { LeetCodeAnalytics } from "@/components/analytics/leetcode-analytics";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useActivitySummary } from "@/hooks/queries/activity-queries";
import { useDeveloperProfile } from "@/hooks/queries/profile-queries";
import { useActiveSlug } from "@/hooks/use-active-slug";
import { getAnalyticsPresetRange } from "@/lib/analytics/transforms";
import { formatApiError } from "@/lib/api/errors";

export function LeetCodeWorkspace() {
  const { activeSlug, selectSlug } = useActiveSlug();
  const [slugInput, setSlugInput] = useState("");
  const [prevSlug, setPrevSlug] = useState("");
  const [range] = useState(() => getAnalyticsPresetRange("90d"));

  if (activeSlug !== prevSlug) {
    setPrevSlug(activeSlug);
    setSlugInput(activeSlug);
  }

  const profileQuery = useDeveloperProfile(activeSlug);
  const summaryQuery = useActivitySummary(profileQuery.data?.slug ?? null, range, {
    enabled: Boolean(profileQuery.data),
  });
  const profileError = activeSlug && profileQuery.error ? formatApiError(profileQuery.error) : null;

  return (
    <div className="content" style={{ display: "grid", gap: 14 }}>
      <div className="title">
        <div>
          <p className="eyebrow">DEVELOPER // LEETCODE</p>
          <h1>LeetCode Analytics</h1>
          <p>
            Solved problem counts, difficulty distribution, and bounded recent submission history.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (slugInput.trim()) selectSlug(slugInput);
          }}
          style={{ display: "flex", gap: 6, alignItems: "center" }}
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
          {profileQuery.data && (
            <Link href="/profile" style={{ textDecoration: "none" }}>
              <Badge tone="cyan">Profile Settings</Badge>
            </Link>
          )}
        </form>
      </div>

      {(!activeSlug || profileError) && !profileQuery.isLoading && (
        <DashboardEmptyState onSelectSlug={selectSlug} initialSlugError={profileError} />
      )}

      {profileQuery.data && (
        <LeetCodeAnalytics
          slug={profileQuery.data.slug}
          username={profileQuery.data.leetcode_profile?.username}
          connected={profileQuery.data.leetcode_connected}
          range={range}
          coverage={summaryQuery.data?.coverage.leetcode}
        />
      )}
    </div>
  );
}
