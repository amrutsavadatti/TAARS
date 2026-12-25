"""Row-level security. The queries here deliberately have no owner filter."""

import asyncio
import uuid
from typing import NamedTuple

import pytest
from sqlalchemy import create_engine, delete, select, text, update
from sqlalchemy.exc import IntegrityError, InvalidRequestError, ProgrammingError
from sqlalchemy.ext.asyncio import create_async_engine

from app.storage.db import create_session_factory, owner_session
from app.storage.models import EMBEDDING_DIMENSIONS, Document, Fact, Link, StoredChunk
from tests.conftest import ADMIN_URL, APP_URL, make_owner


class Owners(NamedTuple):
    maya: uuid.UUID
    sam: uuid.UUID


def run(scenario):
    """Run an async scenario as the app role, on a pool of exactly one connection."""

    async def main():
        engine = create_async_engine(APP_URL, pool_size=1, max_overflow=0)
        try:
            return await scenario(create_session_factory(engine))
        finally:
            await engine.dispose()

    return asyncio.run(main())


async def filenames(session) -> list[str]:
    return list(await session.scalars(select(Document.filename).order_by(Document.filename)))


def new_document(owner_id: uuid.UUID, filename: str) -> Document:
    return Document(owner_id=owner_id, filename=filename, content_hash=filename, size_bytes=1)


def all_rows(owners: Owners) -> set[tuple[uuid.UUID, str]]:
    """What is really stored for these owners, read past row-level security."""
    engine = create_engine(ADMIN_URL)
    with engine.connect() as connection:
        rows = connection.execute(
            select(Document.owner_id, Document.filename).where(Document.owner_id.in_(owners))
        )
        found = {tuple(row) for row in rows}
    engine.dispose()
    return found


@pytest.fixture
def owners(migrated_db) -> Owners:
    """Two new owners with one document each."""
    ids = Owners(make_owner("Maya Example").owner_id, make_owner("Sam Example").owner_id)

    async def add_documents(sessions):
        for owner_id, filename in ((ids.maya, "maya.md"), (ids.sam, "sam.md")):
            async with owner_session(sessions, owner_id) as session:
                session.add(new_document(owner_id, filename))

    run(add_documents)
    return ids


def test_each_owner_sees_only_their_own_rows(owners):
    async def scenario(sessions):
        async with owner_session(sessions, owners.maya) as session:
            assert await filenames(session) == ["maya.md"]
        async with owner_session(sessions, owners.sam) as session:
            assert await filenames(session) == ["sam.md"]

    run(scenario)


def test_another_owners_row_cannot_be_fetched_by_id(owners):
    async def scenario(sessions):
        async with owner_session(sessions, owners.sam) as session:
            sams_id = await session.scalar(select(Document.id))
        async with owner_session(sessions, owners.maya) as session:
            assert await session.get(Document, sams_id) is None

    run(scenario)


def test_update_without_a_filter_changes_only_own_rows(owners):
    async def scenario(sessions):
        async with owner_session(sessions, owners.maya) as session:
            await session.execute(update(Document).values(filename="changed.md"))

    run(scenario)

    assert all_rows(owners) == {(owners.maya, "changed.md"), (owners.sam, "sam.md")}


def test_delete_without_a_filter_removes_only_own_rows(owners):
    async def scenario(sessions):
        async with owner_session(sessions, owners.maya) as session:
            await session.execute(delete(Document))

    run(scenario)

    assert all_rows(owners) == {(owners.sam, "sam.md")}


def test_a_row_cannot_be_written_for_another_owner(owners):
    async def insert_as_sam(sessions):
        async with owner_session(sessions, owners.maya) as session:
            session.add(new_document(owners.sam, "planted.md"))

    async def give_to_sam(sessions):
        async with owner_session(sessions, owners.maya) as session:
            await session.execute(update(Document).values(owner_id=owners.sam))

    for scenario in (insert_as_sam, give_to_sam):
        with pytest.raises(ProgrammingError, match="row-level security"):
            run(scenario)

    assert all_rows(owners) == {(owners.maya, "maya.md"), (owners.sam, "sam.md")}


def test_without_an_owner_nothing_is_visible_or_writable(owners):
    async def read(sessions):
        async with sessions() as session:
            assert await filenames(session) == []

    async def write(sessions):
        async with sessions.begin() as session:
            session.add(new_document(owners.maya, "no-owner.md"))

    run(read)
    with pytest.raises(ProgrammingError, match="row-level security"):
        run(write)


def test_the_owner_does_not_stay_on_a_pooled_connection(owners):
    async def scenario(sessions):
        connection_id = text("SELECT pg_backend_pid()")
        async with owner_session(sessions, owners.maya) as session:
            first = await session.scalar(connection_id)
        async with sessions() as session:
            assert await session.scalar(connection_id) == first  # same connection
            assert await filenames(session) == []

    run(scenario)


