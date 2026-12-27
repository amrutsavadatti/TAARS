"""Shared questionnaire fields in chat. The models are fakes; people are made up."""

import asyncio
import json
import re
import uuid

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app import main
from app.graph import nodes
from app.graph.compose import write_answer
from app.graph.state import Evidence, Finding, PartResult, QuestionPart
from app.profile import Answer
from app.retrieval.profile import load_shared
from app.storage.db import create_engine, create_session_factory
from app.storage.owner_settings import OwnerSettings, save_owner_settings
from app.storage.profiles import save_profile
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeLLM
from tests.test_research import ScriptedModel

EMAIL = "maya@example.com"
PHONE = "+1 (555) 010-0100"


def run(work):
    async def go():
        engine = create_engine(APP_URL)
        try:
            return await work(create_session_factory(engine))
        finally:
            await engine.dispose()

    return asyncio.run(go())


def fill(owner, **answers):
    run(lambda sessions: save_profile(sessions, owner.owner_id, answers))


def shared(owner, answer_logistics=False):
    return run(
        lambda sessions: load_shared(
            sessions, owner.owner_id, answer_logistics=answer_logistics
        )
    )


@pytest.fixture
def owner(migrated_db):
    owner = make_owner("Maya Example")
    fill(
        owner,
        headline=Answer("Made-up engineer", True),
        email=Answer(EMAIL, True),
        phone=Answer(PHONE, False),
        notice_period=Answer("Two made-up weeks", True),
    )
    return owner


def test_only_shared_fields_are_loaded(owner):
    assert [item.key for item in shared(owner)] == ["name", "headline", "email"]


def test_logistics_fields_also_need_the_opt_in(owner):
    keys = [item.key for item in shared(owner, answer_logistics=True)]

    assert keys == ["name", "headline", "email", "notice_period"]


def test_one_owner_never_gets_another_owners_fields(owner):
    theirs = shared(make_owner("Sam Example"))

    assert [(item.key, item.value) for item in theirs] == [("name", "Sam Example")]


def write(evidence, llm, profile=(), extra=()):
    parts = [QuestionPart("How can I reach them?"), *extra]
    results = {0: PartResult(0, Finding("enough", tuple(evidence)))}

    async def go():
        pieces = write_answer(parts, results, 0, llm, set(), profile)
        return "".join([piece async for piece in pieces])

    return asyncio.run(go())


def test_code_writes_contact_details_and_the_model_never_sees_them():
    contact = Evidence(uuid.uuid4(), "Phone (shown to the visitor)", f"Phone: {PHONE}")
    llm = FakeLLM("unused")

    assert write([contact], llm) == f"Phone: {PHONE} [S1]"
    assert llm.calls == []


def test_pronouns_reach_the_prompt_and_the_fixed_sentences(owner):
    fill(owner, pronouns=Answer("she/her", True), name=Answer("Maya Example", True))
    llm = FakeLLM("She is an engineer [S1].")
    evidence = [Evidence(uuid.uuid4(), "Headline: Made-up engineer")]

    answer = write(
        evidence, llm, shared(owner), [QuestionPart("Salary?", "logistics")]
    )

    ((system, _),) = llm.calls
    assert 'using the pronouns "she/her"' in system and '"Maya Example"' in system
    assert "Please contact her directly." in answer


def research_that_cites(monkeypatch, seen):
    """Real research, with a model that cites every profile line it was given."""

    async def split(question, history, llm):
        return [QuestionPart(question)]

    class CitesTheProfile(ScriptedModel):
        def _generate(self, messages, *args, **kwargs):
            text = str(messages[-1].content)
            seen.append(text)
            ids = re.findall(r"^\[([0-9a-f-]{36})\]", text, re.MULTILINE)
            reply = json.dumps({"verdict": "enough", "evidence": ids})
            self.messages = iter([AIMessage(content=reply)])
            return super()._generate(messages, *args, **kwargs)

    model = CitesTheProfile(messages=iter([]), sent=[])
    llm = FakeLLM("They are an engineer [S1].", chat=model)
    monkeypatch.setattr(nodes, "split_into_parts", split)
    monkeypatch.setattr(main, "create_llm", lambda settings: llm)
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    return llm


def ask(client, owner, session_id):
    response = client.get(
        "/api/v1/chat/stream",
        params={"q": "Who are they?", "session_id": session_id, "api_key": owner.chat_key},
    )
    lines = response.text.splitlines()
    answer = "".join(
        json.loads(line[6:])
        for i, line in enumerate(lines)
        if line.startswith('data: "') and not lines[i - 1].startswith("event:")
    )
    sources = next(lines[i + 1] for i, line in enumerate(lines) if line == "event: answer_sources")
    return answer, json.loads(sources[6:])


def test_a_shared_field_is_answered_and_an_unshared_one_never_leaves(owner, monkeypatch):
    seen = []
    llm = research_that_cites(monkeypatch, seen)

    with TestClient(main.app) as client:
        answer, sources = ask(client, owner, "profile-chat")

        assert answer == f"They are an engineer [S1].\n\nEmail: {EMAIL} [S3]"
        sent = "\n".join([*seen, *(part for call in llm.calls for part in call)])
        assert "Made-up engineer" in sent
        assert PHONE not in sent and EMAIL not in sent and "Two made-up weeks" not in sent
        assert [(s["type"], s["title"]) for s in sources] == [
            ("profile", "Profile: Name"),
            ("profile", "Profile: Email"),
        ]

        url = f"/api/v1/chat/sources/{sources[1]['id']}"
        params = {"session_id": "profile-chat", "api_key": owner.chat_key}
        passage = client.get(url, params=params).json()["passages"][0]
        assert passage == {"text": f"Email: {EMAIL}", "highlighted": True}

        fill(owner, email=Answer(EMAIL, False))  # withdrawn
        assert client.get(url, params=params).status_code == 404


def test_the_logistics_opt_in_lets_a_shared_logistics_field_through(owner, monkeypatch):
    seen = []
    research_that_cites(monkeypatch, seen)
    run(
        lambda sessions: save_owner_settings(
            sessions, owner.owner_id, OwnerSettings(answer_logistics=True)
        )
    )

    with TestClient(main.app) as client:
        ask(client, owner, "logistics-chat")

    assert "Notice period: Two made-up weeks" in seen[0]
