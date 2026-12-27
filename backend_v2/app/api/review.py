"""Let an owner check what was extracted, correct it, and approve it.

All endpoints need the owner key. Changes to an approved document take effect
at once.
"""

import logging
import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator
from sqlalchemy import func, select, update

from app.api.auth import OwnerId
from app.api.documents import DocumentOut, Removed, _out, remove_document
from app.ingestion import queue
from app.ingestion.flags import flags
from app.ingestion.private import scrub
from app.ingestion.parse.urls import web_url
from app.storage.combine import release
from app.storage.db import owner_session
from app.storage.models import Document, Fact, Link, StoredChunk

router = APIRouter(prefix="/api/v1/documents", tags=["review"])
logger = logging.getLogger(__name__)

DATE_PATTERN = r"^(19|20)\d\d(-(0[1-9]|1[0-2]))?$"


class _FromDatabase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    page: int | None
    excluded: bool


class ChunkOut(_FromDatabase):
    context: str
    content: str

    @computed_field
    def flags(self) -> list[str]:
        return flags(self.content)


class FactOut(_FromDatabase):
    kind: str
    title: str
    organization: str | None
    start_date: str | None
    end_date: str | None
    is_current: bool
    skills: list[str]
    summary: str | None
    source_text: str  # the line it came from, to check it against


class LinkOut(_FromDatabase):
    url: str
    text: str
    fact_id: uuid.UUID | None


class DocumentDetail(DocumentOut):
    removed: list[Removed]
    chunks: list[ChunkOut]
    facts: list[FactOut]
    links: list[LinkOut]


# In the changes below, only the fields that are sent are applied. A field that
# can be cleared accepts null; the others don't.
class _Change(BaseModel):
    model_config = ConfigDict(extra="forbid")

    excluded: bool = None


class ChunkChange(_Change):
    content: str = Field(None, min_length=1, max_length=4000)


class FactChange(_Change):
    title: str = Field(None, min_length=1, max_length=300)
    organization: str | None = Field(None, max_length=300)
    start_date: str | None = Field(None, pattern=DATE_PATTERN)
    end_date: str | None = Field(None, pattern=DATE_PATTERN)
    is_current: bool = None
    skills: list[str] = Field(None, max_length=100)
    summary: str | None = Field(None, max_length=4000)


class LinkChange(_Change):
    url: str = Field(None, max_length=2000)

    @field_validator("url")
    @classmethod
    def only_web_addresses(cls, value: str) -> str:
        if url := web_url(value):
            return url
        raise ValueError("Use an http or https address.")


async def _document(session, owner_id: uuid.UUID, document_id: uuid.UUID, *, lock=False):
    query = select(Document).where(Document.owner_id == owner_id, Document.id == document_id)
    document = await session.scalar(query.with_for_update() if lock else query)
    # The same answer for a missing document and another owner's document.
    if document is None:
        raise HTTPException(404, "Document not found.")
    return document


async def _item(session, model, owner_id, document_id, item_id):
    item = await session.scalar(
        select(model).where(
            model.owner_id == owner_id, model.document_id == document_id, model.id == item_id
        )
    )
    if item is None:
        raise HTTPException(404, "Not found.")
    return item


async def _detail(session, owner_id: uuid.UUID, document: Document) -> DocumentDetail:
    async def rows(model, *order):
        found = await session.scalars(
            select(model)
            .where(model.owner_id == owner_id, model.document_id == document.id)
            .order_by(*order)
        )
        return list(found)

    statuses = await queue.statuses(session, owner_id)
    return DocumentDetail(
        **_out(document, statuses[document.id]).model_dump(),
        removed=document.removed,
        chunks=await rows(StoredChunk, StoredChunk.position),
        facts=await rows(Fact, Fact.source_block, Fact.title),
        links=await rows(Link, Link.source_block, Link.url),
    )


@router.get("/{document_id}")
async def get_document(request: Request, document_id: uuid.UUID, owner_id: OwnerId) -> DocumentDetail:
    async with owner_session(request.app.state.sessions, owner_id) as session:
        document = await _document(session, owner_id, document_id)
        return await _detail(session, owner_id, document)


