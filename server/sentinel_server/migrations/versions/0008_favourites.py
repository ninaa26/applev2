"""Starred traps, per person (Dec 4 2026).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "favourites" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "favourites",
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
            sa.Column("trap_id", sa.String(32), sa.ForeignKey("traps.id"), primary_key=True),
        )


def downgrade() -> None:
    op.drop_table("favourites")
