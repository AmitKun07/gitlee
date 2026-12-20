from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_current_session
from app.api.v1.endpoints.leetcode import get_activity_service, get_profile_service
from app.api.v1.endpoints.sync import get_leetcode_sync_dispatcher
from app.db.session import get_db_session
from app.main import app
from app.models.profile import DeveloperProfile
from app.models.sync_job import SyncJob
from app.schemas.common import LeetCodeSubmissionRecord
from app.schemas.profile import (
    LeetCodeProfileResponse,
    LeetCodeStatisticsResponse,
    LeetCodeSubmissionsResponse,
)


async def test_leetcode_read_endpoints_filters_and_404() -> None:
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    profile_service = AsyncMock()
    profile_service.get_leetcode_profile.return_value = LeetCodeProfileResponse(
        id=uuid4(),
        username="lee215",
        display_name="lee",
        avatar_url="https://example.com/lc.png",
        bio="Lee codes for fun",
        country="China",
        github_url="https://github.com/lee215",
        profile_url="https://leetcode.com/u/lee215/",
        ranking=96062,
        total_solved=719,
        easy_solved=129,
        medium_solved=432,
        hard_solved=158,
        accepted_submissions=2149,
        total_submissions=4973,
        acceptance_rate=43.21,
        last_synced_at=now,
    )
    profile_service.get_leetcode_statistics.return_value = LeetCodeStatisticsResponse(
        username="lee215",
        ranking=96062,
        total_solved=719,
        easy_solved=129,
        medium_solved=432,
        hard_solved=158,
        accepted_submissions=2149,
        total_submissions=4973,
        acceptance_rate=43.21,
        last_synced_at=now,
    )

    activity_service = AsyncMock()
    activity_service.get_leetcode_submissions.return_value = LeetCodeSubmissionsResponse(
        username="lee215",
        total_submissions=1,
        limit=10,
        offset=0,
        items=[
            LeetCodeSubmissionRecord(
                submission_id="2215876153",
                problem_title="Two Sum",
                problem_slug="two-sum",
                difficulty="Easy",
                status="Accepted",
                language="python3",
                submitted_at=now,
            )
        ],
    )

    app.dependency_overrides[get_profile_service] = lambda: profile_service
    app.dependency_overrides[get_activity_service] = lambda: activity_service
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            prof = await client.get("/api/v1/leetcode/lee215/profile")
            assert prof.status_code == 200
            assert prof.json()["country"] == "China"
            assert prof.json()["total_solved"] == 719

            stats = await client.get("/api/v1/leetcode/lee215/statistics")
            assert stats.status_code == 200
            assert stats.json()["acceptance_rate"] == 43.21

            subs = await client.get(
                "/api/v1/leetcode/lee215/submissions"
                "?limit=10&offset=0&difficulty=Easy&status=Accepted"
                "&start_date=2026-12-01&end_date=2026-12-18"
            )
            assert subs.status_code == 200
            assert subs.json()["total_submissions"] == 1
            activity_service.get_leetcode_submissions.assert_awaited_with(
                "lee215",
                limit=10,
                offset=0,
                difficulty="Easy",
                status="Accepted",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 18),
            )

            bad_range = await client.get(
                "/api/v1/leetcode/lee215/submissions?start_date=2026-12-19&end_date=2026-12-01"
            )
            assert bad_range.status_code == 422

            profile_service.get_leetcode_profile.return_value = None
            profile_service.get_leetcode_statistics.return_value = None
            activity_service.get_leetcode_submissions.return_value = None
            assert (await client.get("/api/v1/leetcode/missing/profile")).status_code == 404
            assert (await client.get("/api/v1/leetcode/missing/statistics")).status_code == 404
            assert (await client.get("/api/v1/leetcode/missing/submissions")).status_code == 404
    finally:
        app.dependency_overrides.clear()


async def test_leetcode_sync_trigger_and_validation(monkeypatch) -> None:
    dev_id = uuid4()
    job_id = uuid4()
    now = datetime.now(UTC)

    dev_profile = DeveloperProfile(id=dev_id, slug="lee215", display_name="lee215", timezone="UTC")
    job = SyncJob(
        id=job_id,
        developer_profile_id=dev_id,
        provider="leetcode",
        status="pending",
        idempotency_key="gitlee:sync:leetcode:lee215:test",
        attempts=0,
        records_processed=0,
        created_at=now,
        updated_at=now,
    )

    session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    async def fake_session_dep():
        yield session

    fake_profile_repo = AsyncMock()
    fake_profile_repo.get_by_slug.return_value = None
    fake_profile_repo.count_for_session.return_value = 0
    fake_profile_repo.create_profile.return_value = dev_profile
    fake_profile_repo.get_or_create.return_value = dev_profile
    fake_profile_repo.get_developer_by_leetcode_username.return_value = None

    fake_sync_repo = AsyncMock()
    fake_sync_repo.create_job.return_value = job
    fake_sync_repo.get_by_id.return_value = job

    monkeypatch.setattr(
        "app.api.v1.endpoints.sync.ProfileRepository", lambda *a, **kw: fake_profile_repo
    )
    monkeypatch.setattr(
        "app.api.v1.endpoints.sync.SyncJobRepository", lambda *a, **kw: fake_sync_repo
    )

    dispatched: list[dict[str, object]] = []

    def fake_dispatcher(**kwargs: object) -> str:
        dispatched.append(kwargs)
        return "lc-celery-task-001"

    app.dependency_overrides[get_db_session] = fake_session_dep
    app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(id=uuid4())
    app.dependency_overrides[get_leetcode_sync_dispatcher] = lambda: fake_dispatcher
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/sync/leetcode/lee215",
                json={"limit": 15, "include_profile": True, "include_submissions": True},
            )
            assert resp.status_code == 202
            body = resp.json()
            assert body["id"] == str(job_id)
            assert body["provider"] == "leetcode"
            assert body["celery_task_id"] == "lc-celery-task-001"
            assert len(dispatched) == 1
            assert dispatched[0]["limit"] == 15

            empty_flags = await client.post(
                "/api/v1/sync/leetcode/lee215",
                json={
                    "include_profile": False,
                    "include_submissions": False,
                    "include_statistics": False,
                },
            )
            assert empty_flags.status_code == 422

            blank_user = await client.post("/api/v1/sync/leetcode/%20%20")
            assert blank_user.status_code == 422

            status_resp = await client.get(f"/api/v1/sync/{job_id}")
            assert status_resp.status_code == 200
            assert status_resp.json()["provider"] == "leetcode"
    finally:
        app.dependency_overrides.clear()
