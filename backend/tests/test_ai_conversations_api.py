from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.ai.context import GroundedContextBuilder
from app.ai.conversation import AIConversationService, ConversationRepository
from app.ai.providers import (
    AIResponseValidationError,
    AITimeoutError,
    MockAIProvider,
)
from app.api.v1.endpoints.ai import get_ai_conversation_service, get_ai_status_service
from app.core.config import Settings
from app.intelligence import IntelligenceService
from app.main import app
from app.services.analytics import AnalyticsService


def _make_repo(*, with_activity: bool = True) -> AsyncMock:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    profile = SimpleNamespace(
        id=uuid4(),
        slug="amit",
        display_name="Amit Kumar",
        timezone="Asia/Kolkata",
        avatar_url=None,
        bio=None,
        github_profile=SimpleNamespace(
            id=uuid4(),
            username="amit-gh",
            display_name="Amit GH",
            avatar_url=None,
            bio=None,
            profile_url="https://github.com/amit-gh",
            public_repos=15,
            followers=40,
            following=10,
            last_synced_at=now if with_activity else None,
        ),
        leetcode_profile=SimpleNamespace(
            id=uuid4(),
            username="amit-lc",
            display_name="Amit LC",
            avatar_url=None,
            bio=None,
            country="IN",
            github_url=None,
            profile_url="https://leetcode.com/u/amit-lc/",
            ranking=3500,
            total_solved=110,
            easy_solved=45,
            medium_solved=50,
            hard_solved=15,
            accepted_submissions=140,
            total_submissions=200,
            acceptance_rate=70.0,
            last_synced_at=now if with_activity else None,
        ),
        created_at=now,
        updated_at=now,
    )
    repo = AsyncMock()

    async def _lookup(slug: str):
        return profile if slug == "amit" else None

    repo.get_developer_by_slug.side_effect = _lookup
    if with_activity:
        repo.list_daily_activities.return_value = [
            SimpleNamespace(
                activity_date=date(2026, 12, 18),
                github_count=3,
                leetcode_count=2,
                total_activity=5,
            ),
            SimpleNamespace(
                activity_date=date(2026, 12, 19),
                github_count=2,
                leetcode_count=1,
                total_activity=3,
            ),
        ]
        repo.get_github_coverage_bounds.return_value = (date(2026, 12, 18), date(2026, 12, 19))
        repo.get_github_daily_totals.return_value = {
            date(2026, 12, 18): 3,
            date(2026, 12, 19): 2,
        }
        repo.get_github_event_breakdown.return_value = (2, {"PushEvent": 2}, {"amit/gitlee": 2})
        repo.get_leetcode_coverage_bounds.return_value = (
            datetime(2026, 12, 18, 9, 0, tzinfo=UTC),
            datetime(2026, 12, 19, 9, 0, tzinfo=UTC),
        )
        repo.get_leetcode_daily_counts.return_value = {
            date(2026, 12, 18): 2,
            date(2026, 12, 19): 1,
        }
        repo.get_leetcode_submission_breakdown.return_value = (
            3,
            2,
            {"Accepted": 2, "Wrong Answer": 1},
            {"python3": 3},
        )
    else:
        repo.list_daily_activities.return_value = []
        repo.get_github_coverage_bounds.return_value = (None, None)
        repo.get_github_daily_totals.return_value = {}
        repo.get_github_event_breakdown.return_value = (0, {}, {})
        repo.get_leetcode_coverage_bounds.return_value = (None, None)
        repo.get_leetcode_daily_counts.return_value = {}
        repo.get_leetcode_submission_breakdown.return_value = (0, 0, {}, {})
    return repo


def _build_service(
    *,
    enabled: bool = True,
    with_activity: bool = True,
    provider=None,
    cache=None,
    rate_limit: int = 30,
) -> AIConversationService:
    repo = _make_repo(with_activity=with_activity)
    analytics_svc = AnalyticsService(repository=repo, cache=None)
    intelligence_svc = IntelligenceService(
        repository=repo, analytics_service=analytics_svc, cache=None
    )
    builder = GroundedContextBuilder(
        analytics_service=analytics_svc,
        intelligence_service=intelligence_svc,
        cache=None,
    )
    settings = Settings(
        gitlee_ai_enabled=enabled,
        gitlee_ai_provider="mock",
        gitlee_ai_rate_limit_requests_per_minute=rate_limit,
    )
    return AIConversationService(
        provider=provider or MockAIProvider(enabled=enabled),
        context_builder=builder,
        conversation_repo=ConversationRepository(cache=None),
        analytics_service=analytics_svc,
        intelligence_service=intelligence_svc,
        cache=cache,
        settings=settings,
    )


