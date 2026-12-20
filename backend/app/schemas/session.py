from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SessionQuotaLimits(BaseModel):
    """Actual configured backend limits governing an anonymous browser session."""

    max_profiles: int
    max_provider_links: int
    ai_enabled: bool
    ai_requests_per_minute: int
    ai_max_input_chars: int
    session_ttl_hours: int
    session_max_lifetime_days: int


class SessionPreferences(BaseModel):
    """Session-scoped non-sensitive UI/workspace preferences."""

    default_range_preset: Literal["7d", "30d", "90d", "6m", "12m"] = "90d"
    compact_tables: bool = True


class SessionStatusResponse(BaseModel):
    """Public anonymous session status metadata (never exposes raw session tokens)."""

    active: bool
    masked_id: str | None = None
    created_at: datetime | None = None
    last_seen_at: datetime | None = None
    expires_at: datetime | None = None
    preferences: SessionPreferences = Field(default_factory=SessionPreferences)
    limits: SessionQuotaLimits
    data_notice: str = (
        "Your Gitlee profiles, linked provider information, analytics, comparisons, and "
        "conversations are scoped to this browser session. There is no login account."
    )


class SessionPreferencesUpdateRequest(BaseModel):
    """Update non-sensitive preferences stored for the active session."""

    default_range_preset: Literal["7d", "30d", "90d", "6m", "12m"] | None = None
    compact_tables: bool | None = None


class SessionRevokeResponse(BaseModel):
    """Confirmation returned after terminating the current anonymous browser session."""

    revoked: bool
    masked_id: str | None = None
    detail: str
