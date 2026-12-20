from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.profile import DeveloperProfile
from app.models.sync_job import SyncJob


class SyncJobRepository:
    """SQLAlchemy async repository for sync job tracking, idempotency, and session scoping."""

    def __init__(self, session: AsyncSession, session_scope_id: UUID | None = None) -> None:
        self._session = session
        self.session_scope_id = session_scope_id

    async def get_by_id(self, job_id: UUID) -> SyncJob | None:
        """Fetch a sync job by UUID, enforcing session scope when configured."""
        if self.session_scope_id is None:
            return await self._session.get(SyncJob, job_id)
        stmt = (
            select(SyncJob)
            .join(DeveloperProfile, DeveloperProfile.id == SyncJob.developer_profile_id)
            .where(
                SyncJob.id == job_id,
                DeveloperProfile.anonymous_session_id == self.session_scope_id,
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_by_idempotency_key(self, idempotency_key: str) -> SyncJob | None:
        """Fetch an existing sync job matching the provided idempotency key."""
        stmt = select(SyncJob).where(SyncJob.idempotency_key == idempotency_key)
        if self.session_scope_id is not None:
            stmt = stmt.join(
                DeveloperProfile, DeveloperProfile.id == SyncJob.developer_profile_id
            ).where(DeveloperProfile.anonymous_session_id == self.session_scope_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def create_job(
        self,
        developer_profile_id: UUID,
        provider: str,
        idempotency_key: str | None = None,
        window_start: datetime | None = None,
        window_end: datetime | None = None,
    ) -> SyncJob:
        """Create a new pending sync job, or return the existing one if idempotent."""
        if idempotency_key is not None:
            existing = await self.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing

        job = SyncJob(
            developer_profile_id=developer_profile_id,
            provider=provider,
            status="pending",
            idempotency_key=idempotency_key,
            window_start=window_start,
            window_end=window_end,
        )
        self._session.add(job)
        await self._session.flush()
        return job

    async def mark_running(self, job_id: UUID, celery_task_id: str | None = None) -> SyncJob:
        """Transition a sync job to running and increment attempt count."""
        job = await self._session.get(SyncJob, job_id)
        if job is None:
            raise ValueError(f"SyncJob {job_id} not found")
        job.status = "running"
        job.attempts = (job.attempts or 0) + 1
        job.started_at = datetime.now(UTC)
        if celery_task_id is not None:
            job.celery_task_id = celery_task_id
        await self._session.flush()
        return job

    async def mark_succeeded(self, job_id: UUID, records_processed: int) -> SyncJob:
        """Mark a sync job as succeeded with processed record count."""
        job = await self._session.get(SyncJob, job_id)
        if job is None:
            raise ValueError(f"SyncJob {job_id} not found")
        job.status = "succeeded"
        job.records_processed = records_processed
        job.completed_at = datetime.now(UTC)
        job.error_message = None
        await self._session.flush()
        return job

    async def mark_failed(self, job_id: UUID, error_message: str) -> SyncJob:
        """Mark a sync job as failed and record the diagnostic error."""
        job = await self._session.get(SyncJob, job_id)
        if job is None:
            raise ValueError(f"SyncJob {job_id} not found")
        job.status = "failed"
        job.completed_at = datetime.now(UTC)
        job.error_message = error_message
        await self._session.flush()
        return job
