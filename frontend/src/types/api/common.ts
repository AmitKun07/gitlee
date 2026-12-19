export type PlatformProvider = "github" | "leetcode";

export type ActivityType = "none" | "github" | "leetcode" | "both";

export type ApiErrorCategory =
  | "bad_request"
  | "unauthorized"
  | "forbidden"
  | "not_found"
  | "conflict"
  | "validation"
  | "rate_limit"
  | "server_error"
  | "unavailable"
  | "network"
  | "timeout"
  | "parse_error"
  | "aborted"
  | "configuration";

export interface FastApiValidationErrorItem {
  loc?: Array<string | number>;
  msg?: string;
  type?: string;
}

export interface BackendErrorBody {
  detail?: string | FastApiValidationErrorItem[];
}

export interface RequestOptions {
  signal?: AbortSignal;
  headers?: HeadersInit;
  timeoutMs?: number;
}
