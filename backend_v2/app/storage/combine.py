"""Combine several facts about one thing into one of them, and take that apart again.

The others are left out, not deleted, and their links move to the one kept.
Every function runs inside an owner_session, and owner_id must come from the
owner's key or login.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.storage.models import Document, Fact, Link

# What combining can change on the fact that is kept.
FIELDS = ("title", "organization", "start_date", "end_date", "is_current", "skills", "summary")


class DifferentKinds(ValueError):
    pass


async def _facts(session: AsyncSession, owner_id: uuid.UUID, *where) -> list[Fact]:
    query = select(Fact).where(Fact.owner_id == owner_id, *where)
    return list(await session.scalars(query.with_for_update()))


async def _links(session: AsyncSession, owner_id: uuid.UUID, *where) -> list[Link]:
    return list(await session.scalars(select(Link).where(Link.owner_id == owner_id, *where)))


async def combine(
    session: AsyncSession, owner_id: uuid.UUID, fact_ids: list[uuid.UUID], values: dict
) -> uuid.UUID | None:
    """The ID of the combined fact. None if any isn't this owner's fact in use."""
    found = {
        f.id: f
        for f in await _facts(session, owner_id, Fact.id.in_(fact_ids), ~Fact.excluded)
    }
    if len(found) != len(fact_ids):
        return None
    if len({f.kind for f in found.values()}) > 1:
        raise DifferentKinds()

    approved = set(
        await session.scalars(
            select(Document.id).where(
                Document.owner_id == owner_id, Document.approved_at.is_not(None)
            )
        )
    )
    # Kept in an approved document if there is one, so that visitors see it.
    keep, *others = sorted(
        (found[i] for i in fact_ids), key=lambda f: f.document_id not in approved
    )

    for other in others:
        # Anything already combined into this one follows it.
        for earlier in await _facts(session, owner_id, Fact.combined_into == other.id):
            earlier.combined_into = keep.id
        for link in await _links(session, owner_id, Link.fact_id == other.id):
            link.combined_from = link.combined_from or other.id
            link.fact_id = keep.id
        other.excluded, other.combined_into, other.text_checked = True, keep.id, False

    keep.before_combining = keep.before_combining or {name: getattr(keep, name) for name in FIELDS}
    for name in FIELDS:
        setattr(keep, name, values[name])
    keep.text_checked = False
    return keep.id


async def release(session: AsyncSession, owner_id: uuid.UUID, fact: Fact) -> None:
    """Give one combined-away fact its links back and forget where it went."""
    for link in await _links(session, owner_id, Link.combined_from == fact.id):
        link.fact_id, link.combined_from = fact.id, None
    fact.combined_into = None


async def separate(session: AsyncSession, owner_id: uuid.UUID, keep_id: uuid.UUID) -> bool:
    """Undo a combination. False if this isn't the owner's combined fact."""
    keep = await _facts(session, owner_id, Fact.id == keep_id)
    members = await _facts(session, owner_id, Fact.combined_into == keep_id)
    if not keep or not (members or keep[0].before_combining):
        return False
    for fact in [*keep, *members]:
        for name, value in (fact.before_combining or {}).items():
            setattr(fact, name, value)
        fact.before_combining, fact.text_checked = None, False
    for member in members:
        await release(session, owner_id, member)
        member.excluded = False
    return True


async def separate_all_in(
    session: AsyncSession, owner_id: uuid.UUID, document_id: uuid.UUID
) -> None:
    """Before a document is deleted: bring back what was combined into its facts,
    which would otherwise be lost along with it.
    """
    mine = select(Fact.id).where(Fact.owner_id == owner_id, Fact.document_id == document_id)
    keeps = await session.scalars(
        select(Fact.combined_into)
        .where(Fact.owner_id == owner_id, Fact.combined_into.in_(mine))
        .distinct()
    )
    for keep_id in list(keeps):
        await separate(session, owner_id, keep_id)
    # Links must be back with their own facts before the deletion cascades.
    await session.flush()
