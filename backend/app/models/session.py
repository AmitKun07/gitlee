from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.github import GitHubProfile
    from app.models.leetcode import LeetCodeProfile
    from app.models.profile import DeveloperProfile
    from app.models.share import PublicShare


class AnonymousSession(Base, TimestampMixin):
    """Persistent anonymous browser session owning isolated Gitlee developer resources."""

    __tablename__ = "anonymous_sessions"
    __table_args__ = (
        Index("ix_anonymous_sessions_expires_at", "expires_at"),
        Index("ix_anonymous_sessions_revoked_at", "revoked_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    session_token_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
    )
    masked_id: Mapped[str] = mapped_column(String(32), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    developer_profiles: Mapped[list[DeveloperProfile]] = relationship(
        back_populates="anonymous_session",
        cascade="all, delete-orphan",
    )
    github_profiles: Mapped[list[GitHubProfile]] = relationship(
        back_populates="anonymous_session",
        cascade="all, delete-orphan",
    )
    leetcode_profiles: Mapped[list[LeetCodeProfile]] = relationship(
        back_populates="anonymous_session",
        cascade="all, delete-orphan",
    )
    public_shares: Mapped[list[PublicShare]] = relationship(
        back_populates="anonymous_session",
        cascade="all, delete-orphan",
    )
