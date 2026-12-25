from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.api.v1.endpoints.profiles import (
    get_github_profile_adapter,
    get_leetcode_adapters,
    get_profile_service,
)
from app.db.session import get_db_session
from app.integrations.base import (
    ProviderAuthenticationError,
    ProviderNotFoundError,
    ProviderRateLimitError,
)
from app.main import app
from app.repositories.exceptions import (
    DuplicateProfileError,
    ProfileNotFoundError,
    ProviderOwnershipConflictError,
)
from app.schemas.profile import (
    DeveloperProfileResponse,
    GitHubProfileResponse,
    LeetCodeProfileResponse,
)


def _sample_dev_response(
    *,
    slug: str = "amit",
    display_name: str = "Amit Kumar",
    gh_username: str | None = None,
    lc_username: str | None = None,
) -> DeveloperProfileResponse:
    now = datetime.now(UTC)
    gh = (
        GitHubProfileResponse(
            id=uuid4(),
            username=gh_username,
            display_name=gh_username,
            profile_url=f"https://github.com/{gh_username}",
            public_repos=5,
            followers=10,
            following=2,
            last_synced_at=now,
        )
        if gh_username
        else None
    )
    lc = (
        LeetCodeProfileResponse(
            id=uuid4(),
            username=lc_username,
            display_name=lc_username,
            profile_url=f"https://leetcode.com/u/{lc_username}/",
            total_solved=100,
            last_synced_at=now,
        )
        if lc_username
        else None
    )
    return DeveloperProfileResponse(
        id=uuid4(),
        slug=slug,
        display_name=display_name,
        timezone="Asia/Kolkata",
        avatar_url=None,
        bio="Backend developer",
        github_connected=gh is not None,
        leetcode_connected=lc is not None,
        github_profile=gh,
        leetcode_profile=lc,
        created_at=now,
        updated_at=now,
    )


async def test_profile_crud_endpoints() -> None:
    session = AsyncMock()

    async def fake_session():
        yield session

    service = AsyncMock()
    service.create_developer_profile.return_value = _sample_dev_response()
    service.get_developer_profile_by_slug.return_value = _sample_dev_response()
    service.update_developer_profile.return_value = _sample_dev_response(
        display_name="Amit K."
    )

    app.dependency_overrides[get_db_session] = fake_session
    app.dependency_overrides[get_profile_service] = lambda: service
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            created = await client.post(
                "/api/v1/profiles",
                json={
                    "display_name": "Amit Kumar",
                    "slug": "amit",
                    "timezone": "Asia/Kolkata",
                    "bio": "Backend developer",
                },
            )
            assert created.status_code == 201
            assert created.json()["slug"] == "amit"
            session.commit.assert_awaited()

            fetched = await client.get("/api/v1/profiles/amit")
            assert fetched.status_code == 200
            assert fetched.json()["timezone"] == "Asia/Kolkata"

            updated = await client.patch(
                "/api/v1/profiles/amit",
                json={"display_name": "Amit K."},
            )
            assert updated.status_code == 200
            assert updated.json()["display_name"] == "Amit K."

            bad_tz = await client.post(
                "/api/v1/profiles",
                json={"display_name": "Test", "timezone": "Mars/Olympus"},
            )
            assert bad_tz.status_code == 422

            bad_slug = await client.post(
                "/api/v1/profiles",
                json={"display_name": "Test", "slug": "Bad Slug!"},
            )
            assert bad_slug.status_code == 422

            service.create_developer_profile.side_effect = DuplicateProfileError("exists")
            conflict = await client.post(
                "/api/v1/profiles",
                json={"display_name": "Amit Kumar", "slug": "amit"},
            )
            assert conflict.status_code == 409

            service.get_developer_profile_by_slug.return_value = None
            missing = await client.get("/api/v1/profiles/unknown")
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()


async def test_profile_link_unlink_and_lookup_endpoints() -> None:
    session = AsyncMock()

    async def fake_session():
        yield session

    service = AsyncMock()
    service.link_github_account.return_value = _sample_dev_response(gh_username="octocat")
    service.link_leetcode_account.return_value = _sample_dev_response(
        gh_username="octocat", lc_username="lee215"
    )
    service.unlink_github_account.return_value = _sample_dev_response(lc_username="lee215")
    service.unlink_leetcode_account.return_value = _sample_dev_response()
    service.get_developer_by_provider.return_value = _sample_dev_response(
        gh_username="octocat", lc_username="lee215"
    )

    app.dependency_overrides[get_db_session] = fake_session
    app.dependency_overrides[get_profile_service] = lambda: service
    app.dependency_overrides[get_github_profile_adapter] = lambda: AsyncMock()
    app.dependency_overrides[get_leetcode_adapters] = lambda: (AsyncMock(), AsyncMock())

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            gh = await client.post("/api/v1/profiles/amit/github", json={"username": "octocat"})
            assert gh.status_code == 200
            assert gh.json()["github_connected"] is True

            lc = await client.post("/api/v1/profiles/amit/leetcode", json={"username": "lee215"})
            assert lc.status_code == 200
            assert lc.json()["leetcode_connected"] is True

            lookup = await client.get("/api/v1/profiles/lookup/github/octocat")
            assert lookup.status_code == 200
            assert lookup.json()["slug"] == "amit"

            un_gh = await client.delete("/api/v1/profiles/amit/github")
            assert un_gh.status_code == 200
            assert un_gh.json()["github_connected"] is False

            un_lc = await client.delete("/api/v1/profiles/amit/leetcode")
            assert un_lc.status_code == 200
            assert un_lc.json()["leetcode_connected"] is False

            # Conflict & provider error mapping
            service.link_github_account.side_effect = ProviderOwnershipConflictError(
                "already claimed"
            )
            assert (
                await client.post("/api/v1/profiles/amit/github", json={"username": "other"})
            ).status_code == 409

            service.link_github_account.side_effect = ProviderNotFoundError("not found")
            assert (
                await client.post("/api/v1/profiles/amit/github", json={"username": "missing"})
            ).status_code == 404

            service.link_github_account.side_effect = ProviderAuthenticationError(
                "GitHub rejected token"
            )
            auth_err_resp = await client.post(
                "/api/v1/profiles/amit/github", json={"username": "AmitKun07"}
            )
            assert auth_err_resp.status_code == 424
            assert "provider authentication error" in auth_err_resp.json()["detail"].lower()

            service.link_leetcode_account.side_effect = ProviderRateLimitError("rate limited")
            assert (
                await client.post("/api/v1/profiles/amit/leetcode", json={"username": "lee215"})
            ).status_code == 429

            service.unlink_github_account.side_effect = ProfileNotFoundError("not linked")
            assert (await client.delete("/api/v1/profiles/amit/github")).status_code == 404
    finally:
        app.dependency_overrides.clear()
