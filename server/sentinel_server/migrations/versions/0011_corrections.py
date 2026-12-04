"""Corrections people make to a photo: boxes moved, added or removed, a count typed in, a photo ignored or its
problem fixed, each with who made it (Dec 4 2026).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "corrections" not in insp.get_table_names():
        op.create_table(
            "corrections",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("capture_id", sa.Integer(), sa.ForeignKey("captures.id"), nullable=False, index=True),
            sa.Column("track_id", sa.Integer(), sa.ForeignKey("tracks.id"), nullable=True, index=True),
            sa.Column("action", sa.String(16), nullable=False),
            sa.Column("before", sa.JSON(), nullable=True),
            sa.Column("after", sa.JSON(), nullable=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    have = {c["name"] for c in insp.get_columns("captures")}
    with op.batch_alter_table("captures") as t:
        if "count_fix" not in have:
            t.add_column(sa.Column("count_fix", sa.JSON(), nullable=True))
        for col in ("ignored_at", "fixed_at", "checked_at"):
            if col not in have:
                t.add_column(sa.Column(col, sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("captures") as t:
        for col in ("checked_at", "fixed_at", "ignored_at", "count_fix"):
            t.drop_column(col)
    op.drop_table("corrections")