@pytest.mark.asyncio
async def test_ai_conversation_lifecycle_grounding_and_isolation() -> None:
    svc = _build_service(enabled=True, with_activity=True)
    app.dependency_overrides[get_ai_conversation_service] = lambda: svc
    app.dependency_overrides[get_ai_status_service] = lambda: svc
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            status_res = await client.get("/api/v1/ai/status")
            assert status_res.status_code == 200
            assert status_res.json()["enabled"] is True

            # Single-turn grounded chat
            chat_res = await client.post(
                "/api/v1/ai/chat",
                json={
                    "developer_slug": "amit",
                    "message": "Analyze my LeetCode solved difficulty mix.",
                    "from_date": "2026-12-18",
                    "to_date": "2026-12-19",
                },
            )
            assert chat_res.status_code == 200
            chat_json = chat_res.json()
            assert "110" in chat_json["response"]["answer"]
            assert len(chat_json["response"]["supporting_metrics"]) >= 1

            # Create conversation
            create_res = await client.post(
                "/api/v1/ai/conversations",
                json={
                    "developer_slug": "amit",
                    "from_date": "2026-12-18",
                    "to_date": "2026-12-19",
                },
            )
            assert create_res.status_code == 201
            conv_id = create_res.json()["id"]

            # Send message inside conversation
            turn_res = await client.post(
                f"/api/v1/ai/conversations/{conv_id}/messages",
                json={
                    "developer_slug": "amit",
                    "message": "Give me a 30-day consistency plan.",
                },
            )
            assert turn_res.status_code == 200
            turn_json = turn_res.json()
            assert turn_json["user_message"]["role"] == "user"
            assert turn_json["assistant_message"]["role"] == "assistant"
            # Context snapshot should not be saved inline on message items
            assert "context_generated_at" not in turn_json["assistant_message"]

            # Cross-developer workspace isolation: bob cannot access amit's conversation
            cross_get = await client.get(
                f"/api/v1/ai/conversations/{conv_id}",
                params={"developer_slug": "bob"},
            )
            assert cross_get.status_code == 404

            cross_del = await client.delete(
                f"/api/v1/ai/conversations/{conv_id}",
                params={"developer_slug": "bob"},
            )
            assert cross_del.status_code == 404

            # List & verify detail
            list_res = await client.get(
                "/api/v1/ai/conversations", params={"developer_slug": "amit"}
            )
            assert list_res.status_code == 200
            assert len(list_res.json()) == 1
            assert list_res.json()[0]["message_count"] == 2

            # Clear & delete
            clear_res = await client.delete(
                f"/api/v1/ai/conversations/{conv_id}/messages",
                params={"developer_slug": "amit"},
            )
            assert clear_res.status_code == 200
            assert clear_res.json()["message_count"] == 0

            del_res = await client.delete(
                f"/api/v1/ai/conversations/{conv_id}",
                params={"developer_slug": "amit"},
            )
            assert del_res.status_code == 204
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_ai_disabled_missing_coverage_rate_limit_and_provider_errors() -> None:
    # 1. Disabled returns 503 for chat while /status reports enabled=false cleanly
    disabled_svc = _build_service(enabled=False)
    app.dependency_overrides[get_ai_conversation_service] = lambda: disabled_svc
    app.dependency_overrides[get_ai_status_service] = lambda: disabled_svc
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            st = await client.get("/api/v1/ai/status")
            assert st.status_code == 200
            assert st.json()["enabled"] is False

            res = await client.post(
                "/api/v1/ai/chat",
                json={"developer_slug": "amit", "message": "Hello"},
            )
            assert res.status_code == 503
    finally:
        app.dependency_overrides.clear()

    # 2. Unsynchronized coverage surfaces missing coverage warnings truthfully
    empty_cov_svc = _build_service(enabled=True, with_activity=False)
    app.dependency_overrides[get_ai_conversation_service] = lambda: empty_cov_svc
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res = await client.post(
                "/api/v1/ai/chat",
                json={
                    "developer_slug": "amit",
                    "message": "Analyze my consistency.",
                    "from_date": "2026-12-01",
                    "to_date": "2026-12-19",
                },
            )
            assert res.status_code == 200
            body = res.json()
            assert any("coverage" in item.lower() for item in body["response"]["limitations"])
    finally:
        app.dependency_overrides.clear()

    # 3. Timeout (504), invalid model JSON (502), and rate limit (429)
    timeout_provider = AsyncMock()
    timeout_provider.generate_structured.side_effect = AITimeoutError("timed out")
    timeout_provider.aclose = AsyncMock()
    app.dependency_overrides[get_ai_conversation_service] = lambda: _build_service(
        enabled=True, provider=timeout_provider
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res = await client.post(
                "/api/v1/ai/chat",
                json={"developer_slug": "amit", "message": "Test timeout"},
            )
            assert res.status_code == 504
    finally:
        app.dependency_overrides.clear()

    bad_provider = AsyncMock()
    bad_provider.generate_structured.side_effect = AIResponseValidationError("bad json")
    bad_provider.aclose = AsyncMock()
    app.dependency_overrides[get_ai_conversation_service] = lambda: _build_service(
        enabled=True, provider=bad_provider
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res = await client.post(
                "/api/v1/ai/chat",
                json={"developer_slug": "amit", "message": "Test bad payload"},
            )
            assert res.status_code == 502
    finally:
        app.dependency_overrides.clear()

    fake_cache = AsyncMock()
    fake_cache.increment_counter.return_value = 31
    app.dependency_overrides[get_ai_conversation_service] = lambda: _build_service(
        enabled=True, cache=fake_cache, rate_limit=30
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res = await client.post(
                "/api/v1/ai/chat",
                json={"developer_slug": "amit", "message": "Rate limit check"},
            )
            assert res.status_code == 429
    finally:
        app.dependency_overrides.clear()
