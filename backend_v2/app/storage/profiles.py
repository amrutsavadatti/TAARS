"""Saving and loading an owner's questionnaire answers."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.profile import Answer
from app.storage.db import owner_session
from app.storage.models import ProfileAnswer


async def load_profile(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> dict[str, Answer]:
    """The fields that have been filled in."""
    async with owner_session(sessions, owner_id) as session:
        rows = await session.scalars(
            select(ProfileAnswer).where(ProfileAnswer.owner_id == owner_id)
        )
        return {row.field: Answer(row.value, row.shared) for row in rows}


async def save_profile(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, answers: dict[str, Answer]
) -> None:
    """Replace the whole profile. Empty fields aren't kept."""
    async with owner_session(sessions, owner_id) as session:
        await session.execute(delete(ProfileAnswer).where(ProfileAnswer.owner_id == owner_id))
        session.add_all(
            ProfileAnswer(owner_id=owner_id, field=key, value=answer.value, shared=answer.share)
            for key, answer in answers.items()
            if answer.value
        )
