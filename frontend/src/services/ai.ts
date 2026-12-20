import { apiClient } from "@/lib/api";
import type {
  AIProviderHealth,
  ConversationDetail,
  ConversationSummary,
  ConversationTurnResponse,
  CreateConversationRequest,
  SendMessageRequest,
  SingleTurnChatRequest,
  SingleTurnChatResponse,
} from "@/types/api/ai";
import type { RequestOptions } from "@/types/api/common";

export type * from "@/types/api/ai";

export function getAIStatus(requestOptions?: RequestOptions): Promise<AIProviderHealth> {
  return apiClient.get<AIProviderHealth>("/api/v1/ai/status", requestOptions);
}

export function sendSingleTurnChat(
  payload: SingleTurnChatRequest,
  requestOptions?: RequestOptions,
): Promise<SingleTurnChatResponse> {
  return apiClient.post<SingleTurnChatResponse, SingleTurnChatRequest>(
    "/api/v1/ai/chat",
    payload,
    requestOptions,
  );
}

export function listAIConversations(
  developerSlug: string,
  requestOptions?: RequestOptions,
): Promise<ConversationSummary[]> {
  return apiClient.get<ConversationSummary[]>("/api/v1/ai/conversations", {
    ...requestOptions,
    params: { developer_slug: developerSlug.trim().toLowerCase() },
  });
}

export function createAIConversation(
  payload: CreateConversationRequest,
  requestOptions?: RequestOptions,
): Promise<ConversationDetail> {
  return apiClient.post<ConversationDetail, CreateConversationRequest>(
    "/api/v1/ai/conversations",
    payload,
    requestOptions,
  );
}

export function getAIConversation(
  conversationId: string,
  developerSlug: string,
  requestOptions?: RequestOptions,
): Promise<ConversationDetail> {
  return apiClient.get<ConversationDetail>(
    `/api/v1/ai/conversations/${encodeURIComponent(conversationId)}`,
    {
      ...requestOptions,
      params: { developer_slug: developerSlug.trim().toLowerCase() },
    },
  );
}

export function deleteAIConversation(
  conversationId: string,
  developerSlug: string,
  requestOptions?: RequestOptions,
): Promise<void> {
  return apiClient.delete<void>(
    `/api/v1/ai/conversations/${encodeURIComponent(conversationId)}`,
    {
      ...requestOptions,
      params: { developer_slug: developerSlug.trim().toLowerCase() },
    },
  );
}

export function clearAIConversationMessages(
  conversationId: string,
  developerSlug: string,
  requestOptions?: RequestOptions,
): Promise<ConversationDetail> {
  return apiClient.delete<ConversationDetail>(
    `/api/v1/ai/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      ...requestOptions,
      params: { developer_slug: developerSlug.trim().toLowerCase() },
    },
  );
}

export function sendAIConversationMessage(
  conversationId: string,
  payload: SendMessageRequest,
  requestOptions?: RequestOptions,
): Promise<ConversationTurnResponse> {
  return apiClient.post<ConversationTurnResponse, SendMessageRequest>(
    `/api/v1/ai/conversations/${encodeURIComponent(conversationId)}/messages`,
    payload,
    requestOptions,
  );
}
