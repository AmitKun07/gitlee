"use client";

import { User, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useDeveloperProfile, useLookupDeveloper } from "@/hooks/queries/profile-queries";
import { formatApiError } from "@/lib/api/errors";
import { SLUG_REGEX } from "@/lib/profile/validation";
import type { PlatformProvider } from "@/types/api/common";
import type { DeveloperProfile } from "@/types/api/profile";

type LookupMethod = "slug" | PlatformProvider;

interface DeveloperSelectorProps {
  slotLabel: string;
  selectedSlug: string;
  otherSlug: string;
  onSelect: (slug: string) => void;
  onClear: () => void;
}

export function DeveloperSelector({
  slotLabel,
  selectedSlug,
  otherSlug,
  onSelect,
  onClear,
}: DeveloperSelectorProps) {
  const [lookupMethod, setLookupMethod] = useState<LookupMethod>("slug");
  const [queryInput, setQueryInput] = useState(selectedSlug);
  const [submittedLookup, setSubmittedLookup] = useState<{
    method: LookupMethod;
    value: string;
  } | null>(selectedSlug ? { method: "slug", value: selectedSlug } : null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [prevSelected, setPrevSelected] = useState(selectedSlug);

  if (selectedSlug !== prevSelected) {
    setPrevSelected(selectedSlug);
    if (selectedSlug) {
      setQueryInput(selectedSlug);
      setSubmittedLookup({ method: "slug", value: selectedSlug });
      setLocalError(null);
    } else {
      setQueryInput("");
      setSubmittedLookup(null);
    }
  }

  const slugToFetch =
    submittedLookup?.method === "slug" ? submittedLookup.value : selectedSlug || "";
  const providerLookupTarget =
    submittedLookup && submittedLookup.method !== "slug" ? submittedLookup : null;

  const slugQuery = useDeveloperProfile(slugToFetch);
  const providerQuery = useLookupDeveloper(
    providerLookupTarget?.method as PlatformProvider | undefined,
    providerLookupTarget?.value,
    { enabled: Boolean(providerLookupTarget) },
  );

  const resolvedProfile: DeveloperProfile | undefined = providerLookupTarget
    ? providerQuery.data
    : slugQuery.data;
  const activeQueryError = providerLookupTarget ? providerQuery.error : slugQuery.error;
  const isFetchingProfile = providerLookupTarget ? providerQuery.isLoading : slugQuery.isLoading;

  useEffect(() => {
    if (!providerLookupTarget || !providerQuery.data) return;
    const foundSlug = providerQuery.data.slug.toLowerCase();
    if (otherSlug && foundSlug === otherSlug.toLowerCase()) {
      setLocalError(`@${foundSlug} is already selected in the other panel. Choose a different developer.`);
      return;
    }
    setLocalError(null);
    if (foundSlug !== selectedSlug) {
      onSelect(foundSlug);
    }
  }, [onSelect, otherSlug, providerLookupTarget, providerQuery.data, selectedSlug]);

  useEffect(() => {
    if (submittedLookup?.method !== "slug" || !slugQuery.data) return;
    const foundSlug = slugQuery.data.slug.toLowerCase();
    if (otherSlug && foundSlug === otherSlug.toLowerCase()) {
      setLocalError(`@${foundSlug} is already selected in the other panel.`);
      return;
    }
    setLocalError(null);
    if (foundSlug !== selectedSlug) {
      onSelect(foundSlug);
    }
  }, [onSelect, otherSlug, selectedSlug, slugQuery.data, submittedLookup]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = queryInput.trim().toLowerCase();
    if (!cleaned) {
      setLocalError("Enter a developer slug or connected provider username.");
      return;
    }
    if (lookupMethod === "slug" && !SLUG_REGEX.test(cleaned)) {
      setLocalError("Developer slug must be lowercase alphanumeric and hyphens.");
      return;
    }
    if (lookupMethod === "slug" && otherSlug && cleaned === otherSlug.toLowerCase()) {
      setLocalError(`@${cleaned} is already selected in the other panel. Choose another developer.`);
      return;
    }
    setLocalError(null);
    setSubmittedLookup({ method: lookupMethod, value: cleaned });
  };

  const displayError =
    localError ?? (activeQueryError ? formatApiError(activeQueryError) : null);

  return (
    <article className="card" aria-label={slotLabel}>
      <div className="card-top" style={{ marginBottom: 12 }}>
        <h3>{slotLabel}</h3>
        {selectedSlug && (
          <button
            type="button"
            className="btn-secondary"
            aria-label={`Clear ${slotLabel}`}
            onClick={() => {
              setLocalError(null);
              setQueryInput("");
              setSubmittedLookup(null);
              onClear();
            }}
            style={{ padding: "4px 8px", fontSize: 12 }}
          >
            <X size={13} />
            <span>Clear</span>
          </button>
        )}
      </div>

      <form onSubmit={handleSubmit} style={{ display: "grid", gap: 10 }}>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select
            aria-label={`${slotLabel} lookup method`}
            value={lookupMethod}
            onChange={(e) => setLookupMethod(e.target.value as LookupMethod)}
            style={{ padding: "8px 10px" }}
          >
            <option value="slug">Gitlee slug</option>
            <option value="github">GitHub username</option>
            <option value="leetcode">LeetCode username</option>
          </select>

          <input
            value={queryInput}
            onChange={(e) => setQueryInput(e.target.value)}
            placeholder={
              lookupMethod === "slug" ? "e.g. alice" : `Linked ${lookupMethod} username`
            }
            aria-label={`${slotLabel} identifier`}
            style={{ flex: 1, minWidth: 160 }}
          />

          <button type="submit" disabled={isFetchingProfile}>
            {isFetchingProfile ? "Loading…" : "Select"}
          </button>
        </div>
      </form>

      {displayError && (
        <div className="alert-banner alert-error" role="alert" style={{ marginTop: 10 }}>
          {displayError}
        </div>
      )}

      {isFetchingProfile && !resolvedProfile && (
        <div className="skeleton-block" style={{ height: 74, marginTop: 12 }} />
      )}

      {resolvedProfile && (
        <div
          style={{
            marginTop: 12,
            padding: 12,
            borderRadius: 8,
            background: "var(--surface-subtle)",
            border: "1px solid var(--border)",
            display: "flex",
            gap: 12,
            alignItems: "center",
          }}
        >
          {resolvedProfile.avatar_url || resolvedProfile.github_profile?.avatar_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={
                resolvedProfile.avatar_url ??
                resolvedProfile.github_profile?.avatar_url ??
                ""
              }
              alt={`${resolvedProfile.display_name} avatar`}
              width={40}
              height={40}
              style={{ borderRadius: "50%", border: "1px solid var(--border)" }}
            />
          ) : (
            <div
              style={{
                width: 40,
                height: 40,
                borderRadius: "50%",
                background: "var(--surface-elevated)",
                border: "1px solid var(--border)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <User size={18} />
            </div>
          )}

          <div style={{ minWidth: 0, flex: 1 }}>
            <div style={{ fontWeight: 600 }}>
              {resolvedProfile.display_name}{" "}
              <span className="muted" style={{ fontWeight: 400, fontSize: 12 }}>
                @{resolvedProfile.slug}
              </span>
            </div>
            <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
              GitHub:{" "}
              <strong>
                {resolvedProfile.github_connected
                  ? `@${resolvedProfile.github_profile?.username}`
                  : "Not connected"}
              </strong>
              {" · "}LeetCode:{" "}
              <strong>
                {resolvedProfile.leetcode_connected
                  ? `@${resolvedProfile.leetcode_profile?.username}`
                  : "Not connected"}
              </strong>
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
