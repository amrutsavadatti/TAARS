"""Questions the owner's documents couldn't answer, so they can see what to add."""

import uuid
from datetime import datetime
from typing import NamedTuple

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.storage.db import owner_session
from app.storage.models import ContentGap

# The text comes from a visitor, by way of the model.
MAX_QUESTION_LENGTH = 500


async def save_gaps(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, questions: list[str]
) -> None:
    """One row each time it is asked, which shows how much a gap matters."""
    if not questions:
        return
    async with owner_session(sessions, owner_id) as session:
        session.add_all(
            ContentGap(owner_id=owner_id, question=q[:MAX_QUESTION_LENGTH]) for q in questions
        )


class Gap(NamedTuple):
    """A question, with how often it went unanswered."""

    id: uuid.UUID  # of the latest time it was asked
    question: str
    times_asked: int
    last_asked: datetime


MAX_LISTED = 200


async def list_gaps(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> list[Gap]:
    """Newest first. The same wording, whatever its capitals, is listed once."""
    latest_first = ContentGap.created_at.desc()
    ids = aggregate_order_by(ContentGap.id, latest_first)
    questions = aggregate_order_by(ContentGap.question, latest_first)
    query = (
        select(
            func.array_agg(ids)[1],
            func.array_agg(questions)[1],
            func.count(),
            func.max(ContentGap.created_at),
        )
        .where(ContentGap.owner_id == owner_id)
        .group_by(func.lower(ContentGap.question))
        .order_by(func.max(ContentGap.created_at).desc())
        .limit(MAX_LISTED)
    )
    async with owner_session(sessions, owner_id) as session:
        return [Gap(*row) for row in await session.execute(query)]


async def close_gap(session: AsyncSession, owner_id: uuid.UUID, gap_id: uuid.UUID) -> bool:
    """Remove a question every time it was asked. False if this owner has no such gap.

    Takes a session tied to this owner, so it can be part of a larger change.
    """
    mine = ContentGap.owner_id == owner_id
    question = await session.scalar(
        select(ContentGap.question).where(mine, ContentGap.id == gap_id)
    )
    if question is None:
        return False
    await session.execute(
        delete(ContentGap).where(mine, func.lower(ContentGap.question) == func.lower(question))
    )
    return True
