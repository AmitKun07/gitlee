from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ActivityType


class DeveloperIdentitySummary(BaseModel):
    """Developer metadata embedded in unified activity responses."""

    model_config = ConfigDict(extra="ignore")

    slug: str
    display_name: str
    timezone: str


class ActivityDateRange(BaseModel):
    """Inclusive date range returned by activity endpoints."""

    model_config = ConfigDict(extra="ignore")

    start_date: date | None = None
    end_date: date | None = None


class ActivityDayItem(BaseModel):
    """Unified daily activity record with heatmap intensity."""

    model_config = ConfigDict(extra="ignore")

    date: date
    timezone: str = "UTC"
    github_count: int = 0
    leetcode_count: int = 0
    total_activity: int = 0
    activity_type: ActivityType
    intensity: int = Field(ge=0, le=4)


class ProviderCoverageItem(BaseModel):
    """Provider coverage metadata describing recorded history and completeness."""

    model_config = ConfigDict(extra="ignore")

    connected: bool
    synced: bool
    last_synced_at: datetime | None = None
    coverage_start: date | None = None
    coverage_end: date | None = None
    history_complete: bool | None = None
    limitation: str | None = None


class ActivityCoverage(BaseModel):
    """Independent coverage metadata for GitHub and LeetCode."""

    model_config = ConfigDict(extra="ignore")

    github: ProviderCoverageItem
    leetcode: ProviderCoverageItem


class ActivitySummaryMetrics(BaseModel):
    """Aggregated cross-platform metrics across daily activity records."""

    model_config = ConfigDict(extra="ignore")

    github_total: int = 0
    leetcode_total: int = 0
    total_activity: int = 0
    active_days: int = 0
    github_only_days: int = 0
    leetcode_only_days: int = 0
    both_days: int = 0
    average_per_active_day: float = 0.0
    most_active_date: date | None = None
    most_active_count: int = 0


class StreakSummaryMetrics(BaseModel):
    """Streak metrics evaluated in the developer's local timezone."""

    model_config = ConfigDict(extra="ignore")

    current_streak: int = 0
    longest_streak: int = 0
    github_longest_streak: int = 0
    leetcode_longest_streak: int = 0
    total_active_days: int = 0
    last_active_date: date | None = None
    timezone: str = "UTC"
    based_on_recorded_activity: bool = True


class UnifiedActivityOutput(BaseModel):
    """Combined GitHub + LeetCode contribution calendar returned by get_unified_activity."""

    model_config = ConfigDict(extra="ignore")

    developer: DeveloperIdentitySummary
    range: ActivityDateRange
    summary: ActivitySummaryMetrics
    days: list[ActivityDayItem] = Field(default_factory=list)
    coverage: ActivityCoverage


class ActivitySummaryOutput(BaseModel):
    """Unified activity analytics summary returned by get_activity_summary."""

    model_config = ConfigDict(extra="ignore")

    developer: DeveloperIdentitySummary
    range: ActivityDateRange
    summary: ActivitySummaryMetrics
    streaks: StreakSummaryMetrics
    coverage: ActivityCoverage


class ActivityStreaksOutput(BaseModel):
    """Unified activity streaks returned by get_activity_streaks."""

    model_config = ConfigDict(extra="ignore")

    developer: DeveloperIdentitySummary
    streaks: StreakSummaryMetrics
    coverage: ActivityCoverage
