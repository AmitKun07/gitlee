from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.activity import ActivityCoverageSchema, DeveloperIdentitySummary
from app.schemas.common import ActivityType

MAX_ANALYTICS_RANGE_DAYS = 731
DEFAULT_ANALYTICS_WINDOW_DAYS = 89

MetricCategory = Literal["activity", "consistency", "github", "leetcode"]
MetricInterpretation = Literal["higher_is_better", "lower_is_better", "contextual"]
AvailabilityStatus = Literal["available", "partial", "unavailable", "not_connected"]


class AnalyticsPeriod(BaseModel):
    """Inclusive local calendar window evaluated for analytics and intelligence."""

    from_date: date
    to_date: date
    days: int = Field(ge=1)
    timezone: str


class AnalyticsMetricDefinition(BaseModel):
    """Formal specification for an analytics metric calculation and its constraints."""

    key: str
    label: str
    category: MetricCategory
    formula: str
    source: str
    unit: str
    coverage_requirement: str
    missing_data_handling: str
    interpretation: MetricInterpretation


class DataAvailabilityItem(BaseModel):
    """Entry in the developer data availability matrix."""

    domain: str
    available_source: str
    status: AvailabilityStatus
    historical_coverage: str
    limitation: str | None = None


class WeekdayDistributionItem(BaseModel):
    """Activity breakdown by day of week (Monday=0 .. Sunday=6)."""

    weekday: int = Field(ge=0, le=6)
    label: str
    github_count: int = Field(default=0, ge=0)
    leetcode_count: int = Field(default=0, ge=0)
    total_activity: int = Field(default=0, ge=0)
    active_days: int = Field(default=0, ge=0)


class MonthlyDistributionItem(BaseModel):
    """Activity breakdown aggregated by local calendar month (YYYY-MM)."""

    month: str
    github_count: int = Field(default=0, ge=0)
    leetcode_count: int = Field(default=0, ge=0)
    total_activity: int = Field(default=0, ge=0)
    active_days: int = Field(default=0, ge=0)


class DailyTrendPoint(BaseModel):
    """Single day point in an aligned chronological activity series."""

    date: date
    github_count: int = Field(default=0, ge=0)
    leetcode_count: int = Field(default=0, ge=0)
    total_activity: int = Field(default=0, ge=0)
    activity_type: ActivityType
    intensity: int = Field(default=0, ge=0, le=4)


class WeeklyTrendPoint(BaseModel):
    """ISO Monday-Sunday weekly aggregation intersecting the selected period."""

    week_start: date
    week_end: date
    github_count: int = Field(default=0, ge=0)
    leetcode_count: int = Field(default=0, ge=0)
    total_activity: int = Field(default=0, ge=0)
    active_days: int = Field(default=0, ge=0)


class ActivityGapItem(BaseModel):
    """Contiguous stretch of zero-activity days inside known observed coverage."""

    start_date: date
    end_date: date
    days: int = Field(ge=1)


class NamedCountItem(BaseModel):
    """Named bucket count and percentage share of non-empty total."""

    name: str
    count: int = Field(ge=0)
    percentage: float = Field(ge=0.0, le=100.0)


class DevelopmentActivityMetrics(BaseModel):
    """Unified development activity metrics computed from persisted DailyActivity records."""

    total_recorded_contributions: int = Field(default=0, ge=0)
    github_contributions: int = Field(default=0, ge=0)
    leetcode_submissions: int = Field(default=0, ge=0)
    active_days: int = Field(default=0, ge=0)
    inactive_days_within_coverage: int | None = Field(default=None, ge=0)
    observed_coverage_days: int = Field(default=0, ge=0)
    daily_average_over_coverage: float | None = Field(default=None, ge=0.0)
    average_per_active_day: float = Field(default=0.0, ge=0.0)
    weekly_average: float | None = Field(default=None, ge=0.0)
    monthly_average: float | None = Field(default=None, ge=0.0)
    most_active_day: date | None = None
    most_active_day_count: int = Field(default=0, ge=0)
    most_active_month: str | None = None
    most_active_month_count: int = Field(default=0, ge=0)
    github_only_days: int = Field(default=0, ge=0)
    leetcode_only_days: int = Field(default=0, ge=0)
    both_days: int = Field(default=0, ge=0)


class ConsistencyMetrics(BaseModel):
    """Coverage-aware consistency, active ratios, and inactivity gaps."""

    current_streak: int = Field(default=0, ge=0)
    longest_streak: int = Field(default=0, ge=0)
    github_longest_streak: int = Field(default=0, ge=0)
    leetcode_longest_streak: int = Field(default=0, ge=0)
    observed_coverage_days: int = Field(default=0, ge=0)
    active_days_in_coverage: int = Field(default=0, ge=0)
    inactive_days_in_coverage: int | None = Field(default=None, ge=0)
    active_day_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    weekly_consistency_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    monthly_consistency_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    active_weeks: int = Field(default=0, ge=0)
    observed_weeks: int = Field(default=0, ge=0)
    consecutive_active_weeks: int = Field(default=0, ge=0)
    max_consecutive_active_weeks: int = Field(default=0, ge=0)
    active_months: int = Field(default=0, ge=0)
    observed_months: int = Field(default=0, ge=0)
    longest_inactivity_gap_days: int | None = Field(default=None, ge=0)
    gaps: list[ActivityGapItem] = Field(default_factory=list)


