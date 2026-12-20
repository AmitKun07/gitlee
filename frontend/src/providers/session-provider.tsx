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
import { formatApiError } from "@/lib/api/errors";
import { performSessionReplacement } from "@/lib/session/reset";
import {
  initializeOrReuseSession,
  refreshSession as apiRefreshSession,
  updateSessionPreferences as apiUpdatePreferences,
} from "@/services/session";
import type {
  SessionPreferencesUpdateRequest,
  SessionStatusResponse,
} from "@/types/session";

export type SessionBootStatus = "initializing" | "ready" | "error";

export interface SessionContextValue {
  session: SessionStatusResponse | null;
  status: SessionBootStatus;
  error: string | null;
  sessionGeneration: number;
  isReplacingSession: boolean;
  refreshSession: () => Promise<void>;
  startNewSession: () => Promise<void>;
  updatePreferences: (payload: SessionPreferencesUpdateRequest) => Promise<void>;
}

const SessionContext = createContext<SessionContextValue | null>(null);

let inFlightBootPromise: Promise<SessionStatusResponse> | null = null;

function bootSessionOnce(): Promise<SessionStatusResponse> {
  if (!inFlightBootPromise) {
    inFlightBootPromise = initializeOrReuseSession().finally(() => {
      inFlightBootPromise = null;
    });
  }
  return inFlightBootPromise;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState<SessionStatusResponse | null>(null);
  const [status, setStatus] = useState<SessionBootStatus>("initializing");
  const [error, setError] = useState<string | null>(null);
  const [sessionGeneration, setSessionGeneration] = useState<number>(1);
  const [isReplacingSession, setIsReplacingSession] = useState<boolean>(false);
  const mountedRef = useRef(true);

  const runInit = useCallback(async () => {
    setStatus("initializing");
    setError(null);
    try {
      const result = await bootSessionOnce();
      if (!mountedRef.current) return;
      setSession(result);
      setStatus("ready");
    } catch (err) {
      if (!mountedRef.current) return;
      setError(formatApiError(err));
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    void runInit();
    return () => {
      mountedRef.current = false;
    };
  }, [runInit]);

  const refreshSession = useCallback(async () => {
    const next = await apiRefreshSession();
    setSession(next);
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
    } finally {
      setIsReplacingSession(false);
    }
  }, [queryClient]);

  const value = useMemo<SessionContextValue>(
    () => ({
      session,
      status,
      error,
      sessionGeneration,
      isReplacingSession,
      refreshSession,
      startNewSession,
      updatePreferences,
    }),
    [
      session,
      status,
      error,
      sessionGeneration,
      isReplacingSession,
      refreshSession,
      startNewSession,
      updatePreferences,
    ],
  );

  if (status === "initializing") {
    return (
      <SessionContext.Provider value={value}>
        <div
          style={{
            minHeight: "100vh",
            display: "grid",
            placeItems: "center",
            background: "var(--bg)",
            color: "var(--text)",
            padding: 24,
          }}
          role="status"
          aria-live="polite"
        >
          <div
            className="card"
            style={{
              maxWidth: 420,
              width: "100%",
              display: "grid",
              gap: 8,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="brand-dot" />
              <span className="mono" style={{ fontSize: 12, fontWeight: 700, letterSpacing: "0.08em" }}>
                INITIALIZING GITLEE SESSION...
              </span>
            </div>
            <p style={{ margin: 0, fontSize: 12.5 }}>Preparing your developer workspace.</p>
          </div>
        </div>
      </SessionContext.Provider>
    );
  }

  if (status === "error") {
    return (
      <SessionContext.Provider value={value}>
        <div
          style={{
            minHeight: "100vh",
            display: "grid",
            placeItems: "center",
            background: "var(--bg)",
            color: "var(--text)",
            padding: 24,
          }}
        >
          <div className="card" style={{ maxWidth: 460, width: "100%", display: "grid", gap: 12 }}>
            <div className="mono" style={{ fontSize: 12, fontWeight: 700 }}>
              SESSION INITIALIZATION FAILED
            </div>
            <div className="alert-banner alert-error" role="alert">
              {error ?? "Unable to initialize anonymous browser session."}
            </div>
            <div>
              <button type="button" onClick={() => void runInit()}>
                Retry session initialization
              </button>
            </div>
          </div>
        </div>
      </SessionContext.Provider>
    );
  }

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
