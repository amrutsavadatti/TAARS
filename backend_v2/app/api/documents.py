"""Upload, list and delete an owner's documents. All endpoints need the owner key."""

import asyncio
import hashlib
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from starlette.datastructures import UploadFile

from app.api.auth import OwnerId
from app.ingestion import queue
from app.ingestion.checks import UploadRejected, check_content, clean_filename
from app.storage.db import owner_session
from app.storage.files import FileRef
from app.storage.models import Document

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])

# Room for the multipart boundaries and headers around the file.
MULTIPART_OVERHEAD = 64 * 1024

UPLOAD_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {"file": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


class DocumentOut(BaseModel):
    id: uuid.UUID
    filename: str
    size_bytes: int
    document_type: str | None  # set once processed
    status: str
    error: str | None  # set when processing has failed
    created_at: datetime
    approved_at: datetime | None  # empty until the owner approves it


class UploadOut(DocumentOut):
    duplicate: bool


def _out(document: Document, job: queue.JobStatus) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        size_bytes=document.size_bytes,
        document_type=document.document_type,
        status=job.status,
        error=job.error,
        created_at=document.created_at,
        approved_at=document.approved_at,
    )


async def _read_upload(request: Request) -> tuple[str, bytes]:
    """Return the filename and content, refusing anything over the size limit.

    The endpoint reads the body itself. With a File() parameter, FastAPI would
    read the whole upload before it checked the API key.
    """
    limit = request.app.state.max_upload_bytes
    too_large = HTTPException(413, f"The file is larger than {limit / 1024 / 1024:g} MB.")

    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise HTTPException(411, "Send a Content-Length header.")
    if int(length) > limit + MULTIPART_OVERHEAD:
        raise too_large

    async with request.form(max_files=1, max_fields=0) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(422, "Send the file in a form field named 'file'.")
        if upload.size > limit:
            raise too_large
        return upload.filename or "", await upload.read()


async def _find_duplicate(request: Request, owner_id: uuid.UUID, content_hash: str):
    async with owner_session(request.app.state.sessions, owner_id) as session:
        document = await session.scalar(
            select(Document).where(
                Document.owner_id == owner_id, Document.content_hash == content_hash
            )
        )
        if document is None:
            return None
        statuses = await queue.statuses(session, owner_id)
    return UploadOut(**_out(document, statuses[document.id]).model_dump(), duplicate=True)


@router.post("", status_code=201, response_model=UploadOut, openapi_extra=UPLOAD_SCHEMA)
async def upload_document(request: Request, response: Response, owner_id: OwnerId) -> UploadOut:
    filename, data = await _read_upload(request)
    try:
        filename = clean_filename(filename)
        check_content(filename, data)
    except UploadRejected as error:
        raise HTTPException(422, str(error)) from None

    content_hash = hashlib.sha256(data).hexdigest()
    if existing := await _find_duplicate(request, owner_id, content_hash):
        response.status_code = 200
        return existing

    # The file is saved first, so a job never points at a file that isn't there.
    document = Document(
        id=uuid.uuid4(),
        owner_id=owner_id,
        filename=filename,
        content_hash=content_hash,
        size_bytes=len(data),
    )
    file = FileRef.for_upload(owner_id, document.id, 1, filename)
    storage = request.app.state.storage
    await asyncio.to_thread(storage.save, file, data)
    try:
        async with owner_session(request.app.state.sessions, owner_id) as session:
            session.add(document)
            await session.flush()  # the job refers to the document
            queue.enqueue(session, owner_id, document.id)
            await session.flush()
            await session.refresh(document)  # reads created_at
    except Exception as error:
        await asyncio.to_thread(storage.delete, file)
        # The same file may have been uploaded twice at the same moment.
        if isinstance(error, IntegrityError):
            if existing := await _find_duplicate(request, owner_id, content_hash):
                response.status_code = 200
                return existing
        raise

    queued = queue.JobStatus("queued", None)
    return UploadOut(**_out(document, queued).model_dump(), duplicate=False)


@router.get("")
async def list_documents(request: Request, owner_id: OwnerId) -> list[DocumentOut]:
    async with owner_session(request.app.state.sessions, owner_id) as session:
        documents = await session.scalars(
            select(Document)
            .where(Document.owner_id == owner_id)
            .order_by(Document.created_at.desc())
        )
        statuses = await queue.statuses(session, owner_id)
        return [_out(document, statuses[document.id]) for document in documents]


@router.delete("/{document_id}", status_code=204)
async def delete_document(request: Request, document_id: uuid.UUID, owner_id: OwnerId) -> None:
    """Remove a document, its file, and everything taken from it."""
    async with owner_session(request.app.state.sessions, owner_id) as session:
        this_document = (Document.owner_id == owner_id, Document.id == document_id)
        # Locked, so a job that is just finishing can't add anything afterwards.
        filename = await session.scalar(
            select(Document.filename).where(*this_document).with_for_update()
        )
        # The same answer for a missing document and another owner's document.
        if filename is None:
            raise HTTPException(404, "Document not found.")
        # The database removes the jobs, facts, links and chunks along with it.
        await session.execute(delete(Document).where(*this_document))
        # Deleted before the transaction commits: if this fails, the document
        # stays and can be deleted again, and no file is left without one.
        file = FileRef.for_upload(owner_id, document_id, 1, filename)
        await asyncio.to_thread(request.app.state.storage.delete, file)
