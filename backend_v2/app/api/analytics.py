"""What visitors asked, for the owner's Home page."""

import logging
from collections import Counter
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.api.auth import OwnerId
from app.storage.analytics import Question, save_topics, subjects_of_sources, visitor_questions
from app.topics import group_questions

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])
logger = logging.getLogger(__name__)

DAYS = 30
TOP = 5
# Bounds on what one request sends to the model.
MAX_NEW, MAX_KNOWN = 100, 100


class Day(BaseModel):
    date: date
    questions: int


class AskedAbout(BaseModel):
    kind: str
    name: str
    count: int


class TopQuestion(BaseModel):
    question: str
    count: int


class Analytics(BaseModel):
    days: list[Day]  # every one of the last 30, oldest first
    chats: int
    questions: int
    answered: int
    partly: int
    unanswered: int
    asked_about: list[AskedAbout]
    top_questions: list[TopQuestion]


async def _grouped(request: Request, owner_id, asked: list[Question]) -> list[str]:
    """Each question's group, asking the model about those not grouped yet."""
    new = [q for q in asked if q.topic is None][-MAX_NEW:]
    topics = {}
    if new:
        known = list(dict.fromkeys(q.topic for q in asked if q.topic))[-MAX_KNOWN:]
        try:
            llm = await request.app.state.models.for_owner(owner_id)
            topics = await group_questions([q.text for q in new], known, llm)
            await save_topics(
                request.app.state.sessions, owner_id, {q.id: topics[q.text] for q in new}
            )
        except Exception:
            # The rest is still worth showing. They are tried again next time.
            logger.exception("Couldn't group questions for owner %s", owner_id)
            topics = {}
    return [q.topic or topics.get(q.text, q.text) for q in asked]


@router.get("")
async def get_analytics(request: Request, owner_id: OwnerId, tz: str = "UTC") -> Analytics:
    """The last 30 days, counted by the owner's calendar."""
    try:
        zone = ZoneInfo(tz)
    except Exception:
        raise HTTPException(422, "Unknown time zone.") from None
    today = datetime.now(zone).date()
    first = today - timedelta(days=DAYS - 1)
    sessions = request.app.state.sessions
    asked = await visitor_questions(sessions, owner_id, datetime.combine(first, time(), zone))

    per_day = Counter(q.asked_at.astimezone(zone).date() for q in asked)
    statuses = Counter(q.status for q in asked)
    subjects = await subjects_of_sources(sessions, owner_id) if asked else {}
    # Once per question, however many of its sources are about the same thing.
    about, names = Counter(), {}
    for q in asked:
        for kind, name in {s for source in q.cited for s in subjects.get(source, ())}:
            names.setdefault((kind, name.lower()), name)
            about[kind, name.lower()] += 1
    groups = Counter(await _grouped(request, owner_id, asked))

    return Analytics(
        days=[
            Day(date=day, questions=per_day[day])
            for day in (first + timedelta(days=n) for n in range(DAYS))
        ],
        chats=len({q.conversation_id for q in asked}),
        questions=len(asked),
        answered=statuses["SUPPORTED"],
        partly=statuses["PARTIAL"],
        unanswered=statuses["UNANSWERABLE"],
        asked_about=[
            AskedAbout(kind=key[0], name=names[key], count=count)
            for key, count in about.most_common(TOP)
        ],
        top_questions=[
            TopQuestion(question=question, count=count)
            for question, count in groups.most_common(TOP)
        ],
    )
