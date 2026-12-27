"""Questions visitors asked that couldn't be answered. Needs the owner key or login.

The text comes from visitors, so anything showing it must treat it as plain text.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.api.auth import OwnerId
from app.storage.db import owner_session
from app.storage.gaps import close_gap, list_gaps

router = APIRouter(prefix="/api/v1/gaps", tags=["gaps"])


class GapOut(BaseModel):
    id: uuid.UUID
    question: str
    times_asked: int
    last_asked: datetime


@router.get("")
async def get_gaps(request: Request, owner_id: OwnerId) -> list[GapOut]:
    gaps = await list_gaps(request.app.state.sessions, owner_id)
    return [GapOut(**gap._asdict()) for gap in gaps]


@router.delete("/{gap_id}", status_code=204)
async def dismiss_gap(request: Request, gap_id: uuid.UUID, owner_id: OwnerId) -> None:
    """To answer one instead, pass its ID when saving the answer."""
    async with owner_session(request.app.state.sessions, owner_id) as session:
        if not await close_gap(session, owner_id, gap_id):
            raise HTTPException(404, "Question not found.")
