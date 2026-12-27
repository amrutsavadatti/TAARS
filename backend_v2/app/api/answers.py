"""The owner's own questions and answers. All endpoints need the owner key or login.

An answer is live as soon as it is saved, since the owner wrote it.
"""

import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from app.api.auth import OwnerId
from app.storage.db import owner_session
from app.storage.gaps import close_gap
from app.storage.models import OwnerAnswer
from app.storage.owner_answers import indexed_text

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/answers", tags=["answers"])

# Each one costs an embedding call, so there is a ceiling.
MAX_ANSWERS = 500


class _Text(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("question", "answer", check_fields=False)
    @classmethod
    def no_null_bytes(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Text can't contain null bytes.")
        return value


class AnswerIn(_Text):
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=4000)
    # The unanswered question this is for, which then leaves that list.
    gap_id: uuid.UUID | None = None


class AnswerChange(_Text):
    question: str = Field(None, min_length=1, max_length=1000)
    answer: str = Field(None, min_length=1, max_length=4000)
    active: bool = None


class AnswerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question: str
    answer: str
    active: bool
    created_at: datetime


async def _embed(request: Request, question: str, answer: str) -> list[float]:
    try:
        (vector,) = await request.app.state.embedder.embed([indexed_text(question, answer)])
    except Exception:
        logger.exception("Could not embed an owner's answer")
        raise HTTPException(502, "The answer couldn't be indexed. Try again.") from None
    return vector


async def _find(session, owner_id: uuid.UUID, answer_id: uuid.UUID) -> OwnerAnswer:
    found = await session.scalar(
        select(OwnerAnswer).where(OwnerAnswer.owner_id == owner_id, OwnerAnswer.id == answer_id)
    )
    # The same reply for a missing answer and another owner's.
    if found is None:
        raise HTTPException(404, "Answer not found.")
    return found


@router.get("")
async def list_answers(request: Request, owner_id: OwnerId) -> list[AnswerOut]:
    async with owner_session(request.app.state.sessions, owner_id) as session:
        rows = await session.scalars(
            select(OwnerAnswer)
            .where(OwnerAnswer.owner_id == owner_id)
            .order_by(OwnerAnswer.created_at.desc(), OwnerAnswer.id)
        )
        return [AnswerOut.model_validate(row) for row in rows]


@router.post("", status_code=201)
async def add_answer(request: Request, body: AnswerIn, owner_id: OwnerId) -> AnswerOut:
    sessions = request.app.state.sessions
    async with owner_session(sessions, owner_id) as session:
        count = await session.scalar(
            select(func.count()).select_from(OwnerAnswer).where(OwnerAnswer.owner_id == owner_id)
        )
    if count >= MAX_ANSWERS:
        raise HTTPException(409, f"There is a limit of {MAX_ANSWERS} answers.")
    # Embedded before saving, so no transaction is open while waiting.
    vector = await _embed(request, body.question, body.answer)
    async with owner_session(sessions, owner_id) as session:
        # A gap that is already gone is no reason to lose what was written.
        if body.gap_id:
            await close_gap(session, owner_id, body.gap_id)
        row = OwnerAnswer(
            owner_id=owner_id, embedding=vector, question=body.question, answer=body.answer
        )
        session.add(row)
        await session.flush()
        await session.refresh(row)
        return AnswerOut.model_validate(row)


@router.patch("/{answer_id}")
async def change_answer(
    request: Request, answer_id: uuid.UUID, change: AnswerChange, owner_id: OwnerId
) -> AnswerOut:
    sessions = request.app.state.sessions
    values = change.model_dump(exclude_unset=True)
    if "question" in values or "answer" in values:
        async with owner_session(sessions, owner_id) as session:
            old = await _find(session, owner_id, answer_id)
        values["embedding"] = await _embed(
            request, values.get("question", old.question), values.get("answer", old.answer)
        )
    async with owner_session(sessions, owner_id) as session:
        row = await _find(session, owner_id, answer_id)
        for name, value in values.items():
            setattr(row, name, value)
        return AnswerOut.model_validate(row)


@router.delete("/{answer_id}", status_code=204)
async def delete_answer(request: Request, answer_id: uuid.UUID, owner_id: OwnerId) -> None:
    async with owner_session(request.app.state.sessions, owner_id) as session:
        await session.delete(await _find(session, owner_id, answer_id))
