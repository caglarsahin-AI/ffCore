"""05a-2: tool_actions.approve_every_call (FOLLOWUP-267)

Revision ID: 05a_0002
Revises: 16_0002
Create Date: 2026-12-05

- `tool_actions.approve_every_call`: an action that needs approval asks on every call; an approved
  call with the same arguments earlier in the run is never reused for it (07 `approval_reused`).

Additive: one column, NOT NULL with default false, so every existing action keeps today's
behaviour (an approved twin in the same run answers). The downgrade drops the column.
"""

import sqlalchemy as sa
from alembic import op

revision = "05a_0002"
down_revision = "16_0002"  # 0.2.2: above FOLLOWUP-263, one head
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tool_actions",
        sa.Column(
            "approve_every_call", sa.Boolean, nullable=False, server_default=sa.text("false")
        ),
    )


def downgrade() -> None:
    op.drop_column("tool_actions", "approve_every_call")
