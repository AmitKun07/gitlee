from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.activity import ActivityCoverageSchema, DeveloperIdentitySummary
from app.schemas.analytics import AnalyticsPeriod

InsightCategory = Literal[
    "consistency",
    "github_activity",
    "leetcode_activity",
    "problem_solving",
    "development_trend",
    "platform_balance",
    "improvement",
]

InsightSentiment = Literal["strength", "observation", "improvement"]
InsightPriority = Literal["high", "medium", "low"]
DataQualityLevel = Literal["high", "partial", "limited"]
TrendDirection = Literal["up", "down", "stable", "insufficient_data"]
DimensionStatus = Literal["available", "partial", "unavailable", "not_connected"]


class InsightItem(BaseModel):
    """Explainable, evidence-backed developer intelligence insight."""

    id: str
    title: str
    category: InsightCategory
    sentiment: InsightSentiment
    priority: InsightPriority
    description: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    period: str
    data_quality: DataQualityLevel
    recommended_action: str | None = None
    confidence_note: str | None = None


class TrendComparisonItem(BaseModel):
    """Deterministic comparison between the active period and the preceding window."""

    metric: str
    label: str
    current_value: int | float | None = None
    previous_value: int | float | None = None
    delta: int | float | None = None
    percentage_change: float | None = None
    direction: TrendDirection
    current_covered_days: int = Field(default=0, ge=0)
    previous_covered_days: int = Field(default=0, ge=0)
    comparable: bool
    note: str | None = None


class DevelopmentDimension(BaseModel):
    """Independent, transparent dimension of developer activity (never a composite score)."""

    key: str
    label: str
    status: DimensionStatus
    summary: str
    metrics: dict[str, int | float | str | None] = Field(default_factory=dict)
    caveat: str | None = None


class IntelligenceReportResponse(BaseModel):
    """Structured rule-based intelligence insights and period-over-period trends."""

    developer: DeveloperIdentitySummary
    period: AnalyticsPeriod
    coverage: ActivityCoverageSchema
    insights: list[InsightItem] = Field(default_factory=list)
    trend_comparisons: list[TrendComparisonItem] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    ai_ready_context: dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime


class DevelopmentProfileResponse(BaseModel):
    """Multi-dimensional developer intelligence profile and practical recommendations."""

    developer: DeveloperIdentitySummary
    period: AnalyticsPeriod
    coverage: ActivityCoverageSchema
    dimensions: list[DevelopmentDimension] = Field(default_factory=list)
    strengths: list[InsightItem] = Field(default_factory=list)
    improvements: list[InsightItem] = Field(default_factory=list)
    patterns: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    ai_ready_context: dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime
