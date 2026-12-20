from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.goals import DeveloperAchievement, DeveloperGoal


class GoalsRepository:
    """Async repository managing DeveloperGoal and DeveloperAchievement records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_goals(self, developer_profile_id: UUID) -> list[DeveloperGoal]:
        stmt = (
            select(DeveloperGoal)
            .where(DeveloperGoal.developer_profile_id == developer_profile_id)
            .order_by(DeveloperGoal.created_at.desc())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_goal(self, developer_profile_id: UUID, goal_id: UUID) -> DeveloperGoal | None:
        stmt = select(DeveloperGoal).where(
            DeveloperGoal.developer_profile_id == developer_profile_id,
            DeveloperGoal.id == goal_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def create_goal(
        self,
        *,
        developer_profile_id: UUID,
        goal_type: str,
        title: str,
        target_value: int,
        start_date: date,
        end_date: date,
    ) -> DeveloperGoal:
        goal = DeveloperGoal(
            developer_profile_id=developer_profile_id,
            goal_type=goal_type,
            title=title,
            target_value=target_value,
            start_date=start_date,
            end_date=end_date,
        )
        self._session.add(goal)
        await self._session.flush()
        return goal

    async def delete_goal(self, goal: DeveloperGoal) -> None:
        await self._session.delete(goal)
        await self._session.flush()

    async def list_achievements(self, developer_profile_id: UUID) -> list[DeveloperAchievement]:
        stmt = (
            select(DeveloperAchievement)
            .where(DeveloperAchievement.developer_profile_id == developer_profile_id)
            .order_by(
                DeveloperAchievement.earned_date.desc(), DeveloperAchievement.created_at.desc()
            )
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def ensure_achievement(
        self,
        *,
        developer_profile_id: UUID,
        achievement_code: str,
        title: str,
        description: str,
        category: str,
        metric_name: str,
        metric_value: int,
        threshold_value: int,
        earned_date: date,
        evidence_json: dict[str, Any],
        data_quality: str,
        coverage_note: str,
    ) -> tuple[DeveloperAchievement, bool]:
        stmt = select(DeveloperAchievement).where(
            DeveloperAchievement.developer_profile_id == developer_profile_id,
            DeveloperAchievement.achievement_code == achievement_code,
        )
        existing = (await self._session.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            return existing, False

        row = DeveloperAchievement(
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
        )
        self._session.add(row)
        await self._session.flush()
        return row, True
