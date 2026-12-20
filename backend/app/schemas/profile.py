import re
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator

from app.core.url_safety import validate_avatar_url
from app.schemas.common import (
    DailyActivityRecord,
    GitHubActivityRecord,
    GitHubEventRecord,
    LeetCodeSubmissionRecord,
)

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def validate_iana_timezone(value: str) -> str:
    """Validate that a timezone string is a valid IANA timezone name."""
    cleaned = value.strip()
    try:
        ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Invalid IANA timezone '{value}'") from exc
    return cleaned


class CreateDeveloperProfileRequest(BaseModel):
    """Request payload for creating a unified Gitlee developer profile."""

    display_name: str = Field(min_length=1, max_length=150)
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    avatar_url: str | None = Field(default=None, max_length=512)
    bio: str | None = Field(default=None, max_length=2000)

    @field_validator("avatar_url")
    @classmethod
    def _validate_avatar_url(cls, value: str | None) -> str | None:
        return validate_avatar_url(value)

    @field_validator("display_name")
    @classmethod
    def _clean_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("display_name must not be empty")
        return cleaned

    @field_validator("slug")
    @classmethod
    def _validate_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not SLUG_PATTERN.match(cleaned):
            raise ValueError("slug must contain lowercase alphanumeric characters and hyphens only")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def _validate_tz(cls, value: str) -> str:
        return validate_iana_timezone(value)


class UpdateDeveloperProfileRequest(BaseModel):
    """Request payload for updating mutable Gitlee developer profile fields."""

    display_name: str | None = Field(default=None, min_length=1, max_length=150)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    avatar_url: str | None = Field(default=None, max_length=512)
    bio: str | None = Field(default=None, max_length=2000)

    @field_validator("avatar_url")
    @classmethod
    def _validate_avatar_url(cls, value: str | None) -> str | None:
        return validate_avatar_url(value)

    @field_validator("display_name")
    @classmethod
    def _clean_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("display_name must not be empty")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def _validate_tz(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_iana_timezone(value)


class LinkProviderAccountRequest(BaseModel):
    """Request payload for linking a public GitHub or LeetCode username."""

    username: str = Field(min_length=1, max_length=100)

    @field_validator("username")
    @classmethod
    def _clean_username(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("username must be non-empty and contain no whitespace")
        return cleaned


class GitHubProfileResponse(BaseModel):
    """API response schema for a linked GitHub profile."""

    id: UUID
    username: str
    display_name: str | None = None
    avatar_url: str | None = None
    bio: str | None = None
    profile_url: str
    public_repos: int = 0
    followers: int = 0
    following: int = 0
    last_synced_at: datetime | None = None


class LeetCodeProfileResponse(BaseModel):
    """API response schema for a linked LeetCode profile."""

    id: UUID
    username: str
    display_name: str | None = None
    avatar_url: str | None = None
    bio: str | None = None
    country: str | None = None
    github_url: str | None = None
    profile_url: str
    ranking: int | None = None
    total_solved: int = 0
    easy_solved: int = 0
    medium_solved: int = 0
    hard_solved: int = 0
    accepted_submissions: int | None = None
    total_submissions: int | None = None
    acceptance_rate: float | None = None
    last_synced_at: datetime | None = None


class LeetCodeStatisticsResponse(BaseModel):
    """API response schema for normalized LeetCode statistics."""

    username: str
    ranking: int | None = None
    total_solved: int = 0
    easy_solved: int = 0
    medium_solved: int = 0
    hard_solved: int = 0
    accepted_submissions: int | None = None
    total_submissions: int | None = None
    acceptance_rate: float | None = None
    last_synced_at: datetime | None = None


class DeveloperProfileResponse(BaseModel):
    """API response schema for an aggregated Gitlee developer profile."""

    id: UUID
    slug: str
    display_name: str
    timezone: str = "UTC"
    avatar_url: str | None = None
    bio: str | None = None
    github_connected: bool = False
    leetcode_connected: bool = False
    github_profile: GitHubProfileResponse | None = None
    leetcode_profile: LeetCodeProfileResponse | None = None
    created_at: datetime
    updated_at: datetime


class GitHubContributionsResponse(BaseModel):
    """API response schema for GitHub contribution history."""

    username: str
    total_contributions: int = 0
    items: list[GitHubActivityRecord] = Field(default_factory=list)


class GitHubRecentActivityResponse(BaseModel):
    """API response schema for recent GitHub public repository events."""

    username: str
    total_events: int = 0
    items: list[GitHubEventRecord] = Field(default_factory=list)


class LeetCodeSubmissionsResponse(BaseModel):
    """API response schema for LeetCode submission history."""

    username: str
    total_submissions: int = 0
    limit: int = 50
    offset: int = 0
    items: list[LeetCodeSubmissionRecord] = Field(default_factory=list)


class ActivityCalendarResponse(BaseModel):
    """API response schema for unified daily activity calendar."""

    username: str
    timezone: str = "UTC"
    total_days: int = 0
    items: list[DailyActivityRecord] = Field(default_factory=list)
