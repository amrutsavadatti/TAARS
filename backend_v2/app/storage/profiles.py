"""Saving and loading an owner's questionnaire answers."""

import uuid

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.profile import Answer
from app.storage.db import owner_session
from app.storage.models import ProfileAnswer


async def owner_name(session: AsyncSession, owner_id: uuid.UUID) -> str:
    """The one place a name is kept: the owner's account."""
    return await session.scalar(
        text("SELECT public.owner_name(:owner_id)"), {"owner_id": owner_id}
    )


async def load_profile(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> dict[str, Answer]:
    """The fields that have been filled in. The name is always there, and shared:
    the chat shows it to everyone.
    """
    async with owner_session(sessions, owner_id) as session:
        rows = await session.scalars(
            select(ProfileAnswer).where(ProfileAnswer.owner_id == owner_id)
        )
        answers = {row.field: Answer(row.value, row.shared) for row in rows}
        return answers | {"name": Answer(await owner_name(session, owner_id), True)}


async def save_profile(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, answers: dict[str, Answer]
) -> None:
    """Replace the whole profile. Empty fields aren't kept, and an empty name
    leaves it as it was.
    """
    async with owner_session(sessions, owner_id) as session:
        await session.execute(delete(ProfileAnswer).where(ProfileAnswer.owner_id == owner_id))
        session.add_all(
            ProfileAnswer(owner_id=owner_id, field=key, value=answer.value, shared=answer.share)
            for key, answer in answers.items()
            if answer.value and key != "name"
        )
        if (name := answers.get("name")) and name.value:
            await session.execute(
                text("SELECT public.set_owner_name(:owner_id, :name)"),
                {"owner_id": owner_id, "name": name.value},
            )
