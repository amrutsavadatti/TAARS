"""What happens to one document. It knows nothing about queues or processes.

Each step replaces its own earlier output, so running a job again is safe.
"""

import asyncio
import uuid
from dataclasses import asdict, dataclass

from sqlalchemy import delete, select, update

from app.embeddings import Embedder
from app.ingestion.chunk import Chunk, chunk_document
from app.ingestion.classify import classify
from app.ingestion.errors import PermanentError
from app.ingestion.extract import Extracted, extract
from app.ingestion.parse import parse_file
from app.ingestion.private import scrub_blocks
from app.llm import LLMClient
from app.storage.db import owner_session
from app.storage.files import FileRef, FileStorage
from app.storage.models import Document, Fact, Link, StoredChunk


@dataclass(frozen=True)
class Job:
    id: uuid.UUID
    owner_id: uuid.UUID
    document_id: uuid.UUID
    attempts: int


def _read(storage: FileStorage, file: FileRef) -> bytes:
    with storage.open(file) as source:
        return source.read()


async def _save(
    session, job: Job, found: Extracted, chunks: list[Chunk], vectors: list[list[float]]
) -> None:
    """Replace this document's facts, links and chunks."""
    for model in (Link, Fact, StoredChunk):
        await session.execute(
            delete(model).where(
                model.owner_id == job.owner_id, model.document_id == job.document_id
            )
        )
    mine = {"owner_id": job.owner_id, "document_id": job.document_id}
    facts = [Fact(id=uuid.uuid4(), **mine, **asdict(fact)) for fact in found.facts]
    session.add_all(facts)
    await session.flush()  # links refer to facts
    for link in found.links:
        values = asdict(link)
        at = values.pop("fact")
        session.add(Link(**mine, **values, fact_id=None if at is None else facts[at].id))
    session.add_all(
        StoredChunk(
            **mine,
            position=position,
            context=chunk.context,
            content=chunk.text,
            page=chunk.page,
            first_block=chunk.first_block,
            last_block=chunk.last_block,
            embedding=vector,
        )
        for position, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
    )


async def process_document(
    job: Job, sessions, storage: FileStorage, llm: LLMClient, embedder: Embedder
) -> None:
    """Parse, remove private details, classify, extract and index. The owner reviews it after."""
    this_document = (Document.owner_id == job.owner_id, Document.id == job.document_id)

    async with owner_session(sessions, job.owner_id) as session:
        row = (
            await session.execute(
                select(Document.filename, Document.version).where(*this_document)
            )
        ).one_or_none()
    if row is None:
        return  # deleted since the job was claimed

    filename, version = row
    file = FileRef.for_upload(job.owner_id, job.document_id, version, filename)
    data = await asyncio.to_thread(_read, storage, file)
    blocks = await asyncio.to_thread(parse_file, filename, data)
    if not blocks:
        raise PermanentError("No text was found in this file.")

    # No transaction is open while waiting for the model.
    # First, so nothing below ever stores or indexes what was removed.
    blocks, removed = await scrub_blocks(llm, blocks)
    document_type = await classify(llm, filename, blocks)
    found = await extract(llm, blocks, document_type, filename)
    chunks = chunk_document(blocks, document_type, filename)
    vectors = await embedder.embed([chunk.embedding_text for chunk in chunks])

    async with owner_session(sessions, job.owner_id) as session:
        # New content hasn't been reviewed, so any earlier approval is withdrawn.
        # This also locks the row, so an approval can't slip in between.
        updated = await session.execute(
            update(Document)
            .where(*this_document)
            .values(document_type=document_type, approved_at=None, removed=removed)
        )
        if updated.rowcount == 0:
            return  # deleted while it was being processed
        await _save(session, job, found, chunks, vectors)
