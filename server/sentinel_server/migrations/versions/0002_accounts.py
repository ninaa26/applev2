"""Accounts: people, their logged-in browsers, farms and each person's role on a farm (Dec 4 2026).

Only new tables, each made if it isn't there yet (a database made by the old create_all already has them).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

meta = sa.MetaData()

sa.Table(
    "users", meta,
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("email", sa.String(length=254), nullable=False),
    sa.Column("name", sa.String(length=80), nullable=False),
    sa.Column("password_hash", sa.String(length=200), nullable=False),
    sa.Column("is_admin", sa.Boolean(), server_default="0", nullable=False),
    sa.Column("created_at", sa.DateTime(), nullable=False),
    sa.Column("last_login_at", sa.DateTime(), nullable=True),
    sa.Column("disabled_at", sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint("id"),
)
sa.Index("ix_users_email", meta.tables["users"].c.email, unique=True)
sa.Table(
    "farms", meta,
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("name", sa.String(length=120), nullable=False),
    sa.Column("created_at", sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint("id"),
)
sa.Table(
    "login_sessions", meta,
    sa.Column("id", sa.String(length=64), nullable=False),
    sa.Column("user_id", sa.Integer(), nullable=False),
    sa.Column("csrf", sa.String(length=64), nullable=False),
    sa.Column("created_at", sa.DateTime(), nullable=False),
    sa.Column("last_used_at", sa.DateTime(), nullable=False),
    sa.Column("ip", sa.String(length=64), nullable=False),
    sa.Column("user_agent", sa.String(length=200), nullable=False),
    sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    sa.PrimaryKeyConstraint("id"),
)
sa.Index("ix_login_sessions_user_id", meta.tables["login_sessions"].c.user_id)
sa.Table(
    "memberships", meta,
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("user_id", sa.Integer(), nullable=False),
    sa.Column("farm_id", sa.Integer(), nullable=False),
    sa.Column("role", sa.String(length=16), nullable=False),
    sa.Column("created_at", sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(["farm_id"], ["farms.id"]),
    sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("user_id", "farm_id"),
)
sa.Index("ix_memberships_farm_id", meta.tables["memberships"].c.farm_id)
sa.Index("ix_memberships_user_id", meta.tables["memberships"].c.user_id)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    for table in meta.sorted_tables:
        if not insp.has_table(table.name):
            table.create(bind)


def downgrade() -> None:
    for table in reversed(meta.sorted_tables):
        table.drop(op.get_bind(), checkfirst=True)
