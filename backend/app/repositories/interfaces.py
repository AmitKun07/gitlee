from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from app.models.activity import DailyActivity
from app.models.github import GitHubActivity, GitHubEvent, GitHubProfile
from app.models.leetcode import LeetCodeProfile, LeetCodeSubmission
from app.models.profile import DeveloperProfile
from app.models.sync_job import SyncJob
from app.schemas.common import (
    DailyActivityRecord,
    GitHubActivityRecord,
    GitHubEventRecord,
    GitHubProfileData,
    LeetCodeProfileData,
    LeetCodeStatsRecord,
    LeetCodeSubmissionRecord,
    NormalizedDeveloperProfile,
)


class ProfileRepositoryProtocol(Protocol):
    """Contract for developer and platform profile persistence."""

    session_scope_id: UUID | None

    async def list_for_session(self) -> list[DeveloperProfile]: ...

    async def count_for_session(self) -> int: ...

    async def count_provider_links_for_session(self) -> int: ...

    async def get_by_slug(self, slug: str) -> DeveloperProfile | None: ...

    async def get_by_id(self, profile_id: UUID) -> DeveloperProfile | None: ...

    async def create_profile(
        self,
        *,
        slug: str,
        display_name: str,
        timezone_name: str = "UTC",
        avatar_url: str | None = None,
        bio: str | None = None,
    ) -> DeveloperProfile: ...

    async def get_or_create(
        self, slug: str, display_name: str, timezone_name: str = "UTC"
    ) -> DeveloperProfile: ...

    async def update_profile(
        self,
        profile: DeveloperProfile,
        *,
        display_name: str | None = None,
        timezone_name: str | None = None,
        avatar_url: str | None = None,
        bio: str | None = None,
        fields_set: set[str] | None = None,
    ) -> DeveloperProfile: ...

    async def upsert_github_profile(
        self,
        developer_profile_id: UUID,
        profile: GitHubProfileData | NormalizedDeveloperProfile,
    ) -> GitHubProfile: ...

    async def upsert_leetcode_profile(
        self,
        developer_profile_id: UUID,
        profile: LeetCodeProfileData | NormalizedDeveloperProfile | None,
        stats: LeetCodeStatsRecord | None = None,
        username_hint: str | None = None,
    ) -> LeetCodeProfile: ...

    async def link_github_profile(
        self,
        developer_profile_id: UUID,
        profile: GitHubProfileData | NormalizedDeveloperProfile,
    ) -> GitHubProfile: ...

    async def link_leetcode_profile(
        self,
        developer_profile_id: UUID,
        profile: LeetCodeProfileData | NormalizedDeveloperProfile,
        stats: LeetCodeStatsRecord | None = None,
    ) -> LeetCodeProfile: ...

    async def unlink_github_profile(self, developer_profile_id: UUID) -> bool: ...

    async def unlink_leetcode_profile(self, developer_profile_id: UUID) -> bool: ...

    async def get_github_profile_by_username(self, username: str) -> GitHubProfile | None: ...

    async def get_leetcode_profile_by_username(self, username: str) -> LeetCodeProfile | None: ...

    async def get_github_profile_by_developer_id(
        self, developer_profile_id: UUID
    ) -> GitHubProfile | None: ...

    async def get_leetcode_profile_by_developer_id(
        self, developer_profile_id: UUID
    ) -> LeetCodeProfile | None: ...

    async def get_developer_by_github_username(self, username: str) -> DeveloperProfile | None: ...

    async def get_developer_by_leetcode_username(
        self, username: str
    ) -> DeveloperProfile | None: ...


