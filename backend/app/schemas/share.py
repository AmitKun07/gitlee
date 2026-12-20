from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

ReportFormat = Literal["json", "csv", "pdf"]


class ShareVisibilityConfig(BaseModel):
    """Explicit opt-in visibility switches for a published public Gitlee profile."""

    show_avatar: bool = False
    show_bio: bool = False
    show_github: bool = True
    show_leetcode: bool = True
    show_calendar: bool = True
    show_analytics: bool = False
    show_insights: bool = False


class PublishShareRequest(BaseModel):
    """Request payload creating, updating, or re-activating a public share link."""

    visible_sections: ShareVisibilityConfig = Field(default_factory=ShareVisibilityConfig)


class ShareSettingsResponse(BaseModel):
    """Session-owned public share status and configuration metadata."""

    developer_slug: str
    share_token: str | None = None
    public_path: str | None = None
    is_active: bool = False
    visible_sections: ShareVisibilityConfig = Field(default_factory=ShareVisibilityConfig)
    published_at: datetime | None = None
    revoked_at: datetime | None = None
    privacy_notice: str = (
        "Only explicitly enabled sections are exposed on public share URLs. "
        "Internal session IDs, AI conversations, comparisons, and private profiles remain isolated."
    )


class PublicGitHubSummary(BaseModel):
    """Whitelisted public GitHub statistics without private internal identifiers."""

    username: str
    profile_url: str
    public_repos: int = 0
    followers: int = 0
    following: int = 0
    last_synced_at: datetime | None = None


class PublicLeetCodeSummary(BaseModel):
    """Whitelisted public LeetCode statistics without internal database IDs."""

    username: str
    profile_url: str
    ranking: int | None = None
    total_solved: int = 0
    easy_solved: int = 0
    medium_solved: int = 0
    hard_solved: int = 0
    acceptance_rate: float | None = None
    last_synced_at: datetime | None = None


class PublicCalendarDay(BaseModel):
    date: date
    github_count: int = 0
    leetcode_count: int = 0
    total_activity: int = 0
    activity_type: str = "none"
    intensity: int = 0


class PublicCalendarSummary(BaseModel):
    start_date: date
    end_date: date
    total_activity: int = 0
    active_days: int = 0
    current_streak: int = 0
    longest_streak: int = 0
    days: list[PublicCalendarDay] = Field(default_factory=list)


class PublicAnalyticsSummary(BaseModel):
    github_total: int = 0
    leetcode_total: int = 0
    total_activity: int = 0
    active_days: int = 0
    active_day_ratio: float | None = None
    average_per_active_day: float = 0.0


class PublicInsightItem(BaseModel):
    title: str
    category: str
    sentiment: str
    summary: str


class PublicCoverageNotice(BaseModel):
    github_connected: bool = False
    leetcode_connected: bool = False
    github_synced_at: datetime | None = None
    leetcode_synced_at: datetime | None = None
    notes: list[str] = Field(default_factory=list)


class PublicDeveloperProfileResponse(BaseModel):
    """Restricted public projection returned by GET /api/v1/public/profiles/{share_token}."""

    share_token: str
    display_name: str
    timezone: str
    avatar_url: str | None = None
    bio: str | None = None
    published_sections: ShareVisibilityConfig
    github: PublicGitHubSummary | None = None
    leetcode: PublicLeetCodeSummary | None = None
    calendar: PublicCalendarSummary | None = None
    analytics: PublicAnalyticsSummary | None = None
    insights: list[PublicInsightItem] = Field(default_factory=list)
    coverage: PublicCoverageNotice
    generated_at: datetime
    disclaimer: str = (
        "Published snapshot displaying only sections explicitly approved by the developer "
        "within an anonymous Gitlee session."
    )
