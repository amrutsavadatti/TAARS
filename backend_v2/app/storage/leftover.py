"""Text sections that may still say what a left-out fact said."""

import uuid
from typing import NamedTuple

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.similar import similar
from app.storage.db import owner_session
from app.storage.models import Document, Fact, Link, StoredChunk


class Section(NamedTuple):
    chunk: StoredChunk
    also: list[str]  # what else stops being used if this section is left out


class LeftOver(NamedTuple):
    fact: Fact
    filename: str
    approved: bool
    sections: list[Section]
    kept: list[tuple[Fact, str]]  # facts still in use about the same thing


def holding(chunks: list[StoredChunk], block: int) -> list[StoredChunk]:
    """The sections a block is in. As in live.py, a heading is in no section's
    range and belongs to the first one after it. `chunks` are in order.
    """
    inside = [c for c in chunks if c.first_block <= block <= c.last_block]
    return inside or [c for c in chunks if c.last_block >= block][:1]


async def left_overs(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> list[LeftOver]:
    """Left-out facts whose text is still in use. owner_id must come from their key or login."""
    async with owner_session(sessions, owner_id) as session:
        documents = {
            d.id: d
            for d in await session.scalars(select(Document).where(Document.owner_id == owner_id))
        }
        chunks: dict[uuid.UUID, list[StoredChunk]] = {}
        for chunk in await session.scalars(
            select(StoredChunk).where(StoredChunk.owner_id == owner_id).order_by(StoredChunk.position)
        ):
            chunks.setdefault(chunk.document_id, []).append(chunk)
        facts = list(
            await session.scalars(
                select(Fact).where(Fact.owner_id == owner_id).order_by(Fact.source_block, Fact.id)
            )
        )
        links = list(
            await session.scalars(
                select(Link).where(Link.owner_id == owner_id, ~Link.excluded).order_by(Link.url)
            )
        )

    def sections_of(item) -> list[StoredChunk]:
        return holding(chunks.get(item.document_id, []), item.source_block)

    # What would go with each section: facts and links that are still in use.
    also: dict[uuid.UUID, list[str]] = {}
    in_use = []
    for fact in facts:
        found = sections_of(fact)
        if fact.excluded or any(c.excluded for c in found):
            continue
        in_use.append(fact)
        for chunk in found:
            also.setdefault(chunk.id, []).append(fact.title)
    for link in links:
        for chunk in sections_of(link):
            also.setdefault(chunk.id, []).append(link.url)

    result = []
    for fact in facts:
        if not fact.excluded or fact.text_checked:
            continue
        found = [c for c in sections_of(fact) if not c.excluded]
        if not found:
            continue
        document = documents[fact.document_id]
        result.append(
            LeftOver(
                fact,
                document.filename,
                document.approved_at is not None,
                [Section(c, also.get(c.id, [])) for c in found],
                [
                    (other, documents[other.document_id].filename)
                    for other in in_use
                    if other.document_id != fact.document_id and similar(fact, other)
                ],
            )
        )
    return result


async def mark_checked(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, fact_id: uuid.UUID
) -> bool:
    """False if it isn't this owner's left-out fact."""
    async with owner_session(sessions, owner_id) as session:
        done = await session.execute(
            update(Fact)
            .where(Fact.owner_id == owner_id, Fact.id == fact_id, Fact.excluded)
            .values(text_checked=True)
        )
        return done.rowcount == 1