@router.post("/{document_id}/approve")
async def approve_document(
    request: Request, document_id: uuid.UUID, owner_id: OwnerId
) -> DocumentDetail:
    """Make everything that isn't excluded live, all at once."""
    async with owner_session(request.app.state.sessions, owner_id) as session:
        document = await _document(session, owner_id, document_id, lock=True)
        if (await queue.statuses(session, owner_id))[document_id].status != "done":
            raise HTTPException(409, "Only a document that has been processed can be approved.")
        if document.approved_at is None:
            replaced = document.replaces_id
            # replaces_id is cleared first: deleting the old row would otherwise
            # take this one with it.
            await session.execute(
                update(Document)
                .where(Document.owner_id == owner_id, Document.id == document_id)
                .values(approved_at=func.now(), replaces_id=None)
            )
            # A new version takes over in this same transaction.
            if replaced:
                await remove_document(session, request.app.state.storage, owner_id, replaced)
            await session.refresh(document)
        return await _detail(session, owner_id, document)


async def without_private(
    request: Request, owner_id: uuid.UUID, values: dict, *names: str
) -> None:
    """An edit goes through the same removal as an upload, before it is saved."""
    given = [name for name in names if values.get(name)]
    if not given:
        return
    try:
        llm = await request.app.state.models.for_owner(owner_id)
        texts, _ = await scrub(llm, [values[name] for name in given])
    except Exception:
        logger.exception("Could not check edited text for private details")
        raise HTTPException(502, "The text couldn't be checked. Try again.") from None
    values |= dict(zip(given, texts, strict=True))


async def _change(request, model, owner_id, document_id, item_id, values: dict):
    async with owner_session(request.app.state.sessions, owner_id) as session:
        item = await _item(session, model, owner_id, document_id, item_id)
        for name, value in values.items():
            setattr(item, name, value)
        # Switching a combined-away fact back on takes it out of the combination.
        if model is Fact and values.get("excluded") is False and item.combined_into:
            await release(session, owner_id, item)
        return item


@router.patch("/{document_id}/chunks/{chunk_id}")
async def change_chunk(
    request: Request,
    document_id: uuid.UUID,
    chunk_id: uuid.UUID,
    change: ChunkChange,
    owner_id: OwnerId,
) -> ChunkOut:
    values = change.model_dump(exclude_unset=True)
    await without_private(request, owner_id, values, "content")
    if "content" in values:
        async with owner_session(request.app.state.sessions, owner_id) as session:
            chunk = await _item(session, StoredChunk, owner_id, document_id, chunk_id)
        # Embedded before saving, so text and vector never disagree. No
        # transaction is open while waiting.
        try:
            (vector,) = await request.app.state.embedder.embed(
                [f"{chunk.context}\n{values['content']}"]
            )
        except Exception:
            logger.exception("Could not embed an edited chunk")
            raise HTTPException(502, "The text couldn't be indexed. Try again.") from None
        values["embedding"] = vector
    item = await _change(request, StoredChunk, owner_id, document_id, chunk_id, values)
    return ChunkOut.model_validate(item)


@router.patch("/{document_id}/facts/{fact_id}")
async def change_fact(
    request: Request,
    document_id: uuid.UUID,
    fact_id: uuid.UUID,
    change: FactChange,
    owner_id: OwnerId,
) -> FactOut:
    values = change.model_dump(exclude_unset=True)
    if "excluded" in values:
        values["text_checked"] = False  # leaving it out again asks again
    await without_private(request, owner_id, values, "title", "organization", "summary")
    item = await _change(request, Fact, owner_id, document_id, fact_id, values)
    return FactOut.model_validate(item)


@router.patch("/{document_id}/links/{link_id}")
async def change_link(
    request: Request,
    document_id: uuid.UUID,
    link_id: uuid.UUID,
    change: LinkChange,
    owner_id: OwnerId,
) -> LinkOut:
    values = change.model_dump(exclude_unset=True)
    item = await _change(request, Link, owner_id, document_id, link_id, values)
    return LinkOut.model_validate(item)
