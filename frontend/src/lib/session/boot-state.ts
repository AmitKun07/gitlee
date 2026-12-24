import { formatApiError, isApiError } from "@/lib/api/errors";
import type { ApiErrorCategory } from "@/types/api/common";

export type SessionBootStatus =
  | "initializing"
  | "ready"
  | "unconfigured"
  | "unavailable"
  | "error";

export interface SessionBootFailureInfo {
  status: "unconfigured" | "unavailable" | "error";
  category: ApiErrorCategory | "unknown";
  title: string;
  message: string;
  nonBlockingNotice: boolean;
}

const UNAVAILABLE_CATEGORIES: ReadonlySet<ApiErrorCategory> = new Set([
  "network",
  "timeout",
  "unavailable",
]);

/**
 * Classify session initialization errors without hiding genuine authorization,
 * CSRF, rate-limit, validation, or backend application errors behind an offline notice.
 */
export function classifySessionBootError(error: unknown): SessionBootFailureInfo {
  const formatted = formatApiError(error);

  if (isApiError(error)) {
    if (error.category === "configuration") {
      return {
        status: "unconfigured",
        category: error.category,
        title: "Backend API configuration required",
        message: formatted,
        nonBlockingNotice: true,
      };
    }
    if (UNAVAILABLE_CATEGORIES.has(error.category)) {
      return {
        status: "unavailable",
        category: error.category,
        title: "Backend services are not connected yet",
        message: formatted,
        nonBlockingNotice: true,
      };
    }
    return {
      status: "error",
      category: error.category,
      title: "Session initialization error",
      message: formatted,
      nonBlockingNotice: false,
    };
  }

  return {
    status: "error",
    category: "unknown",
    title: "Session initialization error",
    message: formatted,
    nonBlockingNotice: false,
  };
}

/**
 * Deduplicate concurrent session initialization calls while cleanly allowing
 * explicit user retries after a failure (without automatic retry loops).
 */
export function createSingleFlightBoot<T>(loader: () => Promise<T>): () => Promise<T> {
  let inFlight: Promise<T> | null = null;
  return () => {
    if (!inFlight) {
      inFlight = loader().finally(() => {
        inFlight = null;
      });
    }
    return inFlight;
  };
}

export function resolveSessionBadgeLabel(
  status: SessionBootStatus,
  maskedId?: string | null,
  active?: boolean,
): string {
  switch (status) {
    case "initializing":
      return "CONNECTING...";
    case "ready":
      return active ? (maskedId ?? "ACTIVE SESSION") : "SESSION INACTIVE";
    case "unconfigured":
      return "API NOT CONFIGURED";
    case "unavailable":
      return "BACKEND OFFLINE";
    case "error":
      return "SESSION ERROR";
  }
}
