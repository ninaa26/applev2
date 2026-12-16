"""Lures are recorded like liners (Dec 4 2026): pest, type, and the day each went in and came out; and a farm
can set how long its lures last.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "lures" not in sa.inspect(bind).get_table_names():
        op.create_table(
            "lures",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("trap_id", sa.String(32), sa.ForeignKey("traps.id"), nullable=False),
            sa.Column("species", sa.String(16), nullable=False),
            sa.Column("kind", sa.String(16), nullable=False),
            sa.Column("put_in_on", sa.Date(), nullable=False),
            sa.Column("taken_out_on", sa.Date(), nullable=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_lures_trap_id", "lures", ["trap_id"])
    if "lure_days" not in {c["name"] for c in sa.inspect(bind).get_columns("farms")}:
        op.add_column("farms", sa.Column("lure_days", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("farms", "lure_days")
    op.drop_index("ix_lures_trap_id", "lures")
    op.drop_table("lures")
