"""Hybrid search over made-up chunks.

Each chunk's vector is chosen, so how close it is to the question is known.
"""

import asyncio
import uuid
from datetime import UTC, datetime

import pytest

from app.retrieval import debug
from app.retrieval.hybrid import CANDIDATES, hybrid_search
from app.storage.db import create_engine, create_session_factory, owner_session
from app.storage.models import EMBEDDING_DIMENSIONS, Document, StoredChunk
from tests.conftest import APP_URL, make_owner


def vector(closeness: float) -> list[float]:
    """A vector whose similarity to the question's vector rises with closeness."""
    return [closeness, 1 - closeness] + [0.0] * (EMBEDDING_DIMENSIONS - 2)


class Embedder:
    def __init__(self) -> None:
        self.texts: list[str] = []

    async def embed(self, texts):
        self.texts += texts
        return [vector(1.0) for _ in texts]


def run(scenario):
    async def wrapper():
        engine = create_engine(APP_URL)
        try:
            return await scenario(create_session_factory(engine))
        finally:
            await engine.dispose()

    return asyncio.run(wrapper())


def add_document(owner, *chunks, approved=True) -> None:
    """Each chunk is (text, closeness), or (text, closeness, excluded)."""
    document_id = uuid.uuid4()

    async def scenario(sessions):
        async with owner_session(sessions, owner.owner_id) as session:
            session.add(
                Document(
                    id=document_id, owner_id=owner.owner_id, filename="n.md",
                    content_hash=str(document_id), size_bytes=1,
                    approved_at=datetime.now(UTC) if approved else None,
                )
            )
            await session.flush()
            for position, (content, closeness, *excluded) in enumerate(chunks):
                session.add(
                    StoredChunk(
                        owner_id=owner.owner_id, document_id=document_id, position=position,
                        context="Notes: n", content=content, first_block=position,
                        last_block=position, embedding=vector(closeness),
                        excluded=bool(excluded and excluded[0]),
                    )
                )

    run(scenario)


def search(owner, question, embedder=None):
    return run(
        lambda sessions: hybrid_search(
            sessions, embedder or Embedder(), owner.owner_id, question
        )
    )


def found(owner, question) -> list[tuple]:
    return [
        (r.chunk.content, r.vector_rank, r.keyword_rank) for r in search(owner, question)
    ]


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


def test_a_chunk_both_searches_find_comes_first(owner):
    add_document(
        owner,
        ("Cooked dinner for the team.", 0.9),
        ("Built a queue with PostgreSQL.", 0.5),
        ("Planted a garden.", 0.1),
    )

    results = search(owner, "Which database is PostgreSQL?")

    assert [(r.chunk.content, r.vector_rank, r.keyword_rank) for r in results] == [
        ("Built a queue with PostgreSQL.", 2, 1),
        ("Cooked dinner for the team.", 1, None),
        ("Planted a garden.", 3, None),
    ]
    assert results[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert results[1].score == pytest.approx(1 / 61)


def test_a_question_matches_on_any_of_its_words(owner):
    add_document(owner, ("Deployed services on Kubernetes.", 0.5))

    ((_, _, keyword_rank),) = found(owner, "Have they ever deployed anything with Terraform?")

    assert keyword_rank == 1


def test_words_are_matched_by_their_stem(owner):
    add_document(owner, ("Managing queues.", 0.5), ("Gardening.", 0.4))

    assert [k for _, _, k in found(owner, "managed a queue")] == [1, None]


def test_a_question_of_common_words_still_searches_by_meaning(owner):
    add_document(owner, ("Built a queue.", 0.5))

    assert found(owner, "and what about it?") == [("Built a queue.", 1, None)]


def test_an_exact_name_is_found_even_when_meaning_ranks_it_far_down(owner):
    others = [(f"Made-up note {n}.", 0.9) for n in range(CANDIDATES + 5)]
    add_document(owner, *others, ("Used FastAPI.", 0.0))

    results = found(owner, "FastAPI")

    assert len(results) == CANDIDATES + 1
    assert ("Used FastAPI.", None, 1) in results


def test_only_live_chunks_are_searched(owner):
    add_document(owner, ("Python, approved.", 0.1), ("Python, excluded.", 0.9, True))
    add_document(owner, ("Python, not approved.", 0.9), approved=False)

    assert found(owner, "Python") == [("Python, approved.", 1, 1)]


def test_each_owner_searches_only_their_own_chunks(owner):
    sam = make_owner("Sam Example")
    add_document(owner, ("Maya wrote Python.", 0.5))
    add_document(sam, ("Sam wrote Python.", 0.9))

    assert found(owner, "Python") == [("Maya wrote Python.", 1, 1)]
    assert found(sam, "Python") == [("Sam wrote Python.", 1, 1)]


def test_a_blank_question_is_not_embedded(owner):
    embedder = Embedder()

    assert search(owner, "   ", embedder) == []
    assert embedder.texts == []


@pytest.fixture
def command(monkeypatch):
    class Settings:
        app_database_url = APP_URL

    monkeypatch.setattr(debug, "Settings", Settings)
    monkeypatch.setattr(debug, "create_embedder", lambda settings: Embedder())
    return lambda key, question: asyncio.run(debug.search(key, question))


def test_the_command_shows_both_ranks(owner, command):
    add_document(owner, ("Cooked dinner.", 0.9), ("Used PostgreSQL.", 0.5))

    lines = command(owner.owner_key, "PostgreSQL").splitlines()

    assert lines[0].split() == ["#", "score", "meaning", "keyword", "chunk"]
    assert lines[1].split()[:4] == ["1", "0.0325", "2", "1"]
    assert lines[2].strip() == "Used PostgreSQL."
    assert lines[3].split()[:4] == ["2", "0.0164", "1", "-"]


@pytest.mark.parametrize("which", ["chat_key", "wrong"])
def test_the_command_needs_an_owner_key(owner, command, which):
    key = owner.chat_key if which == "chat_key" else "wrong"

    assert command(key, "Python") == "That isn't an owner key."
