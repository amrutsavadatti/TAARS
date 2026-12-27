"""Replacing the chat key that goes in the widget. Needs the owner key or login."""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.api.auth import OwnerId
from app.keys import replace_chat_key

router = APIRouter(prefix="/api/v1/chat-key", tags=["chat key"])


class ChatKeyOut(BaseModel):
    chat_key: str


@router.post("", status_code=201)
async def new_chat_key(request: Request, response: Response, owner_id: OwnerId) -> ChatKeyOut:
    """Shown once, since only its hash is kept. The old key stops at once."""
    async with request.app.state.sessions.begin() as session:
        key = await replace_chat_key(session, owner_id)
    response.headers["Cache-Control"] = "no-store"
    return ChatKeyOut(chat_key=key)
