"""Owner-facing content gap analytics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from backend.database import get_db
from backend.models import ContentGap
from backend.owner import configured_owner_id

router = APIRouter(tags=["content-gaps"])
WORKFLOW_STATUSES = {"open", "resolved", "ignored"}


class ContentGapResponse(BaseModel):
    id: str
    sample_question: str
    answer_status: str
    inferred_topic: str
    linked_source_type: str | None
    linked_source_id: str | None
    workflow_status: str
    owner_notes: str | None
    occurrence_count: int
    first_seen_at: str
    last_seen_at: str


class ContentGapListResponse(BaseModel):
    total: int
    gaps: list[ContentGapResponse]


class ContentGapUpdateRequest(BaseModel):
    workflow_status: str | None = None
    owner_notes: str | None = None


def _validate_api_key(api_key: str | None) -> None:
    if not api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header.")


def _gap_response(gap: ContentGap) -> ContentGapResponse:
    return ContentGapResponse(
        id=gap.id,
        sample_question=gap.sample_question,
        answer_status=gap.answer_status,
        inferred_topic=gap.inferred_topic,
        linked_source_type=gap.linked_source_type,
        linked_source_id=gap.linked_source_id,
        workflow_status=gap.workflow_status,
        owner_notes=gap.owner_notes,
        occurrence_count=gap.occurrence_count,
        first_seen_at=gap.first_seen_at.isoformat(),
        last_seen_at=gap.last_seen_at.isoformat(),
    )


@router.get("/content-gaps", response_model=ContentGapListResponse)
async def list_content_gaps(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    _validate_api_key(x_api_key)
    async with get_db() as db:
        result = await db.execute(
            select(ContentGap)
            .where(ContentGap.owner_id == configured_owner_id())
            .order_by(ContentGap.occurrence_count.desc(), ContentGap.last_seen_at.desc())
        )
        gaps = list(result.scalars().all())
    return ContentGapListResponse(
        total=len(gaps),
        gaps=[_gap_response(gap) for gap in gaps],
    )


@router.patch("/content-gaps/{gap_id}", response_model=ContentGapResponse)
async def update_content_gap(
    gap_id: str,
    body: ContentGapUpdateRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
):
    _validate_api_key(x_api_key)
    if body.workflow_status is not None and body.workflow_status not in WORKFLOW_STATUSES:
        raise HTTPException(status_code=422, detail="workflow_status must be open, resolved, or ignored.")

    async with get_db() as db:
        result = await db.execute(
            select(ContentGap).where(
                ContentGap.id == gap_id,
                ContentGap.owner_id == configured_owner_id(),
            )
        )
        gap = result.scalar_one_or_none()
        if gap is None:
            raise HTTPException(status_code=404, detail="Content gap not found.")
        if body.workflow_status is not None:
            gap.workflow_status = body.workflow_status
        if body.owner_notes is not None:
            gap.owner_notes = body.owner_notes.strip() or None
        await db.commit()
        await db.refresh(gap)
        return _gap_response(gap)
