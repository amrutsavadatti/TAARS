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
    # Where a visitor can book a video chat. None means they aren't asked.
    booking_url: str | None = None
    widget_colors: dict | None = None  # None keeps the widget's own


async def load_owner_settings(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> OwnerSettings:
    async with owner_session(sessions, owner_id) as session:
        row = await session.scalar(select(OwnerSetting).where(OwnerSetting.owner_id == owner_id))
        # No row means nothing has been changed from the defaults.
        return (
        OwnerSettings(row.answer_logistics, row.booking_url, row.widget_colors)
        if row
        else OwnerSettings()
    )


async def _save(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, values: dict
) -> None:
    """Set the named columns, leaving the others as they are."""
    async with owner_session(sessions, owner_id) as session:
        await session.execute(
            insert(OwnerSetting)
            .values(owner_id=owner_id, **values)
            .on_conflict_do_update(index_elements=["owner_id"], set_=values)
        )


async def save_owner_settings(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, settings: OwnerSettings
) -> None:
    """What the profile screen sets. The booking link has its own call."""
    await _save(sessions, owner_id, {"answer_logistics": settings.answer_logistics})


async def save_booking_url(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, url: str | None
) -> None:
    await _save(sessions, owner_id, {"booking_url": url})


async def save_widget_colors(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, colors: dict | None
) -> None:
    await _save(sessions, owner_id, {"widget_colors": colors})


# The picture is kept out of OwnerSettings, which every chat turn loads and traces.
async def load_avatar(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> str | None:
    async with owner_session(sessions, owner_id) as session:
        row = await session.get(OwnerSetting, owner_id)
        return row.avatar if row else None


async def save_avatar(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, image: str | None
) -> None:
    await _save(sessions, owner_id, {"avatar": image})


# Also kept out of OwnerSettings, so that the key is never traced.
async def load_llm_choice(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID
) -> dict | None:
    async with owner_session(sessions, owner_id) as session:
        row = await session.get(OwnerSetting, owner_id)
        return row.llm if row else None


async def save_llm_choice(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, choice: dict | None
) -> None:
    await _save(sessions, owner_id, {"llm": choice})
