"""Saving and loading a visitor's chat turns.

owner_id must come from the API key. session_id comes from the visitor, and
only finds conversations belonging to that owner.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.storage.db import owner_session
from app.storage.models import Conversation, Message

Status = Literal["SUPPORTED", "PARTIAL", "UNANSWERABLE"]
# Enough to follow "tell me more about that" without a long prompt.
RECENT_TURNS = 6
MAX_SESSION_ID_LENGTH = 200
# How long a visitor can get their chat back, and how much of it.
SHOWN_FOR = timedelta(days=7)
SHOWN_TURNS = 50


@dataclass(frozen=True)
class Turn:
    question: str
    answer: str
    status: Status
    evidence: tuple[uuid.UUID, ...]
    cited: tuple[uuid.UUID, ...] = ()
    preview: bool = False


def _check(session_id: str) -> None:
    if not 0 < len(session_id) <= MAX_SESSION_ID_LENGTH:
        raise ValueError("session_id must be 1 to 200 characters")


async def save_turn(
    sessions: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
    session_id: str,
    turn: Turn,
) -> None:
    """Add a turn, starting the conversation if this is its first."""
    _check(session_id)
    async with owner_session(sessions, owner_id) as session:
        # Does nothing if it exists, so two first turns at once don't collide.
        await session.execute(
            insert(Conversation)
            .values(owner_id=owner_id, session_id=session_id)
            .on_conflict_do_nothing(index_elements=["owner_id", "session_id"])
        )
        conversation_id = await session.scalar(
            select(Conversation.id).where(
                Conversation.owner_id == owner_id, Conversation.session_id == session_id
            )
        )
        session.add(
            Message(
                owner_id=owner_id,
                conversation_id=conversation_id,
                question=turn.question,
                answer=turn.answer,
                status=turn.status,
                evidence=list(turn.evidence),
                cited=list(turn.cited),
                preview=turn.preview,
            )
        )


async def load_history(
    sessions: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
    session_id: str,
    limit: int = RECENT_TURNS,
) -> list[Turn]:
    """The most recent turns, oldest of them first."""
    _check(session_id)
    async with owner_session(sessions, owner_id) as session:
        messages = await session.scalars(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Message.owner_id == owner_id,
                Conversation.owner_id == owner_id,
                Conversation.session_id == session_id,
            )
            .order_by(Message.number.desc())
            .limit(limit)
        )
        newest_first = [
            Turn(m.question, m.answer, m.status, tuple(m.evidence), tuple(m.cited))
            for m in messages
        ]
    return newest_first[::-1]


async def past_turns(
    sessions: async_sessionmaker[AsyncSession], owner_id: uuid.UUID, session_id: str, preview: bool
) -> list[Turn]:
    """What this conversation may be shown again, oldest first."""
    _check(session_id)
    async with owner_session(sessions, owner_id) as session:
        messages = await session.scalars(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Message.owner_id == owner_id,
                Conversation.owner_id == owner_id,
                Conversation.session_id == session_id,
                Message.preview.is_(True) if preview else Message.preview.is_not(True),
                Message.created_at > func.now() - SHOWN_FOR,
            )
            .order_by(Message.number.desc())
            .limit(SHOWN_TURNS)
        )
        newest_first = [
            Turn(m.question, m.answer, m.status, tuple(m.evidence), tuple(m.cited))
            for m in messages
        ]
    return newest_first[::-1]


async def was_cited(
    sessions: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
    session_id: str,
    source_id: uuid.UUID,
) -> bool:
    """Whether an answer in this conversation cited the source."""
    _check(session_id)
    async with owner_session(sessions, owner_id) as session:
        found = await session.scalar(
            select(Message.id)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Message.owner_id == owner_id,
                Conversation.owner_id == owner_id,
                Conversation.session_id == session_id,
                Message.cited.contains([source_id]),
            )
            .limit(1)
        )
    return found is not None
