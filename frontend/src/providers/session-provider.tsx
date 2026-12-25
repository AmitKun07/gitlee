"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  classifySessionBootError,
  createSingleFlightBoot,
  verifyAndInitializeSession,
  type SessionBootStatus,
} from "@/lib/session/boot-state";
import { performSessionReplacement } from "@/lib/session/reset";
import {
  getSessionStatus,
  initializeOrReuseSession,
  refreshSession as apiRefreshSession,
  updateSessionPreferences as apiUpdatePreferences,
} from "@/services/session";
import type { ApiErrorCategory } from "@/types/api/common";
import type {
  SessionPreferencesUpdateRequest,
  SessionStatusResponse,
} from "@/types/session";

export type { SessionBootStatus };

export interface SessionContextValue {
  session: SessionStatusResponse | null;
  status: SessionBootStatus;
  error: string | null;
  errorCategory: ApiErrorCategory | "unknown" | null;
  errorTitle: string | null;
  sessionGeneration: number;
  isReplacingSession: boolean;
  isRetrying: boolean;
  retrySessionInitialization: () => Promise<void>;
  refreshSession: () => Promise<void>;
  startNewSession: () => Promise<void>;
  updatePreferences: (payload: SessionPreferencesUpdateRequest) => Promise<void>;
}

const SessionContext = createContext<SessionContextValue | null>(null);

const bootSessionOnce = createSingleFlightBoot(() =>
  verifyAndInitializeSession(initializeOrReuseSession, getSessionStatus),
);

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState<SessionStatusResponse | null>(null);
  const [status, setStatus] = useState<SessionBootStatus>("initializing");
  const [error, setError] = useState<string | null>(null);
  const [errorCategory, setErrorCategory] = useState<ApiErrorCategory | "unknown" | null>(null);
  const [errorTitle, setErrorTitle] = useState<string | null>(null);
  const [sessionGeneration, setSessionGeneration] = useState<number>(1);
  const [isReplacingSession, setIsReplacingSession] = useState<boolean>(false);
  const [isRetrying, setIsRetrying] = useState<boolean>(false);
  const mountedRef = useRef(true);

  const runInit = useCallback(async (isManualRetry = false) => {
    if (isManualRetry) {
      setIsRetrying(true);
    }
    setStatus("initializing");
    setError(null);
    setErrorCategory(null);
    setErrorTitle(null);
    try {
      const result = await bootSessionOnce();
      if (!mountedRef.current) return;
      setSession(result);
      setStatus("ready");
    } catch (err) {
      if (!mountedRef.current) return;
      const classified = classifySessionBootError(err);
      setError(classified.message);
      setErrorCategory(classified.category);
      setErrorTitle(classified.title);
      setStatus(classified.status);
    } finally {
      if (mountedRef.current && isManualRetry) {
        setIsRetrying(false);
      }
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    void runInit(false);
    return () => {
      mountedRef.current = false;
    };
  }, [runInit]);

  const retrySessionInitialization = useCallback(async () => {
    await runInit(true);
  }, [runInit]);

  const refreshSession = useCallback(async () => {
    const next = await apiRefreshSession();
    setSession(next);
    setStatus("ready");
    setError(null);
    setErrorCategory(null);
    setErrorTitle(null);
  }, []);

  const updatePreferences = useCallback(async (payload: SessionPreferencesUpdateRequest) => {
    const next = await apiUpdatePreferences(payload);
    setSession(next);
  }, []);

  const startNewSession = useCallback(async () => {
    setIsReplacingSession(true);
    try {
      const next = await performSessionReplacement(queryClient, {
        onWorkspaceSlugClear: () => {
          if (typeof window !== "undefined") {
            window.localStorage.removeItem("gitlee:active_slug");
            window.dispatchEvent(new Event("gitlee:active-slug-changed"));
          }
        },
      });
      setSession(next);
      setSessionGeneration((prev) => prev + 1);
      setStatus("ready");
      setError(null);
      setErrorCategory(null);
      setErrorTitle(null);
    } finally {
      setIsReplacingSession(false);
    }
  }, [queryClient]);

  const value = useMemo<SessionContextValue>(
    () => ({
      session,
      status,
      error,
      errorCategory,
      errorTitle,
      sessionGeneration,
      isReplacingSession,
      isRetrying,
      retrySessionInitialization,
      refreshSession,
      startNewSession,
      updatePreferences,
    }),
    [
      session,
      status,
      error,
      errorCategory,
      errorTitle,
      sessionGeneration,
      isReplacingSession,
      isRetrying,
      retrySessionInitialization,
      refreshSession,
      startNewSession,
      updatePreferences,
    ],
  );

  return (
    <SessionContext.Provider value={value}>
      <div key={sessionGeneration}>{children}</div>
    </SessionContext.Provider>
  );
}

export function useSessionContext(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) {
    throw new Error("useSession must be used inside SessionProvider.");
  }
  return ctx;
}
