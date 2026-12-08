"""Blocks drawn on the map: each block's outline (Dec 8 2026).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "shape" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("blocks")}:
        op.add_column("blocks", sa.Column("shape", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("blocks") as b:
        b.drop_column("shape")
