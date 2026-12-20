"use client";

import { Check, Copy, Download, ExternalLink, RefreshCw, Share2, ShieldAlert, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTop } from "@/components/ui/card";
import {
  usePublishShareMutation,
  useRegenerateShareMutation,
  useRevokeShareMutation,
  useShareSettings,
} from "@/hooks/queries/share-queries";
import { formatApiError } from "@/lib/api/errors";
import { getSessionExportUrl } from "@/services/share";
import type { ReportFormat, ShareVisibilityConfig } from "@/types/api/share";

const DEFAULT_VISIBILITY: ShareVisibilityConfig = {
  show_avatar: false,
  show_bio: false,
  show_github: true,
  show_leetcode: true,
  show_calendar: true,
  show_analytics: false,
  show_insights: false,
};

const VISIBILITY_LABELS: Array<{ key: keyof ShareVisibilityConfig; label: string; hint: string }> = [
  { key: "show_github", label: "GitHub stats", hint: "Username, public repos, followers & profile link" },
  { key: "show_leetcode", label: "LeetCode stats", hint: "Solved counts by difficulty & ranking" },
  { key: "show_calendar", label: "Unified calendar", hint: "180-day contribution matrix & streaks" },
  { key: "show_analytics", label: "Activity metrics", hint: "Totals, active days & consistency ratio" },
  { key: "show_insights", label: "Rule-based insights", hint: "Evidence-backed insights summary" },
  { key: "show_avatar", label: "Avatar image", hint: "Public profile image URL" },
  { key: "show_bio", label: "Profile bio", hint: "Biography text on developer profile" },
];

