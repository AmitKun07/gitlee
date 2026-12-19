import type {
  ApiErrorCategory,
  BackendErrorBody,
  FastApiValidationErrorItem,
} from "@/types/api/common";

export interface ApiErrorOptions {
  status?: number | null;
  message: string;
  details?: string | FastApiValidationErrorItem[] | null;
  url: string;
  category: ApiErrorCategory;
  retryAfterSeconds?: number | null;
  cause?: unknown;
}

export class ApiError extends Error {
  public readonly status: number | null;
  public readonly details: string | FastApiValidationErrorItem[] | null;
  public readonly url: string;
  public readonly category: ApiErrorCategory;
  public readonly retryAfterSeconds: number | null;

  constructor(options: ApiErrorOptions) {
    super(options.message, options.cause !== undefined ? { cause: options.cause } : undefined);
    this.name = "ApiError";
    this.status = options.status ?? null;
    this.details = options.details ?? null;
    this.url = options.url;
    this.category = options.category;
    this.retryAfterSeconds = options.retryAfterSeconds ?? null;
  }
}

export function classifyHttpStatus(status: number): ApiErrorCategory {
  if (status === 400) return "bad_request";
  if (status === 401) return "unauthorized";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 409) return "conflict";
  if (status === 422) return "validation";
  if (status === 429) return "rate_limit";
  if (status === 502 || status === 503 || status === 504) return "unavailable";
  if (status >= 500) return "server_error";
  return "bad_request";
}

export function extractBackendErrorDetail(
  payload: unknown,
): { message: string | null; details: string | FastApiValidationErrorItem[] | null } {
  if (!payload || typeof payload !== "object") {
    return { message: null, details: null };
  }

  const body = payload as BackendErrorBody;
  if (typeof body.detail === "string" && body.detail.trim().length > 0) {
    const trimmed = body.detail.trim();
    return { message: trimmed, details: trimmed };
  }

  if (Array.isArray(body.detail) && body.detail.length > 0) {
    const messages = body.detail
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const fieldPath = Array.isArray(item.loc)
          ? item.loc.filter((part) => part !== "body" && part !== "query").join(".")
          : "";
        const msg = typeof item.msg === "string" ? item.msg : null;
        if (!msg) return null;
        return fieldPath ? `${fieldPath}: ${msg}` : msg;
      })
      .filter((entry): entry is string => Boolean(entry));

    return {
      message: messages.length > 0 ? messages.join("; ") : null,
      details: body.detail,
    };
  }

  return { message: null, details: null };
}

export function parseRetryAfterSeconds(headerValue: string | null): number | null {
  if (!headerValue) {
    return null;
  }
  const numeric = Number(headerValue);
  if (Number.isFinite(numeric) && numeric >= 0) {
    return numeric;
  }
  const parsedDate = Date.parse(headerValue);
  if (!Number.isNaN(parsedDate)) {
    const deltaSeconds = Math.ceil((parsedDate - Date.now()) / 1000);
    return Math.max(0, deltaSeconds);
  }
  return null;
}

const RETRYABLE_CATEGORIES: ReadonlySet<ApiErrorCategory> = new Set([
  "network",
  "timeout",
  "rate_limit",
  "unavailable",
  "server_error",
]);

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

export function isRetryableApiError(error: unknown): boolean {
  if (!isApiError(error)) {
    return false;
  }
  return RETRYABLE_CATEGORIES.has(error.category);
}

export function isValidationApiError(error: unknown): boolean {
  return isApiError(error) && (error.category === "validation" || error.category === "bad_request");
}

export function isProviderUnavailableError(error: unknown): boolean {
  return (
    isApiError(error) &&
    (error.category === "unavailable" ||
      error.category === "network" ||
      error.category === "timeout")
  );
}

export function formatApiError(error: unknown): string {
  if (isApiError(error)) {
    if (error.category === "rate_limit" && error.retryAfterSeconds !== null) {
      return `${error.message} (retry after ${error.retryAfterSeconds}s)`;
    }
    return error.message;
  }
  if (error instanceof Error && error.message.trim().length > 0) {
    return error.message;
  }
  return "An unexpected error occurred while communicating with Gitlee.";
}
