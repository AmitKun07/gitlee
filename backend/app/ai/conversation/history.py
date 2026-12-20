from app.ai.context.limits import MAX_CONVERSATION_HISTORY_MESSAGES
from app.ai.conversation.schemas import ConversationMessageItem
from app.ai.schemas import AIChatMessage


def to_bounded_chat_history(
    messages: list[ConversationMessageItem],
    *,
    max_messages: int = MAX_CONVERSATION_HISTORY_MESSAGES,
) -> list[AIChatMessage]:
    """Convert recent persisted turns into bounded AIChatMessages excluding snapshots."""
    if not messages or max_messages <= 0:
        return []
    recent = messages[-max_messages:]
    return [AIChatMessage(role=item.role, content=item.content) for item in recent]
