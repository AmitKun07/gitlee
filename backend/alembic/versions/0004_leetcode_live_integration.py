"""Add LeetCode profile metadata and submission statistics columns.

Revision ID: 0004_leetcode_live_integration
Revises: 0003_github_live_integration
Create Date: 2026-12-19 02:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_leetcode_live_integration"
down_revision: str | Sequence[str] | None = "0003_github_live_integration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("leetcode_profiles", sa.Column("bio", sa.Text(), nullable=True))
    op.add_column("leetcode_profiles", sa.Column("country", sa.String(length=100), nullable=True))
    op.add_column(
        "leetcode_profiles", sa.Column("github_url", sa.String(length=512), nullable=True)
    )
    op.add_column(
        "leetcode_profiles", sa.Column("accepted_submissions", sa.Integer(), nullable=True)
    )
    op.add_column("leetcode_profiles", sa.Column("total_submissions", sa.Integer(), nullable=True))
    op.add_column("leetcode_profiles", sa.Column("acceptance_rate", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("leetcode_profiles", "acceptance_rate")
    op.drop_column("leetcode_profiles", "total_submissions")
    op.drop_column("leetcode_profiles", "accepted_submissions")
    op.drop_column("leetcode_profiles", "github_url")
    op.drop_column("leetcode_profiles", "country")
    op.drop_column("leetcode_profiles", "bio")
