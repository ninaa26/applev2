"""Blocks are records of their own (Dec 4 2026): name, cultivar, acres and mating disruption, and a trap
belongs to one.

Each distinct block name typed on a farm's traps becomes a block of that farm, and the traps point at it.
The old text column stays, unread, so an older server can still open the database.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "blocks" not in sa.inspect(bind).get_table_names():
        op.create_table(
            "blocks",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id"), nullable=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("cultivar", sa.String(120), nullable=False, server_default=""),
            sa.Column("acres", sa.Float(), nullable=True),
            sa.Column("disrupted", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("disruption_product", sa.String(120), nullable=False, server_default=""),
            sa.Column("disrupted_on", sa.Date(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("farm_id", "name"),
        )
        op.create_index("ix_blocks_farm_id", "blocks", ["farm_id"])
    if "block_id" not in {c["name"] for c in sa.inspect(bind).get_columns("traps")}:
        with op.batch_alter_table("traps") as t:  # batch: SQLite adds a foreign key by rebuilding the table
            t.add_column(sa.Column("block_id", sa.Integer(), nullable=True))
            t.create_foreign_key("fk_traps_block_id_blocks", "blocks", ["block_id"], ["id"])
            t.create_index("ix_traps_block_id", ["block_id"])
    rows = bind.execute(sa.text("SELECT DISTINCT farm_id, trim(block) FROM traps "
                                "WHERE trim(coalesce(block, '')) != '' AND block_id IS NULL")).fetchall()
    for farm_id, name in rows:
        same_farm = "farm_id IS :farm"
        found = bind.execute(sa.text(f"SELECT id FROM blocks WHERE {same_farm} AND name = :name"),  # noqa: S608
                             {"farm": farm_id, "name": name}).scalar()
        if found is None:
            bind.execute(sa.text("INSERT INTO blocks (farm_id, name, cultivar, disrupted, disruption_product, "
                                 "created_at) VALUES (:farm, :name, '', 0, '', CURRENT_TIMESTAMP)"),
                         {"farm": farm_id, "name": name})
            found = bind.execute(sa.text(f"SELECT id FROM blocks WHERE {same_farm} AND name = :name"),  # noqa: S608
                                 {"farm": farm_id, "name": name}).scalar()
        bind.execute(sa.text("UPDATE traps SET block_id = :id WHERE farm_id IS :farm AND trim(block) = :name"),
                     {"id": found, "farm": farm_id, "name": name})


def downgrade() -> None:
    with op.batch_alter_table("traps") as t:
        t.drop_index("ix_traps_block_id")
        t.drop_column("block_id")
    op.drop_index("ix_blocks_farm_id", "blocks")
    op.drop_table("blocks")
