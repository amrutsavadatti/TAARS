"""The owner's questionnaire. Both endpoints need the owner key or login."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.api.auth import OwnerId
from app.profile import BY_KEY, FIELDS, MAX_LENGTHS, Answer, clean
from app.storage.profiles import load_profile, save_profile

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


class AnswerIn(BaseModel):
    # Strict, so that "no" or 0 can't switch sharing by mistake.
    model_config = ConfigDict(extra="forbid", strict=True)

    value: str
    share: bool = False


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: dict[str, AnswerIn]


class FieldOut(BaseModel):
    """Enough to draw the form, so the app keeps no list of its own."""

    key: str
    group: str
    label: str
    kind: str
    max_length: int
    logistics: bool
    value: str
    share: bool


class ProfileOut(BaseModel):
    fields: list[FieldOut]


def _out(answers: dict[str, Answer]) -> ProfileOut:
    empty = Answer("", False)
    return ProfileOut(
        fields=[
            FieldOut(
                **field._asdict(),
                max_length=MAX_LENGTHS[field.kind],
                **answers.get(field.key, empty)._asdict(),
            )
            for field in FIELDS
        ]
    )


@router.get("")
async def get_profile(request: Request, owner_id: OwnerId) -> ProfileOut:
    return _out(await load_profile(request.app.state.sessions, owner_id))


@router.put("")
async def put_profile(request: Request, body: ProfileIn, owner_id: OwnerId) -> ProfileOut:
    """Save the whole form. A field that is left out is cleared."""
    if unknown := sorted(set(body.fields) - set(BY_KEY)):
        raise HTTPException(422, f"Unknown fields: {', '.join(unknown)[:200]}")
    try:
        answers = {
            key: Answer(clean(BY_KEY[key], answer.value), answer.share)
            for key, answer in body.fields.items()
        }
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    await save_profile(request.app.state.sessions, owner_id, answers)
    return _out(await load_profile(request.app.state.sessions, owner_id))
