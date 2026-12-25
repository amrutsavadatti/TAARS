"""The visitor's chat, streamed with the events the widget already handles.

    data: "a piece of the answer"      repeated
    event: answer_metadata             status and sources
    event: answer_sources              the cited sources with their URLs
    data: [DONE]

A source the answer cited can then be opened, to show the passage behind it.
"""

import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.api.auth import ChatOwnerId
from app.graph.build import graph
from app.graph.state import ChatContext, Source
from app.retrieval.passages import Section, open_source
from app.storage.conversations import MAX_SESSION_ID_LENGTH, was_cited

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


async def _answer(context: ChatContext, session_id: str, question: str) -> AsyncIterator[str]:
    sent, output = False, None
    try:
        async for mode, data in graph.astream(
            {"session_id": session_id, "question": question},
            context=context,
            stream_mode=["custom", "values"],
        ):
            if mode == "custom":
                sent = True
                yield _data(data)
            else:
                output = data
        yield _event("answer_metadata", _metadata(output))
        yield _event("answer_sources", [_source(s) for s in output["sources"]])
    except Exception:
        # The response has started, so the failure can only be said in words.
        logger.exception("Answering failed for owner %s", context.owner_id)
        yield _data(("\n\n" if sent else "") + ERROR_MESSAGE)
    yield DONE


@router.get("/stream")
async def stream(
    request: Request,
    owner_id: ChatOwnerId,
    q: Annotated[str, Query(min_length=1, max_length=MAX_QUESTION_LENGTH)],
    session_id: Annotated[str | None, Query(max_length=MAX_SESSION_ID_LENGTH)] = None,
) -> StreamingResponse:
    if not q.strip():
        raise HTTPException(status_code=422, detail="The question is blank.")
    session_id = session_id or str(uuid.uuid4())
    state = request.app.state
    context = ChatContext(owner_id, state.sessions, state.llm, state.embedder)
    return StreamingResponse(
        _answer(context, session_id, q.strip()),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # stop a proxy holding the pieces back
            "X-Session-Id": session_id,
        },
    )


@router.get("/sources/{source_id}")
async def source(
    request: Request,
    response: Response,
    owner_id: ChatOwnerId,
    source_id: uuid.UUID,
    session_id: Annotated[str, Query(min_length=1, max_length=MAX_SESSION_ID_LENGTH)],
) -> Section:
    """Only what this conversation was shown, so documents can't be browsed."""
    sessions = request.app.state.sessions
    section = None
    if await was_cited(sessions, owner_id, session_id, source_id):
        section = await open_source(sessions, owner_id, source_id)
    if section is None:  # one reply for every reason, so nothing is given away
        raise HTTPException(status_code=404, detail="That source isn't available.")
    response.headers["Cache-Control"] = "no-store"  # the owner may withdraw it
    return section
