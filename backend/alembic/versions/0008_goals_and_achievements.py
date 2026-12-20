"""Add developer_goals and developer_achievements tables.

Revision ID: 0008_goals_and_achievements
Revises: 0007_public_shares
Create Date: 2026-12-21 00:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_goals_and_achievements"
down_revision: str | Sequence[str] | None = "0007_public_shares"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "developer_goals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("developer_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("goal_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("target_value", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("start_date <= end_date", name="ck_developer_goals_valid_date_window"),
        sa.CheckConstraint("target_value > 0", name="ck_developer_goals_target_value_positive"),
        sa.ForeignKeyConstraint(
            ["developer_profile_id"],
            ["developer_profiles.id"],
            name=op.f("fk_developer_goals_developer_profile_id_developer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_developer_goals")),
    )
    op.create_index(
        op.f("ix_developer_goals_developer_profile_id"),
        "developer_goals",
        ["developer_profile_id"],
        unique=False,
    )
    op.create_index(
        "ix_developer_goals_profile_dates",
        "developer_goals",
        ["developer_profile_id", "start_date", "end_date"],
        unique=False,
    )

    op.create_table(
        "developer_achievements",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("developer_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("achievement_code", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("metric_name", sa.String(length=80), nullable=False),
        sa.Column("metric_value", sa.Integer(), nullable=False),
        sa.Column("threshold_value", sa.Integer(), nullable=False),
        sa.Column("earned_date", sa.Date(), nullable=False),
        sa.Column("evidence_json", sa.JSON(), nullable=False),
        sa.Column("data_quality", sa.String(length=32), nullable=False),
        sa.Column("coverage_note", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["developer_profile_id"],
            ["developer_profiles.id"],
            name=op.f("fk_developer_achievements_developer_profile_id_developer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_developer_achievements")),
        sa.UniqueConstraint(
            "developer_profile_id",
            "achievement_code",
            name="uq_developer_achievements_profile_code",
        ),
    )
    op.create_index(
        op.f("ix_developer_achievements_developer_profile_id"),
        "developer_achievements",
        ["developer_profile_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_developer_achievements_developer_profile_id"),
        table_name="developer_achievements",
    )
    op.drop_table("developer_achievements")
    op.drop_index("ix_developer_goals_profile_dates", table_name="developer_goals")
    op.drop_index(
        op.f("ix_developer_goals_developer_profile_id"),
        table_name="developer_goals",
    )
    op.drop_table("developer_goals")
