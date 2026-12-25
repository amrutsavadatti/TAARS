"""Hybrid search: by meaning and by keyword, merged by rank.

Vector search handles paraphrases. Keyword search handles exact names such as
"FastAPI". Both look only at the owner's live chunks.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import cast, func, literal
from sqlalchemy.dialects.postgresql import REGCONFIG, TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.embeddings import Embedder
from app.storage.db import owner_session
from app.storage.live import live_chunks
from app.storage.models import StoredChunk

# How many results each search contributes before they are merged.
CANDIDATES = 30
# The usual constant in Reciprocal Rank Fusion. It stops the top places dominating.
RANK_OFFSET = 60


@dataclass(frozen=True)
class SearchResult:
    chunk: StoredChunk
    score: float
    vector_rank: int | None  # 1 is best. None if that search didn't find it.
    keyword_rank: int | None


def _any_word(question: str):
    """A keyword query that matches any of the question's words, not all of them.

    plainto_tsquery drops words such as "the" and reduces the rest to their
    stems, then joins them with "&". Those are changed to "|".
    """
    all_words = func.plainto_tsquery(cast(literal("english"), REGCONFIG), question)
    return cast(func.replace(cast(all_words, StoredChunk.content.type), " & ", " | "), TSQUERY)


async def _by_meaning(
    session: AsyncSession, owner_id: uuid.UUID, vector: list[float]
) -> list[StoredChunk]:
    # Exact search: it compares every chunk of this owner, so none are missed.
    query = (
        live_chunks(owner_id)
        .order_by(StoredChunk.embedding.cosine_distance(vector), StoredChunk.id)
        .limit(CANDIDATES)
    )
    return list(await session.scalars(query))


async def _by_keyword(
    session: AsyncSession, owner_id: uuid.UUID, question: str
) -> list[StoredChunk]:
    words = _any_word(question)
    query = (
        live_chunks(owner_id)
        .where(StoredChunk.search.op("@@")(words))
        .order_by(func.ts_rank_cd(StoredChunk.search, words).desc(), StoredChunk.id)
        .limit(CANDIDATES)
    )
    return list(await session.scalars(query))


def merge(by_meaning: list[StoredChunk], by_keyword: list[StoredChunk]) -> list[SearchResult]:
    """Reciprocal Rank Fusion: each list adds 1 / (60 + rank) to a chunk's score.

    Only ranks are used, because the two searches' scores can't be compared.
    """
    chunks = {chunk.id: chunk for chunk in [*by_meaning, *by_keyword]}
    vector_ranks = {chunk.id: rank for rank, chunk in enumerate(by_meaning, 1)}
    keyword_ranks = {chunk.id: rank for rank, chunk in enumerate(by_keyword, 1)}

    results = []
    for chunk_id, chunk in chunks.items():
        ranks = (vector_ranks.get(chunk_id), keyword_ranks.get(chunk_id))
        score = sum(1 / (RANK_OFFSET + rank) for rank in ranks if rank)
        results.append(SearchResult(chunk, score, *ranks))
    # An exact tie goes to the better match by meaning.
    return sorted(results, key=lambda r: (-r.score, r.vector_rank or CANDIDATES + 1, str(r.chunk.id)))


async def hybrid_search(
    sessions: async_sessionmaker[AsyncSession],
    embedder: Embedder,
    owner_id: uuid.UUID,
    question: str,
) -> list[SearchResult]:
    """The owner's live chunks that best match, best first.

    owner_id must come from the API key, never from a request field or the model.
    """
    if not question.strip():
        return []
    # Embedded first, so no transaction is open while waiting.
    (vector,) = await embedder.embed([question])
    async with owner_session(sessions, owner_id) as session:
        by_meaning = await _by_meaning(session, owner_id, vector)
        by_keyword = await _by_keyword(session, owner_id, question)
    return merge(by_meaning, by_keyword)
