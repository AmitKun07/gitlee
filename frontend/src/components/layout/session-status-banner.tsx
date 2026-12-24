"use client";

import { AlertTriangle, RefreshCw, ServerOff, Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";

export function SessionStatusBanner() {
  const { status, error, errorTitle, isRetrying, retrySessionInitialization } = useSession();

  if (status === "ready" || status === "initializing") {
    return null;
  }

  const isAuthOrAppError = status === "error";
  const Icon =
    status === "unconfigured" ? Settings2 : status === "unavailable" ? ServerOff : AlertTriangle;

  const description =
    status === "unconfigured"
      ? `${error ?? "Backend API base URL is not configured."} Set NEXT_PUBLIC_API_BASE_URL cleanly before connecting to live services.`
      : status === "unavailable"
        ? `Backend services are not connected yet (${error ?? "API unreachable"}). Navigation stays open, while live profiles, analytics, and syncing require the FastAPI backend.`
        : (error ?? "Unable to initialize anonymous browser session.");

  return (
    <div style={{ padding: "12px 16px 0" }}>
      <div
        className={`alert-banner ${isAuthOrAppError ? "alert-error" : "alert-warn"}`}
        role={isAuthOrAppError ? "alert" : "status"}
        aria-live="polite"
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
          flexWrap: "wrap",
        }}
      >
        <div style={{ display: "flex", alignItems: "flex-start", gap: 10, minWidth: 240, flex: 1 }}>
          <Icon size={16} style={{ marginTop: 2, flexShrink: 0 }} />
          <div style={{ display: "grid", gap: 2 }}>
            <strong className="mono" style={{ fontSize: 11.5, letterSpacing: "0.04em" }}>
              {(errorTitle ?? "BACKEND CONNECTION NOTICE").toUpperCase()}
            </strong>
            <span>{description}</span>
          </div>
        </div>

        <Button
          type="button"
          variant="secondary"
          disabled={isRetrying}
          onClick={() => void retrySessionInitialization()}
          style={{ display: "inline-flex", alignItems: "center", gap: 6, flexShrink: 0 }}
        >
          <RefreshCw size={13} />
          {isRetrying ? "Retrying..." : "Retry connection"}
        </Button>
      </div>
    </div>
  );
}
