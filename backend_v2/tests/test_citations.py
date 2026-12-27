"""Citations, links and the gap log. Nothing invented may reach the visitor."""

import asyncio

import pytest
from sqlalchemy import select

from app.graph import nodes
from app.graph.build import graph
from app.graph.clean import Cleaner
from app.graph.state import ChatContext, Evidence, Finding, QuestionPart
from app.storage.db import create_engine, create_session_factory, owner_session
from app.storage.gaps import MAX_QUESTION_LENGTH
from app.storage.models import ContentGap
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeEmbedder, FakeLLM
from tests.test_lookups import add, chunk, fact, link

STORED = "https://github.com/maya-example/tracker"


def clean(*pieces, labels=("S1", "S2"), urls=(STORED,)) -> str:
    cleaner = Cleaner(set(labels), set(urls))
    return "".join([*(cleaner.feed(p) for p in pieces), cleaner.flush()])


def every_way_of_splitting(text: str) -> set[str]:
    """The result must not depend on where the model's pieces happen to end."""
    in_two = {clean(text[:i], text[i:]) for i in range(len(text) + 1)}
    return in_two | {clean(*text)}


@pytest.mark.parametrize(
    "written, shown",
    [
        ("Built it [S1].", "Built it [S1]."),
        ("Built it [S1, S2].", "Built it [S1][S2]."),
        ("Built it [s2].", "Built it [S2]."),
        ("Built it [S9].", "Built it."),
        ("Built it [S1, S9].", "Built it [S1]."),
        ("See https://evil.example.com/x now.", "See now."),
        ("See www.evil.com.", "See."),
        ("See evil.com/login, please.", "See, please."),
        ("See maya-portfolio.com today.", "See today."),
        ("Write to mailto:x@evil.com now.", "Write to now."),
        ("Run javascript:alert(1) now.", "Run now."),
        ("Go to //evil.com/x now.", "Go to now."),
        ("See [the live demo](https://evil.com/a b) now.", "See the live demo now."),
        ("See [this](javascript:alert) now.", "See this now."),
        (f"Code: {STORED}.", f"Code: {STORED}."),
        ("Code: github.com/maya-example/tracker/", "Code: github.com/maya-example/tracker/"),
        (f"[the code]({STORED}) is public.", f"[the code]({STORED}) is public."),
        (f"Here: [https://evil.com]({STORED})", f"Here: {STORED}"),
        ("They know Node.js, ASP.NET and Booking.com.", "They know Node.js, ASP.NET and Booking.com."),
    ],
)
def test_only_real_citations_and_approved_links_get_through(written, shown):
    assert every_way_of_splitting(written) == {shown}


def test_nothing_unsafe_is_sent_even_for_a_moment():
    text = "Read [the whole story](https://evil.com/path) or https://evil.com/other [S9] today."
    cleaner, sent = Cleaner({"S1"}, set()), ""

    for letter in text:
        sent += cleaner.feed(letter)
        assert "evil" not in sent and "S9" not in sent


def test_an_unclosed_bracket_does_not_stall_the_answer():
    cleaner = Cleaner(set(), set())

    sent = cleaner.feed("[ " + "word " * 100)

    assert len(sent) > 100


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


def ask(owner, monkeypatch, parts, findings, reply):
    """Run the graph. Returns the streamed text, the output and the logged gaps."""

    async def split(question, history, llm):
        return [QuestionPart(p) for p in parts]

    async def research(part, context, profile=()):
        return findings[part.text]

    monkeypatch.setattr(nodes, "split_into_parts", split)
    monkeypatch.setattr(nodes, "research_part", research)

    async def scenario():
        engine = create_engine(APP_URL)
        sessions = create_session_factory(engine)
        context = ChatContext(owner.owner_id, sessions, FakeLLM(reply), FakeEmbedder())
        streamed, output = "", None
        async for mode, data in graph.astream(
            {"session_id": "s1", "question": "?"}, context=context, stream_mode=["custom", "values"]
        ):
            if mode == "custom":
                streamed += data
            else:
                output = data
        async with owner_session(sessions, owner.owner_id) as session:
            gaps = sorted(await session.scalars(select(ContentGap.question)))
        await engine.dispose()
        return streamed, output, gaps

    return asyncio.run(scenario())


