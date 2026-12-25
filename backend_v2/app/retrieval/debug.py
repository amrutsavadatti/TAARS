"""See what a search finds, and how each result ranked.

    uv run python -m app.retrieval.debug OWNER_KEY "Which database did they use?"

It searches only what that owner has approved.
"""

import asyncio
import sys

from app.config import Settings
from app.embeddings import create_embedder
from app.keys import find_key
from app.retrieval.hybrid import SearchResult, hybrid_search
from app.storage.db import create_engine, create_session_factory


def describe(results: list[SearchResult]) -> str:
    if not results:
        return "Nothing found. Only approved documents are searched."
    lines = [" #   score    meaning  keyword  chunk"]
    for place, result in enumerate(results, 1):
        first_line = result.chunk.content.split("\n")[0][:70]
        lines.append(
            f"{place:>2}   {result.score:.4f}  {result.vector_rank or '-':>7}  "
            f"{result.keyword_rank or '-':>7}  {result.chunk.context}"
        )
        lines.append(f"{'':34}{first_line}")
    return "\n".join(lines)


async def search(key: str, question: str) -> str:
    settings = Settings()
    engine = create_engine(settings.app_database_url)
    sessions = create_session_factory(engine)
    try:
        async with sessions() as session:
            found = await find_key(session, key)
        if found is None or found.kind != "owner":
            return "That isn't an owner key."
        embedder = create_embedder(settings)
        results = await hybrid_search(sessions, embedder, found.owner_id, question)
        return describe(results)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit('Usage: python -m app.retrieval.debug OWNER_KEY "question"')
    print(asyncio.run(search(sys.argv[1], sys.argv[2])))
