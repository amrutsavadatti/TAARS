"""Hellos and questions about the assistant. Every person here is made up."""

import asyncio

import pytest

from app.graph import nodes
from app.graph.state import QuestionPart
from app.storage.db import create_engine, create_session_factory, owner_session
from app.storage.models import Message
from tests.conftest import APP_URL, key, make_owner
from tests.test_chat import ask, read
from tests.test_similar import client  # noqa: F401  (client is a fixture)

HELLO = (
    "Hi! I'm an AI assistant for Maya Example's career. Ask me about her experience, projects "
    "or skills, the match with a role you have in mind, or how to get in touch."
)


def say(client, owner, monkeypatch, *scopes):
    async def split(question, history, llm):
        return [QuestionPart(question, scope) for scope in scopes]

    monkeypatch.setattr(nodes, "split_into_parts", split)
    return read(ask(client, owner, "hey"))


@pytest.fixture
def owner(client):
    owner = make_owner("Maya Example")
    fields = {"pronouns": {"value": "she/her", "share": True}}
    client.put("/api/v1/profile", json={"fields": fields}, headers=key(owner))
    return owner


def test_a_hello_gets_a_fixed_reply_with_no_label(client, owner, monkeypatch):
    events, answer = say(client, owner, monkeypatch, "greeting")

    assert answer == HELLO
    assert [name for name, _ in events if name != "message"] == []


def test_thanks_is_answered_as_thanks(client, owner, monkeypatch):
    _, answer = say(client, owner, monkeypatch, "thanks")

    assert answer == "You're welcome. Ask me anything else about Maya Example."


def test_a_hello_is_not_saved_as_a_question(client, owner, monkeypatch):
    say(client, owner, monkeypatch, "greeting")

    async def count():
        engine = create_engine(APP_URL)
        async with owner_session(create_session_factory(engine), owner.owner_id) as session:
            found = (await session.execute(Message.__table__.select())).all()
        await engine.dispose()
        return len(found)

    assert asyncio.run(count()) == 0


def test_a_hello_beside_a_refused_question_is_left_unremarked(client, owner, monkeypatch):
    _, answer = say(client, owner, monkeypatch, "greeting", "protected")

    assert answer == "I don't answer questions about personal matters such as health, age or family."
