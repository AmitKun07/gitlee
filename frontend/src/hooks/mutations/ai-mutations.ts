"use client";

import { useMutation, useQueryClient, type UseMutationResult } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api/errors";
import { invalidateAIConversations } from "@/lib/query/invalidation";
import {
  clearAIConversationMessages,
  createAIConversation,
  deleteAIConversation,
  sendAIConversationMessage,
  sendSingleTurnChat,
} from "@/services/ai";
import type {
  ConversationDetail,
  ConversationTurnResponse,
  CreateConversationRequest,
  SendMessageRequest,
  SingleTurnChatRequest,
  SingleTurnChatResponse,
} from "@/types/api/ai";

export function useCreateAIConversation(): UseMutationResult<
  ConversationDetail,
  ApiError,
  CreateConversationRequest
> {
  const queryClient = useQueryClient();
  return useMutation<ConversationDetail, ApiError, CreateConversationRequest>({
    mutationFn: (payload) => createAIConversation(payload),
    onSuccess: async (detail) => {
      await invalidateAIConversations(queryClient, detail.developer_slug, detail.id);
    },
  });
}

export function useDeleteAIConversation(): UseMutationResult<
  void,
  ApiError,
  { conversationId: string; developerSlug: string }
> {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, { conversationId: string; developerSlug: string }>({
    mutationFn: ({ conversationId, developerSlug }) =>
      deleteAIConversation(conversationId, developerSlug),
    onSuccess: async (_, variables) => {
      await invalidateAIConversations(
        queryClient,
        variables.developerSlug,
        variables.conversationId,
      );
    },
  });
}

export function useClearAIConversationMessages(): UseMutationResult<
  ConversationDetail,
  ApiError,
  { conversationId: string; developerSlug: string }
> {
  const queryClient = useQueryClient();
  return useMutation<
    ConversationDetail,
    ApiError,
    { conversationId: string; developerSlug: string }
  >({
    mutationFn: ({ conversationId, developerSlug }) =>
      clearAIConversationMessages(conversationId, developerSlug),
    onSuccess: async (detail) => {
      await invalidateAIConversations(queryClient, detail.developer_slug, detail.id);
    },
  });
}

export function useSendAIMessage(): UseMutationResult<
  ConversationTurnResponse,
  ApiError,
  { conversationId: string; payload: SendMessageRequest }
> {
  const queryClient = useQueryClient();
  return useMutation<
    ConversationTurnResponse,
    ApiError,
    { conversationId: string; payload: SendMessageRequest }
  >({
    mutationFn: ({ conversationId, payload }) =>
      sendAIConversationMessage(conversationId, payload),
    onSuccess: async (turn) => {
      await invalidateAIConversations(queryClient, turn.developer_slug, turn.conversation_id);
    },
  });
}

export function useSingleTurnChat(): UseMutationResult<
  SingleTurnChatResponse,
  ApiError,
  SingleTurnChatRequest
> {
  return useMutation<SingleTurnChatResponse, ApiError, SingleTurnChatRequest>({
    mutationFn: (payload) => sendSingleTurnChat(payload),
  });
}
