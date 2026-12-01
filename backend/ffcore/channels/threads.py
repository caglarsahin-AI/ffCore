"""channel_threads (15-2): a chat channel's thread is one platform conversation per person.

The first question of a person in a thread starts a run without a conversation (06a makes one);
that conversation is then remembered for the person in the thread, so their next question keeps
the context. In a room thread everyone has their own row (r2 MINOR-1): a conversation is its
user's (06a refuses another's), so a second person in the thread starts their own. A remembered
conversation the person can no longer continue (deleted, or the channel now answers with another
agent) is not offered: the question starts a new conversation and the row points to it.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ffcore.models.channels import ChannelThread
from ffcore.models.runs import Conversation


async def conversation_for(
    session: AsyncSession,
    channel_id: uuid.UUID,
    external_thread_id: str,
    *,
    user_id: uuid.UUID,
    agent_id: uuid.UUID,
) -> uuid.UUID | None:
    """The person's conversation in the thread, when they can still continue it here."""
    return await session.scalar(
        select(Conversation.id)
        .join(ChannelThread, ChannelThread.conversation_id == Conversation.id)
        .where(
            ChannelThread.channel_id == channel_id,
            ChannelThread.external_thread_id == external_thread_id,
            ChannelThread.user_id == user_id,
            Conversation.user_id == user_id,
            Conversation.agent_id == agent_id,
            Conversation.deleted_at.is_(None),
        )
    )


async def remember(
    session: AsyncSession,
    channel_id: uuid.UUID,
    *,
    external_channel_id: str,
    external_thread_id: str,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    direct: bool,
) -> None:
    """Write (or move) the person's row: the thread now goes on in this conversation."""
    statement = insert(ChannelThread).values(
        id=uuid.uuid4(),
        channel_id=channel_id,
        external_channel_id=external_channel_id,
        external_thread_id=external_thread_id,
        user_id=user_id,
        conversation_id=conversation_id,
        direct=direct,
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["channel_id", "external_thread_id", "user_id"],
            set_={"conversation_id": conversation_id},
        )
    )


async def thread_of(
    session: AsyncSession, channel_id: uuid.UUID, conversation_id: uuid.UUID
) -> ChannelThread | None:
    """Where a conversation's answers go (an approval decided from a button continues there)."""
    return await session.scalar(
        select(ChannelThread).where(
            ChannelThread.channel_id == channel_id,
            ChannelThread.conversation_id == conversation_id,
        )
    )
