"""Database connections."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


def create_engine(url: str) -> AsyncEngine:
    # pool_pre_ping replaces connections that died, for example when Postgres restarted.
    return create_async_engine(url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def owner_session(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> AsyncIterator[AsyncSession]:
    """One transaction that can only see and write this owner's rows.

    Use it for all owner data. It commits when the block ends and rolls back on
    an error, so don't call commit() inside. owner_id must come from the API key.
    """
    async with sessions.begin() as session:
        # The final "true" drops the setting when the transaction ends, so the
        # next user of this pooled connection doesn't inherit it.
        await session.execute(
            text("SELECT set_config('app.owner_id', :owner_id, true)"),
            {"owner_id": str(owner_id)},
        )
        yield session
