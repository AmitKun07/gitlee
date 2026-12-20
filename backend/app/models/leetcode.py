from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.profile import DeveloperProfile
    from app.models.session import AnonymousSession


class LeetCodeProfile(Base, TimestampMixin):
    """Linked LeetCode account metadata and summary stats."""

    __tablename__ = "leetcode_profiles"
    __table_args__ = (
        Index(
            "uq_leetcode_profiles_session_username_lower",
            "anonymous_session_id",
            text("lower(username)"),
            unique=True,
            postgresql_where=text("anonymous_session_id IS NOT NULL"),
        ),
        Index(
            "uq_leetcode_profiles_legacy_username_lower",
            text("lower(username)"),
            unique=True,
            postgresql_where=text("anonymous_session_id IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    anonymous_session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("anonymous_sessions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    developer_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("developer_profiles.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    username: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    github_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    profile_url: Mapped[str] = mapped_column(String(512), nullable=False)
    ranking: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_solved: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    easy_solved: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    medium_solved: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    hard_solved: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    accepted_submissions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_submissions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    acceptance_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    anonymous_session: Mapped[AnonymousSession | None] = relationship(
        back_populates="leetcode_profiles"
    )
    developer_profile: Mapped[DeveloperProfile | None] = relationship(
        back_populates="leetcode_profile"
    )
    submissions: Mapped[list[LeetCodeSubmission]] = relationship(
        back_populates="leetcode_profile",
        cascade="all, delete-orphan",
    )


class LeetCodeSubmission(Base, TimestampMixin):
    """Historical LeetCode problem submission record with duplicate prevention."""

    __tablename__ = "leetcode_submissions"
    __table_args__ = (
        UniqueConstraint(
            "leetcode_profile_id",
            "dedup_key",
            name="uq_leetcode_submissions_profile_dedup",
        ),
        Index(
            "ix_leetcode_submissions_profile_submitted_at",
            "leetcode_profile_id",
            "submitted_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    leetcode_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leetcode_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_submission_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    dedup_key: Mapped[str] = mapped_column(String(255), nullable=False)
    problem_title: Mapped[str] = mapped_column(String(255), nullable=False)
    problem_slug: Mapped[str | None] = mapped_column(String(255), nullable=True)
    difficulty: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unknown", server_default="unknown"
    )
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    language: Mapped[str | None] = mapped_column(String(64), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    leetcode_profile: Mapped[LeetCodeProfile] = relationship(back_populates="submissions")
