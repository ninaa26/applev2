"""Alerts by email: each person's choices, confirmed addresses, and which alerts went to whom (Dec 8 2026).

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    have = set(sa.inspect(op.get_bind()).get_table_names())
    if "alert_prefs" not in have:
        op.create_table(
            "alert_prefs",
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
            sa.Column("how", sa.String(8), nullable=False, server_default="digest"),
            sa.Column("hour", sa.Integer(), nullable=False, server_default="7"),
            sa.Column("kinds", sa.JSON(), nullable=False),
            sa.Column("confirmed_email", sa.String(254), nullable=False, server_default=""),
            sa.Column("confirmed_at", sa.DateTime(), nullable=True),
            sa.Column("last_digest_on", sa.Date(), nullable=True),
        )
    if "email_confirms" not in have:
        op.create_table(
            "email_confirms",
            sa.Column("token_hash", sa.String(64), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("email", sa.String(254), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("used_at", sa.DateTime(), nullable=True),
        )
    if "alert_sent" not in have:
        op.create_table(
            "alert_sent",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("alert_id", sa.Integer(), sa.ForeignKey("alerts.id"), nullable=False, index=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("alert_id", "user_id"),
        )


def downgrade() -> None:
    op.drop_table("alert_sent")
    op.drop_table("email_confirms")
    op.drop_table("alert_prefs")
