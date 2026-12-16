"""The hourly forecast per trap place, for spray weather (Dec 10 2026).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "weather_hours" in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "weather_hours",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("place", sa.String(40), nullable=False, unique=True),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.Column("hours", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("weather_hours")
