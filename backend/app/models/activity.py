from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.profile import DeveloperProfile


class DailyActivity(Base, TimestampMixin):
    """Pre-aggregated daily developer activity across GitHub and LeetCode."""

    __tablename__ = "daily_activities"
    __table_args__ = (
        UniqueConstraint(
            "developer_profile_id",
            "activity_date",
            name="uq_daily_activities_profile_date",
        ),
        Index("ix_daily_activities_profile_date", "developer_profile_id", "activity_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    developer_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("developer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    activity_date: Mapped[date] = mapped_column(Date, nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="UTC", server_default="UTC"
    )
    github_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    leetcode_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    total_activity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    activity_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="none", server_default="none"
    )

    developer_profile: Mapped[DeveloperProfile] = relationship(back_populates="daily_activities")
