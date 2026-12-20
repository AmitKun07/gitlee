from datetime import UTC, date, datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.activity import DailyActivity
from app.models.github import GitHubEvent
from app.models.leetcode import LeetCodeSubmission
from app.models.profile import DeveloperProfile
from app.repositories.comparison import ComparisonRepository
from app.repositories.profile import ProfileRepository


class AnalyticsRepository:
    """Efficient SQLAlchemy async repository powering advanced analytics and intelligence."""

    def __init__(self, session: AsyncSession, session_scope_id: UUID | None = None) -> None:
        self._session = session
        self.session_scope_id = session_scope_id
        self._profile_repo = ProfileRepository(session, session_scope_id=session_scope_id)
        self._comparison_repo = ComparisonRepository(
            session, session_scope_id=session_scope_id
        )

    async def get_developer_by_slug(self, slug: str) -> DeveloperProfile | None:
        """Load unified developer profile with linked GitHub and LeetCode accounts."""
        return await self._profile_repo.get_by_slug(slug)

    async def list_daily_activities(
        self,
        developer_profile_id: UUID,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[DailyActivity]:
        """List persisted daily activity rows ordered chronologically."""
        return await self._comparison_repo.list_daily_activities(
            developer_profile_id, start_date=start_date, end_date=end_date
        )

    async def get_github_coverage_bounds(
        self, github_profile_id: UUID
    ) -> tuple[date | None, date | None]:
        """Return earliest and latest persisted GitHub total contribution dates."""
        return await self._comparison_repo.get_github_coverage_bounds(github_profile_id)

    async def get_github_daily_totals(
        self, github_profile_id: UUID, from_date: date, to_date: date
    ) -> dict[date, int]:
        """Fetch daily GitHub total contribution counts in [from_date, to_date]."""
        return await self._comparison_repo.get_github_daily_totals(
            github_profile_id, from_date, to_date
        )

    async def get_github_event_breakdown(
        self, github_profile_id: UUID, start_utc: datetime, end_utc: datetime
    ) -> tuple[int, dict[str, int], dict[str, int]]:
        """Aggregate GitHub public event counts by event type and repository in PostgreSQL."""
        base_filter = (
            GitHubEvent.github_profile_id == github_profile_id,
            GitHubEvent.occurred_at >= start_utc,
            GitHubEvent.occurred_at <= end_utc,
        )

        event_stmt = (
            select(GitHubEvent.event_type, func.count(GitHubEvent.id))
            .where(*base_filter)
            .group_by(GitHubEvent.event_type)
        )
        event_rows = (await self._session.execute(event_stmt)).all()
        event_counts = {str(row[0]): int(row[1]) for row in event_rows if row[0]}

        repo_stmt = (
            select(GitHubEvent.repo_name, func.count(GitHubEvent.id))
            .where(*base_filter)
            .group_by(GitHubEvent.repo_name)
        )
        repo_rows = (await self._session.execute(repo_stmt)).all()
        repo_counts = {str(row[0]): int(row[1]) for row in repo_rows if row[0]}

        total_events = sum(event_counts.values())
        return total_events, event_counts, repo_counts

    async def get_leetcode_coverage_bounds(
        self, leetcode_profile_id: UUID
    ) -> tuple[datetime | None, datetime | None]:
        """Return earliest and latest recorded LeetCode submission timestamps."""
        return await self._comparison_repo.get_leetcode_coverage_bounds(leetcode_profile_id)

    async def get_leetcode_daily_counts(
        self,
        leetcode_profile_id: UUID,
        timezone_name: str,
        from_date: date,
        to_date: date,
    ) -> dict[date, int]:
        """Aggregate recorded LeetCode submission counts by local calendar date."""
        return await self._comparison_repo.get_leetcode_daily_submission_counts(
            leetcode_profile_id, timezone_name, from_date, to_date
        )

    async def get_leetcode_submission_breakdown(
        self,
        leetcode_profile_id: UUID,
        timezone_name: str,
        from_date: date,
        to_date: date,
    ) -> tuple[int, int, dict[str, int], dict[str, int]]:
        """Aggregate LeetCode submission status and language counts in developer local range."""
        tz = ZoneInfo(timezone_name)
        start_utc = datetime.combine(from_date, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = datetime.combine(to_date, time.max, tzinfo=tz).astimezone(UTC)

        local_date_expr = func.date(func.timezone(timezone_name, LeetCodeSubmission.submitted_at))
        filters = (
            LeetCodeSubmission.leetcode_profile_id == leetcode_profile_id,
            LeetCodeSubmission.submitted_at >= start_utc,
            LeetCodeSubmission.submitted_at <= end_utc,
            local_date_expr >= from_date,
            local_date_expr <= to_date,
        )

        status_stmt = (
            select(LeetCodeSubmission.status, func.count(LeetCodeSubmission.id))
            .where(*filters)
            .group_by(LeetCodeSubmission.status)
        )
        status_rows = (await self._session.execute(status_stmt)).all()
        status_counts: dict[str, int] = {}
        accepted = 0
        total = 0
        for row in status_rows:
            status_val = str(row[0] or "Unknown")
            cnt = int(row[1])
            status_counts[status_val] = status_counts.get(status_val, 0) + cnt
            total += cnt
            if status_val.strip().lower() == "accepted":
                accepted += cnt

        lang_stmt = (
            select(LeetCodeSubmission.language, func.count(LeetCodeSubmission.id))
            .where(*filters)
            .group_by(LeetCodeSubmission.language)
        )
        lang_rows = (await self._session.execute(lang_stmt)).all()
        language_counts: dict[str, int] = {}
        for row in lang_rows:
            lang_val = str(row[0]).strip() if row[0] else "unknown"
            language_counts[lang_val] = language_counts.get(lang_val, 0) + int(row[1])

        return total, accepted, status_counts, language_counts
