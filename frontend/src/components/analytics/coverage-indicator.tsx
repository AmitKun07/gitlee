"use client";

import type { ProviderCoverageItem } from "@/types/api/activity";

interface CoverageIndicatorProps {
  title: string;
  item: ProviderCoverageItem | undefined;
}

export function CoverageIndicator({ title, item }: CoverageIndicatorProps) {
  if (!item) {
    return (
      <div className="alert-banner">
        <strong>{title}:</strong> Coverage metadata unavailable.
      </div>
    );
  }

  const badgeText = !item.connected
    ? "Disconnected"
    : !item.synced
      ? "Not synced"
      : item.history_complete
        ? "Complete in synced range"
        : "Partial / Bounded";

  return (
    <div className={`alert-banner ${item.history_complete === false ? "alert-warn" : ""}`}>
      <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600 }}>
        <span>{title}</span>
        <span>{badgeText}</span>
      </div>
      <div className="muted" style={{ marginTop: 4, fontSize: 12 }}>
        Window:{" "}
        {item.coverage_start && item.coverage_end
          ? `${item.coverage_start} → ${item.coverage_end}`
          : "No persisted records in window"}
        {" · "}Last sync:{" "}
        {item.last_synced_at ? new Date(item.last_synced_at).toLocaleString() : "Never"}
      </div>
      {item.limitation && (
        <div className="muted" style={{ marginTop: 4, fontSize: 11 }}>
          {item.limitation}
        </div>
      )}
    </div>
  );
}
