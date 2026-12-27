"""The section of a document behind a source, for the widget's popup.

It shows the extracted text, so what the owner excluded or hasn't approved never
appears. The caller checks that the source was cited to this visitor.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.retrieval.facts import full_title
from app.retrieval.pay import without_pay
from app.retrieval.profile import load_shared
from app.retrieval.section import read_section
from app.storage.db import owner_session
from app.storage.live import live_chunks, live_facts
from app.storage.models import Fact, StoredChunk
from app.storage.owner_answers import live_answers
from app.storage.owner_settings import load_owner_settings
from app.text import mentions


@dataclass(frozen=True)
class Passage:
    text: str
    highlighted: bool  # the part the answer cited


@dataclass(frozen=True)
class Section:
    title: str  # the document and headings it sits under
    passages: tuple[Passage, ...]


async def _chunk_behind(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, fact: Fact
) -> uuid.UUID | None:
    """The passage a fact was read from.

    A fact named in a heading, such as a job title, isn't in any passage: its
    passage is the first one under that heading.
    """
    async with owner_session(sessions, owner_id) as session:
        in_document = live_chunks(owner_id).where(StoredChunk.document_id == fact.document_id)
        chunk = await session.scalar(
            in_document.where(
                StoredChunk.first_block <= fact.source_block,
                StoredChunk.last_block >= fact.source_block,
            )
            .order_by(StoredChunk.position)
            .limit(1)
        )
        if chunk is None:
            chunk = await session.scalar(
                in_document.where(StoredChunk.first_block > fact.source_block)
                .order_by(StoredChunk.position)
                .limit(1)
            )
            # Not if that heading had nothing under it, or its text was left out.
            if chunk and not mentions(chunk.context, fact.title):
                chunk = None
        return chunk.id if chunk else None


def _fact_passage(fact: Fact) -> Section:
    """For a fact with no passage to show, what it says itself."""
    title = full_title(fact.title, fact.organization)
    end = "now" if fact.is_current else fact.end_date
    dates = f"{fact.start_date or '?'} to {end or '?'}" if fact.start_date or end else ""
    text = "\n".join(filter(None, [title, dates, fact.summary]))
    return Section("From their documents", (Passage(without_pay(text), True),))


async def open_source(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, source_id: uuid.UUID
) -> Section | None:
    """None if it isn't a live passage, fact, answer or shared profile field of this owner.

    Links have no section.
    """
    for entry in await live_answers(sessions, owner_id, [source_id]):
        text = f"{entry.question}\n{entry.answer}"
        return Section("Written by them", (Passage(text, True),))
    settings = await load_owner_settings(sessions, owner_id)
    shared = await load_shared(sessions, owner_id, answer_logistics=settings.answer_logistics)
    for item in shared:
        if item.id == source_id:
            return Section("Profile", (Passage(f"{item.label}: {item.value}", True),))
    async with owner_session(sessions, owner_id) as session:
        fact = await session.scalar(live_facts(owner_id).where(Fact.id == source_id))
    chunk_id = source_id
    if fact:
        chunk_id = await _chunk_behind(sessions, owner_id, fact)
        if chunk_id is None:
            return _fact_passage(fact)
    chunks = await read_section(sessions, owner_id, chunk_id)
    if not chunks:
        return None
    title = next(c.context for c in chunks if c.id == chunk_id)
    passages = tuple(Passage(without_pay(c.content), c.id == chunk_id) for c in chunks)
    return Section(title, passages)
