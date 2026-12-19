import hashlib
from datetime import UTC, date, datetime, time
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.activity import DailyActivity
from app.models.github import GitHubActivity, GitHubEvent
from app.models.leetcode import LeetCodeSubmission
from app.schemas.common import (
    DailyActivityRecord,
    GitHubActivityRecord,
    GitHubEventRecord,
    LeetCodeSubmissionRecord,
)


def build_submission_dedup_key(record: LeetCodeSubmissionRecord) -> str:
    """Build a deterministic deduplication key for a LeetCode submission."""
    if record.submission_id:
        return f"id:{record.submission_id}"
    raw = "|".join(
        [
            record.problem_title.strip().lower(),
            record.status.strip().lower(),
            record.submitted_at.isoformat(),
        ]
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    return f"hash:{digest}"


class GitHubActivityRepository:
    """SQLAlchemy async repository for GitHub daily contribution records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert_activities(
        self, github_profile_id: UUID, records: list[GitHubActivityRecord]
    ) -> int:
        """Upsert GitHub activity rows idempotently using PostgreSQL ON CONFLICT."""
        if not records:
            return 0

        deduped: dict[tuple[date, str], GitHubActivityRecord] = {
            (record.date, record.contribution_type): record for record in records
        }
        rows = [
            {
                "github_profile_id": github_profile_id,
                "activity_date": record.date,
                "contribution_count": record.contribution_count,
                "contribution_type": record.contribution_type,
            }
            for record in deduped.values()
        ]
        stmt = pg_insert(GitHubActivity).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_github_activities_profile_date_type",
            set_={
                "contribution_count": stmt.excluded.contribution_count,
            },
        )
        await self._session.execute(stmt)
        return len(rows)

    async def list_for_profile(
        self,
        github_profile_id: UUID,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[GitHubActivity]:
        """Query persisted GitHub activity records ordered chronologically."""
        stmt = select(GitHubActivity).where(
            GitHubActivity.github_profile_id == github_profile_id
        )
        if start_date is not None:
            stmt = stmt.where(GitHubActivity.activity_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(GitHubActivity.activity_date <= end_date)
        stmt = stmt.order_by(GitHubActivity.activity_date.asc())
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_coverage_bounds(
        self, github_profile_id: UUID
    ) -> tuple[date | None, date | None]:
        """Return earliest and latest GitHub total contribution dates persisted."""
        stmt = select(
            func.min(GitHubActivity.activity_date),
            func.max(GitHubActivity.activity_date),
        ).where(
            GitHubActivity.github_profile_id == github_profile_id,
            GitHubActivity.contribution_type == "total",
        )
        row = (await self._session.execute(stmt)).one()
        return row[0], row[1]


class GitHubEventRepository:
    """SQLAlchemy async repository for recent GitHub public repository events."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert_events(
        self, github_profile_id: UUID, records: list[GitHubEventRecord]
    ) -> int:
        """Persist GitHub events idempotently ignoring duplicate provider event IDs."""
        if not records:
            return 0

        deduped: dict[str, dict[str, object]] = {}
        for record in records:
            deduped[record.event_id] = {
                "github_profile_id": github_profile_id,
                "provider_event_id": record.event_id,
                "event_type": record.event_type,
                "repo_name": record.repo_name,
                "occurred_at": record.occurred_at,
                "branch": record.branch,
                "commit_count": record.commit_count,
                "commits_json": [c.model_dump(mode="json") for c in record.commits],
            }

        rows = list(deduped.values())
        stmt = pg_insert(GitHubEvent).values(rows)
        stmt = stmt.on_conflict_do_nothing(constraint="uq_github_events_profile_event_id")
        await self._session.execute(stmt)
        return len(rows)

    async def list_recent_for_profile(
        self, github_profile_id: UUID, limit: int = 30
    ) -> list[GitHubEvent]:
        """List persisted GitHub events ordered newest first."""
        stmt = (
            select(GitHubEvent)
            .where(GitHubEvent.github_profile_id == github_profile_id)
            .order_by(GitHubEvent.occurred_at.desc())
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())


