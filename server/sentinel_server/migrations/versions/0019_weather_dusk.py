"""The temperature at sunset per trap place and day, for the arrivals card (Dec 10 2026).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "weather_dusk" in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "weather_dusk",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("place", sa.String(40), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("temp_f", sa.Float(), nullable=False),
        sa.UniqueConstraint("place", "day"),
    )


def downgrade() -> None:
    op.drop_table("weather_dusk")
