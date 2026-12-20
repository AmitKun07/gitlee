from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_session_service
from app.api.v1.endpoints.goals import get_goals_service
from app.db.session import get_db_session
from app.main import app
from app.schemas.activity import (
    ActivityCoverageSchema,
    DeveloperIdentitySummary,
    ProviderCoverageItem,
)
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    AnalyticsPeriod,
    AnalyticsTrendsResponse,
    ConsistencyMetrics,
    DevelopmentActivityMetrics,
    GitHubAnalyticsDetail,
    LeetCodeAnalyticsDetail,
    WeeklyTrendPoint,
)
from app.schemas.goals import CreateGoalRequest
from app.services.goals import GoalsService
from app.services.session import SessionService


class _MemSessionRepo:
    def __init__(self) -> None:
        self.rows: dict[str, SimpleNamespace] = {}

    async def create_session(self, *, token_hash, masked_id, expires_at, metadata_json=None):
        now = datetime.now(UTC)
        row = SimpleNamespace(
            id=uuid4(),
            session_token_hash=token_hash,
            masked_id=masked_id,
            last_seen_at=now,
            expires_at=expires_at,
            revoked_at=None,
            metadata_json=metadata_json or {"default_range_preset": "90d", "compact_tables": True},
            created_at=now,
            updated_at=now,
        )
        self.rows[token_hash] = row
        return row

    async def get_by_token_hash(self, token_hash: str):
        return self.rows.get(token_hash)

    async def get_active_by_token_hash(self, token_hash: str, *, now_utc=None):
        now = now_utc or datetime.now(UTC)
        row = self.rows.get(token_hash)
        if row is None or row.revoked_at is not None or row.expires_at <= now:
            return None
        return row

    async def touch_last_seen(self, session_id, *, seen_at=None):
        return None

    async def update_expiry(self, session_id, *, expires_at, seen_at=None):
        return None

    async def update_metadata(self, session_id, *, metadata_json):
        return None

    async def revoke_session(self, session_id, *, revoked_at=None):
        return None


def _make_overview(
    *,
    slug: str = "alice",
    gh_connected: bool = True,
    gh_synced: bool = True,
    gh_total: int = 115,
    lc_connected: bool = True,
    lc_synced: bool = True,
    lc_solved: int = 24,
    lc_accepted_range: int = 9,
    active_days: int = 14,
    longest_streak: int = 8,
    both_days: int = 3,
    consec_weeks: int = 4,
) -> AnalyticsOverviewResponse:
    today = datetime.now(UTC).date()
    return AnalyticsOverviewResponse(
        developer=DeveloperIdentitySummary(slug=slug, display_name="Alice Dev", timezone="UTC"),
        period=AnalyticsPeriod(
            from_date=today - timedelta(days=30),
            to_date=today,
            days=31,
            timezone="UTC",
        ),
        coverage=ActivityCoverageSchema(
            github=ProviderCoverageItem(
                connected=gh_connected,
                synced=gh_synced,
                last_synced_at=datetime.now(UTC) if gh_synced else None,
            ),
            leetcode=ProviderCoverageItem(
                connected=lc_connected,
                synced=lc_synced,
                last_synced_at=datetime.now(UTC) if lc_synced else None,
                limitation="Bounded recent submissions",
            ),
        ),
        activity=DevelopmentActivityMetrics(
            total_recorded_contributions=gh_total + lc_accepted_range,
            github_contributions=gh_total if gh_synced else 0,
            leetcode_submissions=lc_accepted_range if lc_synced else 0,
            active_days=active_days if (gh_synced or lc_synced) else 0,
            both_days=both_days if (gh_synced and lc_synced) else 0,
        ),
        consistency=ConsistencyMetrics(
            current_streak=longest_streak,
            longest_streak=longest_streak,
            active_weeks=consec_weeks,
            consecutive_active_weeks=consec_weeks,
            max_consecutive_active_weeks=consec_weeks,
        ),
        github=GitHubAnalyticsDetail(
            connected=gh_connected,
            username="alice-gh" if gh_connected else None,
            contributions_available=gh_synced,
            total_contributions=gh_total if gh_synced else None,
            language_distribution_available=False,
            language_distribution_note="Not persisted",
        ),
        leetcode=LeetCodeAnalyticsDetail(
            connected=lc_connected,
            username="alice-lc" if lc_connected else None,
            total_solved=lc_solved if lc_connected else None,
            recorded_accepted_in_range=lc_accepted_range if lc_synced else 0,
        ),
        generated_at=datetime.now(UTC),
    )


