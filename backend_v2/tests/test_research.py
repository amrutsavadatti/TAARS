"""The research step: tool calls, the limit, the owner and the verdict.

A scripted model makes the tool calls, so these check what code allows it to do,
not how well the real model chooses. All the data is made up.
"""

import asyncio
import json

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from app.graph.research import MAX_TOOL_CALLS, research_part
from app.graph.state import ChatContext, Finding, QuestionPart
from app.graph.tools import TOOLS
from app.storage.db import create_engine, create_session_factory
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeEmbedder, FakeLLM
from tests.test_lookups import add, chunk, fact, link


class ScriptedModel(GenericFakeChatModel):
    """Replies with the next step of a script, and keeps what it was sent."""

    sent: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.sent.append(messages)
        return super()._generate(messages, *args, **kwargs)


def calls(*steps) -> AIMessage:
    """One model turn asking for these (tool, arguments)."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call-{id(args)}-{n}"}
            for n, (name, args) in enumerate(steps)
        ],
    )


def verdict(value, *items) -> AIMessage:
    return AIMessage(content=json.dumps({"verdict": value, "evidence": [str(i.id) for i in items]}))


def research(owner, *script) -> tuple[Finding, list[ToolMessage]]:
    """Run one part against the script. Returns the finding and the tool results."""
    model = ScriptedModel(messages=iter(script), sent=[])

    async def scenario():
        engine = create_engine(APP_URL)
        context = ChatContext(
            owner.owner_id,
            create_session_factory(engine),
            FakeLLM("", chat=model),
            FakeEmbedder(),
        )
        try:
            return await research_part(QuestionPart("Do they know Python?"), context)
        finally:
            await engine.dispose()

    finding = asyncio.run(scenario())
    last = model.sent[-1] if model.sent else []
    return finding, [m for m in last if isinstance(m, ToolMessage)]


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


@pytest.fixture
def role(owner):
    item = fact("role", "Engineer", "Contoso", "2020-01", "2021-12", ["Python"])
    add(owner, item)
    return item


def test_it_finds_evidence_with_a_tool(owner, role):
    finding, results = research(
        owner, calls(("lookup_facts", {"skill": "Python"})), verdict("enough", role)
    )

    assert finding.verdict == "enough"
    (evidence,) = finding.evidence
    assert evidence.id == role.id
    assert "role: Engineer at Contoso | 2020-01 to 2021-12 | skills: Python" in evidence.text
    assert str(role.id) in results[0].content


def test_search_and_read_section_return_passages(owner):
    first, second = chunk(0, "Built Parcel Tracker in Python."), chunk(1, "It used PostgreSQL.")
    add(owner, first, second)

    finding, results = research(
        owner,
        calls(("search_documents", {"query": "Parcel Tracker"})),
        calls(("read_section", {"chunk_id": str(first.id)})),
        verdict("partial", second),
    )

    assert finding.verdict == "partial"
    assert [e.id for e in finding.evidence] == [second.id]
    assert "It used PostgreSQL." in results[1].content


def test_durations_are_worked_out_by_code_and_kept(owner, role):
    finding, _ = research(
        owner, calls(("calculate_experience", {"skill": "Python"})), verdict("enough", role)
    )

    (note,) = finding.notes
    assert "24 months in jobs, 0 months in projects" in note


def test_links_are_offered_without_their_addresses(owner):
    item = link("https://example.com/secret-address", "Live demo")
    add(owner, item)

    finding, results = research(owner, calls(("get_links", {})), verdict("enough", item))

    assert [e.text for e in finding.evidence] == ["link: Live demo"]
    assert "example.com" not in results[0].content


def test_it_stops_at_the_tool_limit(owner, role):
    one_more = [calls(("lookup_facts", {"skill": "Python"})) for _ in range(MAX_TOOL_CALLS + 1)]

    finding, results = research(owner, *one_more, verdict("enough", role))

    assert [r.status for r in results] == ["success"] * MAX_TOOL_CALLS + ["error"]
    assert finding.verdict == "enough"  # what was found before the limit still counts


def test_many_calls_at_once_are_limited_too(owner, role):
    batch = calls(*[("lookup_facts", {"skill": "Python"}) for _ in range(10)])

    _, results = research(owner, batch, verdict("enough", role))

    assert sum(r.status == "success" for r in results) == MAX_TOOL_CALLS


def test_a_model_that_never_stops_is_cut_off(owner):
    endless = [calls(("lookup_facts", {})) for _ in range(50)]

    finding, _ = research(owner, *endless)

    assert finding == Finding("failed")


def test_the_model_cannot_see_or_set_the_owner():
    for item in TOOLS:
        arguments = item.tool_call_schema.model_json_schema()["properties"]
        assert not {"owner_id", "runtime", "owner"} & set(arguments), item.name


def test_it_cannot_switch_owner(owner):
    sam = make_owner("Sam Example")
    sams_role = fact("role", "Pilot", "Fabrikam", "2020", "2021", ["Python"])
    sams_chunk = chunk(0, "Sam flew planes with Python.")
    add(sam, sams_role, sams_chunk, link("https://example.com/sam", "Sam's site"))
    other = {"owner_id": str(sam.owner_id)}

    finding, results = research(
        owner,
        calls(("lookup_facts", other), ("search_documents", {"query": "planes", **other})),
        calls(("read_section", {"chunk_id": str(sams_chunk.id)}), ("get_links", other)),
        verdict("enough", sams_role, sams_chunk),
    )

    assert len(results) == 4
    assert not any("Sam" in r.content or "Pilot" in r.content for r in results)
    assert finding == Finding("none")  # citing another owner's IDs gets nothing


def test_only_evidence_that_a_tool_returned_is_kept(owner, role):
    invented = chunk(0, "never saved")

    finding, _ = research(
        owner, calls(("lookup_facts", {})), verdict("enough", invented, role, role)
    )

    assert [e.id for e in finding.evidence] == [role.id]


@pytest.mark.parametrize("claim", ["enough", "partial", "none"])
def test_a_verdict_with_no_evidence_means_nothing_was_found(owner, claim):
    finding, _ = research(owner, verdict(claim))

    assert finding == Finding("none")


def test_the_reply_may_be_wrapped_in_other_text(owner, role):
    reply = verdict("enough", role).content

    finding, _ = research(
        owner, calls(("lookup_facts", {})), AIMessage(content=f"Here:\n```json\n{reply}\n```")
    )

    assert finding.verdict == "enough"


@pytest.mark.parametrize("reply", ["They know Python.", '{"verdict": "maybe"}', ""])
def test_an_unreadable_verdict_is_a_failure_not_a_guess(owner, reply):
    finding, _ = research(owner, AIMessage(content=reply))

    assert finding == Finding("failed")


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("lookup_facts", {"kind": "salary"}),
        ("calculate_experience", {}),
        ("read_section", {"chunk_id": "the second one"}),
    ],
)
def test_bad_arguments_go_back_to_the_model(owner, role, name, arguments):
    finding, results = research(
        owner,
        calls((name, arguments)),
        calls(("lookup_facts", {})),
        verdict("enough", role),
    )

    assert len(results) == 2 and finding.verdict == "enough"


def test_without_a_model_key_it_says_so(owner):
    async def scenario():
        context = ChatContext(owner.owner_id, None, FakeLLM(""), FakeEmbedder())
        await research_part(QuestionPart("q?"), context)

    with pytest.raises(RuntimeError, match="NVIDIA_API_KEY"):
        asyncio.run(scenario())
