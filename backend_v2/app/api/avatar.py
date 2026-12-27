"""The picture shown in the chat widget. Owner key or login only.

It is a small PNG, which the dashboard makes from whatever picture is chosen,
kept as a data URL. The widget reads it from GET /api/v1/chat/owner.
"""

import base64
import binascii

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.auth import OwnerId
from app.storage.owner_settings import load_avatar, save_avatar

router = APIRouter(prefix="/api/v1/avatar", tags=["avatar"])

PREFIX = "data:image/png;base64,"
PNG_START = b"\x89PNG\r\n\x1a\n"
# Every visitor downloads it, so it is kept small. About 100 KB of image.
MAX_LENGTH = 140_000


class Avatar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image: str = Field(max_length=MAX_LENGTH)  # empty removes it

    @field_validator("image")
    @classmethod
    def only_a_png(cls, value: str) -> str:
        if not value:
            return value
        try:
            data = base64.b64decode(value.removeprefix(PREFIX), validate=True)
        except (binascii.Error, ValueError):
            data = b""
        if not value.startswith(PREFIX) or not data.startswith(PNG_START):
            raise ValueError("Use a PNG picture.")
        return value


@router.get("")
async def get_avatar(request: Request, owner_id: OwnerId) -> Avatar:
    return Avatar(image=await load_avatar(request.app.state.sessions, owner_id) or "")


@router.put("")
async def put_avatar(request: Request, body: Avatar, owner_id: OwnerId) -> Avatar:
    await save_avatar(request.app.state.sessions, owner_id, body.image or None)
    return body