class _MemGoalsRepo:
    def __init__(self) -> None:
        self.goals: list[SimpleNamespace] = []
        self.achievements: list[SimpleNamespace] = []

    async def list_goals(self, developer_profile_id):
        return [g for g in self.goals if g.developer_profile_id == developer_profile_id]

    async def get_goal(self, developer_profile_id, goal_id):
        for g in self.goals:
            if g.developer_profile_id == developer_profile_id and g.id == goal_id:
                return g
        return None

    async def create_goal(
        self, *, developer_profile_id, goal_type, title, target_value, start_date, end_date
    ):
        now = datetime.now(UTC)
        row = SimpleNamespace(
            id=uuid4(),
            developer_profile_id=developer_profile_id,
            goal_type=goal_type,
            title=title,
            target_value=target_value,
            start_date=start_date,
            end_date=end_date,
            created_at=now,
            updated_at=now,
        )
        self.goals.append(row)
        return row

    async def delete_goal(self, goal):
        self.goals = [g for g in self.goals if g.id != goal.id]

    async def list_achievements(self, developer_profile_id):
        return [a for a in self.achievements if a.developer_profile_id == developer_profile_id]

    async def ensure_achievement(
        self,
        *,
        developer_profile_id,
        achievement_code,
        title,
        description,
        category,
        metric_name,
        metric_value,
        threshold_value,
        earned_date,
        evidence_json,
        data_quality,
        coverage_note,
    ):
        for existing in self.achievements:
            if (
                existing.developer_profile_id == developer_profile_id
                and existing.achievement_code == achievement_code
            ):
                return existing, False
        now = datetime.now(UTC)
        row = SimpleNamespace(
            id=uuid4(),
            developer_profile_id=developer_profile_id,
            achievement_code=achievement_code,
            title=title,
            description=description,
            category=category,
            metric_name=metric_name,
            metric_value=metric_value,
            threshold_value=threshold_value,
            earned_date=earned_date,
            evidence_json=evidence_json,
            data_quality=data_quality,
            coverage_note=coverage_note,
            created_at=now,
            updated_at=now,
        )
        self.achievements.append(row)
        return row, True


@pytest.mark.asyncio
async def test_goals_evaluation_coverage_guards_and_deterministic_achievements() -> None:
    profile_id = uuid4()
    goals_repo = _MemGoalsRepo()
    analytics_repo = AsyncMock()
    analytics_repo.get_developer_by_slug.return_value = SimpleNamespace(id=profile_id, slug="alice")

    today = datetime.now(UTC).date()
    overview = _make_overview()
    analytics_service = AsyncMock()
    analytics_service.get_overview.return_value = overview
    analytics_service.get_trends.return_value = AnalyticsTrendsResponse(
        developer=overview.developer,
        period=overview.period,
        coverage=overview.coverage,
        weekly_trend=[
            WeeklyTrendPoint(
                week_start=today - timedelta(days=6),
                week_end=today,
                github_count=18,
                leetcode_count=4,
                total_activity=22,
                active_days=5,
            )
        ],
        generated_at=datetime.now(UTC),
    )

    svc = GoalsService(
        goals_repo=goals_repo,
        analytics_repo=analytics_repo,
        analytics_service=analytics_service,
    )

    # 1. Completed goal (leetcode 24 / 20)
    g1 = await svc.create_goal(
        "alice",
        CreateGoalRequest(
            goal_type="leetcode_problems_solved",
            title="Solve 20 problems",
            target_value=20,
            start_date=today - timedelta(days=14),
            end_date=today + timedelta(days=14),
        ),
    )
    assert g1.status == "completed" and g1.current_value == 24 and g1.progress_pct == 100.0

    # 2. Weekly activity goal checks peak weekly activity (22 >= 15)
    g2 = await svc.create_goal(
        "alice",
        CreateGoalRequest(
            goal_type="weekly_activity",
            title="Hit 15 weekly contributions",
            target_value=15,
            start_date=today - timedelta(days=14),
            end_date=today + timedelta(days=3),
        ),
    )
    assert g2.status == "completed" and g2.current_value == 22

    # 3. Approaching deadline notification triggers on in_progress goal ending within 7 days
    g3 = await svc.create_goal(
        "alice",
        CreateGoalRequest(
            goal_type="github_contributions",
            title="Reach 200 GitHub contributions",
            target_value=200,
            start_date=today - timedelta(days=14),
            end_date=today + timedelta(days=4),
        ),
    )
    assert g3.status == "in_progress" and g3.deadline_approaching is True

    # 4. Deterministic achievements unlock once, contain evidence, and never duplicate
    summary_1 = await svc.get_progress_summary("alice")
    codes = {a.achievement_code for a in summary_1.achievements}
    assert {
        "streak_7d",
        "consistent_4_weeks",
        "lc_solved_10",
        "gh_contributions_100",
        "combined_first_day",
    } <= codes
    assert all(a.newly_earned is True for a in summary_1.achievements)
    assert all("observed_value" in a.evidence for a in summary_1.achievements)
    assert any(n.kind == "goal_deadline_approaching" for n in summary_1.notifications)

    summary_2 = await svc.get_progress_summary("alice")
    assert len(summary_2.achievements) == len(summary_1.achievements)
    assert all(a.newly_earned is False for a in summary_2.achievements)

    # 5. Insufficient coverage guard: missing GitHub sync prevents false completion/zero reporting
    analytics_service.get_overview.return_value = _make_overview(
        gh_connected=True, gh_synced=False, lc_connected=False, lc_synced=False
    )
    goals = await svc.list_goals("alice")
    for g in goals:
        assert g.status == "insufficient_coverage"
        assert g.coverage_sufficient is False


