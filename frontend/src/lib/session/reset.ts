import type { QueryClient } from "@tanstack/react-query";
import { initializeOrReuseSession, revokeSession } from "@/services/session";
import type { SessionStatusResponse } from "@/types/session";

export async function performSessionReplacement(
  queryClient: QueryClient,
  options?: {
    onWorkspaceSlugClear?: () => void;
  },
): Promise<SessionStatusResponse> {
  await queryClient.cancelQueries();
  try {
    await revokeSession();
  } catch {
    // Proceed even if old session was already expired/revoked on the server
  }
  queryClient.clear();
  options?.onWorkspaceSlugClear?.();
  return initializeOrReuseSession();
}
