"""What visitors asked an owner's assistant. Preview questions don't count.

owner_id must come from the owner's key or login.
"""

import uuid
from datetime import datetime
from typing import NamedTuple

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.storage.db import owner_session
from app.storage.leftover import holding
from app.storage.models import Fact, Link, Message, StoredChunk

ASKED_ABOUT = ("role", "project")


class Question(NamedTuple):
    id: uuid.UUID
    conversation_id: uuid.UUID
    text: str
    status: str
    cited: list[uuid.UUID]
    asked_at: datetime
    topic: str | None


async def visitor_questions(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, since: datetime
) -> list[Question]:
    """Oldest first."""
    query = (
        select(
            Message.id, Message.conversation_id, Message.question, Message.status,
            Message.cited, Message.created_at, Message.topic,
        )
        .where(
            Message.owner_id == owner_id,
            Message.preview.is_(False),
            Message.created_at >= since,
        )
        .order_by(Message.number)
    )
    async with owner_session(sessions, owner_id) as session:
        return [Question(*row) for row in await session.execute(query)]


async def save_topics(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, topics: dict[uuid.UUID, str]
) -> None:
    async with owner_session(sessions, owner_id) as session:
        for message_id, topic in topics.items():
            await session.execute(
                update(Message)
                .where(Message.owner_id == owner_id, Message.id == message_id)
                .values(topic=topic)
            )


async def subjects_of_sources(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> dict[uuid.UUID, set[tuple[str, str]]]:
    """For each thing an answer can cite, the jobs and projects it is about,
    as (kind, name).
    """
    async with owner_session(sessions, owner_id) as session:

        async def rows(model):
            return list(await session.scalars(select(model).where(model.owner_id == owner_id)))

        facts, links, chunks = await rows(Fact), await rows(Link), await rows(StoredChunk)

    by_id = {fact.id: fact for fact in facts}

    def subject(fact: Fact | None) -> tuple[str, str] | None:
        # A combined entry's words count for the one it went into.
        if fact and fact.combined_into:
            fact = by_id.get(fact.combined_into)
        if fact is None or fact.excluded or fact.kind not in ASKED_ABOUT:
            return None
        at = f" at {fact.organization}" if fact.kind == "role" and fact.organization else ""
        return fact.kind, fact.title + at

    found: dict[uuid.UUID, set] = {}

    def add(source_id, fact) -> None:
        if about := subject(fact):
            found.setdefault(source_id, set()).add(about)

    by_document: dict[uuid.UUID, list[StoredChunk]] = {}
    for chunk in sorted(chunks, key=lambda c: c.position):
        by_document.setdefault(chunk.document_id, []).append(chunk)
    for fact in facts:
        add(fact.id, fact)
        for chunk in holding(by_document.get(fact.document_id, []), fact.source_block):
            add(chunk.id, fact)
    for link in links:
        add(link.id, by_id.get(link.fact_id))
    return found
