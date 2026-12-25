"""Saving and loading chat turns. All of them are made up."""

import asyncio
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.storage.conversations import RECENT_TURNS, Turn, load_history, save_turn
from app.storage.db import create_engine, create_session_factory, owner_session
from app.storage.models import Conversation, Message
from tests.conftest import APP_URL, make_owner
from tests.test_jobs import admin


def run(scenario):
    async def wrapper():
        engine = create_engine(APP_URL)
        try:
            return await scenario(create_session_factory(engine))
        finally:
            await engine.dispose()

    return asyncio.run(wrapper())


def turn(question, status="SUPPORTED", evidence=()) -> Turn:
    return Turn(question, f"Answer to {question}", status, tuple(evidence))


def save(owner, session_id, *turns) -> None:
    async def scenario(sessions):
        for item in turns:
            await save_turn(sessions, owner.owner_id, session_id, item)

    run(scenario)


def load(owner, session_id, **kwargs) -> list[Turn]:
    return run(lambda sessions: load_history(sessions, owner.owner_id, session_id, **kwargs))


def questions(owner, session_id, **kwargs) -> list[str]:
    return [t.question for t in load(owner, session_id, **kwargs)]


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


def test_recent_turns_load_oldest_first(owner):
    save(owner, "s1", *(turn(f"q{n}") for n in range(RECENT_TURNS + 3)))

    assert questions(owner, "s1") == [f"q{n}" for n in range(3, RECENT_TURNS + 3)]
    assert questions(owner, "s1", limit=2) == ["q7", "q8"]


def test_a_turn_comes_back_as_it_was_saved(owner):
    saved = turn("Do they know Rust?", "UNANSWERABLE", [uuid.uuid4(), uuid.uuid4()])

    save(owner, "s1", saved)

    assert load(owner, "s1") == [saved]


def test_sessions_are_kept_apart(owner):
    save(owner, "s1", turn("first"))
    save(owner, "s2", turn("second"))

    assert (questions(owner, "s1"), questions(owner, "s2")) == (["first"], ["second"])
    assert questions(owner, "unknown") == []


def test_the_same_session_id_is_separate_for_each_owner(owner):
    sam = make_owner("Sam Example")
    save(owner, "shared", turn("for Maya"))
    save(sam, "shared", turn("for Sam"))

    assert questions(owner, "shared") == ["for Maya"]
    assert questions(sam, "shared") == ["for Sam"]


def test_turns_saved_at_the_same_moment_share_one_conversation(owner):
    async def scenario(sessions):
        await asyncio.gather(
            *(save_turn(sessions, owner.owner_id, "s1", turn(f"q{n}")) for n in range(5))
        )

    run(scenario)

    assert sorted(questions(owner, "s1")) == [f"q{n}" for n in range(5)]
    ((count,),) = admin(
        "SELECT count(*) FROM conversations WHERE owner_id = :id", id=owner.owner_id
    )
    assert count == 1


@pytest.mark.parametrize("session_id", ["", "x" * 201])
def test_an_unreasonable_session_id_is_refused(owner, session_id):
    with pytest.raises(ValueError):
        save(owner, session_id, turn("q"))
    with pytest.raises(ValueError):
        load(owner, session_id)


def test_another_owner_cannot_read_or_add_to_a_conversation(owner):
    sam = make_owner("Sam Example")
    save(owner, "s1", turn("private"))
    ((maya_conversation,),) = admin(
        "SELECT id FROM conversations WHERE owner_id = :id", id=owner.owner_id
    )

    async def scenario(sessions):
        async with owner_session(sessions, sam.owner_id) as session:
            # No owner filter: row-level security alone.
            assert list(await session.scalars(select(Conversation))) == []
            assert list(await session.scalars(select(Message))) == []
            session.add(
                Message(
                    owner_id=sam.owner_id, conversation_id=maya_conversation,
                    question="planted", answer="", status="SUPPORTED", evidence=[],
                )
            )

    with pytest.raises(IntegrityError, match="foreign key"):
        run(scenario)
    assert questions(owner, "s1") == ["private"]