export function ShareExportCard({ slug }: { slug: string }) {
  const settingsQuery = useShareSettings(slug);
  const publishMutation = usePublishShareMutation(slug);
  const regenMutation = useRegenerateShareMutation(slug);
  const revokeMutation = useRevokeShareMutation(slug);

  const [draftVisibility, setDraftVisibility] = useState<ShareVisibilityConfig | null>(null);
  const [copied, setCopied] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [downloadingFmt, setDownloadingFmt] = useState<ReportFormat | null>(null);

  const serverData = settingsQuery.data;
  const effectiveVisibility = draftVisibility ?? serverData?.visible_sections ?? DEFAULT_VISIBILITY;

  const toggleFlag = (key: keyof ShareVisibilityConfig) => {
    setDraftVisibility({
      ...effectiveVisibility,
      [key]: !effectiveVisibility[key],
    });
  };

  const publicUrl =
    serverData?.is_active && serverData.public_path && typeof window !== "undefined"
      ? `${window.location.origin}${serverData.public_path}`
      : serverData?.public_path ?? null;

  const handleCopy = async () => {
    if (!publicUrl || !navigator.clipboard) return;
    await navigator.clipboard.writeText(publicUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownloadExport = async (format: ReportFormat) => {
    setExportError(null);
    setDownloadingFmt(format);
    try {
      const url = getSessionExportUrl(slug, format);
      const response = await fetch(url, { credentials: "include" });
      if (!response.ok) {
        throw new Error(`Export failed with status ${response.status}`);
      }
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = `gitlee-${slug}-report.${format}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(objectUrl);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Unable to download report.");
    } finally {
      setDownloadingFmt(null);
    }
  };

  const mutationError =
    publishMutation.error || regenMutation.error || revokeMutation.error || settingsQuery.error;

  return (
    <Card style={{ display: "grid", gap: 14, marginTop: 14 }}>
      <CardTop>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Share2 size={15} style={{ color: "var(--accent)" }} />
          <span>Public Sharing &amp; Developer Reports</span>
        </div>
        <Badge tone={serverData?.is_active ? "green" : "neutral"}>
          {serverData?.is_active ? "PUBLISHED" : "PRIVATE"}
        </Badge>
      </CardTop>

      <div className="alert-banner" style={{ fontSize: 12, display: "flex", gap: 8, alignItems: "center" }}>
        <ShieldAlert size={14} style={{ flexShrink: 0, color: "var(--accent-secondary)" }} />
        <span>
          Profiles are strictly private to this anonymous session by default. Publishing creates an
          unpredictable, revocable public URL exposing only the sections checked below. AI Coach
          conversations and comparisons are never published.
        </span>
      </div>

      {mutationError && (
        <div className="alert-banner alert-error" role="alert">
          {formatApiError(mutationError)}
        </div>
      )}

      <div>
        <p className="eyebrow" style={{ marginBottom: 8 }}>
          OPT-IN PUBLIC SECTIONS
        </p>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
            gap: 8,
          }}
        >
          {VISIBILITY_LABELS.map((item) => {
            const checked = effectiveVisibility[item.key];
            return (
              <label
                key={item.key}
                style={{
                  display: "flex",
                  flexDirection: "row",
                  alignItems: "flex-start",
                  gap: 8,
                  padding: "8px 10px",
                  borderRadius: "var(--radius-sm)",
                  border: `1px solid ${checked ? "var(--accent)" : "var(--border)"}`,
                  background: checked ? "var(--accent-soft)" : "var(--surface-subtle)",
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => toggleFlag(item.key)}
                  style={{ width: 14, height: 14, marginTop: 2 }}
                />
                <span style={{ display: "grid", gap: 2 }}>
                  <strong style={{ fontSize: 12 }}>{item.label}</strong>
                  <small className="muted" style={{ fontSize: 11 }}>
                    {item.hint}
                  </small>
                </span>
              </label>
            );
          })}
        </div>
      </div>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <Button
          variant="primary"
          loading={publishMutation.isPending}
          onClick={async () => {
            await publishMutation.mutateAsync(effectiveVisibility);
            setDraftVisibility(null);
          }}
        >
          <Share2 size={13} />
          {serverData?.is_active ? "Update Published Sections" : "Publish Public Profile"}
        </Button>

        {serverData?.is_active && serverData.public_path && (
          <>
            <Link href={serverData.public_path} target="_blank" style={{ textDecoration: "none" }}>
              <Button variant="secondary">
                <ExternalLink size={13} />
                Preview Public Page
              </Button>
            </Link>

            <Button variant="outline" onClick={handleCopy}>
              {copied ? <Check size={13} /> : <Copy size={13} />}
              {copied ? "Copied Link" : "Copy Public Link"}
            </Button>

            <Button
              variant="outline"
              loading={regenMutation.isPending}
              onClick={() => regenMutation.mutate()}
            >
              <RefreshCw size={13} />
              Regenerate Link
            </Button>

            <Button
              variant="destructive"
              loading={revokeMutation.isPending}
              onClick={() => revokeMutation.mutate()}
            >
              <Trash2 size={13} />
              Revoke Share
            </Button>
          </>
        )}
      </div>

      {serverData?.is_active && serverData.public_path && (
        <div className="mono" style={{ fontSize: 11.5, color: "var(--accent-secondary)" }}>
          Public path: {serverData.public_path}
        </div>
      )}

      <div
        style={{
          borderTop: "1px solid var(--border)",
          paddingTop: 12,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 10,
        }}
      >
        <div>
          <strong style={{ fontSize: 12.5 }}>Export Developer Report</strong>
          <p className="muted" style={{ margin: "2px 0 0", fontSize: 11.5 }}>
            Download a session-scoped snapshot with coverage notices (excludes AI chats).
          </p>
        </div>

        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {(["pdf", "json", "csv"] as const).map((fmt) => (
            <Button
              key={fmt}
              variant="secondary"
              loading={downloadingFmt === fmt}
              onClick={() => void handleDownloadExport(fmt)}
            >
              <Download size={13} />
              {fmt.toUpperCase()}
            </Button>
          ))}
        </div>
      </div>

      {exportError && (
        <div className="alert-banner alert-error" role="alert">
          {exportError}
        </div>
      )}
    </Card>
  );
}
