"""More of the text around a search result."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.storage.db import owner_session
from app.storage.live import live_chunks
from app.storage.models import StoredChunk


def _top_section(context: str) -> list[str]:
    """The document title and first heading of "Resume: Maya > Experience > ..."."""
    return context.split(" > ")[:2]


async def read_section(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, chunk_id: uuid.UUID
) -> list[StoredChunk]:
    """The chunk with its live neighbors from the same top-level section.

    Empty if the chunk isn't a live chunk of this owner, whatever ID is asked for.
    """
    async with owner_session(sessions, owner_id) as session:
        chunk = await session.scalar(live_chunks(owner_id).where(StoredChunk.id == chunk_id))
        if chunk is None:
            return []
        nearby = await session.scalars(
            live_chunks(owner_id)
            .where(
                StoredChunk.document_id == chunk.document_id,
                StoredChunk.position.between(chunk.position - 1, chunk.position + 1),
            )
            .order_by(StoredChunk.position)
        )
        return [c for c in nearby if _top_section(c.context) == _top_section(chunk.context)]
