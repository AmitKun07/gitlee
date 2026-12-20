from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AIProviderName = Literal["mock", "ollama", "openai_compatible"]
AnalyticsTargetTab = Literal["unified", "intelligence", "github", "leetcode"]


class AIChatMessage(BaseModel):
    """Single message passed to an AI provider."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class AITokenUsage(BaseModel):
    """Optional token usage counters reported by an AI provider."""

    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class AIModelMetadata(BaseModel):
    """Execution metadata describing which provider and model served a response."""

    provider: str
    model: str
    usage: AITokenUsage | None = None
    latency_ms: int | None = Field(default=None, ge=0)


class AIProviderHealth(BaseModel):
    """Availability status returned for the configured AI provider."""

    enabled: bool
    provider: str
    model: str
    available: bool
    detail: str | None = None


class EvidenceReference(BaseModel):
    """Verified Gitlee metric citation linked to an analytics view."""

    metric: str
    label: str
    value: str
    period: str
    source: str
    analytics_tab: AnalyticsTargetTab = "intelligence"


class SupportingInsightRef(BaseModel):
    """Verified rule-based insight reference attached to an AI coach response."""

    id: str
    title: str
    category: str
    sentiment: str
    data_quality: str


class AIModelOutputPayload(BaseModel):
    """Strict schema validated against raw model JSON before response hydration."""

    answer: str = Field(min_length=1, max_length=6000)
    observed_facts: list[str] = Field(default_factory=list, max_length=10)
    interpretations: list[str] = Field(default_factory=list, max_length=8)
    recommendations: list[str] = Field(default_factory=list, max_length=8)
    unavailable_information: list[str] = Field(default_factory=list, max_length=8)
    cited_metrics: list[str] = Field(default_factory=list, max_length=12)
    cited_insight_ids: list[str] = Field(default_factory=list, max_length=10)


class AIResponse(BaseModel):
    """Validated, grounded response produced by the AI Developer Coach."""

    answer: str
    observed_facts: list[str] = Field(default_factory=list)
    interpretations: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    unavailable_information: list[str] = Field(default_factory=list)
    supporting_metrics: list[EvidenceReference] = Field(default_factory=list)
    supporting_insights: list[SupportingInsightRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    generated_at: datetime
    model_metadata: AIModelMetadata


class GroundedDeveloperContext(BaseModel):
    """Sanitized, allowlisted developer snapshot constructed from Gitlee services."""

    developer: dict[str, Any]
    period: dict[str, Any]
    coverage: dict[str, Any]
    activity_summary: dict[str, Any]
    consistency: dict[str, Any]
    github: dict[str, Any]
    leetcode: dict[str, Any]
    dimensions: list[dict[str, Any]] = Field(default_factory=list)
    trend_comparisons: list[dict[str, Any]] = Field(default_factory=list)
    insights: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    context_generated_at: datetime
    truncated: bool = False
    estimated_tokens: int = Field(default=0, ge=0)
