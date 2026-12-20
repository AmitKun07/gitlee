import { apiClient } from "@/lib/api";
import type { PlatformProvider, RequestOptions } from "@/types/api/common";
import type {
  CreateDeveloperProfileInput,
  DeveloperProfile,
  LinkProviderAccountInput,
  UpdateDeveloperProfileInput,
} from "@/types/api/profile";

export type {
  CreateDeveloperProfileInput,
  DeveloperProfile,
  LinkProviderAccountInput,
  UpdateDeveloperProfileInput,
} from "@/types/api/profile";

export function listDeveloperProfiles(
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile[]> {
  return apiClient.get<DeveloperProfile[]>("/api/v1/profiles", requestOptions);
}

export function createDeveloperProfile(
  data: CreateDeveloperProfileInput,
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile> {
  return apiClient.post<DeveloperProfile, CreateDeveloperProfileInput>(
    "/api/v1/profiles",
    data,
    requestOptions,
  );
}

export function getDeveloperProfile(
  slug: string,
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile> {
  return apiClient.get<DeveloperProfile>(
    `/api/v1/profiles/${encodeURIComponent(slug)}`,
    requestOptions,
  );
}

export function updateDeveloperProfile(
  slug: string,
  data: UpdateDeveloperProfileInput,
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile> {
  return apiClient.patch<DeveloperProfile, UpdateDeveloperProfileInput>(
    `/api/v1/profiles/${encodeURIComponent(slug)}`,
    data,
    requestOptions,
  );
}

export function linkGitHubAccount(
  slug: string,
  username: string,
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile> {
  return apiClient.post<DeveloperProfile, LinkProviderAccountInput>(
    `/api/v1/profiles/${encodeURIComponent(slug)}/github`,
    { username },
    requestOptions,
  );
}

export function linkLeetCodeAccount(
  slug: string,
  username: string,
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile> {
  return apiClient.post<DeveloperProfile, LinkProviderAccountInput>(
    `/api/v1/profiles/${encodeURIComponent(slug)}/leetcode`,
    { username },
    requestOptions,
  );
}

export function unlinkGitHubAccount(
  slug: string,
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile> {
  return apiClient.delete<DeveloperProfile>(
    `/api/v1/profiles/${encodeURIComponent(slug)}/github`,
    requestOptions,
  );
}

export function unlinkLeetCodeAccount(
  slug: string,
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile> {
  return apiClient.delete<DeveloperProfile>(
    `/api/v1/profiles/${encodeURIComponent(slug)}/leetcode`,
    requestOptions,
  );
}

export function lookupDeveloperProfile(
  provider: PlatformProvider,
  username: string,
  requestOptions?: RequestOptions,
): Promise<DeveloperProfile> {
  return apiClient.get<DeveloperProfile>(
    `/api/v1/profiles/lookup/${encodeURIComponent(provider)}/${encodeURIComponent(username)}`,
    requestOptions,
  );
}
