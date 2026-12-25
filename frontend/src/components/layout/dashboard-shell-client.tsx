"use client";

import { AppShell } from "@/components/layout/app-shell";
import { SessionStatusBanner } from "@/components/layout/session-status-banner";
import { useSession } from "@/hooks/use-session";
import {
  resolveSessionBadgeLabel,
  shouldDeferWorkspaceBoot,
} from "@/lib/session/boot-state";

export function DashboardShellClient({ children }: { children: React.ReactNode }) {
  const { session, status } = useSession();
  const label = resolveSessionBadgeLabel(status, session?.masked_id, session?.active);
  const deferChildren = shouldDeferWorkspaceBoot(status);

  return (
    <AppShell sessionLabel={label} sessionActive={status === "ready" && Boolean(session?.active)}>
      <SessionStatusBanner />
      {deferChildren ? (
        <div className="content" role="status" aria-live="polite">
          <div className="card" style={{ maxWidth: 460, display: "grid", gap: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="brand-dot" />
              <span className="mono" style={{ fontSize: 12, fontWeight: 700, letterSpacing: "0.08em" }}>
                INITIALIZING ANONYMOUS SESSION...
              </span>
            </div>
            <p style={{ margin: 0, fontSize: 12.5 }}>
              Establishing your isolated Gitlee browser workspace before loading profile data.
            </p>
          </div>
        </div>
      ) : (
        children
      )}
    </AppShell>
  );
}
