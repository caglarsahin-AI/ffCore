"""10-6: sync_runs.total (FOLLOWUP-310)

Revision ID: 10_0002
Revises: 10_0001
Create Date: 2026-12-16

- `sync_runs.total`: how many items the run will do, so that a running run can show how far it
  is. Null: not known (a raw delta, an emptying run, every run from before this revision).

Additive: one nullable column. The downgrade drops it.
"""

import sqlalchemy as sa
from alembic import op

revision = "10_0002"
down_revision = "10_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sync_runs", sa.Column("total", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("sync_runs", "total")
