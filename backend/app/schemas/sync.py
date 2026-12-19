from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class SyncGitHubRequest(BaseModel):
    """Optional parameters when triggering a GitHub synchronization job."""

    developer_slug: str | None = Field(default=None, min_length=1, max_length=100)
    start_date: date | None = None
    end_date: date | None = None
    include_contributions: bool = True
    include_activity: bool = True
    force: bool = False


class SyncLeetCodeRequest(BaseModel):
    """Optional parameters when triggering a LeetCode synchronization job."""

    developer_slug: str | None = Field(default=None, min_length=1, max_length=100)
    limit: int = Field(default=20, ge=1, le=50)
    include_profile: bool = True
    include_submissions: bool = True
    include_statistics: bool = True
    force: bool = False


class SyncJobResponse(BaseModel):
    """API response schema representing an asynchronous synchronization job."""

    id: UUID
    developer_profile_id: UUID
    provider: str
    status: str
    idempotency_key: str | None = None
    celery_task_id: str | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    attempts: int = 0
    records_processed: int = 0
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
