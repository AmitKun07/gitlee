from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import ActivityType


def validate_optional_timezone(value: str | None) -> str | None:
    """Validate an optional IANA timezone string."""
    if value is None:
        return None
    cleaned = value.strip()
    try:
        ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Invalid IANA timezone '{value}'") from exc
    return cleaned


class DeveloperIdentitySummary(BaseModel):
    """Developer metadata included in unified activity responses."""

    slug: str
    display_name: str
    timezone: str


class ActivityDateRange(BaseModel):
    """Inclusive local calendar date window."""

    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def _validate_order(self) -> "ActivityDateRange":
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("start_date must be on or before end_date")
        return self


class ActivityDayItem(BaseModel):
    """Normalized daily activity record exposed in the unified calendar."""

    date: date
    timezone: str = "UTC"
    github_count: int = Field(ge=0)
    leetcode_count: int = Field(ge=0)
    total_activity: int = Field(ge=0)
    activity_type: ActivityType
    intensity: int = Field(ge=0, le=4)


class ProviderCoverageItem(BaseModel):
    """Coverage metadata describing observed history and known provider bounds."""

    connected: bool
    synced: bool
    last_synced_at: datetime | None = None
    coverage_start: date | None = None
    coverage_end: date | None = None
    history_complete: bool | None = None
    limitation: str | None = None


class ActivityCoverageSchema(BaseModel):
    """Independent coverage metadata for GitHub and LeetCode."""

    github: ProviderCoverageItem
    leetcode: ProviderCoverageItem


class ActivitySummaryMetrics(BaseModel):
    """Aggregated metrics computed across persisted daily activity records."""

    github_total: int = Field(default=0, ge=0)
    leetcode_total: int = Field(default=0, ge=0)
    total_activity: int = Field(default=0, ge=0)
    active_days: int = Field(default=0, ge=0)
    github_only_days: int = Field(default=0, ge=0)
    leetcode_only_days: int = Field(default=0, ge=0)
    both_days: int = Field(default=0, ge=0)
    average_per_active_day: float = Field(default=0.0, ge=0.0)
    most_active_date: date | None = None
    most_active_count: int = Field(default=0, ge=0)


class StreakSummaryMetrics(BaseModel):
    """Streak metrics computed over the developer's local calendar dates."""

    current_streak: int = Field(default=0, ge=0)
    longest_streak: int = Field(default=0, ge=0)
    github_longest_streak: int = Field(default=0, ge=0)
    leetcode_longest_streak: int = Field(default=0, ge=0)
    total_active_days: int = Field(default=0, ge=0)
    last_active_date: date | None = None
    timezone: str = "UTC"
    based_on_recorded_activity: bool = True


class UnifiedCalendarResponse(BaseModel):
    """Unified developer contribution calendar response."""

    developer: DeveloperIdentitySummary
    range: ActivityDateRange
    summary: ActivitySummaryMetrics
    days: list[ActivityDayItem] = Field(default_factory=list)
    coverage: ActivityCoverageSchema


class ActivitySummaryResponse(BaseModel):
    """Cross-platform activity summary and streak response."""

    developer: DeveloperIdentitySummary
    range: ActivityDateRange
    summary: ActivitySummaryMetrics
    streaks: StreakSummaryMetrics
    coverage: ActivityCoverageSchema


class ActivityStreaksResponse(BaseModel):
    """Dedicated streak metrics response."""

    developer: DeveloperIdentitySummary
    streaks: StreakSummaryMetrics
    coverage: ActivityCoverageSchema


class ActivityRebuildRequest(BaseModel):
    """Request payload for triggering a bounded activity calendar rebuild."""

    start_date: date | None = None
    end_date: date | None = None
    async_execution: bool = False

    @model_validator(mode="after")
    def _validate_range(self) -> "ActivityRebuildRequest":
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("start_date must be on or before end_date")
        if (
            self.start_date is not None
            and self.end_date is not None
            and (self.end_date - self.start_date).days > 731
        ):
            raise ValueError("Rebuild date range must not exceed 731 days")
        return self

    @field_validator("start_date", "end_date")
    @classmethod
    def _not_in_far_future(cls, value: date | None) -> date | None:
        return value


class ActivityRebuildResponse(BaseModel):
    """Response payload describing a synchronous or queued activity rebuild."""

    developer_slug: str
    status: str
    timezone: str
    range: ActivityDateRange
    days_updated: int = Field(default=0, ge=0)
    task_id: str | None = None
    error: str | None = None
