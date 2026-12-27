"""The visitor's chat, streamed with the events the widget already handles.

    data: "a piece of the answer"      repeated
    event: answer_metadata             status and sources
    event: answer_sources              the cited sources with their URLs
    data: [DONE]

A visitor over the daily limit gets "event: rate_limit" in place of an answer.

A source the answer cited can then be opened, to show the passage behind it.
"""

import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from langchain_core.callbacks import BaseCallbackHandler

from app.api.auth import Caller
from app.graph.build import graph
from app.graph.state import ChatContext, Source
from app.retrieval.passages import Section, open_source
from app.retrieval.profile import load_shared
from app.retrieval.sources import sources_of_past_answer
from app.storage.conversations import MAX_SESSION_ID_LENGTH, past_turns, was_cited
from app.storage.db import owner_session
from app.storage.owner_settings import load_avatar, load_owner_settings
from app.storage.profiles import owner_name

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])

# Visitors control this, and each question costs model calls.
MAX_QUESTION_LENGTH = 1000
ERROR_MESSAGE = "Something went wrong. Please try again."


def _data(text: str) -> str:
    return f"data: {json.dumps(text)}\n\n"


def _event(name: str, payload: Any) -> str:
    return f"event: {name}\ndata: {json.dumps(payload)}\n\n"


DONE = "data: [DONE]\n\n"

LIMIT_MESSAGE = "You've reached today's question limit. Please come back tomorrow."


async def _over_limit() -> AsyncIterator[str]:
    # There is nowhere to send a visitor's email, so the widget shouldn't ask.
    yield _event("rate_limit", {"message": LIMIT_MESSAGE, "lead_capture": False})
    yield DONE


def _metadata(output: dict) -> dict:
    """What the widget reads. It has no published snapshots to name here."""
    evidence = {
        source.id: {
            "source_type": source.type,
            "source_id": str(source.id),
            "title": f"[{source.label}] {source.title}",
            # Raw document text could show what the answer never would.
            "quote": "",
        }
        for source in output["sources"]
    }
    return {
        "status": output["status"],
        "evidence": list(evidence.values()),  # a fact with two links is one source
        "snapshot_version": 0,
        "knowledge_backend": "v2_graph",
        "knowledge_backend_version": "1",
        "unsupported_questions": output["unanswered"],
    }


def _source(source: Source) -> dict:
    return {
        "label": source.label,
        "id": str(source.id),
        "type": source.type,
        "title": source.title,
        "url": source.url,
    }


async def _answer(
    context: ChatContext,
    session_id: str,
    question: str,
    tracer: BaseCallbackHandler | None,
) -> AsyncIterator[str]:
    sent, output = False, None
    try:
        async for mode, data in graph.astream(
            {"session_id": session_id, "question": question},
            config={"run_name": "chat", "callbacks": [tracer] if tracer else []},
            context=context,
            stream_mode=["custom", "values"],
        ):
            if mode == "custom":
                sent = True
                yield _data(data)
            else:
                output = data
        if output["labelled"]:
            yield _event("answer_metadata", _metadata(output))
            yield _event("answer_sources", [_source(s) for s in output["sources"]])
        if output["offer_booking"]:  # the widget shows its booking prompt
            yield _event("offer_booking", {})
    except Exception:
        # The response has started, so the failure can only be said in words.
        logger.exception("Answering failed for owner %s", context.owner_id)
        yield _data(("\n\n" if sent else "") + ERROR_MESSAGE)
    yield DONE


@router.get("/stream")
async def stream(
    request: Request,
    caller: Caller,
    q: Annotated[str, Query(min_length=1, max_length=MAX_QUESTION_LENGTH)],
    session_id: Annotated[str | None, Query(max_length=MAX_SESSION_ID_LENGTH)] = None,
) -> StreamingResponse:
    if not q.strip():
        raise HTTPException(status_code=422, detail="The question is blank.")
    session_id = session_id or str(uuid.uuid4())
    state = request.app.state
    owner_id = caller.owner_id
    llm = await state.models.for_owner(owner_id)
    context = ChatContext(owner_id, state.sessions, llm, state.embedder, caller.preview)
    # Behind a proxy this is the proxy, unless uvicorn is told to trust it.
    address = request.client.host if request.client else "unknown"
    # The owner's own tries don't use up what visitors may ask.
    allowed = caller.preview or await state.rate_limiter.allow(owner_id, address, session_id)
    return StreamingResponse(
        _answer(context, session_id, q.strip(), state.tracer) if allowed else _over_limit(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # stop a proxy holding the pieces back
            "X-Session-Id": session_id,
        },
    )


@router.get("/history")
async def history(
    request: Request,
    response: Response,
    caller: Caller,
    session_id: Annotated[str, Query(min_length=1, max_length=MAX_SESSION_ID_LENGTH)],
) -> list[dict]:
    """This conversation's last week, for a visitor who comes back to it."""
    sessions, owner_id = request.app.state.sessions, caller.owner_id
    turns = await past_turns(sessions, owner_id, session_id, caller.preview)
    settings = await load_owner_settings(sessions, owner_id)
    profile = await load_shared(sessions, owner_id, answer_logistics=settings.answer_logistics)
    shown = []
    for turn in turns:
        sources = await sources_of_past_answer(
            sessions, owner_id, turn.answer, turn.cited, profile
        )
        # An answer that claims nothing, such as "pick a time", has no label.
        graded = turn.cited or turn.status != "SUPPORTED"
        output = {"status": turn.status, "sources": sources, "unanswered": []}
        shown.append(
            {
                "question": turn.question,
                "answer": turn.answer,
                "metadata": _metadata(output) if graded else None,
                "sources": [_source(source) for source in sources],
            }
        )
    response.headers["Cache-Control"] = "no-store"
    return shown


@router.get("/sources/{source_id}")
async def source(
    request: Request,
    response: Response,
    caller: Caller,
    source_id: uuid.UUID,
    session_id: Annotated[str, Query(min_length=1, max_length=MAX_SESSION_ID_LENGTH)],
) -> Section:
    """Only what this conversation was shown, so documents can't be browsed."""
    sessions, owner_id = request.app.state.sessions, caller.owner_id
    section = None
    if await was_cited(sessions, owner_id, session_id, source_id):
        section = await open_source(sessions, owner_id, source_id)
    if section is None:  # one reply for every reason, so nothing is given away
        raise HTTPException(status_code=404, detail="That source isn't available.")
    response.headers["Cache-Control"] = "no-store"  # the owner may withdraw it
    return section


@router.get("/owner")
async def owner(request: Request, caller: Caller) -> dict:
    """What the widget shows: whose assistant it is, how it looks, and where to book."""
    sessions = request.app.state.sessions
    async with owner_session(sessions, caller.owner_id) as session:
        name = await owner_name(session, caller.owner_id)
    settings = await load_owner_settings(sessions, caller.owner_id)
    return {
        "name": name,
        "booking_url": settings.booking_url,
        "colors": settings.widget_colors,
        "avatar": await load_avatar(sessions, caller.owner_id),
    }
