from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GitHubProfileOutput(BaseModel):
    """Persisted GitHub profile returned by get_github_profile."""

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


class GitHubCommitItem(BaseModel):
    """Compact commit metadata embedded inside recent GitHub PushEvents."""

    model_config = ConfigDict(extra="ignore")

    sha: str
    message: str = ""
    url: str | None = None
    author_name: str | None = None


class GitHubEventItem(BaseModel):
    """Normalized recent public GitHub event."""

    model_config = ConfigDict(extra="ignore")

    event_id: str
    event_type: str
    repo_name: str
    occurred_at: datetime
    branch: str | None = None
    commit_count: int = 0
    commits: list[GitHubCommitItem] = Field(default_factory=list)


class GitHubActivityOutput(BaseModel):
    """Recent persisted public GitHub events returned by get_github_activity."""

    model_config = ConfigDict(extra="ignore")

    username: str
    total_events: int = 0
    items: list[GitHubEventItem] = Field(default_factory=list)
    note: str = Field(
        default=(
            "Public repository events represent recent public GitHub event stream activity only, "
            "not the full GitHub contribution calendar. Use get_unified_activity for calendar "
            "contribution counts."
        )
    )
