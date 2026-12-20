import type { Metadata } from "next";
import { PublicProfileView } from "@/components/public/public-profile-view";
import { fetchPublicDeveloperProfile } from "@/services/share";

export const dynamic = "force-dynamic";

async function loadPublicProfileServer(shareId: string) {
  const internalBase =
    process.env.INTERNAL_API_BASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    "";
  if (!internalBase) return null;
  try {
    return await fetchPublicDeveloperProfile(shareId, { baseUrl: internalBase });
  } catch {
    return null;
  }
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ shareId: string }>;
}): Promise<Metadata> {
  const { shareId } = await params;
  const profile = await loadPublicProfileServer(shareId);
  if (!profile) {
    return {
      title: "Shared Profile Unavailable",
      robots: { index: false, follow: false },
    };
  }

  const title = `${profile.display_name} — Public Developer Profile`;
  const desc = `Published Gitlee developer snapshot for ${profile.display_name} (${profile.timezone}).`;
  return {
    title,
    description: desc,
    alternates: { canonical: `/p/${encodeURIComponent(shareId)}` },
    robots: { index: true, follow: true },
    openGraph: {
      title,
      description: desc,
      type: "profile",
    },
    twitter: {
      card: "summary_large_image",
      title,
      description: desc,
    },
  };
}

export default async function PublicProfilePage({
  params,
}: {
  params: Promise<{ shareId: string }>;
}) {
  const { shareId } = await params;
  const initialProfile = await loadPublicProfileServer(shareId);
  return <PublicProfileView shareId={shareId} initialProfile={initialProfile} />;
}