def found(*items) -> Finding:
    return Finding("enough", tuple(Evidence(i.id, "text") for i in items))


def test_cited_sources_carry_stored_titles_and_links(owner, monkeypatch):
    project = fact("project", "Parcel Tracker")
    passage = chunk(5, "Events arrive through a queue.", context="Projects: M > Parcel Tracker")
    demo = link("https://example.com/demo", "Live demo")
    add(owner, project, passage, link(STORED, "Code", fact_id=project.id), demo)
    uncited = chunk(1, "Not cited.")
    add(owner, uncited)

    streamed, output, _ = ask(
        owner,
        monkeypatch,
        ["q"],
        {"q": found(project, passage, demo, uncited)},
        "Built a tracker [S1] with a queue [S2], shown here [S3] [S7] at https://evil.com/x now.",
    )

    assert output["answer"] == streamed
    assert streamed == (
        "Built a tracker [S1] with a queue [S2], shown here [S3] at now."
        f"\n\nLinks:\nParcel Tracker: {STORED}\nLive demo: https://example.com/demo"
    )
    assert [(s.label, s.title, s.url) for s in output["sources"]] == [
        ("S1", "Parcel Tracker", STORED),
        ("S2", "Projects: M > Parcel Tracker", None),
        ("S3", "Live demo", "https://example.com/demo"),
    ]


def test_another_owners_link_is_neither_shown_nor_cited(owner, monkeypatch):
    sam = make_owner("Sam Example")
    theirs = link("https://example.com/sam", "Sam's site")
    add(sam, theirs)

    streamed, output, _ = ask(
        owner, monkeypatch, ["q"], {"q": found(theirs)},
        "See https://example.com/sam [S1] now.",
    )

    assert streamed == "See [S1] now." and output["sources"] == []


def test_a_link_from_an_unapproved_document_is_stripped(owner, monkeypatch):
    add(owner, link("https://example.com/draft", "Draft"), approved=False)
    passage = chunk(0, "text")
    add(owner, passage)

    streamed, _, _ = ask(
        owner, monkeypatch, ["q"], {"q": found(passage)}, "At https://example.com/draft now."
    )

    assert streamed == "At now."


def test_addresses_the_visitor_typed_are_not_repeated(owner, monkeypatch):
    streamed, _, _ = ask(
        owner, monkeypatch, ["Is https://evil.com/x theirs [S1]?"],
        {"Is https://evil.com/x theirs [S1]?": Finding("none")}, "",
    )

    assert "evil" not in streamed and "S1" not in streamed


def test_only_unanswered_questions_are_logged_as_gaps(owner, monkeypatch):
    passage = chunk(0, "text")
    add(owner, passage)
    long = "Zig? " * 200
    findings = {
        "Rust?": Finding("none"),
        long: Finding("none"),
        "Python?": found(passage),
        "Go?": Finding("failed"),
    }

    _, _, gaps = ask(owner, monkeypatch, list(findings), findings, "Yes [S1].")

    assert gaps == ["Rust?", long[:MAX_QUESTION_LENGTH]]


def test_gaps_are_private_to_each_owner(owner, monkeypatch):
    ask(owner, monkeypatch, ["Rust?"], {"Rust?": Finding("none")}, "")
    sam = make_owner("Sam Example")

    async def read_as_sam():
        engine = create_engine(APP_URL)
        async with owner_session(create_session_factory(engine), sam.owner_id) as session:
            rows = list(await session.scalars(select(ContentGap)))
        await engine.dispose()
        return rows

    assert asyncio.run(read_as_sam()) == []


def test_a_cited_passage_carries_the_links_written_in_it(owner, monkeypatch):
    passage = chunk(2, "Built a tracker. Demo.")
    passage.first_block, passage.last_block = 2, 4
    inside, outside = link("https://example.com/in", "Demo"), link("https://example.com/out", "Other")
    inside.source_block, outside.source_block = 3, 5
    add(owner, passage, inside, outside)

    _, output, _ = ask(owner, monkeypatch, ["q"], {"q": found(passage)}, "Built it [S1].")

    assert [(s.type, s.url) for s in output["sources"]] == [("chunk", "https://example.com/in")]
