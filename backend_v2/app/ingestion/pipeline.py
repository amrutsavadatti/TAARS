"""What happens to one document. It knows nothing about queues or processes."""

import logging
import uuid
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Job:
    id: uuid.UUID
    owner_id: uuid.UUID
    document_id: uuid.UUID
    attempts: int


class PermanentError(Exception):
    """A failure that retrying can't fix. The message is shown to the owner."""


async def process_document(job: Job) -> None:
    """Placeholder: parsing and the later steps are added from task 1.8."""
    logger.info("No processing steps yet for document %s", job.document_id)
