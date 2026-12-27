"""Works through the queue, one job at a time, when the owner asks for it.

Nothing checks the database while it waits, so an idle server does no work. It
must be the only runner: it treats any job marked running as abandoned.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.ingestion import queue
from app.ingestion.errors import PermanentError
from app.ingestion.pipeline import Job

logger = logging.getLogger(__name__)

Process = Callable[[Job], Awaitable[None]]


async def run_next(sessions: queue.Sessions, process: Process, retry_seconds: float) -> float | None:
    """Process one job. None if none was ready, else how long until it is tried again."""
    job = await queue.claim_next(sessions)
    if job is None:
        return None

    try:
        await process(job)
    except Exception as error:
        logger.exception("Job %s failed on attempt %s", job.id, job.attempts)
        permanent = isinstance(error, PermanentError)
        # Other errors may hold internal details, so the owner gets a plain message.
        reason = str(error) if permanent else "Processing failed unexpectedly."
        return await queue.fail(
            sessions, job, reason, permanent=permanent, retry_seconds=retry_seconds
        )
    await queue.complete(sessions, job)
    return 0


async def drain(sessions: queue.Sessions, process: Process, retry_seconds: float) -> None:
    """Work until nothing is left, waiting for any retries."""
    while True:
        retry_in = 0.0
        while (delay := await run_next(sessions, process, retry_seconds)) is not None:
            retry_in = max(retry_in, delay)
        if not retry_in:
            return
        await asyncio.sleep(retry_in)


async def run_when_asked(
    sessions: queue.Sessions, process: Process, asked: asyncio.Event, *, retry_seconds: float
) -> None:
    while True:
        await asked.wait()
        asked.clear()
        try:
            # A restart or a lost connection can leave a job marked running.
            await queue.requeue_interrupted(sessions)
            await drain(sessions, process, retry_seconds)
        except Exception:
            logger.exception("The job runner hit an error. It tries again when next asked")
