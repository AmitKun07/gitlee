export type SessionRangePreset = "7d" | "30d" | "90d" | "6m" | "12m";

export interface SessionQuotaLimits {
  max_profiles: number;
  max_provider_links: number;
  ai_enabled: boolean;
  ai_requests_per_minute: number;
  ai_max_input_chars: number;
  session_ttl_hours: number;
  session_max_lifetime_days: number;
}

export interface SessionPreferences {
  default_range_preset: SessionRangePreset;
  compact_tables: boolean;
}

export interface SessionStatusResponse {
  active: boolean;
  masked_id: string | null;
  created_at: string | null;
  last_seen_at: string | null;
  expires_at: string | null;
  preferences: SessionPreferences;
  limits: SessionQuotaLimits;
  data_notice: string;
}

export interface SessionPreferencesUpdateRequest {
  default_range_preset?: SessionRangePreset;
  compact_tables?: boolean;
}

export interface SessionRevokeResponse {
  revoked: boolean;
  masked_id: string | null;
  detail: string;
}
