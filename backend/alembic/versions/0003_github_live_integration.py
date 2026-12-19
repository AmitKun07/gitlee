"""Add bio to github_profiles and create github_events table for live GitHub activity.

Revision ID: 0003_github_live_integration
Revises: 0002_phase1a_core_models
Create Date: 2026-12-19 02:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_github_live_integration"
down_revision: str | Sequence[str] | None = "0002_phase1a_core_models"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("github_profiles", sa.Column("bio", sa.Text(), nullable=True))

    op.create_table(
        "github_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("github_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider_event_id", sa.String(length=100), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("repo_name", sa.String(length=255), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("branch", sa.String(length=255), nullable=True),
        sa.Column("commit_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("commits_json", sa.JSON(), nullable=True),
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
            ["github_profile_id"],
            ["github_profiles.id"],
            name=op.f("fk_github_events_github_profile_id_github_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_github_events")),
        sa.UniqueConstraint(
            "github_profile_id",
            "provider_event_id",
            name="uq_github_events_profile_event_id",
        ),
    )
    op.create_index(
        "ix_github_events_profile_occurred_at",
        "github_events",
        ["github_profile_id", "occurred_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_github_events_profile_occurred_at", table_name="github_events")
    op.drop_table("github_events")
    op.drop_column("github_profiles", "bio")
