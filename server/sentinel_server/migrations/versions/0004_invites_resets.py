"""Invites to a farm, and password-reset links (Dec 4 2026).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

meta = sa.MetaData()
sa.Table("farms", meta, sa.Column("id", sa.Integer(), primary_key=True))  # only for the foreign keys
sa.Table("users", meta, sa.Column("id", sa.Integer(), primary_key=True))
sa.Table(
    "invites", meta,
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("token_hash", sa.String(length=64), nullable=False),
    sa.Column("farm_id", sa.Integer(), nullable=False),
    sa.Column("email", sa.String(length=254), nullable=False),
    sa.Column("role", sa.String(length=16), nullable=False),
    sa.Column("invited_by", sa.Integer(), nullable=True),
    sa.Column("created_at", sa.DateTime(), nullable=False),
    sa.Column("expires_at", sa.DateTime(), nullable=False),
    sa.Column("accepted_at", sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(["farm_id"], ["farms.id"]),
    sa.ForeignKeyConstraint(["invited_by"], ["users.id"]),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("token_hash"),
)
sa.Index("ix_invites_farm_id", meta.tables["invites"].c.farm_id)
sa.Table(
    "password_resets", meta,
    sa.Column("token_hash", sa.String(length=64), nullable=False),
    sa.Column("user_id", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(), nullable=False),
    sa.Column("expires_at", sa.DateTime(), nullable=False),
    sa.Column("used_at", sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    sa.PrimaryKeyConstraint("token_hash"),
)
sa.Index("ix_password_resets_user_id", meta.tables["password_resets"].c.user_id)
NEW = ("invites", "password_resets")


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    for name in NEW:
        if not insp.has_table(name):
            meta.tables[name].create(bind)


def downgrade() -> None:
    for name in reversed(NEW):
        meta.tables[name].drop(op.get_bind(), checkfirst=True)
