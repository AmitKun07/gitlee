from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.cache.keys import CacheKeys
from app.integrations.base import ProviderNotFoundError
from app.models.github import GitHubProfile
from app.models.leetcode import LeetCodeProfile
from app.models.profile import DeveloperProfile
from app.repositories.exceptions import (
    DuplicateProfileError,
    ProfileNotFoundError,
    ProviderOwnershipConflictError,
)
from app.repositories.profile import ProfileRepository
from app.schemas.common import GitHubProfileData, LeetCodeProfileData, LeetCodeStatsRecord
from app.services.profile import ProfileService


def _make_dev_profile(
    slug: str = "amit",
    display_name: str = "Amit Kumar",
    *,
    github_profile: GitHubProfile | None = None,
    leetcode_profile: LeetCodeProfile | None = None,
) -> DeveloperProfile:
    now = datetime.now(UTC)
    return DeveloperProfile(
        id=uuid4(),
        slug=slug,
        display_name=display_name,
        timezone="Asia/Kolkata",
        avatar_url=None,
        bio="Backend engineer",
        github_profile=github_profile,
        leetcode_profile=leetcode_profile,
        created_at=now,
        updated_at=now,
    )


async def test_repository_create_profile_duplicate_raises_conflict() -> None:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush.side_effect = IntegrityError("insert", {}, Exception("unique violation"))
    repo = ProfileRepository(session)

    with pytest.raises(DuplicateProfileError):
        await repo.create_profile(slug="amit", display_name="Amit Kumar")


async def test_repository_link_github_ownership_conflict_and_concurrent_integrity_error() -> None:
    dev_a_id = uuid4()
    dev_b_id = uuid4()

    repo = ProfileRepository(AsyncMock())
    existing_gh = GitHubProfile(
        id=uuid4(),
        developer_profile_id=dev_b_id,
        username="octocat",
        profile_url="https://github.com/octocat",
    )
    repo.get_github_profile_by_developer_id = AsyncMock(return_value=None)  # type: ignore[method-assign]
    repo.get_github_profile_by_username = AsyncMock(return_value=existing_gh)  # type: ignore[method-assign]

    gh_data = GitHubProfileData(
        username="octocat",
        profile_url="https://github.com/octocat",
    )
    with pytest.raises(ProviderOwnershipConflictError):
        await repo.link_github_profile(dev_a_id, gh_data)

    # Simulate race condition hitting PostgreSQL unique constraint on flush
    session = AsyncMock()
    session.add = MagicMock()
    session.flush.side_effect = IntegrityError("insert", {}, Exception("uq_github_profiles"))
    race_repo = ProfileRepository(session)
    race_repo.get_github_profile_by_developer_id = AsyncMock(return_value=None)  # type: ignore[method-assign]
    race_repo.get_github_profile_by_username = AsyncMock(return_value=None)  # type: ignore[method-assign]
    with pytest.raises(ProviderOwnershipConflictError):
        await race_repo.link_github_profile(dev_a_id, gh_data)


async def test_repository_unlink_preserves_provider_row() -> None:
    dev_id = uuid4()
    gh = GitHubProfile(
        id=uuid4(),
        developer_profile_id=dev_id,
        username="octocat",
        profile_url="https://github.com/octocat",
    )
    lc = LeetCodeProfile(
        id=uuid4(),
        developer_profile_id=dev_id,
        username="lee215",
        profile_url="https://leetcode.com/u/lee215/",
    )

    session = AsyncMock()
    repo = ProfileRepository(session)
    repo.get_github_profile_by_developer_id = AsyncMock(return_value=gh)  # type: ignore[method-assign]
    repo.get_leetcode_profile_by_developer_id = AsyncMock(return_value=lc)  # type: ignore[method-assign]

    assert await repo.unlink_github_profile(dev_id) is True
    assert gh.developer_profile_id is None
    assert await repo.unlink_leetcode_profile(dev_id) is True
    assert lc.developer_profile_id is None
    session.delete.assert_not_called()


async def test_service_create_profile_generates_collision_safe_slug() -> None:
    existing = _make_dev_profile(slug="amit-kumar", display_name="Amit Kumar")
    created = _make_dev_profile(slug="amit-kumar-2", display_name="Amit Kumar")

    repo = AsyncMock()
    repo.get_by_slug.side_effect = [existing, None]
    repo.create_profile.return_value = created
    cache = AsyncMock()

    service = ProfileService(repository=repo, cache=cache)
    result = await service.create_developer_profile(display_name="Amit Kumar")

    assert result.slug == "amit-kumar-2"
    repo.create_profile.assert_awaited_once()
    cache.delete.assert_any_await(CacheKeys.developer_profile("amit-kumar-2"))
    cache.delete.assert_any_await(CacheKeys.developer_profile_by_id(created.id))


