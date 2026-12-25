import { ApiError, formatApiError, isApiError } from "@/lib/api/errors";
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

/**
 * Prevent workspace pages from mounting and issuing profile/analytics requests
 * while initial POST /api/v1/session handshake is still in flight.
 */
export function shouldDeferWorkspaceBoot(status: SessionBootStatus): boolean {
  return status === "initializing";
}

/**
 * Initialize or reuse the anonymous session via POST /api/v1/session, then
 * immediately verify with GET /api/v1/session that the browser actually stored
 * and transmitted the HttpOnly session cookie (avoiding false "ACTIVE" states
 * when third-party cookie rules drop Set-Cookie).
 */
export async function verifyAndInitializeSession<T extends { active: boolean }>(
  initFn: () => Promise<T>,
  statusFn: () => Promise<T>,
): Promise<T> {
  await initFn();
  const verified = await statusFn();
  if (!verified.active) {
    throw new ApiError({
      status: 401,
      category: "unauthorized",
      message:
        "Anonymous session cookie was not stored or transmitted by the browser. Ensure same-origin API proxying or first-party cookie support is active.",
      url: "/api/v1/session",
    });
  }
  return verified;
}
