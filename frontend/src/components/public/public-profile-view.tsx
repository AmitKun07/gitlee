"use client";

import { Code2, Download, ExternalLink, GitBranch, Globe, ShieldCheck, Sparkles, Trophy } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTop } from "@/components/ui/card";
import { fetchPublicDeveloperProfile, getPublicExportUrl } from "@/services/share";
import type { PublicDeveloperProfileResponse, ReportFormat } from "@/types/api/share";

function cellColor(activityType: string, intensity: number): string {
  const level = Math.max(0, Math.min(4, intensity));
  if (level === 0 || activityType === "none") return "var(--cal-none-0)";
  if (activityType === "github") return `var(--cal-gh-${level})`;
  if (activityType === "leetcode") return `var(--cal-lc-${level})`;
  return `var(--cal-both-${level})`;
}

export function PublicProfileView({
  shareId,
  initialProfile,
}: {
  shareId: string;
  initialProfile: PublicDeveloperProfileResponse | null;
}) {
  const [profile, setProfile] = useState<PublicDeveloperProfileResponse | null>(initialProfile);
  const [loading, setLoading] = useState<boolean>(initialProfile === null);
  const [notFoundError, setNotFoundError] = useState<boolean>(false);

  useEffect(() => {
    if (initialProfile !== null) return;
    let active = true;
    const ctrl = new AbortController();
    fetchPublicDeveloperProfile(shareId, { signal: ctrl.signal })
      .then((res) => {
        if (!active) return;
        if (res === null) {
          setNotFoundError(true);
        } else {
          setProfile(res);
        }
      })
      .catch(() => {
        if (active) setNotFoundError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      ctrl.abort();
    };
  }, [initialProfile, shareId]);

  const handleDownload = (format: ReportFormat) => {
    const url = getPublicExportUrl(shareId, format);
    window.open(url, "_blank", "noopener,noreferrer");
  };

  return (
    <div style={{ minHeight: "100vh", background: "var(--bg)", color: "var(--text)" }}>
      <header
        style={{
          borderBottom: "1px solid var(--border)",
          background: "var(--bg-sidebar)",
          padding: "12px 24px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 12,
          flexWrap: "wrap",
        }}
      >
        <Link href="/" style={{ display: "inline-flex", alignItems: "center", gap: 10, textDecoration: "none", color: "inherit" }}>
          <Image src="/brand/gitlee-mark.svg" alt="Gitlee" width={24} height={24} unoptimized />
          <span className="mono" style={{ fontWeight: 700, fontSize: 14, letterSpacing: "0.06em" }}>
            GITLEE
          </span>
          <Badge tone="violet">PUBLIC PROFILE</Badge>
        </Link>

        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {profile && (
            <div style={{ display: "flex", gap: 6 }}>
              {(["pdf", "json", "csv"] as const).map((fmt) => (
                <Button key={fmt} variant="outline" onClick={() => handleDownload(fmt)}>
                  <Download size={12} />
                  {fmt.toUpperCase()}
                </Button>
              ))}
            </div>
          )}
          <Link href="/" style={{ textDecoration: "none" }}>
            <Button variant="primary">Open Your Workspace</Button>
          </Link>
        </div>
      </header>

      <main style={{ maxWidth: 1060, margin: "0 auto", padding: "24px 18px", display: "grid", gap: 16 }}>
        {loading && (
          <Card>
            <div className="skeleton-block" style={{ height: 180 }} aria-label="Loading public profile" />
          </Card>
        )}

        {!loading && (notFoundError || !profile) && (
          <Card style={{ display: "grid", gap: 12, padding: 24 }}>
            <Badge tone="red">UNAVAILABLE</Badge>
            <h1 style={{ margin: 0, fontSize: 20 }}>Public Profile Not Found or Revoked</h1>
            <p className="muted" style={{ margin: 0, fontSize: 13.5, lineHeight: 1.5 }}>
              This Gitlee share link either does not exist, has been revoked by its session owner,
              or was rotated to a new URL.
            </p>
            <div>
              <Link href="/" style={{ textDecoration: "none" }}>
                <Button variant="secondary">Return to Gitlee</Button>
              </Link>
            </div>
          </Card>
        )}

        {profile && (
          <>
            <div className="alert-banner" style={{ fontSize: 12, display: "flex", gap: 8, alignItems: "center" }}>
              <ShieldCheck size={14} style={{ color: "var(--accent-secondary)", flexShrink: 0 }} />
              <span>{profile.disclaimer}</span>
            </div>

            <Card style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 16 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                {profile.avatar_url && (
                  <Image
                    src={profile.avatar_url}
                    alt={profile.display_name}
                    width={56}
                    height={56}
                    unoptimized
                    style={{ borderRadius: 12, border: "1px solid var(--border)", objectFit: "cover" }}
                  />
                )}
                <div>
                  <p className="eyebrow">PUBLISHED DEVELOPER SNAPSHOT</p>
                  <h1 style={{ margin: "2px 0 4px", fontSize: 24 }}>{profile.display_name}</h1>
                  <div className="muted mono" style={{ fontSize: 12, display: "flex", gap: 12, flexWrap: "wrap" }}>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                      <Globe size={12} /> {profile.timezone}
                    </span>
                    <span>Generated {new Date(profile.generated_at).toLocaleDateString()}</span>
                  </div>
                  {profile.bio && (
                    <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--text-secondary)", maxWidth: 640 }}>
                      {profile.bio}
                    </p>
                  )}
                </div>
              </div>
            </Card>

            {(profile.github || profile.leetcode) && (
              <div className="grid-two" style={{ marginTop: 0 }}>
                {profile.github && (
                  <Card style={{ display: "grid", gap: 10 }}>
                    <CardTop>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                        <GitBranch size={14} style={{ color: "var(--accent)" }} />
                        GitHub
                      </span>
                      <a
                        href={profile.github.profile_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mono"
                        style={{ fontSize: 12, color: "var(--accent-secondary)", display: "inline-flex", gap: 4, alignItems: "center" }}
                      >
                        @{profile.github.username}
                        <ExternalLink size={11} />
                      </a>
                    </CardTop>
                    <div className="kpi-grid">
                      <div>
                        <small className="muted">Public Repos</small>
                        <strong className="mono" style={{ display: "block", fontSize: 18 }}>
                          {profile.github.public_repos}
                        </strong>
                      </div>
                      <div>
                        <small className="muted">Followers</small>
                        <strong className="mono" style={{ display: "block", fontSize: 18 }}>
                          {profile.github.followers}
                        </strong>
                      </div>
                      <div>
                        <small className="muted">Following</small>
                        <strong className="mono" style={{ display: "block", fontSize: 18 }}>
                          {profile.github.following}
                        </strong>
                      </div>
                    </div>
                  </Card>
                )}

                {profile.leetcode && (
                  <Card style={{ display: "grid", gap: 10 }}>
                    <CardTop>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                        <Code2 size={14} style={{ color: "var(--accent-secondary)" }} />
                        LeetCode
                      </span>
                      <a
                        href={profile.leetcode.profile_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mono"
                        style={{ fontSize: 12, color: "var(--accent-secondary)", display: "inline-flex", gap: 4, alignItems: "center" }}
                      >
                        @{profile.leetcode.username}
                        <ExternalLink size={11} />
                      </a>
                    </CardTop>
                    <div className="kpi-grid">
                      <div>
                        <small className="muted">Total Solved</small>
                        <strong className="mono" style={{ display: "block", fontSize: 18 }}>
                          {profile.leetcode.total_solved}
                        </strong>
                      </div>
                      <div>
                        <small className="muted">Easy / Med / Hard</small>
                        <strong className="mono" style={{ display: "block", fontSize: 16 }}>
                          {profile.leetcode.easy_solved} / {profile.leetcode.medium_solved} / {profile.leetcode.hard_solved}
                        </strong>
                      </div>
                      <div>
                        <small className="muted">Ranking</small>
                        <strong className="mono" style={{ display: "block", fontSize: 16 }}>
                          {profile.leetcode.ranking ?? "—"}
                        </strong>
                      </div>
                    </div>
                  </Card>
                )}
              </div>
            )}

            {profile.calendar && (
              <Card style={{ display: "grid", gap: 12 }}>
                <CardTop>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <Trophy size={14} style={{ color: "var(--status-ok)" }} />
                    Published Activity Calendar ({profile.calendar.start_date} → {profile.calendar.end_date})
                  </span>
                  <span className="mono muted" style={{ fontSize: 12 }}>
                    {profile.calendar.total_activity} total · {profile.calendar.active_days} active days ·{" "}
                    {profile.calendar.current_streak}d current streak
                  </span>
                </CardTop>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 3 }}>
                  {profile.calendar.days.map((day) => (
                    <span
                      key={day.date}
                      title={`${day.date}: ${day.total_activity} (${day.activity_type})`}
                      style={{
                        width: 11,
                        height: 11,
                        borderRadius: 2,
                        background: cellColor(day.activity_type, day.intensity),
                        display: "inline-block",
                      }}
                    />
                  ))}
                </div>
              </Card>
            )}

            {profile.analytics && (
              <Card style={{ display: "grid", gap: 10 }}>
                <CardTop>
                  <span>Published Analytics Summary</span>
                </CardTop>
                <div className="kpi-grid">
                  <div>
                    <small className="muted">GitHub Total</small>
                    <strong className="mono" style={{ display: "block", fontSize: 18 }}>
                      {profile.analytics.github_total}
                    </strong>
                  </div>
                  <div>
                    <small className="muted">LeetCode Total</small>
                    <strong className="mono" style={{ display: "block", fontSize: 18 }}>
                      {profile.analytics.leetcode_total}
                    </strong>
                  </div>
                  <div>
                    <small className="muted">Active Day Ratio</small>
                    <strong className="mono" style={{ display: "block", fontSize: 18 }}>
                      {profile.analytics.active_day_ratio !== null
                        ? `${(profile.analytics.active_day_ratio * 100).toFixed(1)}%`
                        : "—"}
                    </strong>
                  </div>
                </div>
              </Card>
            )}

            {profile.insights.length > 0 && (
              <Card style={{ display: "grid", gap: 10 }}>
                <CardTop>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <Sparkles size={14} style={{ color: "var(--accent)" }} />
                    Published Developer Insights
                  </span>
                </CardTop>
                <div style={{ display: "grid", gap: 8 }}>
                  {profile.insights.map((ins) => (
                    <div
                      key={ins.title}
                      style={{
                        padding: "10px 12px",
                        borderRadius: "var(--radius-sm)",
                        border: "1px solid var(--border)",
                        background: "var(--surface-subtle)",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                        <strong style={{ fontSize: 13 }}>{ins.title}</strong>
                        <Badge tone="cyan">{ins.category}</Badge>
                      </div>
                      <p className="muted" style={{ margin: "4px 0 0", fontSize: 12.5 }}>
                        {ins.summary}
                      </p>
                    </div>
                  ))}
                </div>
              </Card>
            )}

            {profile.coverage.notes.length > 0 && (
              <Card>
                <p className="eyebrow">DATA COVERAGE NOTES</p>
                <ul className="muted" style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 12 }}>
                  {profile.coverage.notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              </Card>
            )}
          </>
        )}
      </main>
    </div>
  );
}
