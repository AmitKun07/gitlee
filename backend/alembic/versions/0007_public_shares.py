"""Add public_shares table for opt-in revocable public developer profile sharing.

Revision ID: 0007_public_shares
Revises: 0006_anonymous_sessions
Create Date: 2026-12-21 00:25:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_public_shares"
down_revision: str | Sequence[str] | None = "0006_anonymous_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "public_shares",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("developer_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("anonymous_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("share_token", sa.String(length=64), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("visible_sections", sa.JSON(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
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
            ["anonymous_session_id"],
            ["anonymous_sessions.id"],
            name=op.f("fk_public_shares_anonymous_session_id_anonymous_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["developer_profile_id"],
            ["developer_profiles.id"],
            name=op.f("fk_public_shares_developer_profile_id_developer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_public_shares")),
        sa.UniqueConstraint(
            "developer_profile_id",
            name=op.f("uq_public_shares_developer_profile_id"),
        ),
        sa.UniqueConstraint("share_token", name=op.f("uq_public_shares_share_token")),
    )
    op.create_index(
        op.f("ix_public_shares_anonymous_session_id"),
        "public_shares",
        ["anonymous_session_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_public_shares_share_token"),
        "public_shares",
        ["share_token"],
        unique=True,
    )
    op.create_index(
        "ix_public_shares_token_active",
        "public_shares",
        ["share_token", "is_active"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_public_shares_token_active", table_name="public_shares")
    op.drop_index(op.f("ix_public_shares_share_token"), table_name="public_shares")
    op.drop_index(op.f("ix_public_shares_anonymous_session_id"), table_name="public_shares")
    op.drop_table("public_shares")
