"""Text sections that may still say what a left-out fact said."""

import uuid
from typing import NamedTuple

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.similar import dates_still_true, similar
from app.storage.db import owner_session
from app.storage.models import Document, Fact, Link, StoredChunk


class Section(NamedTuple):
    chunk: StoredChunk
    also: list[str]  # what else stops being used if this section is left out


class Before(NamedTuple):
    """What a combined fact said before."""

    id: uuid.UUID
    document_id: uuid.UUID
    source_block: int
    title: str
    organization: str | None
    start_date: str | None
    end_date: str | None
    is_current: bool


class LeftOver(NamedTuple):
    fact: Fact | Before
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

    # Entries whose text may now be wrong, each with what is used instead.
    by_id = {fact.id: fact for fact in facts}
    stale: list[tuple[Fact | Before, list[Fact]]] = []
    for fact in facts:
        if fact.text_checked:
            continue
        if keep := by_id.get(fact.combined_into):
            # Its words were combined. Only dates that changed are a problem.
            if not dates_still_true(fact, keep):
                stale.append((fact, [keep]))
        elif fact.excluded:
            stale.append(
                (fact, [o for o in in_use if o.document_id != fact.document_id and similar(fact, o)])
            )
        elif fact.before_combining:
            old = Before(
                fact.id, fact.document_id, fact.source_block,
                **{name: fact.before_combining[name] for name in Before._fields[3:]},
            )
            if not dates_still_true(old, fact):
                stale.append((old, [fact]))

    result = []
    for fact, kept in stale:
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
                [(other, documents[other.document_id].filename) for other in kept],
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
            .where(
                Fact.owner_id == owner_id,
                Fact.id == fact_id,
                or_(Fact.excluded, Fact.before_combining.is_not(None)),
            )
            .values(text_checked=True)
        )
        return done.rowcount == 1
