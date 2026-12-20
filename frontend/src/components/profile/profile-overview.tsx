"use client";

import { useState } from "react";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import { ProfileEditForm } from "@/components/profile/profile-edit-form";
import { ProfileHeader } from "@/components/profile/profile-header";
import { ProviderAccountCard } from "@/components/profile/provider-account-card";
import { ShareExportCard } from "@/components/profile/share-export-card";
import { useDeveloperProfile } from "@/hooks/queries/profile-queries";
import { useActiveSlug } from "@/hooks/use-active-slug";
import { formatApiError } from "@/lib/api/errors";

export function ProfileOverview() {
  const { activeSlug, selectSlug } = useActiveSlug();
  const [slugInput, setSlugInput] = useState("");
  const [prevSlug, setPrevSlug] = useState("");

  if (activeSlug !== prevSlug) {
    setPrevSlug(activeSlug);
    setSlugInput(activeSlug);
  }

  const profileQuery = useDeveloperProfile(activeSlug);
  const errorMessage = activeSlug && profileQuery.error ? formatApiError(profileQuery.error) : null;

  return (
    <div className="content">
      <div className="title">
        <div>
          <p className="eyebrow">YOUR IDENTITY</p>
          <h1>Developer profile</h1>
          <p>
            Manage your Gitlee identity, local timezone, and linked GitHub and LeetCode accounts.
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
            placeholder="Developer slug (e.g. amit)"
            aria-label="Profile developer slug"
            style={{ width: 190 }}
          />
          <button type="submit" className="btn-secondary">
            Load
          </button>
        </form>
      </div>

      {profileQuery.isLoading && activeSlug && (
        <div className="skeleton-block" style={{ height: 180 }} aria-label="Loading developer profile" />
      )}

      {(!activeSlug || errorMessage) && !profileQuery.isLoading && (
        <DashboardEmptyState onSelectSlug={selectSlug} initialSlugError={errorMessage} />
      )}

      {profileQuery.data && (
        <>
          <ProfileHeader profile={profileQuery.data} />
          <div className="grid-two">
            <ProviderAccountCard provider="github" profile={profileQuery.data} />
            <ProviderAccountCard provider="leetcode" profile={profileQuery.data} />
          </div>
          <ProfileEditForm profile={profileQuery.data} />
          <ShareExportCard slug={profileQuery.data.slug} />
        </>
      )}
    </div>
  );
}
