"""Cameras heard from without a photo, from their hub's report (Dec 4 2026).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "checkins" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "checkins",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("trap_id", sa.String(32), sa.ForeignKey("traps.id"), nullable=False),
            sa.Column("at", sa.DateTime(), nullable=False),
            sa.Column("rssi", sa.Integer(), nullable=True),
            sa.Column("battery_v", sa.Float(), nullable=True),
            sa.Column("error", sa.String(200), nullable=True),
        )
        op.create_index("ix_checkins_trap_id", "checkins", ["trap_id"])
        op.create_index("ix_checkins_at", "checkins", ["at"])


def downgrade() -> None:
    op.drop_index("ix_checkins_at", "checkins")
    op.drop_index("ix_checkins_trap_id", "checkins")
    op.drop_table("checkins")
