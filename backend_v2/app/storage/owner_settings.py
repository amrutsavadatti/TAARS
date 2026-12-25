"""An owner's choices about how their assistant answers."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.storage.db import owner_session
from app.storage.models import OwnerSetting


@dataclass(frozen=True)
class OwnerSettings:
    # Salary, visa, notice period and relocation. Off until the owner opts in.
    answer_logistics: bool = False


async def load_owner_settings(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> OwnerSettings:
    async with owner_session(sessions, owner_id) as session:
        row = await session.scalar(select(OwnerSetting).where(OwnerSetting.owner_id == owner_id))
        # No row means nothing has been changed from the defaults.
        return OwnerSettings(row.answer_logistics) if row else OwnerSettings()


async def save_owner_settings(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, settings: OwnerSettings
) -> None:
    values = {"answer_logistics": settings.answer_logistics}
    async with owner_session(sessions, owner_id) as session:
        await session.execute(
            insert(OwnerSetting)
            .values(owner_id=owner_id, **values)
            .on_conflict_do_update(index_elements=["owner_id"], set_=values)
        )
