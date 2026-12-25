"""The loop that works through the queue, one job at a time.

It must be the only one running: it treats any job marked running as abandoned.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.ingestion import queue
from app.ingestion.errors import PermanentError
from app.ingestion.pipeline import Job

logger = logging.getLogger(__name__)

Process = Callable[[Job], Awaitable[None]]


async def run_next(sessions: queue.Sessions, process: Process, retry_seconds: float) -> bool:
    """Process one job. Returns False if none was ready."""
    job = await queue.claim_next(sessions)
    if job is None:
        return False

    try:
        await process(job)
    except Exception as error:
        logger.exception("Job %s failed on attempt %s", job.id, job.attempts)
        permanent = isinstance(error, PermanentError)
        # Other errors may hold internal details, so the owner gets a plain message.
        reason = str(error) if permanent else "Processing failed unexpectedly."
        await queue.fail(
            sessions, job, reason, permanent=permanent, retry_seconds=retry_seconds
        )
    else:
        await queue.complete(sessions, job)
    return True


async def run_forever(
    sessions: queue.Sessions, process: Process, *, poll_seconds: float, retry_seconds: float
) -> None:
    # True at startup, and again after an error such as a lost database
    # connection, when a job may have been left marked running.
    recover = True
    while True:
        try:
            if recover:
                await queue.requeue_interrupted(sessions)
                recover = False
            if await run_next(sessions, process, retry_seconds):
                continue  # look for the next one straight away
        except Exception:
            logger.exception("The job runner hit an error and will try again")
            recover = True
        await asyncio.sleep(poll_seconds)
