from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.activity import ActivityCoverageSchema
from app.schemas.profile import SLUG_PATTERN

ComparisonMode = Literal["github", "leetcode", "full", "activity"]

MetricStatus = Literal[
    "available",
    "partial",
    "unavailable",
    "not_connected",
    "insufficient_data",
]

ComparisonOutcome = Literal["developer_a", "developer_b", "tie", "not_comparable"]

MAX_COMPARISON_RANGE_DAYS = 731


class ComparisonRequest(BaseModel):
    """Validated request payload for comparing two Gitlee developer profiles."""

    developer_a: str = Field(min_length=1, max_length=100)
    developer_b: str = Field(min_length=1, max_length=100)
    mode: ComparisonMode = "full"
    from_date: date | None = None
    to_date: date | None = None

    @field_validator("developer_a", "developer_b")
    @classmethod
    def _validate_slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned or not SLUG_PATTERN.match(cleaned):
            raise ValueError(
                "Developer slug must contain lowercase alphanumeric characters and hyphens"
            )
        return cleaned

    @model_validator(mode="after")
    def _validate_request(self) -> "ComparisonRequest":
        if self.developer_a == self.developer_b:
            raise ValueError("developer_a and developer_b must be different developer profiles")
        if (
            self.from_date is not None
            and self.to_date is not None
            and self.from_date > self.to_date
        ):
            raise ValueError("from_date must be on or before to_date")
        if (
            self.from_date is not None
            and self.to_date is not None
            and (self.to_date - self.from_date).days > MAX_COMPARISON_RANGE_DAYS
        ):
            raise ValueError(
                f"Comparison date range must not exceed {MAX_COMPARISON_RANGE_DAYS} days"
            )
        return self


class ComparisonPeriod(BaseModel):
    """Inclusive local calendar comparison window."""

    from_date: date
    to_date: date


class ComparedDeveloperInfo(BaseModel):
    """Overview of each developer included in the comparison."""

    slug: str
    display_name: str
    timezone: str
    avatar_url: str | None = None
    github_connected: bool
    github_username: str | None = None
    github_last_synced_at: datetime | None = None
    leetcode_connected: bool
    leetcode_username: str | None = None
    leetcode_last_synced_at: datetime | None = None


class ComparedDevelopersPair(BaseModel):
    """Pair of developer summaries matching developer_a and developer_b."""

    developer_a: ComparedDeveloperInfo
    developer_b: ComparedDeveloperInfo


class ComparisonMetric(BaseModel):
    """Single deterministic metric comparison with status, difference, and outcome."""

    metric: str
    label: str
    developer_a_value: int | float | None = None
    developer_b_value: int | float | None = None
    difference: int | float | None = None
    difference_percentage: float | None = None
    unit: str
    status: MetricStatus
    outcome: ComparisonOutcome
    higher_is_better: bool = True
    explanation: str | None = None


class ComparisonTimeSeriesPoint(BaseModel):
    """Aligned date-indexed comparison point preserving missing/outside-coverage gaps as null."""

    date: date
    developer_a: int | None = None
    developer_b: int | None = None


class GitHubComparisonSection(BaseModel):
    """GitHub comparison metrics and contribution trend series."""

    metrics: list[ComparisonMetric] = Field(default_factory=list)
    contribution_series: list[ComparisonTimeSeriesPoint] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class LeetCodeComparisonSection(BaseModel):
    """LeetCode comparison metrics and bounded submission trend series."""

    metrics: list[ComparisonMetric] = Field(default_factory=list)
    submission_series: list[ComparisonTimeSeriesPoint] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class UnifiedActivityComparisonSection(BaseModel):
    """Unified daily activity and streak comparison metrics and trends."""

    metrics: list[ComparisonMetric] = Field(default_factory=list)
    daily_activity_series: list[ComparisonTimeSeriesPoint] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ComparisonSections(BaseModel):
    """Mode-scoped comparison sections."""

    github: GitHubComparisonSection | None = None
    leetcode: LeetCodeComparisonSection | None = None
    activity: UnifiedActivityComparisonSection | None = None


class ComparisonDataCoverage(BaseModel):
    """Historical coverage, timezone alignment, and fairness warnings for both developers."""

    developer_a: ActivityCoverageSchema
    developer_b: ActivityCoverageSchema
    timezones_differ: bool = False
    timezone_alignment_note: str
    coverage_warnings: list[str] = Field(default_factory=list)


class ComparisonResponse(BaseModel):
    """Structured developer comparison payload returned by POST /api/v1/compare."""

    comparison_id: str
    mode: ComparisonMode
    period: ComparisonPeriod
    developers: ComparedDevelopersPair
    sections: ComparisonSections
    data_coverage: ComparisonDataCoverage
    generated_at: datetime