def test_owners_working_at_the_same_time_do_not_mix(owners):
    async def main():
        engine = create_async_engine(APP_URL, pool_size=2)
        sessions = create_session_factory(engine)

        async def read_repeatedly(owner_id):
            seen = set()
            for _ in range(20):
                async with owner_session(sessions, owner_id) as session:
                    seen.update(await filenames(session))
            return seen

        results = await asyncio.gather(
            read_repeatedly(owners.maya), read_repeatedly(owners.sam)
        )
        await engine.dispose()
        return results

    assert asyncio.run(main()) == [{"maya.md"}, {"sam.md"}]


def test_an_error_rolls_the_transaction_back(owners):
    async def scenario(sessions):
        async with owner_session(sessions, owners.maya) as session:
            session.add(new_document(owners.maya, "half-done.md"))
            await session.flush()
            raise RuntimeError("something failed")

    with pytest.raises(RuntimeError):
        run(scenario)

    assert (owners.maya, "half-done.md") not in all_rows(owners)


def test_committing_inside_the_block_is_refused(owners):
    async def scenario(sessions):
        async with owner_session(sessions, owners.maya) as session:
            await session.commit()  # this would drop the owner setting
            await filenames(session)

    with pytest.raises(InvalidRequestError):
        run(scenario)


def test_every_table_has_row_level_security(migrated_db):
    # Catches a new table that was added without it.
    engine = create_engine(ADMIN_URL)
    with engine.connect() as connection:
        unprotected = connection.execute(
            text(
                "SELECT relname FROM pg_class "
                "WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p') "
                "AND NOT relrowsecurity AND relname <> 'alembic_version'"
            )
        ).scalars().all()
    engine.dispose()

    assert unprotected == []


def test_app_role_cannot_truncate(migrated_db):
    engine = create_engine(APP_URL)
    with engine.connect() as connection, pytest.raises(ProgrammingError, match="permission denied"):
        connection.execute(text("TRUNCATE documents"))
    engine.dispose()


def new_fact(owner_id: uuid.UUID, document_id: uuid.UUID) -> Fact:
    return Fact(
        id=uuid.uuid4(), owner_id=owner_id, document_id=document_id, kind="skill",
        title="Python", is_current=False, skills=[], source_block=0, source_text="Python",
    )


def new_link(owner_id: uuid.UUID, document_id: uuid.UUID, fact_id=None) -> Link:
    return Link(
        owner_id=owner_id, document_id=document_id, fact_id=fact_id,
        url="https://example.com", text="demo", source_block=0,
    )


def test_facts_and_links_are_private_to_their_owner(owners):
    async def scenario(sessions):
        async with owner_session(sessions, owners.sam) as session:
            document_id = await session.scalar(select(Document.id))
            fact = new_fact(owners.sam, document_id)
            session.add(fact)
            await session.flush()
            session.add(new_link(owners.sam, document_id, fact.id))
        async with owner_session(sessions, owners.maya) as session:
            assert list(await session.scalars(select(Fact))) == []
            assert list(await session.scalars(select(Link))) == []

    run(scenario)


def test_a_fact_or_link_cannot_point_at_another_owners_rows(owners):
    async def sams_ids(sessions):
        async with owner_session(sessions, owners.sam) as session:
            document_id = await session.scalar(select(Document.id))
            fact = new_fact(owners.sam, document_id)
            session.add(fact)
        return document_id, fact.id

    sams_document, sams_fact = run(sams_ids)

    # Written as Maya, so row-level security allows the row itself.
    async def fact_on_sams_document(sessions):
        async with owner_session(sessions, owners.maya) as session:
            session.add(new_fact(owners.maya, sams_document))

    async def link_to_sams_fact(sessions):
        async with owner_session(sessions, owners.maya) as session:
            document_id = await session.scalar(select(Document.id))
            session.add(new_link(owners.maya, document_id, sams_fact))

    for scenario in (fact_on_sams_document, link_to_sams_fact):
        with pytest.raises(IntegrityError, match="foreign key"):
            run(scenario)


def new_chunk(owner_id: uuid.UUID, document_id: uuid.UUID) -> StoredChunk:
    return StoredChunk(
        owner_id=owner_id, document_id=document_id, position=0, context="Notes: n",
        content="Python", first_block=0, last_block=0,
        embedding=[1.0] * EMBEDDING_DIMENSIONS,
    )


def test_chunks_are_private_to_their_owner(owners):
    async def scenario(sessions):
        async with owner_session(sessions, owners.sam) as session:
            document_id = await session.scalar(select(Document.id))
            session.add(new_chunk(owners.sam, document_id))
        async with owner_session(sessions, owners.maya) as session:
            assert list(await session.scalars(select(StoredChunk))) == []
            # Nor can one be attached to another owner's document.
            planted = new_chunk(owners.maya, document_id)
            planted.position = 1  # a free position, so only the ownership check can fail
            session.add(planted)

    with pytest.raises(IntegrityError, match="foreign key"):
        run(scenario)
