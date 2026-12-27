"""Remove private details from documents that are already stored.

Uploads are cleaned as they arrive. Run this for older ones, or after the
removal rules improve:

    uv run python -m app.ingestion.reclean            # only says what would go
    uv run python -m app.ingestion.reclean --apply
"""

import asyncio
import sys
import uuid

from sqlalchemy import select, update

from app.config import Settings
from app.embeddings import Embedder, create_embedder
from app.ingestion.private import scrub
from app.llm import LLMClient, create_llm
from app.storage.db import create_engine, create_session_factory, owner_session
from app.storage.models import Document, Fact, Owner, StoredChunk


async def _reclean_document(
    sessions, llm: LLMClient, embedder: Embedder, document: Document, *, apply: bool
) -> list[dict]:
    """What was, or would be, removed from one document: category and place."""
    async with owner_session(sessions, document.owner_id) as session:
        chunks = await session.scalars(
            select(StoredChunk)
            .where(StoredChunk.document_id == document.id)
            .order_by(StoredChunk.position)
        )
        facts = await session.scalars(select(Fact).where(Fact.document_id == document.id))
        fields = [(chunk, "content") for chunk in chunks]
        fields += [
            (fact, name)
            for fact in facts
            for name in ("summary", "source_text")
            if getattr(fact, name)
        ]

    texts, removals = await scrub(llm, [getattr(row, name) for row, name in fields])
    places = {}
    for removal in removals:
        row, name = fields[removal.text_number]
        place = row.context.split(" > ")[-1] if name == "content" else row.title
        places[removal.category, place[:100]] = {"category": removal.category, "place": place[:100]}
    removed = list(places.values())
    if not removed or not apply:
        return removed

    changed = [
        (row, name, text)
        for (row, name), text in zip(fields, texts, strict=True)
        if text != getattr(row, name)
    ]
    # A changed passage needs a new vector. Embedded before the transaction opens.
    passages = [(row, text) for row, name, text in changed if name == "content"]
    vectors = []
    if passages:
        vectors = await embedder.embed([f"{row.context}\n{text}" for row, text in passages])

    async with owner_session(sessions, document.owner_id) as session:
        for (row, text), vector in zip(passages, vectors, strict=True):
            await session.execute(
                update(StoredChunk)
                .where(StoredChunk.id == row.id)
                .values(content=text, embedding=vector)
            )
        for row, name, text in changed:
            if name != "content":
                await session.execute(update(Fact).where(Fact.id == row.id).values({name: text}))
        await session.execute(
            update(Document)
            .where(Document.id == document.id)
            .values(removed=document.removed + removed)
        )
    return removed


async def clean_stored(
    sessions, llm: LLMClient, embedder: Embedder, owner_id: uuid.UUID, *, apply: bool
) -> list[str]:
    """One line for each removal from one owner's documents."""
    async with owner_session(sessions, owner_id) as session:
        documents = list(
            await session.scalars(select(Document).where(Document.owner_id == owner_id))
        )
    report = []
    for document in documents:
        removed = await _reclean_document(sessions, llm, embedder, document, apply=apply)
        report += [f"{document.filename}: {r['category']} under '{r['place']}'" for r in removed]
    return report


async def _main(apply: bool) -> None:
    settings = Settings()
    admin = create_engine(settings.admin_database_url)  # only the admin may list owners
    app = create_engine(settings.app_database_url)
    llm, embedder = create_llm(settings), create_embedder(settings)
    try:
        async with create_session_factory(admin)() as session:
            owners = (await session.execute(select(Owner.id, Owner.name))).all()
        for owner_id, name in owners:
            found = await clean_stored(
                create_session_factory(app), llm, embedder, owner_id, apply=apply
            )
            print(f"{name}: {len(found)} {'removed' if apply else 'to remove'}")
            for line in found:
                print(f"  {line}")
    finally:
        await admin.dispose()
        await app.dispose()


if __name__ == "__main__":
    asyncio.run(_main("--apply" in sys.argv))
