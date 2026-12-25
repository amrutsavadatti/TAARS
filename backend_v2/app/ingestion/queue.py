"""The ingestion queue. This is the only code that touches ingestion_jobs."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.storage.models import IngestionJob


def enqueue(session: AsyncSession, owner_id: uuid.UUID, document_id: uuid.UUID) -> None:
    """Add a queued job. It is saved when the caller's transaction commits."""
    session.add(IngestionJob(owner_id=owner_id, document_id=document_id))


async def statuses(session: AsyncSession, owner_id: uuid.UUID) -> dict[uuid.UUID, str]:
    """The status of each document's newest job."""
    rows = await session.execute(
        select(IngestionJob.document_id, IngestionJob.status)
        .where(IngestionJob.owner_id == owner_id)
        .order_by(IngestionJob.created_at)
    )
    return {document_id: status for document_id, status in rows}
