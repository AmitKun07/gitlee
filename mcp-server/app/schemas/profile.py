from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GitHubProfileSummary(BaseModel):
    """GitHub profile summary embedded inside DeveloperProfileOutput."""

    model_config = ConfigDict(extra="ignore")

    username: str
    display_name: str | None = None
    avatar_url: str | None = None
    bio: str | None = None
    profile_url: str
    public_repos: int = 0
    followers: int = 0
    following: int = 0
    last_synced_at: datetime | None = None


class LeetCodeProfileSummary(BaseModel):
    """LeetCode profile summary embedded inside DeveloperProfileOutput."""

    model_config = ConfigDict(extra="ignore")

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


class DeveloperProfileOutput(BaseModel):
    """Unified Gitlee developer profile returned by get_developer_profile and lookup_developer."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    slug: str
    display_name: str
    timezone: str = "UTC"
    avatar_url: str | None = None
    bio: str | None = None
    github_connected: bool = False
    leetcode_connected: bool = False
    github_profile: GitHubProfileSummary | None = None
    leetcode_profile: LeetCodeProfileSummary | None = None
    created_at: datetime
    updated_at: datetime
    ownership_note: str = Field(
        default="Provider accounts are linked via public usernames without OAuth verification."
    )
