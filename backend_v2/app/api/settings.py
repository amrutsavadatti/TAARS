"""Show and change the owner's settings. Both endpoints need the owner key."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.api.auth import OwnerId
from app.storage.owner_settings import OwnerSettings, load_owner_settings, save_owner_settings

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


class SettingsBody(BaseModel):
    # Strict, so that "no" or 0 can't be taken for a yes or a no by mistake.
    model_config = ConfigDict(extra="forbid", strict=True)

    answer_logistics: bool


@router.get("")
async def get_settings(request: Request, owner_id: OwnerId) -> SettingsBody:
    settings = await load_owner_settings(request.app.state.sessions, owner_id)
    return SettingsBody(answer_logistics=settings.answer_logistics)


@router.put("")
async def put_settings(request: Request, body: SettingsBody, owner_id: OwnerId) -> SettingsBody:
    settings = OwnerSettings(answer_logistics=body.answer_logistics)
    await save_owner_settings(request.app.state.sessions, owner_id, settings)
    return body
