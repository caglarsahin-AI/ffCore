"""15 tables (migration 15_0001): channels, which agent answers in them, and who talks there.

`channels`: one user surface of a project (15-1: the web widget). `config` holds only what the
screen shows (allowed origins, greeting, rate limit); the widget's signing key is Fernet-encrypted
in `secret_encrypted`, shown once at creation or rotation, never returned again.
`channel_bindings`: the agent that answers (`default`; `mention`/`room` arrive with 15-2/15-3).
`channel_identities`: a channel user -> platform user. No raw e-mail is stored (K-15-0003 d):
`external_user_id` and `email_hash` are HMAC-SHA256 values; `email_hint` is masked (`a***@x`).
`user_id` NULL is an unmatched identity, listed on the screen.
`channel_threads` (15-2, migration 15_0002): a chat channel's thread (Mattermost: the root post)
-> the platform conversation its runs share.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Text,
    func,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from ffcore.channels.kinds import KINDS, STATUSES
from ffcore.models.base import Base
from ffcore.models.identity import Timestamps

SCOPES = ("default", "mention", "room")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN {values}"


class ChannelRow(Timestamps, Base):
    __tablename__ = "channels"
    __table_args__ = (
        CheckConstraint(_in("kind", KINDS), name="kind"),
        CheckConstraint(_in("status", STATUSES), name="status"),
        Index(
            "uq_channels_project_name_live",
            "project_id",
            "name",
            unique=True,
            postgresql_where=sql_text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, server_default=sql_text("'{}'::jsonb"))
    secret_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(Text, server_default=sql_text("'active'"))
    created_by: Mapped[str] = mapped_column(Text, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChannelBinding(Base):
    __tablename__ = "channel_bindings"
    __table_args__ = (
        CheckConstraint(_in("scope", SCOPES), name="scope"),
        CheckConstraint("(scope = 'room') = (room_id IS NOT NULL)", name="room"),
        Index(
            "uq_channel_bindings_default",
            "channel_id",
            unique=True,
            postgresql_where=sql_text("scope = 'default'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    scope: Mapped[str] = mapped_column(Text, server_default=sql_text("'default'"))
    room_id: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChannelIdentity(Base):
    __tablename__ = "channel_identities"
    __table_args__ = (
        Index("uq_channel_identities_external", "channel_id", "external_user_id", unique=True),
        Index(
            "ix_channel_identities_unmatched",
            "channel_id",
            postgresql_where=sql_text("user_id IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    external_user_id: Mapped[str] = mapped_column(Text, nullable=False)
    email_hash: Mapped[str | None] = mapped_column(Text)
    email_hint: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_refusal: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChannelThread(Base):
    __tablename__ = "channel_threads"
    __table_args__ = (
        # r2 MINOR-1: one row per person in a thread (each keeps their own conversation).
        Index(
            "uq_channel_threads_thread",
            "channel_id",
            "external_thread_id",
            "user_id",
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    external_channel_id: Mapped[str] = mapped_column(Text, nullable=False)
    external_thread_id: Mapped[str] = mapped_column(Text, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # r2 MAJOR-2: a direct message (only there the owner's masked values are revealed).
    direct: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=sql_text("false"))
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
