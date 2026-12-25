"""What visitors may see: content of approved documents that isn't excluded.

Every search and lookup for visitors must start from these queries.
"""

import uuid

from sqlalchemy import Select, and_, exists, not_, or_, select
from sqlalchemy.orm import aliased

from app.storage.models import Document, Fact, Link, StoredChunk


def _approved(model, owner_id: uuid.UUID) -> Select:
    return (
        select(model)
        .join(Document, and_(Document.id == model.document_id, Document.owner_id == owner_id))
        .where(model.owner_id == owner_id, Document.approved_at.is_not(None), not_(model.excluded))
    )


def _in_an_excluded_chunk(model):
    """Whether the block a fact or link came from is in text the owner excluded."""
    chunk, earlier = aliased(StoredChunk), aliased(StoredChunk)
    holds_it = and_(chunk.first_block <= model.source_block, model.source_block <= chunk.last_block)
    # A heading is in no chunk's range: it belongs to the first chunk after it.
    comes_next = and_(
        chunk.last_block >= model.source_block,
        # correlate() ties this to the outer rows. Without it the query would
        # compare against every fact in the table, not this one.
        ~exists()
        .where(
            earlier.document_id == chunk.document_id,
            earlier.last_block >= model.source_block,
            earlier.position < chunk.position,
        )
        .correlate(chunk, model),
    )
    return (
        exists()
        .where(chunk.document_id == model.document_id, chunk.excluded, or_(holds_it, comes_next))
        .correlate(model)
    )


def live_chunks(owner_id: uuid.UUID) -> Select:
    return _approved(StoredChunk, owner_id)


def live_facts(owner_id: uuid.UUID) -> Select:
    return _approved(Fact, owner_id).where(~_in_an_excluded_chunk(Fact))


def live_links(owner_id: uuid.UUID) -> Select:
    excluded_fact = exists().where(Fact.id == Link.fact_id, Fact.excluded)
    return _approved(Link, owner_id).where(~_in_an_excluded_chunk(Link), ~excluded_fact)
