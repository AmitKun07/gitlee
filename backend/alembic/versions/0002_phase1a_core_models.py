"""Phase 1A core domain models for GitHub, LeetCode, daily activity, and sync jobs.

Revision ID: 0002_phase1a_core_models
Revises: 0001_initial_foundation
Create Date: 2026-12-19 01:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase1a_core_models"
down_revision: str | Sequence[str] | None = "0001_initial_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "developer_profiles",
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
    )
    op.add_column(
        "developer_profiles",
        sa.Column("avatar_url", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "developer_profiles",
        sa.Column("bio", sa.Text(), nullable=True),
    )

    op.create_table(
        "github_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("developer_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("provider_user_id", sa.String(length=100), nullable=True),
        sa.Column("display_name", sa.String(length=150), nullable=True),
        sa.Column("avatar_url", sa.String(length=512), nullable=True),
        sa.Column("profile_url", sa.String(length=512), nullable=False),
        sa.Column("public_repos", sa.Integer(), server_default="0", nullable=False),
        sa.Column("followers", sa.Integer(), server_default="0", nullable=False),
        sa.Column("following", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_github_profiles_developer_profile_id_developer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_github_profiles")),
        sa.UniqueConstraint(
            "developer_profile_id",
            name=op.f("uq_github_profiles_developer_profile_id"),
        ),
    )
    op.create_index(
        op.f("ix_github_profiles_username"),
        "github_profiles",
        ["username"],
        unique=True,
    )

    op.create_table(
        "leetcode_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("developer_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("display_name", sa.String(length=150), nullable=True),
        sa.Column("avatar_url", sa.String(length=512), nullable=True),
        sa.Column("profile_url", sa.String(length=512), nullable=False),
        sa.Column("ranking", sa.Integer(), nullable=True),
        sa.Column("total_solved", sa.Integer(), server_default="0", nullable=False),
        sa.Column("easy_solved", sa.Integer(), server_default="0", nullable=False),
        sa.Column("medium_solved", sa.Integer(), server_default="0", nullable=False),
        sa.Column("hard_solved", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_leetcode_profiles_developer_profile_id_developer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leetcode_profiles")),
        sa.UniqueConstraint(
            "developer_profile_id",
            name=op.f("uq_leetcode_profiles_developer_profile_id"),
        ),
    )
    op.create_index(
        op.f("ix_leetcode_profiles_username"),
        "leetcode_profiles",
        ["username"],
        unique=True,
    )

    op.create_table(
        "github_activities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("github_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("activity_date", sa.Date(), nullable=False),
        sa.Column("contribution_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "contribution_type",
            sa.String(length=50),
            server_default="total",
            nullable=False,
        ),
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
            name=op.f("fk_github_activities_github_profile_id_github_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_github_activities")),
        sa.UniqueConstraint(
            "github_profile_id",
            "activity_date",
            "contribution_type",
            name="uq_github_activities_profile_date_type",
        ),
    )
    op.create_index(
        "ix_github_activities_profile_date",
        "github_activities",
        ["github_profile_id", "activity_date"],
        unique=False,
    )

    op.create_table(
        "leetcode_submissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("leetcode_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider_submission_id", sa.String(length=100), nullable=True),
        sa.Column("dedup_key", sa.String(length=255), nullable=False),
        sa.Column("problem_title", sa.String(length=255), nullable=False),
        sa.Column("problem_slug", sa.String(length=255), nullable=True),
        sa.Column("difficulty", sa.String(length=32), server_default="unknown", nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("language", sa.String(length=64), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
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
            ["leetcode_profile_id"],
            ["leetcode_profiles.id"],
            name=op.f("fk_leetcode_submissions_leetcode_profile_id_leetcode_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leetcode_submissions")),
        sa.UniqueConstraint(
            "leetcode_profile_id",
            "dedup_key",
            name="uq_leetcode_submissions_profile_dedup",
        ),
    )
    op.create_index(
        "ix_leetcode_submissions_profile_submitted_at",
        "leetcode_submissions",
        ["leetcode_profile_id", "submitted_at"],
        unique=False,
    )

    op.create_table(
        "daily_activities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("developer_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("activity_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("github_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("leetcode_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_activity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("activity_type", sa.String(length=32), server_default="none", nullable=False),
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
            name=op.f("fk_daily_activities_developer_profile_id_developer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_daily_activities")),
        sa.UniqueConstraint(
            "developer_profile_id",
            "activity_date",
            name="uq_daily_activities_profile_date",
        ),
    )
    op.create_index(
        "ix_daily_activities_profile_date",
        "daily_activities",
        ["developer_profile_id", "activity_date"],
        unique=False,
    )

    op.create_table(
        "sync_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("developer_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("celery_task_id", sa.String(length=128), nullable=True),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("records_processed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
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
            name=op.f("fk_sync_jobs_developer_profile_id_developer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sync_jobs")),
    )
    op.create_index(
        op.f("ix_sync_jobs_celery_task_id"), "sync_jobs", ["celery_task_id"], unique=False
    )
    op.create_index(
        op.f("ix_sync_jobs_idempotency_key"), "sync_jobs", ["idempotency_key"], unique=True
    )
    op.create_index(
        "ix_sync_jobs_profile_provider_status",
        "sync_jobs",
        ["developer_profile_id", "provider", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_sync_jobs_profile_provider_status", table_name="sync_jobs")
    op.drop_index(op.f("ix_sync_jobs_idempotency_key"), table_name="sync_jobs")
    op.drop_index(op.f("ix_sync_jobs_celery_task_id"), table_name="sync_jobs")
    op.drop_table("sync_jobs")

    op.drop_index("ix_daily_activities_profile_date", table_name="daily_activities")
    op.drop_table("daily_activities")

    op.drop_index("ix_leetcode_submissions_profile_submitted_at", table_name="leetcode_submissions")
    op.drop_table("leetcode_submissions")

    op.drop_index("ix_github_activities_profile_date", table_name="github_activities")
    op.drop_table("github_activities")

    op.drop_index(op.f("ix_leetcode_profiles_username"), table_name="leetcode_profiles")
    op.drop_table("leetcode_profiles")

    op.drop_index(op.f("ix_github_profiles_username"), table_name="github_profiles")
    op.drop_table("github_profiles")

    op.drop_column("developer_profiles", "bio")
    op.drop_column("developer_profiles", "avatar_url")
    op.drop_column("developer_profiles", "timezone")
