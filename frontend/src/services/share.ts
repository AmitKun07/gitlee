import { apiClient, resolveApiUrl } from "@/lib/api";
import type { RequestOptions } from "@/types/api/common";
import type {
  PublicDeveloperProfileResponse,
  PublishShareRequest,
  ReportFormat,
  ShareSettingsResponse,
} from "@/types/api/share";

export type * from "@/types/api/share";

export function getShareSettings(
  slug: string,
  requestOptions?: RequestOptions,
): Promise<ShareSettingsResponse> {
  return apiClient.get<ShareSettingsResponse>(
    `/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/share`,
    requestOptions,
  );
}

export function publishOrUpdateShare(
  slug: string,
  payload: PublishShareRequest,
  requestOptions?: RequestOptions,
): Promise<ShareSettingsResponse> {
  return apiClient.put<ShareSettingsResponse, PublishShareRequest>(
    `/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/share`,
    payload,
    requestOptions,
  );
}

export function regenerateShareToken(
  slug: string,
  requestOptions?: RequestOptions,
): Promise<ShareSettingsResponse> {
  return apiClient.post<ShareSettingsResponse, undefined>(
    `/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/share/regenerate`,
    undefined,
    requestOptions,
  );
}

export function revokeShare(
  slug: string,
  requestOptions?: RequestOptions,
): Promise<ShareSettingsResponse> {
  return apiClient.delete<ShareSettingsResponse>(
    `/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/share`,
    requestOptions,
  );
}

export async function fetchPublicDeveloperProfile(
  shareToken: string,
  options?: { baseUrl?: string; signal?: AbortSignal },
): Promise<PublicDeveloperProfileResponse | null> {
  const url = resolveApiUrl(`/api/v1/public/profiles/${encodeURIComponent(shareToken.trim())}`, {
    baseUrl: options?.baseUrl,
  });
  const response = await fetch(url, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
    signal: options?.signal,
  });
  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`Public share fetch failed (HTTP ${response.status})`);
  }
  return (await response.json()) as PublicDeveloperProfileResponse;
}

export function getSessionExportUrl(slug: string, format: ReportFormat): string {
  return resolveApiUrl(`/api/v1/profiles/${encodeURIComponent(slug.trim().toLowerCase())}/export`, {
    params: { format },
  });
}

export function getPublicExportUrl(shareToken: string, format: ReportFormat): string {
  return resolveApiUrl(`/api/v1/public/profiles/${encodeURIComponent(shareToken.trim())}/export`, {
    params: { format },
  });
}
