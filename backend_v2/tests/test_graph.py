"""The shape of the answer graph, with stand-in logic and no model."""

import asyncio
import re
import uuid

import pytest

from app.graph import nodes
from app.graph.build import graph
from app.graph.state import ChatContext, Evidence, Finding, PartResult, QuestionPart
from app.storage.conversations import load_history
from app.storage.db import create_engine, create_session_factory
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeEmbedder, FakeLLM

THREE_PARTS = "What did they build? Are they married? Do they know Rust?"


@pytest.fixture(autouse=True)
def split_on_question_marks(monkeypatch):
    """Analyzing is tested on its own. Here each "?" ends a part."""

    async def split(question, history, llm):
        return [QuestionPart(t.strip()) for t in re.findall(r"[^?]+\??", question) if t.strip()]

    monkeypatch.setattr(nodes, "split_into_parts", split)


@pytest.fixture(autouse=True)
def find_nothing(monkeypatch):
    """Research is tested on its own."""

    async def research(part, context, profile=()):
        return Finding("none")

    monkeypatch.setattr(nodes, "research_part", research)


async def one_line_per_part(parts, results, dropped, llm, urls, profile=(), offer_booking=False):
    """Writing is tested on its own. This shows what each part got."""
    for i, part in enumerate(parts):
        verdict = results[i].finding.verdict if i in results else "refused"
        yield f"{'\n' if i else ''}{part.text} [{verdict}]"


@pytest.fixture(autouse=True)
def plain_answers(monkeypatch):
    monkeypatch.setattr(nodes, "write_answer", one_line_per_part)


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


def ask(owner, question, session_id="s1") -> tuple[dict, list]:
    """Run the graph once. Returns its output and the saved history."""

    async def scenario():
        engine = create_engine(APP_URL)
        sessions = create_session_factory(engine)
        context = ChatContext(owner.owner_id, sessions, FakeLLM(""), FakeEmbedder())
        try:
            output = await graph.ainvoke(
                {"session_id": session_id, "question": question}, context=context
            )
            history = await load_history(sessions, owner.owner_id, session_id)
        finally:
            await engine.dispose()
        return output, history

    return asyncio.run(scenario())


def use_parts(monkeypatch, *scopes):
    async def split(question, history, llm):
        return [QuestionPart(f"part {n}", scope) for n, scope in enumerate(scopes)]

    monkeypatch.setattr(nodes, "split_into_parts", split)


def use_research(monkeypatch, verdicts: dict, evidence=None, delays=None):
    async def research(part, context, profile=()):
        await asyncio.sleep((delays or {}).get(part.text, 0))
        outcome = verdicts[part.text]
        if isinstance(outcome, Exception):
            raise outcome
        ids = (evidence or {}).get(part.text, ())
        return Finding(outcome, tuple(Evidence(i, "text") for i in ids))

    monkeypatch.setattr(nodes, "research_part", research)


def test_a_three_part_question_fans_out_and_joins_again(owner, monkeypatch):
    running, together = set(), []

    async def research(part, context, profile=()):
        running.add(part.text)
        await asyncio.sleep(0.05)
        together.append(len(running))
        return Finding("enough")

    monkeypatch.setattr(nodes, "research_part", research)
    composed = []
    async def compose(parts, results, dropped, llm, urls, profile=(), offer_booking=False):
        composed.append(sorted(results))
        async for piece in one_line_per_part(parts, results, dropped, llm, urls):
            yield piece

    monkeypatch.setattr(nodes, "write_answer", compose)

    output, _ = ask(owner, THREE_PARTS)

    assert together == [3, 3, 3]  # all three were running at once
    assert composed == [[0, 1, 2]]  # one answer, written after all of them
    assert output["answer"].split("\n") == [
        "What did they build? [enough]",
        "Are they married? [enough]",
        "Do they know Rust? [enough]",
    ]


