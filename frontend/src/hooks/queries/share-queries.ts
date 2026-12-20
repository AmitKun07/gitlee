"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import { queryKeys } from "@/lib/query/query-keys";
import {
  getShareSettings,
  publishOrUpdateShare,
  regenerateShareToken,
  revokeShare,
} from "@/services/share";
import type { ShareSettingsResponse, ShareVisibilityConfig } from "@/types/api/share";

export function useShareSettings(slug: string | null | undefined) {
  const clean = slug?.trim().toLowerCase() || "";
  return useQuery<ShareSettingsResponse, ApiError>({
    queryKey: queryKeys.sharing.settings(clean),
    queryFn: ({ signal }) => getShareSettings(clean, { signal }),
    enabled: Boolean(clean),
  });
}

export function usePublishShareMutation(slug: string) {
  const qc = useQueryClient();
  const clean = slug.trim().toLowerCase();
  return useMutation<ShareSettingsResponse, ApiError, ShareVisibilityConfig>({
    mutationFn: (visible_sections) => publishOrUpdateShare(clean, { visible_sections }),
    onSuccess: (data) => {
      qc.setQueryData(queryKeys.sharing.settings(clean), data);
    },
  });
}

export function useRegenerateShareMutation(slug: string) {
  const qc = useQueryClient();
  const clean = slug.trim().toLowerCase();
  return useMutation<ShareSettingsResponse, ApiError, void>({
    mutationFn: () => regenerateShareToken(clean),
    onSuccess: (data) => {
      qc.setQueryData(queryKeys.sharing.settings(clean), data);
    },
  });
}

export function useRevokeShareMutation(slug: string) {
  const qc = useQueryClient();
  const clean = slug.trim().toLowerCase();
  return useMutation<ShareSettingsResponse, ApiError, void>({
    mutationFn: () => revokeShare(clean),
    onSuccess: (data) => {
      qc.setQueryData(queryKeys.sharing.settings(clean), data);
    },
  });
}
