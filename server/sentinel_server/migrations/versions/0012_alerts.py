"""Alerts: each thing a person should hear about, made once, and who has marked it seen (Dec 6 2026).

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    have = set(sa.inspect(op.get_bind()).get_table_names())
    if "alerts" not in have:
        op.create_table(
            "alerts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(200), nullable=False, unique=True),
            sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id"), nullable=True, index=True),
            sa.Column("trap_id", sa.String(32), sa.ForeignKey("traps.id"), nullable=True, index=True),
            sa.Column("kind", sa.String(40), nullable=False),
            sa.Column("level", sa.String(10), nullable=False),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("detail", sa.String(600), nullable=False),
            sa.Column("on", sa.Date(), nullable=False),
            sa.Column("quiet", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("at", sa.DateTime(), nullable=False, index=True),
        )
    if "alert_seen" not in have:
        op.create_table(
            "alert_seen",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("alert_id", sa.Integer(), sa.ForeignKey("alerts.id"), nullable=False, index=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("alert_id", "user_id"),
        )


def downgrade() -> None:
    op.drop_table("alert_seen")
    op.drop_table("alerts")
