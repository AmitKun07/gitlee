from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.ai.context.limits import MAX_AI_RANGE_DAYS, MAX_USER_MESSAGE_CHARS
from app.ai.schemas import AIModelMetadata, AIResponse
from app.schemas.profile import SLUG_PATTERN


def _normalize_slug(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or not SLUG_PATTERN.match(cleaned):
        raise ValueError(
            "developer_slug must contain lowercase alphanumeric characters and hyphens only"
        )
    return cleaned


class CreateConversationRequest(BaseModel):
    """Create a workspace-scoped ephemeral AI Coach conversation."""

    developer_slug: str = Field(min_length=1, max_length=100)
    title: str | None = Field(default=None, max_length=140)
    from_date: date | None = None
    to_date: date | None = None

    @field_validator("developer_slug")
    @classmethod
    def _validate_slug(cls, value: str) -> str:
        return _normalize_slug(value)

    @model_validator(mode="after")
    def _validate_dates(self) -> "CreateConversationRequest":
        if (
            self.from_date is not None
            and self.to_date is not None
            and self.from_date > self.to_date
        ):
            raise ValueError("from_date must be on or before to_date")
        if (
            self.from_date is not None
            and self.to_date is not None
            and (self.to_date - self.from_date).days > MAX_AI_RANGE_DAYS
        ):
            raise ValueError(f"Date range must not exceed {MAX_AI_RANGE_DAYS} days")
        return self


class SendMessageRequest(BaseModel):
    """Submit a question into an existing developer conversation."""

    developer_slug: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=MAX_USER_MESSAGE_CHARS)
    from_date: date | None = None
    to_date: date | None = None

    @field_validator("developer_slug")
    @classmethod
    def _validate_slug(cls, value: str) -> str:
        return _normalize_slug(value)

    @model_validator(mode="after")
    def _validate_dates(self) -> "SendMessageRequest":
        if (
            self.from_date is not None
            and self.to_date is not None
            and self.from_date > self.to_date
        ):
            raise ValueError("from_date must be on or before to_date")
        if (
            self.from_date is not None
            and self.to_date is not None
            and (self.to_date - self.from_date).days > MAX_AI_RANGE_DAYS
        ):
            raise ValueError(f"Date range must not exceed {MAX_AI_RANGE_DAYS} days")
        return self


class SingleTurnChatRequest(BaseModel):
    """Stateless single-turn grounded Q&A request."""

    developer_slug: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=MAX_USER_MESSAGE_CHARS)
    from_date: date | None = None
    to_date: date | None = None

    @field_validator("developer_slug")
    @classmethod
    def _validate_slug(cls, value: str) -> str:
        return _normalize_slug(value)

    @model_validator(mode="after")
    def _validate_dates(self) -> "SingleTurnChatRequest":
        if (
            self.from_date is not None
            and self.to_date is not None
            and self.from_date > self.to_date
        ):
            raise ValueError("from_date must be on or before to_date")
        if (
            self.from_date is not None
            and self.to_date is not None
            and (self.to_date - self.from_date).days > MAX_AI_RANGE_DAYS
        ):
            raise ValueError(f"Date range must not exceed {MAX_AI_RANGE_DAYS} days")
        return self


class ConversationMessageItem(BaseModel):
    """Persisted conversational turn without duplicate developer context dumps."""

    id: UUID
    role: Literal["user", "assistant"]
    content: str
    structured_response: AIResponse | None = None
    model_metadata: AIModelMetadata | None = None
    created_at: datetime


class ConversationSummary(BaseModel):
    """Compact conversation listing metadata."""

    id: UUID
    developer_slug: str
    title: str
    from_date: date | None = None
    to_date: date | None = None
    message_count: int = Field(default=0, ge=0)
    persistence_mode: Literal["ephemeral_redis"] = "ephemeral_redis"
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationSummary):
    """Full workspace-scoped conversation with message turns."""

    messages: list[ConversationMessageItem] = Field(default_factory=list)
    ownership_notice: str = (
        "Conversations are scoped by workspace developer_slug with 24h ephemeral Redis retention; "
        "cryptographic user authentication is not yet enabled."
    )


class ConversationTurnResponse(BaseModel):
    """Response returned after adding a user turn + grounded AI Coach reply."""

    conversation_id: UUID
    developer_slug: str
    user_message: ConversationMessageItem
    assistant_message: ConversationMessageItem
    response: AIResponse


class SingleTurnChatResponse(BaseModel):
    """Response returned by POST /api/v1/ai/chat."""

    developer_slug: str
    question: str
    response: AIResponse
    context_generated_at: datetime
    context_truncated: bool
