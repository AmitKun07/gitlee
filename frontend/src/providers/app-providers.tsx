"use client";

import type { ReactNode } from "react";
import { PwaProvider } from "@/providers/pwa-provider";
import { QueryProvider } from "@/providers/query-provider";
import { SessionProvider } from "@/providers/session-provider";

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <QueryProvider>
      <SessionProvider>
        <PwaProvider>{children}</PwaProvider>
      </SessionProvider>
    </QueryProvider>
  );
}
