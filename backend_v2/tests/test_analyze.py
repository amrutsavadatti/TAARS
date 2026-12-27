"""Splitting questions and the scope policy.

A fake model gives the labels, so these check what the model is asked and what
code does with its reply, not how well the real model labels.
"""

import asyncio
import json

import pytest

from app.graph import nodes
from app.graph.analyze import MAX_ANSWER_CHARS, SYSTEM_PROMPT, _Part, split_into_parts
from app.graph.build import graph
from app.graph.compose import DECLINED
from app.graph.state import ChatContext, Finding, QuestionPart, is_researched
from app.storage.conversations import Turn
from app.storage.db import create_engine, create_session_factory
from app.storage.owner_settings import OwnerSettings, load_owner_settings, save_owner_settings
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeEmbedder, FakeLLM


def reply(*parts) -> str:
    """Each part is (text, scope) or (text, scope, type)."""
    return json.dumps(
        {"parts": [{"text": p[0], "scope": p[1], "type": (p[2:] or ["fact"])[0]} for p in parts]}
    )


def split(question, *parts, history=(), raw=None):
    llm = FakeLLM("", raw if raw is not None else reply(*parts))
    return asyncio.run(split_into_parts(question, list(history), llm)), llm


def test_each_part_keeps_its_label_and_order():
    found, _ = split(
        "What did they build, and how long have they used Python?",
        ("What did they build?", "career", "list"),
        ("How long have they used Python?", "career", "duration"),
    )

    assert found == [
        QuestionPart("What did they build?", "career", "list"),
        QuestionPart("How long have they used Python?", "career", "duration"),
    ]


def test_the_model_sees_the_earlier_turns_and_the_message():
    history = [Turn("What is Parcel Tracker?", "x" * 2000, "SUPPORTED", ())]

    _, llm = split("Tell me more about that", ("more", "career"), history=history)

    ((system, user),) = llm.calls
    assert system == SYSTEM_PROMPT
    assert "Visitor: What is Parcel Tracker?" in user
    assert "x" * MAX_ANSWER_CHARS in user and "x" * (MAX_ANSWER_CHARS + 1) not in user
    assert user.endswith("<message>\nTell me more about that\n</message>")


@pytest.mark.parametrize("scope", ["secret", "", None, 3])
def test_a_label_that_cannot_be_read_is_declined(scope):
    (part,), _ = split("q?", raw=json.dumps({"parts": [{"text": "q?", "scope": scope}]}))

    assert part.scope == "unrelated"


@pytest.mark.parametrize("item", [{"scope": "career"}, {"text": "  ", "scope": "career"}, "career"])
def test_a_part_without_text_is_declined(item):
    (part,), _ = split("the question?", raw=json.dumps({"parts": [item]}))

    assert (part.text, part.scope) == ("the question?", "unrelated")


def test_an_unknown_type_becomes_a_plain_fact():
    (part,), _ = split("q?", ("q?", "career", "essay"))

    assert (part.scope, part.type) == ("career", "fact")


def test_no_parts_means_the_message_is_declined():
    found, _ = split("hello", raw='{"parts": []}')

    assert found == [QuestionPart("hello", "unrelated")]


def test_a_blank_message_is_not_sent_to_the_model():
    found, llm = split("   ")

    assert found == [] and llm.calls == []


@pytest.mark.parametrize("raw", ["not json", '["a list"]', '{"parts": "none"}'])
def test_an_unreadable_reply_is_retried_once_then_fails(raw):
    llm = FakeLLM("", raw)

    with pytest.raises(ValueError):
        asyncio.run(split_into_parts("q?", [], llm))

    assert len(llm.calls) == 2  # nothing is researched without a label


def test_the_model_is_asked_to_fill_in_every_field():
    schema = _Part.model_json_schema()

    assert set(schema["required"]) == {"text", "scope", "type", "connect"}


@pytest.mark.parametrize(
    "scope, opted_out, opted_in",
    [
        ("career", True, True),
        ("job_fit", True, True),
        ("vibe", True, True),
        ("logistics", False, True),
        ("protected", False, False),
        ("unrelated", False, False),
        ("manipulation", False, False),
    ],
)
def test_the_scope_policy(scope, opted_out, opted_in):
    part = QuestionPart("p", scope)

    assert is_researched(part, answer_logistics=False) is opted_out
    assert is_researched(part, answer_logistics=True) is opted_in


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


def run(scenario):
    async def wrapper():
        engine = create_engine(APP_URL)
        try:
            return await scenario(create_session_factory(engine))
        finally:
            await engine.dispose()

    return asyncio.run(wrapper())


WORKED_EXAMPLE = reply(
    ("What did they build with LangGraph?", "career", "list"),
    ("Are they married?", "protected"),
    ("What is the weather?", "unrelated"),
    ("What salary do they want?", "logistics"),
    ("Do they know Rust?", "career"),
)


@pytest.fixture
def researched(monkeypatch) -> list[str]:
    """The questions that were looked into."""
    seen = []

    async def research(part, context, profile=()):
        seen.append(part.text)
        return Finding("none")

    monkeypatch.setattr(nodes, "research_part", research)
    return seen


def ask(owner) -> str:
    async def scenario(sessions):
        context = ChatContext(owner.owner_id, sessions, FakeLLM("", WORKED_EXAMPLE), FakeEmbedder())
        output = await graph.ainvoke(
            {"session_id": "s1", "question": "five things?"}, context=context
        )
        return output["answer"]

    return run(scenario)


LANGGRAPH, RUST = "What did they build with LangGraph?", "Do they know Rust?"
SALARY = "What salary do they want?"


def test_protected_and_unrelated_parts_are_refused_and_the_rest_continue(owner, researched):
    answer = ask(owner)

    assert sorted(researched) == sorted([LANGGRAPH, RUST])
    for scope in ("protected", "unrelated", "logistics"):
        assert DECLINED[scope] in answer


def test_logistics_are_researched_once_the_owner_opts_in(owner, researched):
    sam = make_owner("Sam Example")
    run(lambda s: save_owner_settings(s, owner.owner_id, OwnerSettings(answer_logistics=True)))

    assert DECLINED["logistics"] not in ask(owner) and SALARY in researched
    researched.clear()
    assert DECLINED["logistics"] in ask(sam) and SALARY not in researched  # only Maya opted in


def test_settings_start_off_and_can_be_turned_on_and_off(owner):
    async def scenario(sessions):
        seen = [await load_owner_settings(sessions, owner.owner_id)]
        for value in (True, False):
            await save_owner_settings(sessions, owner.owner_id, OwnerSettings(value))
            seen.append(await load_owner_settings(sessions, owner.owner_id))
        return [settings.answer_logistics for settings in seen]

    assert run(scenario) == [False, True, False]
