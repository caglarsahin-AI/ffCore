"""Database engines that several event loops of one test process share.

SQLAlchemy runs the first connection of an engine under an asyncio lock. When two threads, each
with its own loop, use a new engine for the first time together, the one that waits may never be
woken: the test hangs. A test process has such threads (every TestClient runs the app in one), a
real process has one loop. So an engine makes its first connection before the others see it."""

from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ffcore.core import db


async def connect_once(engine) -> None:
    async with engine.connect() as connection:
        await connection.execute(db.text("SELECT 1"))


@asynccontextmanager
async def worker_engine(url: str):
    """A pooled engine like a real worker's, for the body; then the app's engine is back."""
    before = db._engine, db._sessionmaker
    engine = create_async_engine(url, pool_pre_ping=True)
    await connect_once(engine)
    db._engine, db._sessionmaker = engine, async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield
    finally:
        db._engine, db._sessionmaker = before
        await engine.dispose()
