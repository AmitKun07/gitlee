from datetime import UTC, date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator

PlatformType = Literal["github", "leetcode"]
ActivityType = Literal["none", "github", "leetcode", "both"]
SyncStatusType = Literal["pending", "running", "succeeded", "failed", "retrying"]


def ensure_utc_datetime(value: datetime) -> datetime:
    """Normalize a datetime instance to timezone-aware UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def to_developer_local_date(value: datetime, timezone_name: str = "UTC") -> date:
    """Convert a UTC or offset datetime into the developer's local calendar date."""
    utc_dt = ensure_utc_datetime(value)
    return utc_dt.astimezone(ZoneInfo(timezone_name)).date()


class NormalizedDeveloperProfile(BaseModel):
    """Normalized provider-agnostic developer profile schema."""

    username: str = Field(min_length=1, max_length=100)
    display_name: str | None = Field(default=None, max_length=150)
    avatar_url: str | None = Field(default=None, max_length=512)
    profile_url: str = Field(min_length=1, max_length=512)
    platform: PlatformType


class GitHubProfileData(BaseModel):
    """Normalized full GitHub profile payload retrieved from GitHub REST API."""

    username: str = Field(min_length=1, max_length=100)
    provider_user_id: str | None = Field(default=None, max_length=100)
    display_name: str | None = Field(default=None, max_length=150)
    avatar_url: str | None = Field(default=None, max_length=512)
    bio: str | None = None
    public_repos: int = Field(default=0, ge=0)
    followers: int = Field(default=0, ge=0)
    following: int = Field(default=0, ge=0)
    profile_url: str = Field(min_length=1, max_length=512)


class GitHubActivityRecord(BaseModel):
    """Normalized GitHub daily contribution or activity record."""

    date: date
    contribution_count: int = Field(ge=0)
    contribution_type: str = Field(default="total", min_length=1, max_length=50)


class GitHubCommitSummary(BaseModel):
    """Summary of an individual commit included in a GitHub PushEvent."""

    sha: str = Field(min_length=1, max_length=64)
    message: str = Field(default="")
    url: str | None = Field(default=None, max_length=512)
    author_name: str | None = Field(default=None, max_length=150)


class GitHubEventRecord(BaseModel):
    """Normalized recent GitHub public repository event."""

    event_id: str = Field(min_length=1, max_length=100)
    event_type: str = Field(min_length=1, max_length=64)
    repo_name: str = Field(min_length=1, max_length=255)
    occurred_at: datetime
    branch: str | None = Field(default=None, max_length=255)
    commit_count: int = Field(default=0, ge=0)
    commits: list[GitHubCommitSummary] = Field(default_factory=list)

    @field_validator("occurred_at")
    @classmethod
    def _normalize_occurred_at_utc(cls, value: datetime) -> datetime:
        return ensure_utc_datetime(value)


class LeetCodeSubmissionRecord(BaseModel):
    """Normalized LeetCode submission record preserving UTC timestamp and provider ID."""

    submission_id: str | None = Field(default=None, max_length=100)
    problem_title: str = Field(min_length=1, max_length=255)
    problem_slug: str | None = Field(default=None, max_length=255)
    difficulty: str = Field(default="unknown", min_length=1, max_length=32)
    status: str = Field(min_length=1, max_length=64)
    language: str | None = Field(default=None, max_length=64)
    submitted_at: datetime

    @field_validator("submitted_at")
    @classmethod
    def _normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc_datetime(value)


class LeetCodeProfileData(BaseModel):
    """Normalized full LeetCode profile payload retrieved from LeetCode GraphQL."""

    username: str = Field(min_length=1, max_length=100)
    display_name: str | None = Field(default=None, max_length=150)
    avatar_url: str | None = Field(default=None, max_length=512)
    bio: str | None = None
    country: str | None = Field(default=None, max_length=100)
    github_url: str | None = Field(default=None, max_length=512)
    ranking: int | None = Field(default=None, ge=0)
    profile_url: str = Field(min_length=1, max_length=512)


class LeetCodeStatsRecord(BaseModel):
    """Normalized LeetCode problem-solving summary statistics."""

    username: str = Field(min_length=1, max_length=100)
    ranking: int | None = Field(default=None, ge=0)
    total_solved: int = Field(default=0, ge=0)
    easy_solved: int = Field(default=0, ge=0)
    medium_solved: int = Field(default=0, ge=0)
    hard_solved: int = Field(default=0, ge=0)
    accepted_submissions: int | None = Field(default=None, ge=0)
    total_submissions: int | None = Field(default=None, ge=0)
    acceptance_rate: float | None = Field(default=None, ge=0.0, le=100.0)


class DailyActivityRecord(BaseModel):
    """Normalized combined daily developer activity summary."""

    activity_date: date
    github_count: int = Field(ge=0)
    leetcode_count: int = Field(ge=0)
    total_activity: int = Field(ge=0)
    activity_type: ActivityType
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
