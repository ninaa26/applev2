"""Catch thresholds as a setting of each block (Dec 4 2026).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "thresholds" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("blocks")}:
        op.add_column("blocks", sa.Column("thresholds", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("blocks", "thresholds")
