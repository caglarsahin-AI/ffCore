"""FOLLOWUP-263: data_sources.text_filter (a named text filter per source)

Revision ID: 16_0002
Revises: 15_0002
Create Date: 2026-12-05

- `data_sources.text_filter`: the named text filter (19: `pii_regex`, `pii_ner`) a source's silver,
  gold and document metadata get; raw stays as read. NULL: none (every existing source keeps
  today's behaviour). A CHECK keeps it to the known names.

Additive: one nullable column. The downgrade drops it (documents keep their recorded
`text_filter` label in `documents.meta`, so a reindex still applies the same filter).
"""

import sqlalchemy as sa
from alembic import op

revision = "16_0002"
down_revision = "15_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("data_sources", sa.Column("text_filter", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_data_sources_text_filter"),
        "data_sources",
        "text_filter IS NULL OR text_filter IN ('pii_regex', 'pii_ner')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_data_sources_text_filter"), "data_sources", type_="check")
    op.drop_column("data_sources", "text_filter")
