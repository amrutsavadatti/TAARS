"""What to show for the sources an answer cites. URLs only ever come from here."""

import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.graph.state import Source
from app.ingestion.parse.urls import find_links
from app.retrieval.facts import full_title
from app.retrieval.links import link_title
from app.storage.db import owner_session
from app.storage.live import live_chunks, live_facts, live_links
from app.storage.models import Fact, Link, StoredChunk
from app.storage.owner_answers import live_answers


async def approved_urls(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> set[str]:
    async with owner_session(sessions, owner_id) as session:
        return {link.url for link in await session.scalars(live_links(owner_id))}


async def describe_sources(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[str, str, str | None]]]:
    """(type, title, url) for each ID that is a live item of this owner.

    A fact gets its own links, and a passage those written in it. owner_id must come from the API key.
    """
    found: dict[uuid.UUID, list[tuple[str, str, str | None]]] = {}
    async with owner_session(sessions, owner_id) as session:
        for link in await session.scalars(live_links(owner_id).where(Link.id.in_(ids))):
            found[link.id] = [("link", link_title(link), link.url)]

        fact_links: dict[uuid.UUID, dict[str, None]] = {}
        for link in await session.scalars(
            live_links(owner_id).where(Link.fact_id.in_(ids)).order_by(Link.url)
        ):
            fact_links.setdefault(link.fact_id, {})[link.url] = None
        for fact in await session.scalars(live_facts(owner_id).where(Fact.id.in_(ids))):
            title = full_title(fact.title, fact.organization)
            found[fact.id] = [("fact", title, url) for url in fact_links.get(fact.id, [None])]

        chunks = await session.scalars(live_chunks(owner_id).where(StoredChunk.id.in_(ids)))
        for chunk in chunks.all():
            written_here = await session.scalars(
                live_links(owner_id)
                .where(
                    Link.document_id == chunk.document_id,
                    Link.source_block.between(chunk.first_block, chunk.last_block),
                )
                .order_by(Link.source_block, Link.url)
            )
            urls = dict.fromkeys(link.url for link in written_here)
            found[chunk.id] = [("chunk", chunk.context, url) for url in urls or [None]]
    for entry in await live_answers(sessions, owner_id, ids):
        urls = dict.fromkeys(link.url for link in find_links(entry.answer))
        title = f"Their own answer: {entry.question}"
        found[entry.id] = [("answer", title, url) for url in urls or [None]]
    return found


async def sources_of_past_answer(
    sessions: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
    answer: str,
    cited: tuple[uuid.UUID, ...],
    profile: list,
) -> list[Source]:
    """The sources of a saved answer, as far as they are still approved and shared.

    The cited IDs are saved in the order of their labels, so the two are matched
    up. If they don't pair off, no sources are given rather than wrong ones.
    """
    labels = sorted({int(number) for number in re.findall(r"\[S(\d+)\]", answer)})
    if len(labels) != len(cited):
        return []
    found = await describe_sources(sessions, owner_id, list(cited))
    for item in profile:
        found[item.id] = [("profile", f"Profile: {item.label}", item.url)]
    return [
        Source(f"S{number}", item_id, kind, title, url)
        for number, item_id in zip(labels, cited)
        for kind, title, url in found.get(item_id, [])
    ]
