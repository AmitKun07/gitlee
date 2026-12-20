"""Introduce anonymous_sessions and session-scoped profile ownership with partial unique indexes.

Revision ID: 0006_anonymous_sessions_isolation
Revises: 0005_unified_profile_linking
Create Date: 2026-12-20 10:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_anonymous_sessions"
down_revision: str | Sequence[str] | None = "0005_unified_profile_linking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "anonymous_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_token_hash", sa.String(length=64), nullable=False),
        sa.Column("masked_id", sa.String(length=32), nullable=False),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_anonymous_sessions")),
        sa.UniqueConstraint(
            "session_token_hash", name=op.f("uq_anonymous_sessions_session_token_hash")
        ),
    )
    op.create_index(
        "ix_anonymous_sessions_expires_at",
        "anonymous_sessions",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_anonymous_sessions_revoked_at",
        "anonymous_sessions",
        ["revoked_at"],
        unique=False,
    )

    # Add nullable anonymous_session_id columns (preserving pre-session legacy rows unowned)
    for table_name in ("developer_profiles", "github_profiles", "leetcode_profiles"):
        op.add_column(
            table_name,
            sa.Column("anonymous_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        )
        op.create_foreign_key(
            op.f(f"fk_{table_name}_anonymous_session_id_anonymous_sessions"),
            table_name,
            "anonymous_sessions",
            ["anonymous_session_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_index(
            op.f(f"ix_{table_name}_anonymous_session_id"),
            table_name,
            ["anonymous_session_id"],
            unique=False,
        )

    # Replace global uniqueness with session-scoped partial unique indexes
    op.drop_index("uq_developer_profiles_slug_lower", table_name="developer_profiles")
    op.drop_index(op.f("ix_developer_profiles_slug"), table_name="developer_profiles")
    op.create_index(
        "ix_developer_profiles_slug", "developer_profiles", ["slug"], unique=False
    )
    op.create_index(
        "uq_developer_profiles_session_slug_lower",
        "developer_profiles",
        ["anonymous_session_id", sa.text("lower(slug)")],
        unique=True,
        postgresql_where=sa.text("anonymous_session_id IS NOT NULL"),
    )
    op.create_index(
        "uq_developer_profiles_legacy_slug_lower",
        "developer_profiles",
        [sa.text("lower(slug)")],
        unique=True,
        postgresql_where=sa.text("anonymous_session_id IS NULL"),
    )

    op.drop_index("uq_github_profiles_username_lower", table_name="github_profiles")
    op.drop_index(op.f("ix_github_profiles_username"), table_name="github_profiles")
    op.create_index("ix_github_profiles_username", "github_profiles", ["username"], unique=False)
    op.create_index(
        "uq_github_profiles_session_username_lower",
        "github_profiles",
        ["anonymous_session_id", sa.text("lower(username)")],
        unique=True,
        postgresql_where=sa.text("anonymous_session_id IS NOT NULL"),
    )
    op.create_index(
        "uq_github_profiles_legacy_username_lower",
        "github_profiles",
        [sa.text("lower(username)")],
        unique=True,
        postgresql_where=sa.text("anonymous_session_id IS NULL"),
    )

    op.drop_index("uq_leetcode_profiles_username_lower", table_name="leetcode_profiles")
    op.drop_index(op.f("ix_leetcode_profiles_username"), table_name="leetcode_profiles")
    op.create_index(
        "ix_leetcode_profiles_username", "leetcode_profiles", ["username"], unique=False
    )
    op.create_index(
        "uq_leetcode_profiles_session_username_lower",
        "leetcode_profiles",
        ["anonymous_session_id", sa.text("lower(username)")],
        unique=True,
        postgresql_where=sa.text("anonymous_session_id IS NOT NULL"),
    )
    op.create_index(
        "uq_leetcode_profiles_legacy_username_lower",
        "leetcode_profiles",
        [sa.text("lower(username)")],
        unique=True,
        postgresql_where=sa.text("anonymous_session_id IS NULL"),
    )


def downgrade() -> None:
    # Restore global uniqueness (safe only when no cross-session duplicate usernames exist)
    op.drop_index("uq_leetcode_profiles_legacy_username_lower", table_name="leetcode_profiles")
    op.drop_index("uq_leetcode_profiles_session_username_lower", table_name="leetcode_profiles")
    op.drop_index("ix_leetcode_profiles_username", table_name="leetcode_profiles")
    op.create_index(
        op.f("ix_leetcode_profiles_username"),
        "leetcode_profiles",
        ["username"],
        unique=True,
    )
    op.create_index(
        "uq_leetcode_profiles_username_lower",
        "leetcode_profiles",
        [sa.text("lower(username)")],
        unique=True,
    )

    op.drop_index("uq_github_profiles_legacy_username_lower", table_name="github_profiles")
    op.drop_index("uq_github_profiles_session_username_lower", table_name="github_profiles")
    op.drop_index("ix_github_profiles_username", table_name="github_profiles")
    op.create_index(
        op.f("ix_github_profiles_username"),
        "github_profiles",
        ["username"],
        unique=True,
    )
    op.create_index(
        "uq_github_profiles_username_lower",
        "github_profiles",
        [sa.text("lower(username)")],
        unique=True,
    )

    op.drop_index("uq_developer_profiles_legacy_slug_lower", table_name="developer_profiles")
    op.drop_index("uq_developer_profiles_session_slug_lower", table_name="developer_profiles")
    op.drop_index("ix_developer_profiles_slug", table_name="developer_profiles")
    op.create_index(
        op.f("ix_developer_profiles_slug"),
        "developer_profiles",
        ["slug"],
        unique=True,
    )
    op.create_index(
        "uq_developer_profiles_slug_lower",
        "developer_profiles",
        [sa.text("lower(slug)")],
        unique=True,
    )

    for table_name in ("leetcode_profiles", "github_profiles", "developer_profiles"):
        op.drop_index(op.f(f"ix_{table_name}_anonymous_session_id"), table_name=table_name)
        op.drop_constraint(
            op.f(f"fk_{table_name}_anonymous_session_id_anonymous_sessions"),
            table_name,
            type_="foreignkey",
        )
        op.drop_column(table_name, "anonymous_session_id")

    op.drop_index("ix_anonymous_sessions_revoked_at", table_name="anonymous_sessions")
    op.drop_index("ix_anonymous_sessions_expires_at", table_name="anonymous_sessions")
    op.drop_table("anonymous_sessions")
