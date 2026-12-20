from datetime import UTC, date, datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.activity import DailyActivity
from app.models.github import GitHubActivity
from app.models.leetcode import LeetCodeSubmission
from app.models.profile import DeveloperProfile
from app.repositories.activity import (
    DailyActivityRepository,
    GitHubActivityRepository,
    LeetCodeSubmissionRepository,
)


class ComparisonRepository:
    """Efficient SQLAlchemy async repository supporting multi-mode developer comparisons."""

    def __init__(self, session: AsyncSession, session_scope_id: UUID | None = None) -> None:
        self._session = session
        self.session_scope_id = session_scope_id
        self._gh_repo = GitHubActivityRepository(session)
        self._lc_repo = LeetCodeSubmissionRepository(session)
        self._daily_repo = DailyActivityRepository(session)

    async def get_profiles_pair(
        self, slug_a: str, slug_b: str
    ) -> tuple[DeveloperProfile | None, DeveloperProfile | None]:
        """Load both DeveloperProfile rows with linked provider accounts in a single query."""
        target_a = slug_a.strip().lower()
        target_b = slug_b.strip().lower()
        stmt = (
            select(DeveloperProfile)
            .where(func.lower(DeveloperProfile.slug).in_([target_a, target_b]))
            .options(
                selectinload(DeveloperProfile.github_profile),
                selectinload(DeveloperProfile.leetcode_profile),
            )
            .execution_options(populate_existing=True)
        )
        if self.session_scope_id is not None:
            stmt = stmt.where(DeveloperProfile.anonymous_session_id == self.session_scope_id)
        rows = list((await self._session.execute(stmt)).scalars().all())
        by_slug = {row.slug.lower(): row for row in rows}
        return by_slug.get(target_a), by_slug.get(target_b)

    async def get_github_daily_totals(
        self, github_profile_id: UUID, from_date: date, to_date: date
    ) -> dict[date, int]:
        """Fetch daily GitHub total contribution counts (excluding events) in range."""
        stmt = (
            select(GitHubActivity.activity_date, GitHubActivity.contribution_count)
            .where(
                GitHubActivity.github_profile_id == github_profile_id,
                GitHubActivity.contribution_type == "total",
                GitHubActivity.activity_date >= from_date,
                GitHubActivity.activity_date <= to_date,
            )
            .order_by(GitHubActivity.activity_date.asc())
        )
        rows = (await self._session.execute(stmt)).all()
        return {row[0]: int(row[1]) for row in rows}

    async def get_github_coverage_bounds(
        self, github_profile_id: UUID
    ) -> tuple[date | None, date | None]:
        """Return earliest and latest persisted GitHub total contribution dates."""
        return await self._gh_repo.get_coverage_bounds(github_profile_id)

    async def get_leetcode_daily_submission_counts(
        self,
        leetcode_profile_id: UUID,
        timezone_name: str,
        from_date: date,
        to_date: date,
    ) -> dict[date, int]:
        """Aggregate recorded LeetCode submissions by developer-local date inside PostgreSQL."""
        tz = ZoneInfo(timezone_name)
        start_utc = datetime.combine(from_date, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = datetime.combine(to_date, time.max, tzinfo=tz).astimezone(UTC)
        local_date_expr = func.date(func.timezone(timezone_name, LeetCodeSubmission.submitted_at))
        stmt = (
            select(local_date_expr, func.count(LeetCodeSubmission.id))
            .where(
                LeetCodeSubmission.leetcode_profile_id == leetcode_profile_id,
                LeetCodeSubmission.submitted_at >= start_utc,
                LeetCodeSubmission.submitted_at <= end_utc,
            )
            .group_by(local_date_expr)
            .order_by(local_date_expr.asc())
        )
        rows = (await self._session.execute(stmt)).all()
        return {
            row[0]: int(row[1])
            for row in rows
            if row[0] is not None and from_date <= row[0] <= to_date
        }

    async def get_leetcode_coverage_bounds(
        self, leetcode_profile_id: UUID
    ) -> tuple[datetime | None, datetime | None]:
        """Return earliest and latest persisted UTC LeetCode submission timestamps."""
        return await self._lc_repo.get_coverage_bounds(leetcode_profile_id)

    async def list_daily_activities(
        self,
        developer_profile_id: UUID,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[DailyActivity]:
        """List unified daily activity rows chronologically for summary and streak calculation."""
        return await self._daily_repo.list_calendar(
            developer_profile_id,
            start_date=start_date,
            end_date=end_date,
        )
