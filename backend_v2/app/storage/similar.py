"""An owner's similar facts, and the ones they have said are different things."""

import uuid
from itertools import combinations
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.similar import KINDS, group, similar
from app.storage.db import owner_session
from app.storage.live import _in_an_excluded_chunk
from app.storage.models import DistinctFacts, Document, Fact, Link


class FromDocument(NamedTuple):
    fact: Fact
    filename: str
    approved: bool
    replaces_id: uuid.UUID | None
    links: tuple[str, ...] = ()  # these stop being used if the fact is left out


def _replacement(a: FromDocument, b: FromDocument) -> bool:
    """A new version repeats the old one, which it is about to replace."""
    return a.replaces_id == b.fact.document_id or b.replaces_id == a.fact.document_id


async def similar_groups(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> list[list[FromDocument]]:
    """Facts still in use, grouped. owner_id must come from their key or login."""
    query = (
        select(Fact, Document.filename, Document.approved_at, Document.replaces_id)
        .join(Document, Document.id == Fact.document_id)
        .where(
            Fact.owner_id == owner_id,
            Document.owner_id == owner_id,
            Fact.kind.in_(KINDS),
            ~Fact.excluded,
            ~_in_an_excluded_chunk(Fact),
        )
        .order_by(Fact.kind, Document.created_at, Fact.source_block, Fact.id)
    )
    async with owner_session(sessions, owner_id) as session:
        items = [
            FromDocument(fact, filename, approved_at is not None, replaces)
            for fact, filename, approved_at, replaces in await session.execute(query)
        ]
        distinct = {
            (row.first_id, row.second_id)
            for row in await session.scalars(
                select(DistinctFacts).where(DistinctFacts.owner_id == owner_id)
            )
        }
        links: dict[uuid.UUID, list[str]] = {}
        for link in await session.scalars(
            select(Link)
            .where(Link.owner_id == owner_id, Link.fact_id.is_not(None), ~Link.excluded)
            .order_by(Link.source_block, Link.url)
        ):
            links.setdefault(link.fact_id, []).append(link.url)
    items = [item._replace(links=tuple(links.get(item.fact.id, ()))) for item in items]

    pairs = []
    for i, j in combinations(range(len(items)), 2):
        a, b = items[i], items[j]
        if a.fact.document_id == b.fact.document_id or _replacement(a, b):
            continue
        if tuple(sorted((a.fact.id, b.fact.id))) in distinct:
            continue
        if similar(a.fact, b.fact):
            pairs.append((i, j))
    return group(items, pairs)


async def keep_apart(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, fact_ids: set[uuid.UUID]
) -> bool:
    """Record that these are different things. False if any isn't this owner's."""
    async with owner_session(sessions, owner_id) as session:
        mine = await session.scalars(
            select(Fact.id).where(Fact.owner_id == owner_id, Fact.id.in_(fact_ids))
        )
        if set(mine) != fact_ids:
            return False
        pairs = [
            {"owner_id": owner_id, "first_id": first, "second_id": second}
            for first, second in combinations(sorted(fact_ids), 2)
        ]
        await session.execute(insert(DistinctFacts).values(pairs).on_conflict_do_nothing())
    return True
