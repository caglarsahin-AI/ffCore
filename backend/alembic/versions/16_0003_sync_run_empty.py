"""16-x: sync_runs.empty (FOLLOWUP-273)

Revision ID: 16_0003
Revises: 05a_0002
Create Date: 2026-12-05

- `sync_runs.empty`: an emptying run (`POST .../data-sources/{id}/empty`): it never contacts or
  lists the source and deletes every item the source brought, in the safe delete order, so the
  source can then be deleted (the runbook's rollback path).

Additive: one column, NOT NULL with default false, so every existing run stays an ordinary run.
The downgrade drops the column.
"""

import sqlalchemy as sa
from alembic import op

revision = "16_0003"
down_revision = "05a_0002"  # 0.2.3: above FOLLOWUP-267, one head
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sync_runs",
        sa.Column("empty", sa.Boolean, nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("sync_runs", "empty")
