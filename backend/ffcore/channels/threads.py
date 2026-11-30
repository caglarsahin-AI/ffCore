"""channel_threads (15-2): a chat channel's thread is one platform conversation.

The first question of a thread starts a run without a conversation (06a makes one); its
conversation is then remembered for the thread, so the next question keeps the context. Two
first questions at once in a new thread: the first row wins, the other conversation stays as
the run's own (no error, nothing lost).
"""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ffcore.models.channels import ChannelThread


async def conversation_for(
    session: AsyncSession, channel_id: uuid.UUID, external_thread_id: str
) -> uuid.UUID | None:
    return await session.scalar(
        select(ChannelThread.conversation_id).where(
            ChannelThread.channel_id == channel_id,
            ChannelThread.external_thread_id == external_thread_id,
        )
    )


async def remember(
    session: AsyncSession,
    channel_id: uuid.UUID,
    *,
    external_channel_id: str,
    external_thread_id: str,
    conversation_id: uuid.UUID,
) -> None:
    await session.execute(
        insert(ChannelThread)
        .values(
            id=uuid.uuid4(),
            channel_id=channel_id,
            external_channel_id=external_channel_id,
            external_thread_id=external_thread_id,
            conversation_id=conversation_id,
        )
        .on_conflict_do_nothing(index_elements=["channel_id", "external_thread_id"])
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
