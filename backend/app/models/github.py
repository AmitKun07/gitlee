from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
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


class GitHubProfile(Base, TimestampMixin):
    """Linked GitHub account metadata for a developer profile."""

    __tablename__ = "github_profiles"
    __table_args__ = (
        Index(
            "uq_github_profiles_session_username_lower",
            "anonymous_session_id",
            text("lower(username)"),
            unique=True,
            postgresql_where=text("anonymous_session_id IS NOT NULL"),
        ),
        Index(
            "uq_github_profiles_legacy_username_lower",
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
    provider_user_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile_url: Mapped[str] = mapped_column(String(512), nullable=False)
    public_repos: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    followers: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    following: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    anonymous_session: Mapped[AnonymousSession | None] = relationship(
        back_populates="github_profiles"
    )
    developer_profile: Mapped[DeveloperProfile | None] = relationship(
        back_populates="github_profile"
    )
    activities: Mapped[list[GitHubActivity]] = relationship(
        back_populates="github_profile",
        cascade="all, delete-orphan",
    )
    events: Mapped[list[GitHubEvent]] = relationship(
        back_populates="github_profile",
        cascade="all, delete-orphan",
    )


class GitHubActivity(Base, TimestampMixin):
    """Normalized daily GitHub contribution count by contribution type."""

    __tablename__ = "github_activities"
    __table_args__ = (
        UniqueConstraint(
            "github_profile_id",
            "activity_date",
            "contribution_type",
            name="uq_github_activities_profile_date_type",
        ),
        Index("ix_github_activities_profile_date", "github_profile_id", "activity_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    github_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("github_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    activity_date: Mapped[date] = mapped_column(Date, nullable=False)
    contribution_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    contribution_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="total", server_default="total"
    )

    github_profile: Mapped[GitHubProfile] = relationship(back_populates="activities")


class GitHubEvent(Base, TimestampMixin):
    """Recent public GitHub event record with repository and commit metadata."""

    __tablename__ = "github_events"
    __table_args__ = (
        UniqueConstraint(
            "github_profile_id",
            "provider_event_id",
            name="uq_github_events_profile_event_id",
        ),
        Index("ix_github_events_profile_occurred_at", "github_profile_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    github_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("github_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_event_id: Mapped[str] = mapped_column(String(100), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    repo_name: Mapped[str] = mapped_column(String(255), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    branch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    commit_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    commits_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)

    github_profile: Mapped[GitHubProfile] = relationship(back_populates="events")
