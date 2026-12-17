"""FOLLOWUP-339: installation_settings

Revision ID: 339_0001
Revises: 10_0003
Create Date: 2026-12-17

- `installation_settings`: values set in the console for the whole installation, one row per
  key (key text PK, value jsonb, updated_by, updated_at). Today only `convert_threads` is
  written (the converter's thread count); no row means the environment's value counts.

Additive: a new table, no row. The downgrade drops it; a value saved in the console is then gone
and CONVERT_THREADS counts again. down_revision is the head of the branch this package started
from (337 on 10-7); 04-10 (10_0004) and 320b add migrations on the same head and are put in order
when the branches are joined.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "339_0001"
down_revision = "10_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "installation_settings",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("value", JSONB(), nullable=False),
        sa.Column("updated_by", sa.Text(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("installation_settings")
