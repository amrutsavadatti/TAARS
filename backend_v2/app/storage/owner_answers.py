"""Questions and answers written by the owner. owner_id must come from their key or login."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.embeddings import Embedder
from app.storage.db import owner_session
from app.storage.models import OwnerAnswer

# The model judges whether they are relevant, so a few are enough.
MAX_MATCHES = 3


def indexed_text(question: str, answer: str) -> str:
    return f"{question}\n{answer}"


async def matching_answers(
    sessions: async_sessionmaker[AsyncSession],
    embedder: Embedder,
    owner_id: uuid.UUID,
    question: str,
) -> list[OwnerAnswer]:
    """The owner's active answers closest in meaning to the question."""
    live = select(OwnerAnswer).where(OwnerAnswer.owner_id == owner_id, OwnerAnswer.active)
    async with owner_session(sessions, owner_id) as session:
        if await session.scalar(live.limit(1)) is None:
            return []  # nothing written, so nothing to pay for
    (vector,) = await embedder.embed([question])
    async with owner_session(sessions, owner_id) as session:
        nearest = live.order_by(OwnerAnswer.embedding.cosine_distance(vector), OwnerAnswer.id)
        return list(await session.scalars(nearest.limit(MAX_MATCHES)))


async def live_answers(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, ids: list[uuid.UUID]
) -> list[OwnerAnswer]:
    async with owner_session(sessions, owner_id) as session:
        found = await session.scalars(
            select(OwnerAnswer).where(
                OwnerAnswer.owner_id == owner_id, OwnerAnswer.active, OwnerAnswer.id.in_(ids)
            )
        )
        return list(found)
