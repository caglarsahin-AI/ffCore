"""320b: data_sources.parallel_documents (documents of a source worked on at once)

Revision ID: 320b_0001
Revises: 10_0003
Create Date: 2026-12-17

- `data_sources.parallel_documents`: how many documents of the source a silver or gold run, and a
  knowledge base rebuild for the source's documents, works on at the same time. 1 is the behaviour
  before 320b; the default 3 is the user's decision (K-106-0068) and applies to the sources that
  exist (server default). A CHECK keeps it to 1..8.

Additive: one column with a default. The downgrade drops it (runs then work one at a time).
When 04-10 (`10_0004`) is merged before this, the merge revision puts both on one head.
"""

import sqlalchemy as sa
from alembic import op

revision = "320b_0001"
down_revision = "10_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "data_sources",
        sa.Column("parallel_documents", sa.Integer(), nullable=False, server_default="3"),
    )
    op.create_check_constraint(
        op.f("ck_data_sources_parallel_documents"),
        "data_sources",
        "parallel_documents BETWEEN 1 AND 8",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_data_sources_parallel_documents"), "data_sources", type_="check")
    op.drop_column("data_sources", "parallel_documents")
