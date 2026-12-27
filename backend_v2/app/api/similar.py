"""Facts from different documents that seem to say the same thing.

To keep one, leave the others out with the review endpoints.
"""

import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.auth import OwnerId
from app.api.review import FactOut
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
