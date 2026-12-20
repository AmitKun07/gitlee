from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_current_session
from app.api.v1.endpoints.github import get_activity_service, get_profile_service
from app.api.v1.endpoints.sync import get_github_sync_dispatcher
from app.db.session import get_db_session
from app.main import app
from app.models.profile import DeveloperProfile
from app.models.sync_job import SyncJob
from app.schemas.common import GitHubActivityRecord, GitHubCommitSummary, GitHubEventRecord
from app.schemas.profile import (
    GitHubContributionsResponse,
    GitHubProfileResponse,
    GitHubRecentActivityResponse,
)


async def test_github_read_endpoints_and_404() -> None:
    profile_service = AsyncMock()
    profile_service.get_github_profile.return_value = GitHubProfileResponse(
        id=uuid4(),
        username="octocat",
        display_name="The Octocat",
        avatar_url="https://example.com/octo.png",
        bio="GitHub mascot",
        profile_url="https://github.com/octocat",
        public_repos=8,
        followers=100,
        following=9,
        last_synced_at=datetime(2026, 12, 18, 12, 0, tzinfo=UTC),
    )

    activity_service = AsyncMock()
    activity_service.get_github_contributions.return_value = GitHubContributionsResponse(
        username="octocat",
        total_contributions=5,
        items=[
            GitHubActivityRecord(
                date=date(2026, 12, 18), contribution_count=5, contribution_type="total"
            )
        ],
    )
    activity_service.get_github_activity.return_value = GitHubRecentActivityResponse(
        username="octocat",
        total_events=1,
        items=[
            GitHubEventRecord(
                event_id="evt-1",
                event_type="PushEvent",
                repo_name="octocat/Hello-World",
                occurred_at=datetime(2026, 12, 18, 12, 0, tzinfo=UTC),
                branch="main",
                commit_count=1,
                commits=[GitHubCommitSummary(sha="abc123", message="init")],
            )
        ],
    )

    app.dependency_overrides[get_profile_service] = lambda: profile_service
    app.dependency_overrides[get_activity_service] = lambda: activity_service
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            prof = await client.get("/api/v1/github/octocat/profile")
            assert prof.status_code == 200
            assert prof.json()["bio"] == "GitHub mascot"
            assert prof.json()["public_repos"] == 8

            contrib = await client.get(
                "/api/v1/github/octocat/contributions?start_date=2026-12-01&end_date=2026-12-18"
            )
            assert contrib.status_code == 200
            assert contrib.json()["total_contributions"] == 5

            bad_range = await client.get(
                "/api/v1/github/octocat/contributions?start_date=2026-12-19&end_date=2026-12-01"
            )
            assert bad_range.status_code == 422

            act = await client.get("/api/v1/github/octocat/activity?limit=10")
            assert act.status_code == 200
            assert act.json()["items"][0]["repo_name"] == "octocat/Hello-World"

            profile_service.get_github_profile.return_value = None
            missing = await client.get("/api/v1/github/nobody/profile")
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()


async def test_sync_endpoints_trigger_and_status(monkeypatch) -> None:
    dev_id = uuid4()
    job_id = uuid4()
    now = datetime.now(UTC)

    dev_profile = DeveloperProfile(
        id=dev_id, slug="octocat", display_name="octocat", timezone="UTC"
    )
    job = SyncJob(
        id=job_id,
        developer_profile_id=dev_id,
        provider="github",
        status="pending",
        idempotency_key="gitlee:sync:github:octocat:test",
        attempts=0,
        records_processed=0,
        created_at=now,
        updated_at=now,
    )

    session = AsyncMock()
    session.get.return_value = job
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
    fake_profile_repo.get_developer_by_github_username.return_value = None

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
        return "celery-task-001"

    app.dependency_overrides[get_db_session] = fake_session_dep
    app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(id=uuid4())
    app.dependency_overrides[get_github_sync_dispatcher] = lambda: fake_dispatcher
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/sync/github/octocat",
                json={"include_contributions": False},
            )
            assert resp.status_code == 202
            body = resp.json()
            assert body["id"] == str(job_id)
            assert body["provider"] == "github"
            assert body["celery_task_id"] == "celery-task-001"
            assert len(dispatched) == 1

            status_resp = await client.get(f"/api/v1/sync/{job_id}")
            assert status_resp.status_code == 200
            assert status_resp.json()["id"] == str(job_id)

            fake_sync_repo.get_by_id.return_value = None
            missing = await client.get(f"/api/v1/sync/{uuid4()}")
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()
