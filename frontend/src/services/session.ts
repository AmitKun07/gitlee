import { apiClient } from "@/lib/api";
import type { RequestOptions } from "@/types/api/common";
import type {
  SessionPreferencesUpdateRequest,
  SessionRevokeResponse,
  SessionStatusResponse,
} from "@/types/session";

export type * from "@/types/session";

export function getSessionStatus(requestOptions?: RequestOptions): Promise<SessionStatusResponse> {
  return apiClient.get<SessionStatusResponse>("/api/v1/session", requestOptions);
}

export function initializeOrReuseSession(
  requestOptions?: RequestOptions,
): Promise<SessionStatusResponse> {
  return apiClient.post<SessionStatusResponse, undefined>(
    "/api/v1/session",
    undefined,
    requestOptions,
  );
}

export function refreshSession(requestOptions?: RequestOptions): Promise<SessionStatusResponse> {
  return apiClient.post<SessionStatusResponse, undefined>(
    "/api/v1/session/refresh",
    undefined,
    requestOptions,
  );
}

export function updateSessionPreferences(
  payload: SessionPreferencesUpdateRequest,
  requestOptions?: RequestOptions,
): Promise<SessionStatusResponse> {
  return apiClient.patch<SessionStatusResponse, SessionPreferencesUpdateRequest>(
    "/api/v1/session/preferences",
    payload,
    requestOptions,
  );
}

export function revokeSession(requestOptions?: RequestOptions): Promise<SessionRevokeResponse> {
  return apiClient.delete<SessionRevokeResponse>("/api/v1/session", requestOptions);
}
