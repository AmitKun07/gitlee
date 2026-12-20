"use client";

import Link from "next/link";
import { Calendar, Globe, User } from "lucide-react";
import type { DeveloperProfile } from "@/types/api/profile";

interface ProfileHeaderProps {
  profile: DeveloperProfile;
}

export function ProfileHeader({ profile }: ProfileHeaderProps) {
  const avatar =
    profile.avatar_url ??
    profile.github_profile?.avatar_url ??
    profile.leetcode_profile?.avatar_url ??
    null;

  return (
    <section className="card" aria-label="Developer identity">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          flexWrap: "wrap",
          gap: 16,
        }}
      >
        <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
          {avatar ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={avatar}
              alt={`${profile.display_name} avatar`}
              width={64}
              height={64}
              style={{
                borderRadius: "50%",
                border: "1px solid var(--border)",
                objectFit: "cover",
              }}
            />
          ) : (
            <div
              style={{
                width: 64,
                height: 64,
                borderRadius: "50%",
                border: "1px solid var(--border)",
                background: "var(--surface-elevated)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "var(--text-muted)",
              }}
            >
              <User size={26} />
            </div>
          )}

          <div>
            <h2 style={{ margin: 0, fontSize: 22 }}>{profile.display_name}</h2>
            <div style={{ fontSize: 13, color: "var(--text-muted)", marginTop: 2 }}>
              @{profile.slug}
            </div>
            {profile.bio && (
              <p style={{ margin: "6px 0 0", fontSize: 13, maxWidth: 620 }}>{profile.bio}</p>
            )}
          </div>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <Link href={`/?slug=${encodeURIComponent(profile.slug)}`} style={{ textDecoration: "none" }}>
            <button type="button" className="btn-secondary">
              View dashboard
            </button>
          </Link>
          <Link
            href={`/analytics?slug=${encodeURIComponent(profile.slug)}`}
            style={{ textDecoration: "none" }}
          >
            <button type="button">View analytics</button>
          </Link>
        </div>
      </div>

      <div
        style={{
          marginTop: 16,
          paddingTop: 14,
          borderTop: "1px solid var(--border)",
          display: "flex",
          gap: 18,
          flexWrap: "wrap",
          fontSize: 12,
          color: "var(--text-muted)",
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
          <Globe size={13} />
          Timezone: <strong style={{ color: "var(--text)" }}>{profile.timezone}</strong>
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
          <Calendar size={13} />
          Created: {new Date(profile.created_at).toLocaleDateString()}
        </span>
        <span>
          GitHub:{" "}
          <strong style={{ color: "var(--text)" }}>
            {profile.github_connected
              ? `@${profile.github_profile?.username ?? "connected"}`
              : "Not connected"}
          </strong>
        </span>
        <span>
          LeetCode:{" "}
          <strong style={{ color: "var(--text)" }}>
            {profile.leetcode_connected
              ? `@${profile.leetcode_profile?.username ?? "connected"}`
              : "Not connected"}
          </strong>
        </span>
      </div>

      <div className="alert-banner" style={{ marginTop: 12, fontSize: 11 }}>
        Provider connections link public GitHub and LeetCode usernames to your Gitlee profile and
        do not assert OAuth account ownership verification.
      </div>
    </section>
  );
}
