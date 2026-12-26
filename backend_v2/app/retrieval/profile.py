"""The questionnaire answers visitors may be told about."""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.profile import FIELDS
from app.storage.profiles import load_profile


@dataclass(frozen=True)
class ProfileItem:
    id: uuid.UUID  # what an answer cites
    key: str
    label: str
    value: str
    url: str | None
    # A contact detail, which code writes out so it is exactly as typed.
    exact: bool


async def load_shared(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, *, answer_logistics: bool
) -> list[ProfileItem]:
    """Only shared fields, and logistics ones only with the opt-in (C26).

    Anything left out here never reaches a model. owner_id must come from the
    API key.
    """
    answers = await load_profile(sessions, owner_id)
    return [
        ProfileItem(
            # The same for a field every time, so a cited source can be reopened.
            id=uuid.uuid5(owner_id, field.key),
            key=field.key,
            label=field.label,
            value=answer.value,
            url=answer.value if field.kind == "link" else None,
            exact=field.group == "Contact",
        )
        for field in FIELDS
        if (answer := answers.get(field.key))
        and answer.share
        and (answer_logistics or not field.logistics)
    ]
