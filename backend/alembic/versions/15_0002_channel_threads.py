"""15-2: channel_threads (a chat channel's thread = one platform conversation)

Revision ID: 15_0002
Revises: 15_0001
Create Date: 2026-12-01

- `channel_threads`: the thread a channel message belongs to (Mattermost: the root post) and the
  conversation its runs share, so the second question in a thread keeps the first one's context
  (brief 15). One row per (channel, thread); the conversation goes with the channel's project.

Additive only: one new table. The downgrade drops it (the conversations stay; a later message in
an old thread starts a new conversation).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "15_0002"
down_revision = "15_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "channel_threads",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "channel_id",
            UUID(as_uuid=True),
            sa.ForeignKey("channels.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_channel_id", sa.Text, nullable=False),
        sa.Column("external_thread_id", sa.Text, nullable=False),
        sa.Column(
            "conversation_id",
            UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "uq_channel_threads_thread",
        "channel_threads",
        ["channel_id", "external_thread_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_table("channel_threads")