class LeetCodeSubmissionRepository:
    """SQLAlchemy async repository for historical LeetCode submissions."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert_submissions(
        self, leetcode_profile_id: UUID, records: list[LeetCodeSubmissionRecord]
    ) -> int:
        """Insert historical LeetCode submissions while ignoring duplicates."""
        if not records:
            return 0

        deduped: dict[str, dict[str, object]] = {}
        for record in records:
            dedup_key = build_submission_dedup_key(record)
            deduped[dedup_key] = {
                "leetcode_profile_id": leetcode_profile_id,
                "provider_submission_id": record.submission_id,
                "dedup_key": dedup_key,
                "problem_title": record.problem_title,
                "problem_slug": record.problem_slug,
                "difficulty": record.difficulty,
                "status": record.status,
                "language": record.language,
                "submitted_at": record.submitted_at,
            }

        rows = list(deduped.values())
        stmt = pg_insert(LeetCodeSubmission).values(rows)
        stmt = stmt.on_conflict_do_nothing(
            constraint="uq_leetcode_submissions_profile_dedup"
        )
        await self._session.execute(stmt)
        return len(rows)

    @staticmethod
    def _apply_filters(
        stmt: object,
        *,
        leetcode_profile_id: UUID,
        difficulty: str | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> object:
        query = stmt.where(LeetCodeSubmission.leetcode_profile_id == leetcode_profile_id)  # type: ignore[attr-defined]
        if difficulty:
            query = query.where(func.lower(LeetCodeSubmission.difficulty) == difficulty.lower())
        if status:
            query = query.where(func.lower(LeetCodeSubmission.status) == status.lower())
        if start_date is not None:
            query = query.where(
                LeetCodeSubmission.submitted_at
                >= datetime.combine(start_date, time.min, tzinfo=UTC)
            )
        if end_date is not None:
            query = query.where(
                LeetCodeSubmission.submitted_at
                <= datetime.combine(end_date, time.max, tzinfo=UTC)
            )
        return query

    async def list_for_profile(
        self,
        leetcode_profile_id: UUID,
        limit: int = 50,
        offset: int = 0,
        difficulty: str | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[LeetCodeSubmission]:
        """List filtered LeetCode submissions ordered newest first."""
        base_stmt = select(LeetCodeSubmission)
        filtered = self._apply_filters(
            base_stmt,
            leetcode_profile_id=leetcode_profile_id,
            difficulty=difficulty,
            status=status,
            start_date=start_date,
            end_date=end_date,
        )
        stmt = filtered.order_by(LeetCodeSubmission.submitted_at.desc()).offset(offset).limit(limit)  # type: ignore[attr-defined]
        return list((await self._session.execute(stmt)).scalars().all())

    async def count_for_profile(
        self,
        leetcode_profile_id: UUID,
        difficulty: str | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        """Count filtered LeetCode submissions for pagination."""
        base_stmt = select(func.count(LeetCodeSubmission.id))
        filtered = self._apply_filters(
            base_stmt,
            leetcode_profile_id=leetcode_profile_id,
            difficulty=difficulty,
            status=status,
            start_date=start_date,
            end_date=end_date,
        )
        result = await self._session.execute(filtered)  # type: ignore[arg-type]
        return int(result.scalar_one() or 0)

    async def list_for_calendar(
        self,
        leetcode_profile_id: UUID,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> list[LeetCodeSubmission]:
        """Return all persisted submissions within a UTC timestamp window ordered ascending."""
        stmt = select(LeetCodeSubmission).where(
            LeetCodeSubmission.leetcode_profile_id == leetcode_profile_id
        )
        if start_utc is not None:
            stmt = stmt.where(LeetCodeSubmission.submitted_at >= start_utc)
        if end_utc is not None:
            stmt = stmt.where(LeetCodeSubmission.submitted_at <= end_utc)
        stmt = stmt.order_by(LeetCodeSubmission.submitted_at.asc())
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_coverage_bounds(
        self, leetcode_profile_id: UUID
    ) -> tuple[datetime | None, datetime | None]:
        """Return earliest and latest UTC submission timestamps persisted."""
        stmt = select(
            func.min(LeetCodeSubmission.submitted_at),
            func.max(LeetCodeSubmission.submitted_at),
        ).where(LeetCodeSubmission.leetcode_profile_id == leetcode_profile_id)
        row = (await self._session.execute(stmt)).one()
        return row[0], row[1]


class DailyActivityRepository:
    """SQLAlchemy async repository for pre-aggregated daily developer activity."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert_daily_activities(
        self, developer_profile_id: UUID, records: list[DailyActivityRecord]
    ) -> int:
        """Upsert unified daily activity rows idempotently."""
        if not records:
            return 0

        rows = [
            {
                "developer_profile_id": developer_profile_id,
                "activity_date": record.activity_date,
                "timezone": record.timezone,
                "github_count": record.github_count,
                "leetcode_count": record.leetcode_count,
                "total_activity": record.total_activity,
                "activity_type": record.activity_type,
            }
            for record in records
        ]
        stmt = pg_insert(DailyActivity).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_daily_activities_profile_date",
            set_={
                "timezone": stmt.excluded.timezone,
                "github_count": stmt.excluded.github_count,
                "leetcode_count": stmt.excluded.leetcode_count,
                "total_activity": stmt.excluded.total_activity,
                "activity_type": stmt.excluded.activity_type,
            },
        )
        await self._session.execute(stmt)
        return len(rows)

    async def list_calendar(
        self,
        developer_profile_id: UUID,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[DailyActivity]:
        """Fetch daily activity calendar rows ordered chronologically."""
        stmt = select(DailyActivity).where(
            DailyActivity.developer_profile_id == developer_profile_id
        )
        if start_date is not None:
            stmt = stmt.where(DailyActivity.activity_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(DailyActivity.activity_date <= end_date)
        stmt = stmt.order_by(DailyActivity.activity_date.asc())
        return list((await self._session.execute(stmt)).scalars().all())

    async def delete_stale_for_range(
        self,
        developer_profile_id: UUID,
        keep_dates: set[date],
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        """Delete stale daily rows in range that no longer have non-zero activity."""
        stmt = delete(DailyActivity).where(
            DailyActivity.developer_profile_id == developer_profile_id
        )
        if start_date is not None:
            stmt = stmt.where(DailyActivity.activity_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(DailyActivity.activity_date <= end_date)
        if keep_dates:
            stmt = stmt.where(~DailyActivity.activity_date.in_(keep_dates))
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)
