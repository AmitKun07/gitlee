export type AnalyticsTargetTab = "unified" | "intelligence" | "github" | "leetcode";

export interface AITokenUsage {
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
}

export interface AIModelMetadata {
  provider: string;
  model: string;
  usage: AITokenUsage | null;
  latency_ms: number | null;
}

export interface AIProviderHealth {
  enabled: boolean;
  provider: string;
  model: string;
  available: boolean;
  detail: string | null;
}

export interface EvidenceReference {
  metric: string;
  label: string;
  value: string;
  period: string;
  source: string;
  analytics_tab: AnalyticsTargetTab;
}

export interface SupportingInsightRef {
  id: string;
  title: string;
  category: string;
  sentiment: string;
  data_quality: string;
}

export interface AIResponse {
  answer: string;
  observed_facts: string[];
  interpretations: string[];
  recommendations: string[];
  unavailable_information: string[];
  supporting_metrics: EvidenceReference[];
  supporting_insights: SupportingInsightRef[];
  limitations: string[];
  generated_at: string;
  model_metadata: AIModelMetadata;
}

export interface ConversationMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  structured_response: AIResponse | null;
  model_metadata: AIModelMetadata | null;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  developer_slug: string;
  title: string;
  from_date: string | null;
  to_date: string | null;
  message_count: number;
  persistence_mode: "ephemeral_redis";
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ConversationMessageItem[];
  ownership_notice: string;
}

export interface ConversationTurnResponse {
  conversation_id: string;
  developer_slug: string;
  user_message: ConversationMessageItem;
  assistant_message: ConversationMessageItem;
  response: AIResponse;
}

export interface SingleTurnChatResponse {
  developer_slug: string;
  question: string;
  response: AIResponse;
  context_generated_at: string;
  context_truncated: boolean;
}

export interface CreateConversationRequest {
  developer_slug: string;
  title?: string | null;
  from_date?: string | null;
  to_date?: string | null;
}

export interface SendMessageRequest {
  developer_slug: string;
  message: string;
  from_date?: string | null;
  to_date?: string | null;
}

export interface SingleTurnChatRequest {
  developer_slug: string;
  message: string;
  from_date?: string | null;
  to_date?: string | null;
}
