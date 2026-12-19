"""Allow nullable provider developer_profile_id for safe unlinking and add case-insensitive indexes.

Revision ID: 0005_unified_profile_linking
Revises: 0004_leetcode_live_integration
Create Date: 2026-12-19 03:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_unified_profile_linking"
down_revision: str | Sequence[str] | None = "0004_leetcode_live_integration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("fk_github_profiles_developer_profile_id_developer_profiles"),
        "github_profiles",
        type_="foreignkey",
    )
    op.alter_column("github_profiles", "developer_profile_id", nullable=True)
    op.create_foreign_key(
        op.f("fk_github_profiles_developer_profile_id_developer_profiles"),
        "github_profiles",
        "developer_profiles",
        ["developer_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.drop_constraint(
        op.f("fk_leetcode_profiles_developer_profile_id_developer_profiles"),
        "leetcode_profiles",
        type_="foreignkey",
    )
    op.alter_column("leetcode_profiles", "developer_profile_id", nullable=True)
    op.create_foreign_key(
        op.f("fk_leetcode_profiles_developer_profile_id_developer_profiles"),
        "leetcode_profiles",
        "developer_profiles",
        ["developer_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_index(
        "uq_developer_profiles_slug_lower",
        "developer_profiles",
        [sa.text("lower(slug)")],
        unique=True,
    )
    op.create_index(
        "uq_github_profiles_username_lower",
        "github_profiles",
        [sa.text("lower(username)")],
        unique=True,
    )
    op.create_index(
        "uq_leetcode_profiles_username_lower",
        "leetcode_profiles",
        [sa.text("lower(username)")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_leetcode_profiles_username_lower", table_name="leetcode_profiles")
    op.drop_index("uq_github_profiles_username_lower", table_name="github_profiles")
    op.drop_index("uq_developer_profiles_slug_lower", table_name="developer_profiles")

    op.drop_constraint(
        op.f("fk_leetcode_profiles_developer_profile_id_developer_profiles"),
        "leetcode_profiles",
        type_="foreignkey",
    )
    op.alter_column("leetcode_profiles", "developer_profile_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_leetcode_profiles_developer_profile_id_developer_profiles"),
        "leetcode_profiles",
        "developer_profiles",
        ["developer_profile_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint(
        op.f("fk_github_profiles_developer_profile_id_developer_profiles"),
        "github_profiles",
        type_="foreignkey",
    )
    op.alter_column("github_profiles", "developer_profile_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_github_profiles_developer_profile_id_developer_profiles"),
        "github_profiles",
        "developer_profiles",
        ["developer_profile_id"],
        ["id"],
        ondelete="CASCADE",
    )
