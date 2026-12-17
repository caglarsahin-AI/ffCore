"""04-10: ner_results

Revision ID: 10_0004
Revises: 10_0003
Create Date: 2026-12-17

- `ner_results`: what the NER model found in a text at ingest, under a keyed hash of the text and
  of everything that made the answer. Category, offsets and score only; no text, name, document
  or project. Unread rows are removed by the daily retention pass.

Additive: a new table, filled as documents are converted. The downgrade drops it; the model is
asked again.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "10_0004"
down_revision = "10_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ner_results",
        sa.Column("key", sa.LargeBinary(), primary_key=True),
        sa.Column("findings", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "last_used_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_ner_results_last_used_at", "ner_results", ["last_used_at"])


def downgrade() -> None:
    op.drop_table("ner_results")