class GitHubActivityRepositoryProtocol(Protocol):
    """Contract for persisting and querying GitHub contribution records."""

    async def upsert_activities(
        self, github_profile_id: UUID, records: list[GitHubActivityRecord]
    ) -> int: ...

    async def list_for_profile(
        self,
        github_profile_id: UUID,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[GitHubActivity]: ...

    async def get_coverage_bounds(
        self, github_profile_id: UUID
    ) -> tuple[date | None, date | None]: ...


class GitHubEventRepositoryProtocol(Protocol):
    """Contract for persisting and querying GitHub public repository events."""

    async def upsert_events(
        self, github_profile_id: UUID, records: list[GitHubEventRecord]
    ) -> int: ...

    async def list_recent_for_profile(
        self, github_profile_id: UUID, limit: int = 30
    ) -> list[GitHubEvent]: ...


class LeetCodeSubmissionRepositoryProtocol(Protocol):
    """Contract for persisting and querying LeetCode submissions."""

    async def upsert_submissions(
        self, leetcode_profile_id: UUID, records: list[LeetCodeSubmissionRecord]
    ) -> int: ...

    async def list_for_profile(
        self,
        leetcode_profile_id: UUID,
        limit: int = 50,
        offset: int = 0,
        difficulty: str | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[LeetCodeSubmission]: ...

    async def count_for_profile(
        self,
        leetcode_profile_id: UUID,
        difficulty: str | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int: ...

    async def list_for_calendar(
        self,
        leetcode_profile_id: UUID,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> list[LeetCodeSubmission]: ...

    async def get_coverage_bounds(
        self, leetcode_profile_id: UUID
    ) -> tuple[datetime | None, datetime | None]: ...


class DailyActivityRepositoryProtocol(Protocol):
    """Contract for persisting and querying unified daily activity records."""

    async def upsert_daily_activities(
        self, developer_profile_id: UUID, records: list[DailyActivityRecord]
    ) -> int: ...

    async def list_calendar(
        self,
        developer_profile_id: UUID,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[DailyActivity]: ...

    async def delete_stale_for_range(
        self,
        developer_profile_id: UUID,
        keep_dates: set[date],
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int: ...


class SyncJobRepositoryProtocol(Protocol):
    """Contract for sync job status tracking and idempotency."""

    async def get_by_id(self, job_id: UUID) -> SyncJob | None: ...

    async def get_by_idempotency_key(self, idempotency_key: str) -> SyncJob | None: ...

    async def create_job(
        self,
        developer_profile_id: UUID,
        provider: str,
        idempotency_key: str | None = None,
        window_start: datetime | None = None,
        window_end: datetime | None = None,
    ) -> SyncJob: ...

    async def mark_running(self, job_id: UUID, celery_task_id: str | None = None) -> SyncJob: ...

    async def mark_succeeded(self, job_id: UUID, records_processed: int) -> SyncJob: ...

    async def mark_failed(self, job_id: UUID, error_message: str) -> SyncJob: ...


class ComparisonRepositoryProtocol(Protocol):
    """Contract for efficient comparison queries across two developer profiles."""

    async def get_profiles_pair(
        self, slug_a: str, slug_b: str
    ) -> tuple[DeveloperProfile | None, DeveloperProfile | None]: ...

    async def get_github_daily_totals(
        self, github_profile_id: UUID, from_date: date, to_date: date
    ) -> dict[date, int]: ...

    async def get_github_coverage_bounds(
        self, github_profile_id: UUID
    ) -> tuple[date | None, date | None]: ...

    async def get_leetcode_daily_submission_counts(
        self,
        leetcode_profile_id: UUID,
        timezone_name: str,
        from_date: date,
        to_date: date,
    ) -> dict[date, int]: ...

    async def get_leetcode_coverage_bounds(
        self, leetcode_profile_id: UUID
    ) -> tuple[datetime | None, datetime | None]: ...

    async def list_daily_activities(
        self,
        developer_profile_id: UUID,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[DailyActivity]: ...


class AnalyticsRepositoryProtocol(Protocol):
    """Contract for aggregated developer analytics queries across Gitlee tables."""

    async def get_developer_by_slug(self, slug: str) -> DeveloperProfile | None: ...

    async def list_daily_activities(
        self,
        developer_profile_id: UUID,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[DailyActivity]: ...

    async def get_github_coverage_bounds(
        self, github_profile_id: UUID
    ) -> tuple[date | None, date | None]: ...

    async def get_github_daily_totals(
        self, github_profile_id: UUID, from_date: date, to_date: date
    ) -> dict[date, int]: ...

    async def get_github_event_breakdown(
        self, github_profile_id: UUID, start_utc: datetime, end_utc: datetime
    ) -> tuple[int, dict[str, int], dict[str, int]]: ...

    async def get_leetcode_coverage_bounds(
        self, leetcode_profile_id: UUID
    ) -> tuple[datetime | None, datetime | None]: ...

    async def get_leetcode_daily_counts(
        self,
        leetcode_profile_id: UUID,
        timezone_name: str,
        from_date: date,
        to_date: date,
    ) -> dict[date, int]: ...

    async def get_leetcode_submission_breakdown(
        self,
        leetcode_profile_id: UUID,
        timezone_name: str,
        from_date: date,
        to_date: date,
    ) -> tuple[int, int, dict[str, int], dict[str, int]]: ...

