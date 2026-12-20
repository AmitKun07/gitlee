from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.profile import DeveloperProfile


class DeveloperGoal(Base, TimestampMixin):
    """Session-scoped measurable developer goal tied to a DeveloperProfile."""

    __tablename__ = "developer_goals"
    __table_args__ = (
        CheckConstraint("target_value > 0", name="target_value_positive"),
        CheckConstraint("start_date <= end_date", name="valid_date_window"),
        Index("ix_developer_goals_profile_dates", "developer_profile_id", "start_date", "end_date"),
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
        index=True,
    )
    goal_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    target_value: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)

    developer_profile: Mapped[DeveloperProfile] = relationship(back_populates="goals")


class DeveloperAchievement(Base, TimestampMixin):
    """Deterministic milestone achievement earned and persisted with supporting evidence."""

    __tablename__ = "developer_achievements"
    __table_args__ = (
        UniqueConstraint(
            "developer_profile_id",
            "achievement_code",
            name="uq_developer_achievements_profile_code",
        ),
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
        index=True,
    )
    achievement_code: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(80), nullable=False)
    metric_value: Mapped[int] = mapped_column(Integer, nullable=False)
    threshold_value: Mapped[int] = mapped_column(Integer, nullable=False)
    earned_date: Mapped[date] = mapped_column(Date, nullable=False)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    data_quality: Mapped[str] = mapped_column(String(32), nullable=False)
    coverage_note: Mapped[str] = mapped_column(Text, nullable=False)

    developer_profile: Mapped[DeveloperProfile] = relationship(back_populates="achievements")
