from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.activity import DailyActivity
    from app.models.github import GitHubProfile
    from app.models.leetcode import LeetCodeProfile
    from app.models.sync_job import SyncJob


class DeveloperProfile(Base, TimestampMixin):
    """Unified developer identity profile aggregating platform accounts."""

    __tablename__ = "developer_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="UTC",
        server_default="UTC",
    )
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)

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
