"""FOLLOWUP-319: chunks.embed_max_tokens

Revision ID: 10_0003
Revises: 10_0002
Create Date: 2026-12-16

- `chunks.embed_max_tokens`: how many tokens of the text the embedder read. Null: 512, for every
  chunk from before this revision; the vector of a longer one is not taken over on a reindex.

Additive: one nullable column, no row is rewritten. The downgrade drops it.
"""

import sqlalchemy as sa
from alembic import op

revision = "10_0003"
down_revision = "10_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chunks", sa.Column("embed_max_tokens", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("chunks", "embed_max_tokens")
