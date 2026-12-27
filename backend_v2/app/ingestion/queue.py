"""The ingestion queue. This is the only code that touches ingestion_jobs.

A job goes queued -> running -> done. A failed attempt puts it back to queued,
until the attempts are used up and it becomes failed.
"""

import uuid
from datetime import timedelta
from typing import NamedTuple

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ingestion.pipeline import Job
from app.storage.db import owner_session
from app.storage.models import IngestionJob

MAX_ATTEMPTS = 3

Sessions = async_sessionmaker[AsyncSession]


class JobStatus(NamedTuple):
    status: str
    error: str | None


def enqueue(session: AsyncSession, owner_id: uuid.UUID, document_id: uuid.UUID) -> None:
    """Add a queued job. It is saved when the caller's transaction commits."""
    session.add(IngestionJob(owner_id=owner_id, document_id=document_id))


async def statuses(session: AsyncSession, owner_id: uuid.UUID) -> dict[uuid.UUID, JobStatus]:
    """The status of each document's newest job."""
    rows = await session.execute(
        select(IngestionJob.document_id, IngestionJob.status, IngestionJob.error)
        .where(IngestionJob.owner_id == owner_id)
        .order_by(IngestionJob.created_at)
    )
    return {document_id: JobStatus(status, error) for document_id, status, error in rows}


async def claim_next(sessions: Sessions) -> Job | None:
    """Take the oldest job that is ready, in a transaction that commits at once."""
    async with sessions.begin() as session:
        result = await session.execute(text("SELECT * FROM public.claim_next_job()"))
        row = result.one_or_none()
    return Job(**row._mapping) if row else None


async def requeue_interrupted(sessions: Sessions) -> None:
    """Put jobs left running back in the queue. Only safe while nothing is running."""
    async with sessions.begin() as session:
        await session.execute(
            text("SELECT public.requeue_interrupted_jobs(:max_attempts)"),
            {"max_attempts": MAX_ATTEMPTS},
        )


async def complete(sessions: Sessions, job: Job) -> None:
    await _finish(sessions, job, status="done", error=None)


async def fail(
    sessions: Sessions, job: Job, reason: str, *, permanent: bool, retry_seconds: float
) -> float:
    """Queue another attempt, or mark the job failed if there is no point.

    Returns the seconds until the next attempt, or 0 if there won't be one.
    """
    if permanent or job.attempts >= MAX_ATTEMPTS:
        await _finish(sessions, job, status="failed", error=reason)
        return 0
    else:
        # Wait longer after each attempt, in case the cause is temporary.
        delay = timedelta(seconds=retry_seconds * job.attempts)
        await _finish(sessions, job, status="queued", error=None, run_after=func.now() + delay)
        return delay.total_seconds()


async def _finish(sessions: Sessions, job: Job, **values) -> None:
    async with owner_session(sessions, job.owner_id) as session:
        await session.execute(
            update(IngestionJob)
            .where(IngestionJob.id == job.id, IngestionJob.owner_id == job.owner_id)
            .values(**values)
        )
