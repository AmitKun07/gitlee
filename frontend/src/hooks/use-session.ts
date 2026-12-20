"use client";

import { useSessionContext, type SessionContextValue } from "@/providers/session-provider";

export function useSession(): SessionContextValue {
  return useSessionContext();
}