class GitHubAnalyticsDetail(BaseModel):
    """GitHub analytics separating contribution-calendar totals from public events."""

    connected: bool
    username: str | None = None
    last_synced_at: datetime | None = None
    contributions_available: bool = False
    total_contributions: int | None = Field(default=None, ge=0)
    active_contribution_days: int | None = Field(default=None, ge=0)
    average_daily_contributions: float | None = Field(default=None, ge=0.0)
    public_repos: int | None = Field(default=None, ge=0)
    followers: int | None = Field(default=None, ge=0)
    following: int | None = Field(default=None, ge=0)
    recent_events_count: int = Field(default=0, ge=0)
    event_type_distribution: list[NamedCountItem] = Field(default_factory=list)
    repository_distribution: list[NamedCountItem] = Field(default_factory=list)
    language_distribution_available: bool = False
    language_distribution_note: str
    weekly_contributions: list[WeeklyTrendPoint] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class LeetCodeAnalyticsDetail(BaseModel):
    """LeetCode analytics distinguishing solved totals from bounded recorded submissions."""

    connected: bool
    username: str | None = None
    last_synced_at: datetime | None = None
    ranking: int | None = Field(default=None, ge=0)
    total_solved: int | None = Field(default=None, ge=0)
    easy_solved: int | None = Field(default=None, ge=0)
    medium_solved: int | None = Field(default=None, ge=0)
    hard_solved: int | None = Field(default=None, ge=0)
    provider_accepted_submissions: int | None = Field(default=None, ge=0)
    provider_total_submissions: int | None = Field(default=None, ge=0)
    provider_acceptance_rate: float | None = Field(default=None, ge=0.0, le=100.0)
    recorded_submissions_in_range: int = Field(default=0, ge=0)
    recorded_accepted_in_range: int = Field(default=0, ge=0)
    recorded_acceptance_rate_in_range: float | None = Field(default=None, ge=0.0, le=100.0)
    active_submission_days: int = Field(default=0, ge=0)
    submissions_per_active_day: float = Field(default=0.0, ge=0.0)
    difficulty_solved_distribution: list[NamedCountItem] = Field(default_factory=list)
    recorded_status_distribution: list[NamedCountItem] = Field(default_factory=list)
    recorded_language_distribution: list[NamedCountItem] = Field(default_factory=list)
    weekly_submissions: list[WeeklyTrendPoint] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AnalyticsOverviewResponse(BaseModel):
    """Unified analytics overview across activity, consistency, and provider breakdowns."""

    developer: DeveloperIdentitySummary
    period: AnalyticsPeriod
    coverage: ActivityCoverageSchema
    data_availability: list[DataAvailabilityItem] = Field(default_factory=list)
    activity: DevelopmentActivityMetrics
    consistency: ConsistencyMetrics
    weekday_distribution: list[WeekdayDistributionItem] = Field(default_factory=list)
    monthly_distribution: list[MonthlyDistributionItem] = Field(default_factory=list)
    github: GitHubAnalyticsDetail
    leetcode: LeetCodeAnalyticsDetail
    metric_definitions: list[AnalyticsMetricDefinition] = Field(default_factory=list)
    generated_at: datetime


class AnalyticsTrendsResponse(BaseModel):
    """Chronological daily, weekly, monthly, and weekday activity distributions."""

    developer: DeveloperIdentitySummary
    period: AnalyticsPeriod
    coverage: ActivityCoverageSchema
    daily_trend: list[DailyTrendPoint] = Field(default_factory=list)
    weekly_trend: list[WeeklyTrendPoint] = Field(default_factory=list)
    monthly_trend: list[MonthlyDistributionItem] = Field(default_factory=list)
    weekday_distribution: list[WeekdayDistributionItem] = Field(default_factory=list)
    generated_at: datetime


class AnalyticsConsistencyResponse(BaseModel):
    """Consistency ratios, active weeks/months, streaks, and inactivity gaps."""

    developer: DeveloperIdentitySummary
    period: AnalyticsPeriod
    coverage: ActivityCoverageSchema
    consistency: ConsistencyMetrics
    weekly_trend: list[WeeklyTrendPoint] = Field(default_factory=list)
    monthly_trend: list[MonthlyDistributionItem] = Field(default_factory=list)
    metric_definitions: list[AnalyticsMetricDefinition] = Field(default_factory=list)
    generated_at: datetime


class AnalyticsGitHubResponse(BaseModel):
    """Dedicated GitHub analytics payload."""

    developer: DeveloperIdentitySummary
    period: AnalyticsPeriod
    coverage: ActivityCoverageSchema
    github: GitHubAnalyticsDetail
    metric_definitions: list[AnalyticsMetricDefinition] = Field(default_factory=list)
    generated_at: datetime


class AnalyticsLeetCodeResponse(BaseModel):
    """Dedicated LeetCode analytics payload."""

    developer: DeveloperIdentitySummary
    period: AnalyticsPeriod
    coverage: ActivityCoverageSchema
    leetcode: LeetCodeAnalyticsDetail
    metric_definitions: list[AnalyticsMetricDefinition] = Field(default_factory=list)
    generated_at: datetime
