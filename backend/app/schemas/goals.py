from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

GoalType = Literal[
    "leetcode_problems_solved",
    "leetcode_accepted_submissions",
    "active_days",
    "weekly_activity",
    "github_contributions",
    "consistent_weeks",
]

GoalStatus = Literal[
    "in_progress",
    "completed",
    "expired",
    "insufficient_coverage",
]

AchievementCategory = Literal["consistency", "leetcode", "github", "combined"]
MAX_GOAL_RANGE_DAYS = 731


class CreateGoalRequest(BaseModel):
    """Create a measurable developer goal backed by persisted Gitlee metrics."""

    goal_type: GoalType
    title: str = Field(min_length=1, max_length=140)
    target_value: int = Field(ge=1, le=100000)
    start_date: date
    end_date: date

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title must not be empty")
        return cleaned

    @model_validator(mode="after")
    def _validate_window(self) -> "CreateGoalRequest":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        if (self.end_date - self.start_date).days > MAX_GOAL_RANGE_DAYS:
            raise ValueError(f"Goal window must not exceed {MAX_GOAL_RANGE_DAYS} days")
        return self


class UpdateGoalRequest(BaseModel):
    """Update mutable goal target, title, or deadline window."""

    title: str | None = Field(default=None, min_length=1, max_length=140)
    target_value: int | None = Field(default=None, ge=1, le=100000)
    start_date: date | None = None
    end_date: date | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title must not be empty")
        return cleaned


class GoalProgressResponse(BaseModel):
    """Evaluated goal progress with explicit coverage sufficiency & deadline warnings."""

    id: UUID
    developer_slug: str
    goal_type: GoalType
    title: str
    target_value: int
    current_value: int
    progress_pct: float = Field(ge=0.0, le=100.0)
    start_date: date
    end_date: date
    status: GoalStatus
    coverage_sufficient: bool
    data_quality: Literal["complete", "partial", "unavailable"]
    limitation: str | None = None
    deadline_approaching: bool = False
    created_at: datetime
    updated_at: datetime


class AchievementItemResponse(BaseModel):
    """Deterministic milestone achievement with full evidence & coverage provenance."""

    id: UUID
    achievement_code: str
    title: str
    description: str
    category: AchievementCategory
    metric_name: str
    metric_value: int
    threshold_value: int
    earned_date: date
    evidence: dict[str, Any]
    data_quality: str
    coverage_note: str
    newly_earned: bool = False


class ProgressNotificationItem(BaseModel):
    """In-app milestone or deadline notification derived from actual persisted state."""

    kind: Literal["goal_completed", "goal_deadline_approaching", "achievement_earned"]
    title: str
    detail: str
    related_id: str


class GoalsAndProgressSummaryResponse(BaseModel):
    """Unified goals, deterministic achievements, and milestone notifications for a profile."""

    developer_slug: str
    goals: list[GoalProgressResponse] = Field(default_factory=list)
    achievements: list[AchievementItemResponse] = Field(default_factory=list)
    notifications: list[ProgressNotificationItem] = Field(default_factory=list)
