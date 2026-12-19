from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LeetCodeProfileOutput(BaseModel):
    """Persisted LeetCode profile returned by get_leetcode_profile."""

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


class LeetCodeSubmissionItem(BaseModel):
    """Persisted normalized LeetCode submission item."""

    model_config = ConfigDict(extra="ignore")

    submission_id: str | None = None
    problem_title: str
    problem_slug: str | None = None
    difficulty: str = "unknown"
    status: str
    language: str | None = None
    submitted_at: datetime


class LeetCodeSubmissionsOutput(BaseModel):
    """Filtered persisted LeetCode submissions returned by get_leetcode_submissions."""

    model_config = ConfigDict(extra="ignore")

    username: str
    total_submissions: int = 0
    limit: int = 50
    offset: int = 0
    items: list[LeetCodeSubmissionItem] = Field(default_factory=list)
    limitation: str = Field(
        default=(
            "Persisted submissions are sourced from LeetCode's bounded recentSubmissionList "
            "GraphQL query (~20 most recent submissions per sync) and do not represent "
            "complete lifetime submission history."
        )
    )


class LeetCodeStatisticsOutput(BaseModel):
    """Persisted LeetCode problem-solving statistics returned by get_leetcode_statistics."""

    model_config = ConfigDict(extra="ignore")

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
