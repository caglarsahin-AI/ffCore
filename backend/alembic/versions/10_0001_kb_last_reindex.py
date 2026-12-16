"""10-5: knowledge_bases.last_reindex (FOLLOWUP-293)

Revision ID: 10_0001
Revises: 16_0003
Create Date: 2026-12-16

- `knowledge_bases.last_reindex`: what the latest rebuild of the knowledge base does or how it
  ended (layer, scope, counts, times, error code; `knowledge/reindex_status.py`). No content.

Additive: one nullable column; null means that no rebuild was recorded. The downgrade drops it.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "10_0001"
down_revision = "16_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("knowledge_bases", sa.Column("last_reindex", JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("knowledge_bases", "last_reindex")
