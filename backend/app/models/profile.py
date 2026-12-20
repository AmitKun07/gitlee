from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.activity import DailyActivity
    from app.models.github import GitHubProfile
    from app.models.goals import DeveloperAchievement, DeveloperGoal
    from app.models.leetcode import LeetCodeProfile
    from app.models.session import AnonymousSession
    from app.models.share import PublicShare
    from app.models.sync_job import SyncJob


class DeveloperProfile(Base, TimestampMixin):
    """Unified developer identity profile aggregating platform accounts."""

    __tablename__ = "developer_profiles"
    __table_args__ = (
        Index(
            "uq_developer_profiles_session_slug_lower",
            "anonymous_session_id",
            text("lower(slug)"),
            unique=True,
            postgresql_where=text("anonymous_session_id IS NOT NULL"),
        ),
        Index(
            "uq_developer_profiles_legacy_slug_lower",
            text("lower(slug)"),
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
    slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="UTC",
        server_default="UTC",
    )
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)

    anonymous_session: Mapped[AnonymousSession | None] = relationship(
        back_populates="developer_profiles"
    )
    github_profile: Mapped[GitHubProfile | None] = relationship(
        back_populates="developer_profile",
        cascade="save-update, merge",
        passive_deletes=True,
        uselist=False,
    )
    leetcode_profile: Mapped[LeetCodeProfile | None] = relationship(
        back_populates="developer_profile",
        cascade="save-update, merge",
        passive_deletes=True,
        uselist=False,
    )
    daily_activities: Mapped[list[DailyActivity]] = relationship(
        back_populates="developer_profile",
        cascade="all, delete-orphan",
    )
    sync_jobs: Mapped[list[SyncJob]] = relationship(
        back_populates="developer_profile",
        cascade="all, delete-orphan",
    )
    public_share: Mapped[PublicShare | None] = relationship(
        back_populates="developer_profile",
        cascade="all, delete-orphan",
        uselist=False,
    )
    goals: Mapped[list[DeveloperGoal]] = relationship(
        back_populates="developer_profile",
        cascade="all, delete-orphan",
    )
    achievements: Mapped[list[DeveloperAchievement]] = relationship(
        back_populates="developer_profile",
        cascade="all, delete-orphan",
    )
