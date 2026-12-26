"""Writing the answer. A fake model stands in, and all the data is made up."""

import asyncio
import uuid

import pytest

from app.graph import nodes
from app.graph.build import graph
from app.graph.compose import (
    DECLINED,
    NOT_CHECKED,
    NOT_FOUND,
    SYSTEM_PROMPT,
    TOO_MANY,
    write_answer,
)
from app.graph.state import ChatContext, Evidence, Finding, PartResult, QuestionPart
from app.storage.conversations import load_history
from app.storage.db import create_engine, create_session_factory
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeEmbedder, FakeLLM

REPLY = "They built a triage agent."


def finding(verdict, *texts, notes=()) -> Finding:
    return Finding(verdict, tuple(Evidence(uuid.uuid4(), t) for t in texts), tuple(notes))


def write(parts, findings: dict, dropped=0, reply=REPLY, urls=()):
    """Returns the pieces of the answer and the model."""
    llm = FakeLLM(reply)
    results = {i: PartResult(i, f) for i, f in findings.items()}

    async def collect():
        return [piece async for piece in write_answer(parts, results, dropped, llm, set(urls))]

    return asyncio.run(collect()), llm


WORKED_EXAMPLE = [
    QuestionPart("What did they build with LangGraph?"),
    QuestionPart("Are they married?", "protected"),
    QuestionPart("Do they know Rust?"),
]


def test_every_part_is_addressed():
    pieces, llm = write(
        WORKED_EXAMPLE, {0: finding("enough", "Built a triage agent."), 2: finding("none")}
    )

    assert "".join(pieces) == (
        f"{REPLY}\n\n{DECLINED['protected']}\n{NOT_FOUND.format('Do they know Rust?')}"
    )
    assert len(llm.calls) == 1


def test_the_model_sees_only_what_has_evidence():
    _, llm = write(
        WORKED_EXAMPLE,
        {0: finding("partial", "Built a triage agent.", notes=["24 months"]), 2: finding("none")},
    )

    ((system, user),) = llm.calls
    assert system == SYSTEM_PROMPT
    assert user == (
        '<question coverage="partial">\nWhat did they build with LangGraph?\n'
        '<note>24 months</note>\n<evidence id="S1">Built a triage agent.</evidence>\n</question>'
    )


def test_the_answer_arrives_in_pieces_as_the_model_writes():
    pieces, _ = write([QuestionPart("q?")], {0: finding("enough", "e")})

    assert len(pieces) > 1 and "".join(pieces) == REPLY


@pytest.mark.parametrize("scope", ["logistics", "protected", "unrelated", "manipulation"])
def test_a_declined_question_is_answered_by_code_alone(scope):
    pieces, llm = write([QuestionPart("something sensitive", scope)], {})

    assert pieces == [DECLINED[scope]]
    assert llm.calls == []  # the question never reaches the model


def test_two_refusals_of_one_kind_are_said_once():
    parts = [QuestionPart("How old?", "protected"), QuestionPart("Married?", "protected")]

    pieces, _ = write(parts, {})

    assert pieces == [DECLINED["protected"]]


def test_gaps_and_failures_each_name_their_question():
    parts = [QuestionPart("Rust?"), QuestionPart("Go?"), QuestionPart("Zig?")]

    pieces, llm = write(parts, {0: finding("none"), 1: finding("none"), 2: finding("failed")})

    assert "".join(pieces).split("\n") == [
        NOT_FOUND.format("Rust?"),
        NOT_FOUND.format("Go?"),
        NOT_CHECKED.format("Zig?"),
    ]
    assert llm.calls == []


def test_dropped_parts_are_mentioned():
    pieces, _ = write([QuestionPart("q?")], {0: finding("none")}, dropped=2)

    assert pieces[0].endswith(TOO_MANY.format(1))


def test_no_parts_still_gets_a_reply():
    pieces, _ = write([], {})

    assert pieces == [DECLINED["unrelated"]]


def test_a_model_that_writes_nothing_is_an_error():
    with pytest.raises(RuntimeError, match="no answer"):
        write([QuestionPart("q?")], {0: finding("enough", "e")}, reply="")


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


def test_the_graph_streams_the_same_answer_it_saves(owner, monkeypatch):
    async def split(question, history, llm):
        return [QuestionPart("What did they build?"), *[QuestionPart("How old?", "protected")] * 7]

    async def research(part, context, profile=()):
        return finding("enough", "Built a triage agent.")

    monkeypatch.setattr(nodes, "split_into_parts", split)
    monkeypatch.setattr(nodes, "research_part", research)

    async def scenario():
        engine = create_engine(APP_URL)
        sessions = create_session_factory(engine)
        context = ChatContext(owner.owner_id, sessions, FakeLLM(REPLY), FakeEmbedder())
        pieces = [
            piece
            async for piece in graph.astream(
                {"session_id": "s1", "question": "eight things?"},
                context=context,
                stream_mode="custom",
            )
        ]
        history = await load_history(sessions, owner.owner_id, "s1")
        await engine.dispose()
        return pieces, history

    pieces, (turn,) = asyncio.run(scenario())

    assert len(pieces) > 1
    assert "".join(pieces) == turn.answer
    assert turn.answer == (
        f"{REPLY}\n\n{DECLINED['protected']}\n{TOO_MANY.format(nodes.MAX_PARTS)}"
    )
    assert turn.status == "PARTIAL"
