"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import { Button } from "@/components/ui/button";
import { useDeveloperProfile } from "@/hooks/queries/profile-queries";
import { useActiveSlug } from "@/hooks/use-active-slug";
import {
  getAnalyticsPresetRange,
  type AnalyticsPresetKey,
} from "@/lib/analytics/transforms";
import { formatApiError } from "@/lib/api/errors";
import type { ActivityRangeParams } from "@/types/api/activity";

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

const PRESET_OPTIONS: Array<{ key: Exclude<AnalyticsPresetKey, "custom">; label: string }> = [
  { key: "30d", label: "30d" },
  { key: "90d", label: "90d" },
  { key: "6m", label: "6m" },
  { key: "12m", label: "12m" },
];

export function InsightsWorkspace() {
  const { activeSlug, selectSlug } = useActiveSlug();
  const [slugInput, setSlugInput] = useState("");
  const [prevSlug, setPrevSlug] = useState("");
  const [preset, setPreset] = useState<Exclude<AnalyticsPresetKey, "custom">>("90d");
  const [range, setRange] = useState<Required<ActivityRangeParams>>(() =>
    getAnalyticsPresetRange("90d"),
  );

  if (activeSlug !== prevSlug) {
    setPrevSlug(activeSlug);
    setSlugInput(activeSlug);
  }

  const profileQuery = useDeveloperProfile(activeSlug);
  const profileError = activeSlug && profileQuery.error ? formatApiError(profileQuery.error) : null;

  return (
    <div className="content" style={{ display: "grid", gap: 14 }}>
      <div className="title">
        <div>
          <p className="eyebrow">INTELLIGENCE // EVIDENCE ENGINE</p>
          <h1>Developer Insights</h1>
          <p>
            Rule-based pattern detection, independent development dimensions, and trend
            comparisons backed by Gitlee data.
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
              style={{ width: 150 }}
            />
            <Button type="submit" variant="secondary">
              Load
            </Button>
          </form>

          <div style={{ display: "flex", gap: 4 }}>
            {PRESET_OPTIONS.map((opt) => (
              <Button
                key={opt.key}
                variant={preset === opt.key ? "primary" : "secondary"}
                onClick={() => {
                  setPreset(opt.key);
                  setRange(getAnalyticsPresetRange(opt.key));
                }}
              >
                {opt.label}
              </Button>
            ))}
          </div>
        </div>
      </div>

      {(!activeSlug || profileError) && !profileQuery.isLoading && (
        <DashboardEmptyState onSelectSlug={selectSlug} initialSlugError={profileError} />
      )}

      {profileQuery.data && <IntelligencePanel slug={profileQuery.data.slug} range={range} />}
    </div>
  );
}
