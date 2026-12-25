"use client";

import { useState } from "react";
import {
  useCreateDeveloperProfile,
  useLinkGitHubAccount,
  useLinkLeetCodeAccount,
} from "@/hooks/mutations/profile-mutations";
import { formatApiError } from "@/lib/api/errors";

interface DashboardEmptyStateProps {
  onSelectSlug: (slug: string) => void;
  initialSlugError?: string | null;
}

export function DashboardEmptyState({
  onSelectSlug,
  initialSlugError,
}: DashboardEmptyStateProps) {
  const [lookupSlug, setLookupSlug] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [newSlug, setNewSlug] = useState("");
  const [timezone, setTimezone] = useState("UTC");
  const [githubUsername, setGithubUsername] = useState("");
  const [leetcodeUsername, setLeetcodeUsername] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const createProfile = useCreateDeveloperProfile();
  const linkGitHub = useLinkGitHubAccount();
  const linkLeetCode = useLinkLeetCodeAccount();

  const busy = createProfile.isPending || linkGitHub.isPending || linkLeetCode.isPending;

  const handleLoadExisting = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = lookupSlug.trim().toLowerCase();
    if (!cleaned) return;
    onSelectSlug(cleaned);
  };

  const handleCreateAndLink = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!displayName.trim()) {
      setFormError("Display name is required.");
      return;
    }

    try {
      const created = await createProfile.mutateAsync({
        display_name: displayName.trim(),
        slug: newSlug.trim() || undefined,
        timezone: timezone.trim() || "UTC",
      });

      const linkWarnings: string[] = [];
      if (githubUsername.trim()) {
        try {
          await linkGitHub.mutateAsync({
            slug: created.slug,
            username: githubUsername.trim(),
          });
        } catch (err) {
          linkWarnings.push(`GitHub link failed: ${formatApiError(err)}`);
        }
      }
      if (leetcodeUsername.trim()) {
        try {
          await linkLeetCode.mutateAsync({
            slug: created.slug,
            username: leetcodeUsername.trim(),
          });
        } catch (err) {
          linkWarnings.push(`LeetCode link failed: ${formatApiError(err)}`);
        }
      }

      if (linkWarnings.length > 0) {
        setFormError(
          `Profile '${created.slug}' created, with warnings: ${linkWarnings.join("; ")}`,
        );
      }
      onSelectSlug(created.slug);
    } catch (err) {
      setFormError(formatApiError(err));
    }
  };

  return (
    <div className="grid-two" style={{ marginTop: 16 }}>
      <article className="card">
        <h3>Load existing developer profile</h3>
        <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>
          Enter an existing Gitlee developer slug to inspect their unified GitHub + LeetCode
          calendar and streaks.
        </p>

        {initialSlugError && (
          <div className="alert-banner alert-error" role="alert" style={{ marginTop: 10 }}>
            {initialSlugError}
          </div>
        )}

        <form
          onSubmit={handleLoadExisting}
          style={{ display: "grid", gap: 12, marginTop: 14 }}
        >
          <label htmlFor="load-profile-slug">
            <span>Developer slug</span>
            <input
              id="load-profile-slug"
              name="lookupSlug"
              value={lookupSlug}
              onChange={(e) => setLookupSlug(e.target.value)}
              placeholder="e.g. amit"
              aria-label="Existing developer slug"
            />
          </label>
          <div>
            <button type="submit" disabled={!lookupSlug.trim()}>
              Load dashboard
            </button>
          </div>
        </form>
      </article>

      <article className="card">
        <h3>Create unified profile & connect providers</h3>
        <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>
          Provider linking associates public GitHub or LeetCode usernames with your Gitlee
          identity (non-OAuth).
        </p>

        {formError && (
          <div className="alert-banner alert-error" role="alert" style={{ marginTop: 10 }}>
            {formError}
          </div>
        )}

        <form
          onSubmit={handleCreateAndLink}
          style={{ display: "grid", gap: 10, marginTop: 14 }}
        >
          <label htmlFor="create-profile-display-name">
            <span>Display name *</span>
            <input
              id="create-profile-display-name"
              name="displayName"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Amit Kumar"
              required
            />
          </label>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <label htmlFor="create-profile-slug">
              <span>Slug (optional)</span>
              <input
                id="create-profile-slug"
                name="slug"
                value={newSlug}
                onChange={(e) => setNewSlug(e.target.value)}
                placeholder="amit"
              />
            </label>
            <label htmlFor="create-profile-timezone">
              <span>Timezone</span>
              <input
                id="create-profile-timezone"
                name="timezone"
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                placeholder="Asia/Kolkata"
              />
            </label>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <label htmlFor="create-profile-github">
              <span>GitHub username (optional)</span>
              <input
                id="create-profile-github"
                name="githubUsername"
                value={githubUsername}
                onChange={(e) => setGithubUsername(e.target.value)}
                placeholder="octocat"
              />
            </label>
            <label htmlFor="create-profile-leetcode">
              <span>LeetCode username (optional)</span>
              <input
                id="create-profile-leetcode"
                name="leetcodeUsername"
                value={leetcodeUsername}
                onChange={(e) => setLeetcodeUsername(e.target.value)}
                placeholder="neal_wu"
              />
            </label>
          </div>
          <div style={{ marginTop: 4 }}>
            <button type="submit" disabled={busy}>
              {busy ? "Creating profile…" : "+ Add profile"}
            </button>
          </div>
        </form>
      </article>
    </div>
  );
}
