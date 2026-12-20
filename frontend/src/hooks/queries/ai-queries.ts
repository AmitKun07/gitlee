"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import type { QueryHookOptions } from "@/hooks/queries/profile-queries";
import type { ApiError } from "@/lib/api/errors";
import { queryKeys } from "@/lib/query/query-keys";
import { getAIConversation, getAIStatus, listAIConversations } from "@/services/ai";
import type { AIProviderHealth, ConversationDetail, ConversationSummary } from "@/types/api/ai";

export function useAIStatus(
  options?: QueryHookOptions<AIProviderHealth>,
): UseQueryResult<AIProviderHealth, ApiError> {
  return useQuery<AIProviderHealth, ApiError>({
    queryKey: queryKeys.ai.status(),
    queryFn: ({ signal }) => getAIStatus({ signal }),
    staleTime: 60_000,
    ...options,
  });
}

export function useAIConversations(
  developerSlug: string | null | undefined,
  options?: QueryHookOptions<ConversationSummary[]>,
): UseQueryResult<ConversationSummary[], ApiError> {
  const cleanSlug = developerSlug?.trim() ?? "";
  return useQuery<ConversationSummary[], ApiError>({
    queryKey: queryKeys.ai.conversations(cleanSlug),
    queryFn: ({ signal }) => listAIConversations(cleanSlug, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && (options?.enabled ?? true),
  });
}

export function useAIConversation(
  developerSlug: string | null | undefined,
  conversationId: string | null | undefined,
  options?: QueryHookOptions<ConversationDetail>,
): UseQueryResult<ConversationDetail, ApiError> {
  const cleanSlug = developerSlug?.trim() ?? "";
  const cleanId = conversationId?.trim() ?? "";
  return useQuery<ConversationDetail, ApiError>({
    queryKey: queryKeys.ai.conversation(cleanSlug, cleanId),
    queryFn: ({ signal }) => getAIConversation(cleanId, cleanSlug, { signal }),
    ...options,
    enabled: Boolean(cleanSlug) && Boolean(cleanId) && (options?.enabled ?? true),
  });
}
