from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from app.models.profile import DeveloperProfile
from app.models.sync_job import SyncJob
from app.repositories.activity import build_submission_dedup_key
from app.repositories.profile import ProfileRepository
from app.repositories.sync_job import SyncJobRepository
from app.schemas.common import LeetCodeSubmissionRecord


def test_build_submission_dedup_key_prefers_provider_id() -> None:
    ts = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)
    with_id = LeetCodeSubmissionRecord(
        submission_id="42",
        problem_title="Two Sum",
        status="Accepted",
        submitted_at=ts,
    )
    assert build_submission_dedup_key(with_id) == "id:42"

    without_id_a = LeetCodeSubmissionRecord(
        submission_id=None,
        problem_title="Two Sum",
        status="Accepted",
        submitted_at=ts,
    )
    without_id_b = LeetCodeSubmissionRecord(
        submission_id=None,
        problem_title="two sum ",
        status="accepted",
        submitted_at=ts,
    )
    assert build_submission_dedup_key(without_id_a) == build_submission_dedup_key(without_id_b)
    assert build_submission_dedup_key(without_id_a).startswith("hash:")


async def test_profile_repository_get_or_create_returns_existing() -> None:
    existing = DeveloperProfile(id=uuid4(), slug="octocat", display_name="Octocat", timezone="UTC")
    scalar_result = MagicMock()
    scalar_result.scalar_one_or_none.return_value = existing

    session = AsyncMock()
    session.execute.return_value = scalar_result

    repo = ProfileRepository(session)
    profile = await repo.get_or_create("octocat", "Octocat")
    assert profile is existing
    session.add.assert_not_called()


async def test_sync_job_repository_idempotency_and_transitions() -> None:
    dev_id = uuid4()
    existing_job = SyncJob(
        id=uuid4(),
        developer_profile_id=dev_id,
        provider="github",
        status="succeeded",
        idempotency_key="gitlee:sync:github:octocat:2026121901",
    )
    scalar_result = MagicMock()
    scalar_result.scalar_one_or_none.return_value = existing_job

    session = AsyncMock()
    session.execute.return_value = scalar_result
    session.get.return_value = existing_job

    repo = SyncJobRepository(session)
    job = await repo.create_job(
        developer_profile_id=dev_id,
        provider="github",
        idempotency_key="gitlee:sync:github:octocat:2026121901",
    )
    assert job is existing_job
    session.add.assert_not_called()

    updated = await repo.mark_running(existing_job.id, celery_task_id="task-123")
    assert updated.status == "running"
    assert updated.attempts == 1
    assert updated.celery_task_id == "task-123"
