"""Sprays per block, with the trap readings that were the reason (Dec 9 2026).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "sprays" in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "sprays",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id"), nullable=True, index=True),
        sa.Column("block_id", sa.Integer(), sa.ForeignKey("blocks.id"), nullable=False, index=True),
        sa.Column("on", sa.Date(), nullable=False, index=True),
        sa.Column("product", sa.String(120), nullable=False),
        sa.Column("pest", sa.String(16), nullable=False, server_default=""),
        sa.Column("lasts_days", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(300), nullable=False, server_default=""),
        sa.Column("reason", sa.JSON(), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("sprays")
