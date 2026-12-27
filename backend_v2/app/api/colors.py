"""The colours of the chat widget, so it can match the owner's website.

Owner key or login only. The widget reads them from GET /api/v1/chat/owner.
"""

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.api.auth import OwnerId
from app.storage.owner_settings import load_owner_settings, save_widget_colors

router = APIRouter(prefix="/api/v1/colors", tags=["colors"])

# "#rrggbb", or empty to keep the widget's own. Nothing else reaches its styles.
Color = Annotated[str, StringConstraints(pattern=r"^(#[0-9a-fA-F]{6})?$", to_lower=True)]


class Colors(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary: Color = ""
    background: Color = ""
    text: Color = ""


@router.get("")
async def get_colors(request: Request, owner_id: OwnerId) -> Colors:
    settings = await load_owner_settings(request.app.state.sessions, owner_id)
    return Colors(**(settings.widget_colors or {}))


@router.put("")
async def put_colors(request: Request, body: Colors, owner_id: OwnerId) -> Colors:
    chosen = {name: value for name, value in body.model_dump().items() if value}
    await save_widget_colors(request.app.state.sessions, owner_id, chosen or None)
    return body
