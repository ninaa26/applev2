"""Who made each change: events and reviews record the person, and events the farm (Dec 4 2026).

Events from before keep no person; their farm is their trap's.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _has(table: str, column: str) -> bool:
    return column in {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # batch: SQLite can only add a foreign key by rebuilding the table
    if not _has("events", "user_id"):
        with op.batch_alter_table("events") as t:
            t.add_column(sa.Column("user_id", sa.Integer(), nullable=True))
            t.add_column(sa.Column("farm_id", sa.Integer(), nullable=True))
            t.create_foreign_key("fk_events_user_id_users", "users", ["user_id"], ["id"])
            t.create_foreign_key("fk_events_farm_id_farms", "farms", ["farm_id"], ["id"])
            t.create_index("ix_events_farm_id", ["farm_id"])
    if not _has("reviews", "user_id"):
        with op.batch_alter_table("reviews") as t:
            t.add_column(sa.Column("user_id", sa.Integer(), nullable=True))
            t.create_foreign_key("fk_reviews_user_id_users", "users", ["user_id"], ["id"])
    op.execute(sa.text("UPDATE events SET farm_id = (SELECT farm_id FROM traps WHERE traps.id = events.trap_id) "
                       "WHERE farm_id IS NULL AND trap_id IS NOT NULL"))


def downgrade() -> None:
    with op.batch_alter_table("reviews") as t:
        t.drop_column("user_id")
    with op.batch_alter_table("events") as t:
        t.drop_index("ix_events_farm_id")
        t.drop_column("farm_id")
        t.drop_column("user_id")
