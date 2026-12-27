"""Upload, list and delete an owner's documents. All endpoints need the owner key."""

import asyncio
import hashlib
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from starlette.datastructures import UploadFile

from app.api.auth import OwnerId
from app.ingestion import queue
from app.ingestion.checks import UploadRejected, check_content, clean_filename
from app.storage.combine import separate_all_in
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
    version: int
    replaces_id: uuid.UUID | None  # set while a new version waits for approval
    document_type: str | None  # set once processed
    status: str
    error: str | None  # set when processing has failed
    created_at: datetime
    approved_at: datetime | None  # empty until the owner approves it


class Removed(BaseModel):
    category: str
    place: str


class UploadOut(DocumentOut):
    duplicate: bool


def _out(document: Document, job: queue.JobStatus) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        size_bytes=document.size_bytes,
        version=document.version,
        replaces_id=document.replaces_id,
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


async def _checked_upload(request: Request) -> tuple[str, bytes]:
    """The filename and content of the upload, if it is an acceptable file."""
    filename, data = await _read_upload(request)
    try:
        filename = clean_filename(filename)
        check_content(filename, data)
    except UploadRejected as error:
        raise HTTPException(422, str(error)) from None
    return filename, data


async def _store(
    request: Request,
    response: Response,
    owner_id: uuid.UUID,
    filename: str,
    data: bytes,
    replaces: Document | None = None,
) -> UploadOut:
    """Save the file and queue it, unless this owner already has it."""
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
        replaces_id=replaces.id if replaces else None,
        version=replaces.version + 1 if replaces else 1,
    )
    file = FileRef.for_upload(owner_id, document.id, document.version, filename)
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
        if isinstance(error, IntegrityError):
            # The same file may have been uploaded twice at the same moment.
            if existing := await _find_duplicate(request, owner_id, content_hash):
                response.status_code = 200
                return existing
            if replaces:  # another new version, or the old one was just deleted
                raise HTTPException(409, "The document changed. Try again.") from None
        raise

    queued = queue.JobStatus("queued", None)
    return UploadOut(**_out(document, queued).model_dump(), duplicate=False)


@router.post("", status_code=201, response_model=UploadOut, openapi_extra=UPLOAD_SCHEMA)
async def upload_document(request: Request, response: Response, owner_id: OwnerId) -> UploadOut:
    filename, data = await _checked_upload(request)
    return await _store(request, response, owner_id, filename, data)


@router.post(
    "/{document_id}/versions",
    status_code=201,
    response_model=UploadOut,
    openapi_extra=UPLOAD_SCHEMA,
)
async def upload_new_version(
    request: Request, response: Response, document_id: uuid.UUID, owner_id: OwnerId
) -> UploadOut:
    """Upload a replacement. The current version stays live until it is approved."""
    filename, data = await _checked_upload(request)
    async with owner_session(request.app.state.sessions, owner_id) as session:
        current = await session.scalar(
            select(Document).where(Document.owner_id == owner_id, Document.id == document_id)
        )
        if current is None:
            raise HTTPException(404, "Document not found.")
        waiting = await session.scalar(
            select(Document.content_hash).where(
                Document.owner_id == owner_id, Document.replaces_id == document_id
            )
        )
    if current.replaces_id:
        raise HTTPException(409, "This version isn't approved yet. Approve or delete it first.")
    # Sending the waiting file again is just a repeat, which _store reports.
    if waiting and waiting != hashlib.sha256(data).hexdigest():
        raise HTTPException(409, "A new version is already waiting. Approve or delete it first.")
    return await _store(request, response, owner_id, filename, data, replaces=current)


@router.post("/process", status_code=202)
async def process_uploads(request: Request, owner_id: OwnerId) -> None:
    """Start reading whatever is waiting. Nothing is processed until this is asked."""
    request.app.state.process_uploads.set()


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


async def remove_document(session, storage, owner_id: uuid.UUID, document_id: uuid.UUID) -> bool:
    """Delete a document and any new version waiting for it. False if not found.

    Run it inside an owner_session.
    """
    found = (
        await session.execute(
            select(Document.id, Document.version, Document.filename)
            .where(
                Document.owner_id == owner_id,
                or_(Document.id == document_id, Document.replaces_id == document_id),
            )
            # Locked, so a job that is just finishing can't add anything afterwards.
            .with_for_update()
        )
    ).all()
    if not found:
        return False
    for found_id, _, _ in found:
        await separate_all_in(session, owner_id, found_id)
    # The database removes the waiting version, jobs, facts, links and chunks.
    await session.execute(
        delete(Document).where(Document.owner_id == owner_id, Document.id == document_id)
    )
    # Deleted before the transaction commits: if this fails, the rows stay and
    # can be deleted again, and no file is left without one.
    for found_id, version, filename in found:
        file = FileRef.for_upload(owner_id, found_id, version, filename)
        await asyncio.to_thread(storage.delete, file)
    return True


@router.delete("/{document_id}", status_code=204)
async def delete_document(request: Request, document_id: uuid.UUID, owner_id: OwnerId) -> None:
    """Remove a document, its files, and everything taken from it."""
    async with owner_session(request.app.state.sessions, owner_id) as session:
        storage = request.app.state.storage
        # The same answer for a missing document and another owner's document.
        if not await remove_document(session, storage, owner_id, document_id):
            raise HTTPException(404, "Document not found.")
