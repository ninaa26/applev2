"""The weekly report: who else it goes to, when it last went, and each person's choice (Dec 8 2026).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def _cols(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    have = _cols("farms")
    if "report_to" not in have:
        op.add_column("farms", sa.Column("report_to", sa.String(254), nullable=False, server_default=""))
    if "report_sent_on" not in have:
        op.add_column("farms", sa.Column("report_sent_on", sa.Date(), nullable=True))
    if "weekly" not in _cols("alert_prefs"):
        op.add_column("alert_prefs", sa.Column("weekly", sa.Boolean(), nullable=False, server_default="1"))


def downgrade() -> None:
    with op.batch_alter_table("alert_prefs") as b:
        b.drop_column("weekly")
    with op.batch_alter_table("farms") as b:
        b.drop_column("report_sent_on")
        b.drop_column("report_to")
