"use client";

import {
  Check,
  Copy,
  Eraser,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { AIEvidenceCard } from "@/components/ai/ai-evidence-card";
import { SafeMarkdown } from "@/components/ai/safe-markdown";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import {
  useClearAIConversationMessages,
  useCreateAIConversation,
  useDeleteAIConversation,
  useSendAIMessage,
} from "@/hooks/mutations/ai-mutations";
import {
  useAIConversation,
  useAIConversations,
  useAIStatus,
} from "@/hooks/queries/ai-queries";
import { useDeveloperProfile } from "@/hooks/queries/profile-queries";
import { useActiveSlug } from "@/hooks/use-active-slug";
import {
  formatAICoachError,
  MAX_AI_INPUT_CHARS,
  SUGGESTED_COACH_QUESTIONS,
} from "@/lib/ai/helpers";
import { getAnalyticsPresetRange } from "@/lib/analytics/transforms";
import { formatApiError } from "@/lib/api/errors";

type CoachRangePreset = "30d" | "90d" | "6m";

const RANGE_LABELS: Array<{ key: CoachRangePreset; label: string }> = [
  { key: "30d", label: "Last 30 days" },
  { key: "90d", label: "Last 90 days" },
  { key: "6m", label: "Last 6 months" },
];

export function AICoachWorkspace() {
  const { activeSlug, selectSlug } = useActiveSlug();
  const [slugInput, setSlugInput] = useState("");
  const [prevSlug, setPrevSlug] = useState("");
  const [preset, setPreset] = useState<CoachRangePreset>("90d");
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null);
  const [draftMessage, setDraftMessage] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [lastFailedQuestion, setLastFailedQuestion] = useState<string | null>(null);

  if (activeSlug !== prevSlug) {
    setPrevSlug(activeSlug);
    setSlugInput(activeSlug);
    setSelectedConversationId(null);
  }

  const presetBounds = getAnalyticsPresetRange(preset);
  const rangeParams = {
    from_date: presetBounds.start_date,
    to_date: presetBounds.end_date,
  };

  const statusQuery = useAIStatus();
  const profileQuery = useDeveloperProfile(activeSlug);
  const resolvedSlug = profileQuery.data?.slug ?? null;
  const profileError = activeSlug && profileQuery.error ? formatApiError(profileQuery.error) : null;

  const conversationsQuery = useAIConversations(resolvedSlug);
  const activeConversationId =
    selectedConversationId ?? conversationsQuery.data?.[0]?.id ?? null;
  const detailQuery = useAIConversation(resolvedSlug, activeConversationId);

  const createConv = useCreateAIConversation();
  const deleteConv = useDeleteAIConversation();
  const clearConv = useClearAIConversationMessages();
  const sendMessage = useSendAIMessage();

  const aiEnabled = statusQuery.data?.enabled ?? false;
  const aiAvailable = statusQuery.data?.available ?? false;
  const isBusy = createConv.isPending || sendMessage.isPending;

  const handleSlugSwitch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!slugInput.trim()) return;
    selectSlug(slugInput);
  };

  const handleCreateSession = async () => {
    if (!resolvedSlug) return;
    const created = await createConv.mutateAsync({
      developer_slug: resolvedSlug,
      from_date: rangeParams.from_date,
      to_date: rangeParams.to_date,
    });
    setSelectedConversationId(created.id);
  };

  const submitQuestion = async (rawQuestion: string) => {
    const clean = rawQuestion.trim();
    if (!resolvedSlug || !clean || !aiEnabled) return;
    setLastFailedQuestion(null);
    try {
      let convId = activeConversationId;
      if (!convId) {
        const created = await createConv.mutateAsync({
          developer_slug: resolvedSlug,
          from_date: rangeParams.from_date,
          to_date: rangeParams.to_date,
        });
        convId = created.id;
        setSelectedConversationId(convId);
      }
      await sendMessage.mutateAsync({
        conversationId: convId,
        payload: {
          developer_slug: resolvedSlug,
          message: clean,
          from_date: rangeParams.from_date,
          to_date: rangeParams.to_date,
        },
      });
      setDraftMessage("");
    } catch {
      setLastFailedQuestion(clean);
    }
  };

  const handleFormSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitQuestion(draftMessage);
  };

  const handleCopy = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1500);
    } catch {
      // Clipboard may be unavailable in restricted contexts
    }
  };

  const mutationError = createConv.error ?? sendMessage.error ?? deleteConv.error ?? clearConv.error;

  return (
    <div className="content">
      <div className="title">
        <div>
          <p className="eyebrow">AI DEVELOPER COACH</p>
          <h1>Conversational Intelligence</h1>
          <p>
            Ask grounded questions about coding consistency, GitHub contributions, LeetCode
            progression, and realistic development habits.
          </p>
        </div>

        <form onSubmit={handleSlugSwitch} style={{ display: "flex", gap: 6 }}>
          <input
            value={slugInput}
            onChange={(e) => setSlugInput(e.target.value)}
            placeholder="Developer slug (e.g. amit)"
            aria-label="Developer slug for AI Coach"
            style={{ width: 170 }}
          />
          <button type="submit" className="btn-secondary">
            Load
          </button>
        </form>
      </div>

      {/* AI availability & disabled guard banner */}
      {statusQuery.data && (!aiEnabled || !aiAvailable) && (
        <div
          className="alert-banner alert-warn"
          role="status"
          style={{
            marginBottom: 16,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 10,
          }}
        >
          <div>
            <strong>
              {!aiEnabled
                ? "AI Coach is disabled in backend configuration"
                : `AI provider (${statusQuery.data.provider}) is currently unavailable`}
            </strong>
            <div style={{ marginTop: 2 }}>
              {statusQuery.data.detail ??
                "Deterministic analytics and insights remain fully available on the Analytics page."}
            </div>
          </div>
          <Link href="/analytics?tab=intelligence" style={{ textDecoration: "none" }}>
            <button type="button" className="btn-secondary">
              View Analytics &amp; Insights
            </button>
          </Link>
        </div>
      )}

      {(!activeSlug || profileError) && !profileQuery.isLoading && (
        <DashboardEmptyState onSelectSlug={selectSlug} initialSlugError={profileError} />
      )}

      {profileQuery.data && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "280px 1fr",
            gap: 16,
            alignItems: "start",
          }}
        >
          {/* Conversation History Sidebar */}
          <aside
            className="card"
            style={{
              width: "100%",
              padding: 16,
              borderRight: "1px solid var(--border)",
              display: "grid",
              gap: 12,
            }}
            aria-label="Coach sessions"
          >
            <button
              type="button"
              onClick={handleCreateSession}
              disabled={isBusy || !resolvedSlug}
              style={{ width: "100%", justifyContent: "center" }}
            >
              <MessageSquarePlus size={15} />
              New conversation
            </button>

            <div style={{ display: "grid", gap: 6 }}>
              <small className="muted" style={{ fontSize: 11, fontWeight: 600 }}>
                Evidence Context Window
              </small>
              <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                {RANGE_LABELS.map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    className={preset === item.key ? undefined : "btn-secondary"}
                    onClick={() => setPreset(item.key)}
                    style={{ padding: "5px 8px", fontSize: 11 }}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>

            <div style={{ display: "grid", gap: 6 }}>
              <small className="muted" style={{ fontSize: 11, fontWeight: 600 }}>
                Recent Sessions ({conversationsQuery.data?.length ?? 0})
              </small>

              {conversationsQuery.isLoading ? (
                <div className="skeleton-block" style={{ height: 64 }} />
              ) : !conversationsQuery.data || conversationsQuery.data.length === 0 ? (
                <div className="muted" style={{ fontSize: 12, padding: "8px 0" }}>
                  No saved sessions yet. Start by picking a question or typing below.
                </div>
              ) : (
                <div style={{ display: "grid", gap: 6 }}>
                  {conversationsQuery.data.map((conv) => {
                    const selected = conv.id === activeConversationId;
                    return (
                      <div
                        key={conv.id}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 6,
                          padding: "8px 10px",
                          borderRadius: 8,
                          background: selected
                            ? "var(--surface-elevated)"
                            : "var(--surface-subtle)",
                          border: selected
                            ? "1px solid var(--accent)"
                            : "1px solid var(--border)",
                        }}
                      >
                        <button
                          type="button"
                          onClick={() => setSelectedConversationId(conv.id)}
                          style={{
                            background: "transparent",
                            color: "var(--text)",
                            padding: 0,
                            flex: 1,
                            justifyContent: "flex-start",
                            textAlign: "left",
                            display: "grid",
                            gap: 2,
                          }}
                        >
                          <span
                            style={{
                              fontSize: 12,
                              fontWeight: 500,
                              overflow: "hidden",
                              textOverflow: "ellipsis",
                              whiteSpace: "nowrap",
                            }}
                          >
                            {conv.title}
                          </span>
                          <small className="muted" style={{ fontSize: 10 }}>
                            {conv.message_count} messages
                          </small>
                        </button>
                        <button
                          type="button"
                          className="btn-secondary"
                          aria-label={`Delete conversation ${conv.title}`}
                          style={{ padding: "4px 6px" }}
                          onClick={() => {
                            if (selected) setSelectedConversationId(null);
                            deleteConv.mutate({
                              conversationId: conv.id,
                              developerSlug: profileQuery.data.slug,
                            });
                          }}
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <small className="muted" style={{ fontSize: 10, lineHeight: 1.4 }}>
              Sessions are stored ephemerally in Redis (24h retention) scoped to slug{" "}
              <code>{profileQuery.data.slug}</code>.
            </small>
          </aside>

          {/* Main Chat Workspace */}
          <section
            className="card"
            style={{ display: "grid", gap: 14, minHeight: 520 }}
            aria-label="AI Coach conversation"
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: 8,
                paddingBottom: 10,
                borderBottom: "1px solid var(--border)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Sparkles size={16} style={{ color: "#8b5cf6" }} />
                <div>
                  <h3>{detailQuery.data?.title ?? "Grounded AI Developer Coach"}</h3>
                  <small className="muted">
                    Context: {rangeParams.from_date} to {rangeParams.to_date} ·{" "}
                    {statusQuery.data
                      ? `${statusQuery.data.provider} (${statusQuery.data.model})`
                      : "Checking provider..."}
                  </small>
                </div>
              </div>

              {activeConversationId && detailQuery.data && detailQuery.data.messages.length > 0 && (
                <button
                  type="button"
                  className="btn-secondary"
                  style={{ padding: "6px 10px", fontSize: 12 }}
                  onClick={() =>
                    clearConv.mutate({
                      conversationId: activeConversationId,
                      developerSlug: profileQuery.data.slug,
                    })
                  }
                >
                  <Eraser size={13} />
                  Clear history
                </button>
              )}
            </div>

            {/* Messages area */}
            <div style={{ display: "grid", gap: 12, maxHeight: 560, overflowY: "auto", paddingRight: 4 }}>
              {detailQuery.isLoading && activeConversationId ? (
                <div className="skeleton-block" style={{ height: 140 }} />
              ) : !detailQuery.data || detailQuery.data.messages.length === 0 ? (
                <div style={{ display: "grid", gap: 12 }}>
                  <div className="empty" style={{ marginTop: 0 }}>
                    Ask a question about <strong>{profileQuery.data.display_name}</strong>&apos;s
                    GitHub contributions, LeetCode progression, consistency, or improvement plan.
                  </div>

                  <div style={{ display: "grid", gap: 8 }}>
                    <small className="muted" style={{ fontSize: 11, fontWeight: 600 }}>
                      Suggested Starter Questions
                    </small>
                    <div
                      style={{
                        display: "grid",
                        gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
                        gap: 8,
                      }}
                    >
                      {SUGGESTED_COACH_QUESTIONS.map((q) => (
                        <button
                          key={q}
                          type="button"
                          className="btn-secondary"
                          disabled={isBusy || !aiEnabled}
                          onClick={() => submitQuestion(q)}
                          style={{
                            justifyContent: "flex-start",
                            textAlign: "left",
                            padding: "10px 12px",
                            fontSize: 12,
                            lineHeight: 1.4,
                          }}
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                detailQuery.data.messages.map((msg) => (
                  <article
                    key={msg.id}
                    style={{
                      padding: 14,
                      borderRadius: 10,
                      background:
                        msg.role === "user"
                          ? "var(--surface-elevated)"
                          : "var(--surface-subtle)",
                      border: "1px solid var(--border)",
                      display: "grid",
                      gap: 8,
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        fontSize: 11,
                      }}
                    >
                      <strong style={{ textTransform: "capitalize" }}>
                        {msg.role === "user" ? profileQuery.data.display_name : "Gitlee AI Coach"}
                      </strong>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <span className="muted">
                          {new Date(msg.created_at).toLocaleTimeString()}
                        </span>
                        {msg.role === "assistant" && (
                          <button
                            type="button"
                            className="btn-secondary"
                            aria-label="Copy assistant response"
                            style={{ padding: "3px 7px", fontSize: 11 }}
                            onClick={() => handleCopy(msg.id, msg.content)}
                          >
                            {copiedId === msg.id ? <Check size={12} /> : <Copy size={12} />}
                          </button>
                        )}
                      </div>
                    </div>

                    <SafeMarkdown content={msg.content} />

                    {msg.structured_response && (
                      <AIEvidenceCard response={msg.structured_response} />
                    )}
                  </article>
                ))
              )}

              {sendMessage.isPending && (
                <div className="card" style={{ padding: 14 }}>
                  <small className="muted">Analyzing grounded developer metrics...</small>
                  <div className="skeleton-block" style={{ height: 48, marginTop: 8 }} />
                </div>
              )}
            </div>

            {mutationError && (
              <div
                className="alert-banner alert-error"
                role="alert"
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 10,
                }}
              >
                <span>{formatAICoachError(mutationError)}</span>
                {lastFailedQuestion && aiEnabled && (
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ padding: "5px 9px", fontSize: 11 }}
                    onClick={() => submitQuestion(lastFailedQuestion)}
                  >
                    <RefreshCw size={12} />
                    Retry
                  </button>
                )}
              </div>
            )}

            {/* Input Form */}
            <form
              onSubmit={handleFormSubmit}
              style={{
                display: "grid",
                gap: 8,
                paddingTop: 10,
                borderTop: "1px solid var(--border)",
              }}
            >
              <div style={{ display: "flex", gap: 8 }}>
                <input
                  value={draftMessage}
                  onChange={(e) => setDraftMessage(e.target.value)}
                  maxLength={MAX_AI_INPUT_CHARS}
                  disabled={isBusy || !aiEnabled}
                  placeholder={
                    aiEnabled
                      ? "Ask about your consistency, LeetCode difficulty, GitHub trends, or 30-day plan..."
                      : "Enable GITLEE_AI_ENABLED=true in backend settings to chat..."
                  }
                  aria-label="Message to AI Developer Coach"
                  style={{ flex: 1 }}
                />
                <button
                  type="submit"
                  disabled={isBusy || !aiEnabled || !draftMessage.trim()}
                >
                  <Send size={14} />
                  {sendMessage.isPending ? "Thinking..." : "Ask"}
                </button>
              </div>
              <div
                className="muted"
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  fontSize: 11,
                }}
              >
                <span>Responses cite verified Gitlee metrics and report missing coverage.</span>
                <span>
                  {draftMessage.length} / {MAX_AI_INPUT_CHARS}
                </span>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
