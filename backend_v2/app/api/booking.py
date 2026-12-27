"""The link a visitor is offered for booking a video chat. Owner key or login only.

It is only a public link, from any booking service, so no service's key is held.
The widget reads it from GET /api/v1/chat/owner.
"""

from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.auth import OwnerId
from app.storage.owner_settings import load_owner_settings, save_booking_url

router = APIRouter(prefix="/api/v1/booking", tags=["booking"])


class Booking(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(max_length=500)  # empty switches the prompt off

    @field_validator("url")
    @classmethod
    def only_https(cls, value: str) -> str:
        value = value.strip()
        parts = urlsplit(value)
        if value and (parts.scheme != "https" or not parts.hostname or any(map(str.isspace, value))):
            raise ValueError("Use a link that starts with https://")
        return value


@router.get("")
async def get_booking(request: Request, owner_id: OwnerId) -> Booking:
    settings = await load_owner_settings(request.app.state.sessions, owner_id)
    return Booking(url=settings.booking_url or "")


@router.put("")
async def put_booking(request: Request, body: Booking, owner_id: OwnerId) -> Booking:
    await save_booking_url(request.app.state.sessions, owner_id, body.url or None)
    return body
