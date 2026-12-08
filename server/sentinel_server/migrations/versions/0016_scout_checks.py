"""Scouting checks per block: bloom stages, OFM fruit checks, harvest damage (Dec 8 2026).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "scout_checks" in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "scout_checks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id"), nullable=True, index=True),
        sa.Column("block_id", sa.Integer(), sa.ForeignKey("blocks.id"), nullable=False, index=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("on", sa.Date(), nullable=False, index=True),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("note", sa.String(500), nullable=False, server_default=""),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("scout_checks")
