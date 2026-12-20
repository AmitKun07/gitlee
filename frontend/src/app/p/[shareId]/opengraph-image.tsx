import { ImageResponse } from "next/og";
import { fetchPublicDeveloperProfile } from "@/services/share";

export const runtime = "nodejs";
export const alt = "Gitlee Shared Developer Profile";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default async function PublicProfileOgImage({
  params,
}: {
  params: Promise<{ shareId: string }>;
}) {
  const { shareId } = await params;
  const internalBase =
    process.env.INTERNAL_API_BASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    "";

  let profile = null;
  if (internalBase) {
    try {
      profile = await fetchPublicDeveloperProfile(shareId, { baseUrl: internalBase });
    } catch {
      profile = null;
    }
  }

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "58px 68px",
          background: "linear-gradient(145deg, #0B0F14 0%, #111827 100%)",
          color: "#E5E7EB",
          fontFamily: "sans-serif",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <div
              style={{
                width: 44,
                height: 44,
                borderRadius: 12,
                border: "2px solid #8B5CF6",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#22D3EE",
                fontWeight: 700,
                fontSize: 24,
              }}
            >
              G
            </div>
            <span style={{ fontSize: 30, fontWeight: 700 }}>Gitlee</span>
          </div>
          <div
            style={{
              padding: "8px 16px",
              borderRadius: 999,
              border: "1px solid #8B5CF6",
              color: "#C4B5FD",
              fontSize: 16,
            }}
          >
            {profile ? "PUBLIC DEVELOPER SNAPSHOT" : "DEVELOPER INTELLIGENCE PLATFORM"}
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ fontSize: 54, fontWeight: 700, color: "#F9FAFB" }}>
            {profile ? profile.display_name : "Track. Analyze. Compare. Improve."}
          </div>
          <div style={{ fontSize: 24, color: "#9CA3AF" }}>
            {profile
              ? [
                  profile.github ? `GitHub: @${profile.github.username}` : null,
                  profile.leetcode
                    ? `LeetCode: @${profile.leetcode.username} (${profile.leetcode.total_solved} solved)`
                    : null,
                  profile.calendar
                    ? `${profile.calendar.active_days} active days`
                    : null,
                ]
                  .filter(Boolean)
                  .join("  •  ") || `Published profile (${profile.timezone})`
              : "Unify your GitHub and LeetCode journey with analytics, insights, and an AI developer coach."}
          </div>
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            borderTop: "1px solid #1F2937",
            paddingTop: 18,
            fontSize: 18,
            color: "#9CA3AF",
          }}
        >
          <span>Your Development Journey, In One Place.</span>
          <span style={{ color: "#22D3EE" }}>gitlee.dev</span>
        </div>
      </div>
    ),
    { ...size },
  );
}
