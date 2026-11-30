"""15: channels (`channels`, `channel_bindings`, `channel_identities`)

Revision ID: 15_0001
Revises: 17_0001
Create Date: 2026-11-30

- `channels`: one user surface of a project; `kind` widget|slack|teams|mattermost (15-1 creates
  the widget only), `config` jsonb (screen values), `secret_encrypted` (Fernet), `status`,
  soft delete; a live name is unique per project.
- `channel_bindings`: the answering agent; one `default` binding per channel.
- `channel_identities`: channel user -> platform user; HMAC values and a masked hint only, no raw
  e-mail (K-15-0003 d); `user_id` NULL = unmatched.
- `channel_threads` comes with 15-2 (its first user, Mattermost; K-15-0003 S3).
- `alert_rules.kind` gains `channel_identity_unmatched` (K-15-0004 A): the CHECK is rebuilt with
  every earlier kind kept; the downgrade goes back to 17's list and refuses while rules of the new
  kind exist (no silent data loss, the 17_0001 pattern).

Additive only: new tables and one new CHECK value; `runs.channel` already allows `widget` (06a).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "15_0001"
down_revision = "17_0001"
branch_labels = ("15",)
depends_on = None

KINDS = ("widget", "slack", "teams", "mattermost")
STATUSES = ("active", "disabled")
SCOPES = ("default", "mention", "room")
# ck_alert_rules_kind: 17_0001's list, unchanged, then 15's kind.
ALERT_KINDS_17 = (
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
)
ALERT_KINDS_15 = (*ALERT_KINDS_17, "channel_identity_unmatched")


def _in(column: str, values) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _fk(name: str, target: str, ondelete: str | None = "CASCADE", nullable=False) -> sa.Column:
    return sa.Column(
        name, UUID(as_uuid=True), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable
    )


def upgrade() -> None:
    op.drop_constraint(op.f("ck_alert_rules_kind"), "alert_rules", type_="check")
    op.create_check_constraint(
        op.f("ck_alert_rules_kind"), "alert_rules", _in("kind", ALERT_KINDS_15)
    )
    op.create_table(
        "channels",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _fk("project_id", "projects.id"),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("config", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("secret_encrypted", sa.LargeBinary, nullable=True),
        sa.Column("status", sa.Text, server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_by", sa.Text, nullable=False),
        _now("created_at"),
        _now("updated_at"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"kind IN {KINDS}", name="kind"),
        sa.CheckConstraint(f"status IN {STATUSES}", name="status"),
    )
    op.create_index(
        "uq_channels_project_name_live",
        "channels",
        ["project_id", "name"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "channel_bindings",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _fk("channel_id", "channels.id"),
        _fk("agent_id", "agents.id"),
        sa.Column("scope", sa.Text, server_default=sa.text("'default'"), nullable=False),
        sa.Column("room_id", sa.Text, nullable=True),
        sa.Column("created_by", sa.Text, nullable=False),
        _now("created_at"),
        sa.CheckConstraint(f"scope IN {SCOPES}", name="scope"),
        sa.CheckConstraint("(scope = 'room') = (room_id IS NOT NULL)", name="room"),
    )
    op.create_index(
        "uq_channel_bindings_default",
        "channel_bindings",
        ["channel_id"],
        unique=True,
        postgresql_where=sa.text("scope = 'default'"),
    )

    op.create_table(
        "channel_identities",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _fk("channel_id", "channels.id"),
        sa.Column("external_user_id", sa.Text, nullable=False),
        sa.Column("email_hash", sa.Text, nullable=True),
        sa.Column("email_hint", sa.Text, nullable=True),
        _fk("user_id", "users.id", ondelete="SET NULL", nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        _now("last_seen_at"),
        sa.Column("last_refusal", sa.Text, nullable=True),
        _now("created_at"),
    )
    op.create_index(
        "uq_channel_identities_external",
        "channel_identities",
        ["channel_id", "external_user_id"],
        unique=True,
    )
    op.create_index(
        "ix_channel_identities_unmatched",
        "channel_identities",
        ["channel_id"],
        postgresql_where=sa.text("user_id IS NULL"),
    )


def downgrade() -> None:
    rules = (
        op.get_bind()
        .execute(
            sa.text("SELECT count(*) FROM alert_rules WHERE kind = 'channel_identity_unmatched'")
        )
        .scalar()
    )
    if rules:
        raise RuntimeError(
            f"15_0001 downgrade refused: {rules} alert rule(s) of kind channel_identity_unmatched "
            "exist; delete them first."
        )
    op.drop_constraint(op.f("ck_alert_rules_kind"), "alert_rules", type_="check")
    op.create_check_constraint(
        op.f("ck_alert_rules_kind"), "alert_rules", _in("kind", ALERT_KINDS_17)
    )
    for table in ("channel_identities", "channel_bindings", "channels"):
        op.drop_table(table)
