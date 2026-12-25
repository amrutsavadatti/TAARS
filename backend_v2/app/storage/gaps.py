"""Questions the owner's documents couldn't answer, so they can see what to add."""

import uuid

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
