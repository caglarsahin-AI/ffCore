"""15-2: channel_threads (a chat channel's thread = one platform conversation)

Revision ID: 15_0002
Revises: 15_0001
Create Date: 2026-12-01

- `channel_threads`: the thread a channel message belongs to (Mattermost: the root post) and the
  conversation its runs share, so the second question in a thread keeps the first one's context
  (brief 15). One row per (channel, thread, person) (r2 MINOR-1: in a room thread everyone keeps
  their own conversation) and whether the thread is a direct message (r2 MAJOR-2).
- `alert_rules.kind` gains `channel_listener_failed` (r2 MINOR-3): the CHECK is rebuilt with every
  earlier kind kept; the downgrade goes back to 15_0001's list and refuses while rules of the
  new kind exist (the 15_0001 pattern).

Additive: one new table and one more alert kind. The downgrade drops the table (the conversations
stay; a later message in an old thread starts a new conversation).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "15_0002"
down_revision = "15_0001"
branch_labels = None
depends_on = None

# ck_alert_rules_kind: 15_0001's list, unchanged, then 15-2's kind.
ALERT_KINDS_15 = (
    "budget_threshold",
    "service_down",
    "ingest_error",
    "sync_error",
    "prune_refused",
    "approval_pending_age",
    "guardrail_block_rate",
    "quota_warn",
    "convert_timeout",
    "disk_memory",
    "checkpoint_purge_overdue",
    "identity_sync_refused",
    "channel_identity_unmatched",
)
ALERT_KINDS_15_2 = (*ALERT_KINDS_15, "channel_listener_failed")


def _in(column: str, values) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _alert_kinds(kinds) -> None:
    op.drop_constraint(op.f("ck_alert_rules_kind"), "alert_rules", type_="check")
    op.create_check_constraint(op.f("ck_alert_rules_kind"), "alert_rules", _in("kind", kinds))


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
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("direct", sa.Boolean, server_default=sa.false(), nullable=False),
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
        ["channel_id", "external_thread_id", "user_id"],
        unique=True,
    )
    _alert_kinds(ALERT_KINDS_15_2)


def downgrade() -> None:
    rules = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM alert_rules WHERE kind = 'channel_listener_failed'"))
        .scalar()
    )
    if rules:
        raise RuntimeError(
            f"15_0002 downgrade refused: {rules} alert rule(s) of kind channel_listener_failed "
            "exist; delete them first."
        )
    _alert_kinds(ALERT_KINDS_15)
    op.drop_table("channel_threads")