def test_the_answer_keeps_the_order_asked_whatever_finishes_first(owner, monkeypatch):
    use_parts(monkeypatch, "career", "career")
    mine, theirs = uuid.uuid4(), uuid.uuid4()
    use_research(
        monkeypatch,
        {"part 0": "enough", "part 1": "partial"},
        evidence={"part 0": (mine,), "part 1": (theirs, mine)},
        delays={"part 0": 0.05},
    )

    output, history = ask(owner, "two things?")

    assert output["answer"] == "part 0 [enough]\npart 1 [partial]"
    assert history[0].evidence == (mine, theirs)  # each listed once


def test_refused_parts_are_not_researched(owner, monkeypatch):
    use_parts(monkeypatch, "career", "protected", "unrelated")
    use_research(monkeypatch, {"part 0": "enough"})  # any other part would fail the lookup

    output, _ = ask(owner, "mixed?")

    assert output["answer"] == "part 0 [enough]\npart 1 [refused]\npart 2 [refused]"
    assert output["status"] == "PARTIAL"


def test_when_every_part_is_refused_the_answer_is_still_written(owner, monkeypatch):
    use_parts(monkeypatch, "protected", "manipulation")
    use_research(monkeypatch, {})

    output, history = ask(owner, "no?")

    assert output["answer"] == "part 0 [refused]\npart 1 [refused]"
    assert output["status"] == "UNANSWERABLE" and len(history) == 1


def test_one_failed_branch_does_not_lose_the_others(owner, monkeypatch):
    use_parts(monkeypatch, "career", "career")
    use_research(monkeypatch, {"part 0": RuntimeError("down"), "part 1": "enough"})

    output, _ = ask(owner, "two?")

    assert output["answer"] == "part 0 [failed]\npart 1 [enough]"
    assert output["status"] == "PARTIAL"


@pytest.mark.parametrize(
    "scopes, verdicts, status",
    [
        (["career"], ["enough"], "SUPPORTED"),
        (["career", "career"], ["enough", "enough"], "SUPPORTED"),
        (["career", "career"], ["enough", "none"], "PARTIAL"),
        (["career"], ["partial"], "PARTIAL"),
        (["career"], ["none"], "UNANSWERABLE"),
        (["career"], ["failed"], "UNANSWERABLE"),
        (["career", "protected"], ["enough"], "PARTIAL"),
        ([], [], "UNANSWERABLE"),
    ],
)
def test_the_overall_status(scopes, verdicts, status):
    parts = [QuestionPart("p", scope) for scope in scopes]
    results = [PartResult(n, Finding(verdict)) for n, verdict in enumerate(verdicts)]

    assert nodes.overall_status(parts, results) == status


def test_the_number_of_parts_is_limited(owner):
    output, _ = ask(owner, "a? " * 20)

    assert len(output["answer"].split("\n")) == nodes.MAX_PARTS


def test_earlier_turns_are_loaded_and_results_do_not_carry_over(owner, monkeypatch):
    seen = []

    async def split(question, history, llm):
        seen.append([turn.question for turn in history])
        return [QuestionPart(question)]

    monkeypatch.setattr(nodes, "split_into_parts", split)

    ask(owner, "first?")
    output, history = ask(owner, "second?")

    assert seen == [[], ["first?"]]
    assert output["answer"] == "second? [none]"
    assert [turn.question for turn in history] == ["first?", "second?"]


def test_the_visitor_cannot_choose_the_owner(owner):
    sam = make_owner("Sam Example")

    async def scenario():
        engine = create_engine(APP_URL)
        sessions = create_session_factory(engine)
        try:
            await graph.ainvoke(
                {"session_id": "s1", "question": "Hello?", "owner_id": sam.owner_id},
                context=ChatContext(owner.owner_id, sessions, FakeLLM(""), FakeEmbedder()),
            )
            return (
                await load_history(sessions, owner.owner_id, "s1"),
                await load_history(sessions, sam.owner_id, "s1"),
            )
        finally:
            await engine.dispose()

    mine, sams = asyncio.run(scenario())

    assert (len(mine), sams) == (1, [])


def test_only_the_answer_leaves_the_graph(owner):
    output, _ = ask(owner, "Anything?")

    assert set(output) == {
        "answer", "sources", "status", "unanswered", "offer_booking", "labelled"
    }
