"""Facts from different documents that seem to say the same thing.

To keep one, leave the others out with the review endpoints.
"""

import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.auth import OwnerId
from app.api.review import without_private
from app.api.review import DATE_PATTERN, ChunkOut, FactOut
from app.storage.combine import DifferentKinds, combine, separate
from app.storage.db import owner_session
from app.storage.leftover import left_overs, mark_checked
from app.storage.similar import FromDocument, keep_apart, similar_groups

router = APIRouter(prefix="/api/v1/similar", tags=["similar"])
COMPARED = ("title", "organization", "start_date", "end_date")


class SimilarEntry(FactOut):
    document_id: uuid.UUID
    filename: str
    approved: bool
    links: list[str]


class SimilarGroup(BaseModel):
    kind: str
    differs: list[str]  # which of the compared fields aren't all the same
    entries: list[SimilarEntry]


class KeepBoth(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_ids: list[uuid.UUID] = Field(min_length=2, max_length=20)


def _entry(found: FromDocument) -> SimilarEntry:
    return SimilarEntry(
        **FactOut.model_validate(found.fact).model_dump(),
        document_id=found.fact.document_id,
        filename=found.filename,
        approved=found.approved,
        links=list(found.links),
    )


@router.get("")
async def get_similar(request: Request, owner_id: OwnerId) -> list[SimilarGroup]:
    groups = await similar_groups(request.app.state.sessions, owner_id)
    return [
        SimilarGroup(
            kind=members[0].fact.kind,
            differs=[f for f in COMPARED if len({getattr(m.fact, f) for m in members}) > 1],
            entries=[_entry(member) for member in members],
        )
        for members in groups
    ]


@router.post("/keep-both", status_code=204)
async def keep_both(request: Request, body: KeepBoth, owner_id: OwnerId) -> None:
    ids = set(body.fact_ids)
    if len(ids) < 2:
        raise HTTPException(422, "Name at least two different entries.")
    if not await keep_apart(request.app.state.sessions, owner_id, ids):
        raise HTTPException(404, "Entry not found.")


# The owner corrects or leaves out a section with the review endpoints.
class Wording(BaseModel):
    document_id: uuid.UUID
    filename: str
    title: str
    organization: str | None
    start_date: str | None
    end_date: str | None
    is_current: bool


class SectionOut(ChunkOut):
    document_id: uuid.UUID
    also: list[str]


class LeftOverOut(BaseModel):
    fact_id: uuid.UUID
    approved: bool
    left_out: Wording
    kept: list[Wording]
    sections: list[SectionOut]


class Checked(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_id: uuid.UUID


def _wording(fact, filename: str) -> Wording:
    fields = ("document_id", "title", "organization", "start_date", "end_date", "is_current")
    return Wording(filename=filename, **{name: getattr(fact, name) for name in fields})


@router.get("/sections")
async def get_sections(request: Request, owner_id: OwnerId) -> list[LeftOverOut]:
    return [
        LeftOverOut(
            fact_id=found.fact.id,
            approved=found.approved,
            left_out=_wording(found.fact, found.filename),
            kept=[_wording(fact, filename) for fact, filename in found.kept],
            sections=[
                SectionOut(
                    **ChunkOut.model_validate(s.chunk).model_dump(),
                    document_id=s.chunk.document_id,
                    also=s.also,
                )
                for s in found.sections
            ],
        )
        for found in await left_overs(request.app.state.sessions, owner_id)
    ]


@router.post("/sections/checked", status_code=204)
async def checked(request: Request, body: Checked, owner_id: OwnerId) -> None:
    if not await mark_checked(request.app.state.sessions, owner_id, body.fact_id):
        raise HTTPException(404, "Entry not found.")


class Combine(BaseModel):
    """The entries, and what the one they become should say."""

    model_config = ConfigDict(extra="forbid")

    fact_ids: list[uuid.UUID] = Field(min_length=2, max_length=20)
    title: str = Field(min_length=1, max_length=300)
    organization: str | None = Field(max_length=300)
    start_date: str | None = Field(pattern=DATE_PATTERN)
    end_date: str | None = Field(pattern=DATE_PATTERN)
    is_current: bool
    skills: list[str] = Field(max_length=100)
    summary: str | None = Field(max_length=4000)


class Combined(BaseModel):
    fact_id: uuid.UUID


@router.post("/combine", status_code=201)
async def combine_entries(request: Request, body: Combine, owner_id: OwnerId) -> Combined:
    ids = list(dict.fromkeys(body.fact_ids))
    if len(ids) < 2:
        raise HTTPException(422, "Name at least two different entries.")
    values = body.model_dump(exclude={"fact_ids"})
    await without_private(request, owner_id, values, "title", "organization", "summary")
    try:
        async with owner_session(request.app.state.sessions, owner_id) as session:
            kept = await combine(session, owner_id, ids, values)
    except DifferentKinds:
        raise HTTPException(422, "Only entries of the same kind can be combined.") from None
    if kept is None:
        raise HTTPException(404, "Entry not found.")
    return Combined(fact_id=kept)


@router.post("/{fact_id}/separate", status_code=204)
async def separate_entries(request: Request, fact_id: uuid.UUID, owner_id: OwnerId) -> None:
    """Undo a combination."""
    async with owner_session(request.app.state.sessions, owner_id) as session:
        if not await separate(session, owner_id, fact_id):
            raise HTTPException(404, "Entry not found.")