@pytest.mark.asyncio
async def test_goals_endpoints_crud_and_cross_session_isolation() -> None:
    session_repo = _MemSessionRepo()
    session_svc = SessionService(repository=session_repo, cache=None)
    db = AsyncMock()

    async def fake_db():
        yield db

    owner_id = uuid4()
    goals_repo = _MemGoalsRepo()
    today = datetime.now(UTC).date()
    overview = _make_overview()
    analytics_service = AsyncMock()
    analytics_service.get_overview.return_value = overview
    analytics_service.get_trends.return_value = AnalyticsTrendsResponse(
        developer=overview.developer,
        period=overview.period,
        coverage=overview.coverage,
        weekly_trend=[],
        generated_at=datetime.now(UTC),
    )

    analytics_repo = AsyncMock()

    def _service_for(slug_allowed: bool):
        async def _lookup(slug: str):
            if slug_allowed and slug == "alice":
                return SimpleNamespace(id=owner_id, slug="alice")
            return None

        analytics_repo.get_developer_by_slug.side_effect = _lookup
        return GoalsService(
            goals_repo=goals_repo,
            analytics_repo=analytics_repo,
            analytics_service=analytics_service,
        )

    app.dependency_overrides[get_db_session] = fake_db
    app.dependency_overrides[get_session_service] = lambda: session_svc
    app.dependency_overrides[get_goals_service] = lambda: _service_for(True)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            await client.post("/api/v1/session")

            created = await client.post(
                "/api/v1/profiles/alice/goals",
                json={
                    "goal_type": "active_days",
                    "title": "Be active 20 days",
                    "target_value": 20,
                    "start_date": (today - timedelta(days=7)).isoformat(),
                    "end_date": (today + timedelta(days=20)).isoformat(),
                },
            )
            assert created.status_code == 201
            gid = created.json()["id"]

            updated = await client.patch(
                f"/api/v1/profiles/alice/goals/{gid}",
                json={"target_value": 10},
            )
            assert updated.status_code == 200
            assert updated.json()["status"] == "completed"

            prog = await client.get("/api/v1/profiles/alice/progress")
            assert prog.status_code == 200
            assert len(prog.json()["goals"]) == 1
            assert len(prog.json()["achievements"]) > 0

            deleted = await client.delete(f"/api/v1/profiles/alice/goals/{gid}")
            assert deleted.status_code == 204

            # Cross-session lookup raises 404
            app.dependency_overrides[get_goals_service] = lambda: _service_for(False)
            assert (await client.get("/api/v1/profiles/alice/goals")).status_code == 404
    finally:
        app.dependency_overrides.clear()
