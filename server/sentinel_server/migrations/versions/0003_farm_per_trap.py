"""Every trap belongs to a farm; a farm may be shown to the public; a browser remembers the farm it is on
(Dec 4 2026).

With no farm yet, traps keep farm_id NULL: the first farm made (auth.new_farm) takes every trap that has
none. A farm made by 0002's accounts before this revision is that first farm: it takes them here, and is
public, as the whole dashboard was.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _has(table: str, column: str) -> bool:
    return column in {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # batch: SQLite can only add a foreign key by rebuilding the table
    if not _has("traps", "farm_id"):
        with op.batch_alter_table("traps") as t:
            t.add_column(sa.Column("farm_id", sa.Integer(), nullable=True))
            t.create_foreign_key("fk_traps_farm_id_farms", "farms", ["farm_id"], ["id"])
            t.create_index("ix_traps_farm_id", ["farm_id"])
    if not _has("farms", "public"):
        op.add_column("farms", sa.Column("public", sa.Boolean(), server_default="0", nullable=False))
    first = op.get_bind().execute(sa.text("SELECT min(id) FROM farms")).scalar()
    if first is not None:
        op.execute(sa.text("UPDATE traps SET farm_id = :f WHERE farm_id IS NULL").bindparams(f=first))
        op.execute(sa.text("UPDATE farms SET public = 1 WHERE id = :f").bindparams(f=first))
    if not _has("login_sessions", "farm_id"):
        with op.batch_alter_table("login_sessions") as t:
            t.add_column(sa.Column("farm_id", sa.Integer(), nullable=True))
            t.create_foreign_key("fk_login_sessions_farm_id_farms", "farms", ["farm_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("login_sessions") as t:
        t.drop_column("farm_id")
    op.drop_column("farms", "public")
    with op.batch_alter_table("traps") as t:
        t.drop_index("ix_traps_farm_id")
        t.drop_column("farm_id")
