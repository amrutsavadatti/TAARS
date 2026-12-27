"""The owner's choice of language model. Owner key or login only.

The API key goes in and is never sent back.
"""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app import owner_llm
from app.api.auth import OwnerId
from app.storage.owner_settings import load_llm_choice, save_llm_choice

router = APIRouter(prefix="/api/v1/model", tags=["model"])


class Option(BaseModel):
    id: str
    name: str


class ModelOut(BaseModel):
    providers: list[Option]
    provider: str  # empty means the server's model
    model: str
    available: bool  # False until the server can keep keys safely
    free_service: str  # who gets the data of those on the server's model, if it's free


class ModelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["", "openai", "openrouter", "nvidia", "groq", "gemini"]
    model: str = Field(default="", max_length=200)
    api_key: str = Field(default="", max_length=500)  # empty keeps the saved one


async def _current(request: Request, owner_id) -> ModelOut:
    choice = await load_llm_choice(request.app.state.sessions, owner_id)
    return ModelOut(
        providers=[Option(id=i, name=p.name) for i, p in owner_llm.PROVIDERS.items()],
        provider=choice["provider"] if choice else "",
        model=choice["model"] if choice else "",
        available=request.app.state.models.box is not None,
        free_service=request.app.state.models.free_service,
    )


@router.get("")
async def get_model(request: Request, owner_id: OwnerId) -> ModelOut:
    return await _current(request, owner_id)


@router.put("")
async def put_model(request: Request, body: ModelIn, owner_id: OwnerId) -> ModelOut:
    """A new choice is tried first, and saved only if it works."""
    sessions, models = request.app.state.sessions, request.app.state.models
    if not body.provider:
        await save_llm_choice(sessions, owner_id, None)
        return await _current(request, owner_id)
    if models.box is None:
        raise HTTPException(503, "Set SECRETS_KEY on the server before saving API keys.")
    model = body.model.strip()
    if not model:
        raise HTTPException(422, "Enter the model's name.")

    api_key = body.api_key.strip()
    saved = await load_llm_choice(sessions, owner_id)
    # A saved key is only ever sent to the provider it was given for.
    if not api_key and saved and saved["provider"] == body.provider:
        api_key = models.decrypt(saved["key"])
    if not api_key:
        raise HTTPException(422, "Enter your API key for this provider.")

    if problem := await owner_llm.problem_with(owner_llm.client_for(body.provider, model, api_key)):
        raise HTTPException(422, problem)
    choice = {"provider": body.provider, "model": model, "key": models.encrypt(api_key)}
    await save_llm_choice(sessions, owner_id, choice)
    return await _current(request, owner_id)