async def test_service_link_github_and_leetcode_independently_and_unlink() -> None:
    dev = _make_dev_profile(slug="amit", display_name="Amit Kumar")
    gh_model = GitHubProfile(
        id=uuid4(),
        developer_profile_id=dev.id,
        username="amit-gh",
        display_name="Amit GH",
        profile_url="https://github.com/amit-gh",
        public_repos=12,
        followers=50,
        following=10,
        last_synced_at=datetime.now(UTC),
    )
    lc_model = LeetCodeProfile(
        id=uuid4(),
        developer_profile_id=dev.id,
        username="amit-lc",
        display_name="Amit LC",
        profile_url="https://leetcode.com/u/amit-lc/",
        ranking=5000,
        total_solved=250,
        easy_solved=100,
        medium_solved=120,
        hard_solved=30,
        last_synced_at=datetime.now(UTC),
    )

    dev_with_gh = _make_dev_profile(slug="amit", display_name="Amit Kumar", github_profile=gh_model)
    dev_with_gh.id = dev.id

    dev_with_both = _make_dev_profile(
        slug="amit", display_name="Amit Kumar", github_profile=gh_model, leetcode_profile=lc_model
    )
    dev_with_both.id = dev.id

    dev_unlinked_gh = _make_dev_profile(
        slug="amit", display_name="Amit Kumar", github_profile=None, leetcode_profile=lc_model
    )
    dev_unlinked_gh.id = dev.id

    repo = AsyncMock()
    repo.get_by_slug.side_effect = [dev, dev_with_gh, dev_with_both]
    repo.get_github_profile_by_username.return_value = None
    repo.get_leetcode_profile_by_username.return_value = None
    repo.get_by_id.side_effect = [dev_with_gh, dev_with_both, dev_unlinked_gh]
    cache = AsyncMock()

    gh_adapter = AsyncMock()
    gh_adapter.get_profile_details.return_value = GitHubProfileData(
        username="amit-gh",
        display_name="Amit GH",
        profile_url="https://github.com/amit-gh",
        public_repos=12,
        followers=50,
        following=10,
    )

    lc_adapter = AsyncMock()
    lc_adapter.get_profile_details.return_value = LeetCodeProfileData(
        username="amit-lc",
        display_name="Amit LC",
        profile_url="https://leetcode.com/u/amit-lc/",
        ranking=5000,
    )
    lc_stats_adapter = AsyncMock()
    lc_stats_adapter.get_statistics.return_value = LeetCodeStatsRecord(
        username="amit-lc",
        ranking=5000,
        total_solved=250,
        easy_solved=100,
        medium_solved=120,
        hard_solved=30,
    )

    service = ProfileService(repository=repo, cache=cache)

    linked_gh = await service.link_github_account("amit", "amit-gh", gh_adapter)
    assert linked_gh.github_connected is True
    assert linked_gh.leetcode_connected is False
    assert linked_gh.github_profile is not None
    assert linked_gh.github_profile.username == "amit-gh"

    linked_both = await service.link_leetcode_account(
        "amit", "amit-lc", lc_adapter, statistics_adapter=lc_stats_adapter
    )
    assert linked_both.github_connected is True
    assert linked_both.leetcode_connected is True
    assert linked_both.leetcode_profile is not None
    assert linked_both.leetcode_profile.username == "amit-lc"

    unlinked = await service.unlink_github_account("amit")
    assert unlinked.github_connected is False
    assert unlinked.leetcode_connected is True
    cache.delete.assert_any_await(CacheKeys.profile_lookup("github", "amit-gh"))


async def test_service_link_provider_not_found_and_conflict_checks() -> None:
    dev = _make_dev_profile(slug="amit")
    repo = AsyncMock()
    repo.get_by_slug.return_value = dev
    repo.get_github_profile_by_username.return_value = None

    gh_adapter = AsyncMock()
    gh_adapter.get_profile_details.side_effect = ProviderNotFoundError("GitHub user not found")

    service = ProfileService(repository=repo, cache=AsyncMock())
    with pytest.raises(ProviderNotFoundError):
        await service.link_github_account("amit", "no-such-user", gh_adapter)
    repo.link_github_profile.assert_not_called()

    # Missing developer profile
    repo.get_by_slug.return_value = None
    with pytest.raises(ProfileNotFoundError):
        await service.update_developer_profile(
            "missing", display_name="X", fields_set={"display_name"}
        )


async def test_service_get_profile_uses_redis_cache() -> None:
    dev = _make_dev_profile(slug="amit")
    repo = AsyncMock()
    repo.get_by_slug.return_value = dev

    cache = MagicMock()
    cache.get_json = AsyncMock(return_value=None)
    cache.set_json = AsyncMock(return_value=True)

    service = ProfileService(repository=repo, cache=cache)
    first = await service.get_developer_profile_by_slug("amit")
    assert first is not None
    cache.set_json.assert_awaited_once()

    cached_payload = first.model_dump(mode="json")
    cache.get_json = AsyncMock(return_value=cached_payload)
    second = await service.get_developer_profile_by_slug("amit")
    assert second is not None
    assert second.slug == "amit"
    assert repo.get_by_slug.await_count == 1
