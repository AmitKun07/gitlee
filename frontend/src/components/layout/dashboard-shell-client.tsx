"use client";

import { AppShell } from "@/components/layout/app-shell";
import { SessionStatusBanner } from "@/components/layout/session-status-banner";
import { useSession } from "@/hooks/use-session";
import { resolveSessionBadgeLabel } from "@/lib/session/boot-state";

export function DashboardShellClient({ children }: { children: React.ReactNode }) {
  const { session, status } = useSession();
  const label = resolveSessionBadgeLabel(status, session?.masked_id, session?.active);

  return (
    <AppShell sessionLabel={label} sessionActive={status === "ready" && Boolean(session?.active)}>
      <SessionStatusBanner />
      {children}
    </AppShell>
  );
}
