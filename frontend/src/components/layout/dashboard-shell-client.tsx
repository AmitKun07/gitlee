"use client";

import { AppShell } from "@/components/layout/app-shell";
import { useSession } from "@/hooks/use-session";

export function DashboardShellClient({ children }: { children: React.ReactNode }) {
  const { session } = useSession();
  const label = session?.active ? (session.masked_id ?? "ACTIVE SESSION") : "SESSION INACTIVE";

  return (
    <AppShell sessionLabel={label} sessionActive={Boolean(session?.active)}>
      {children}
    </AppShell>
  );
}
