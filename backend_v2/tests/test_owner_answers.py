"""The owner's own questions and answers. The models are fakes; people are made up."""

import json
import re

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app import main
from app.graph import nodes
from app.graph.state import QuestionPart
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeLLM
from tests.test_research import ScriptedModel

URL = "/api/v1/answers"
BODY = {
    "question": "What is your favourite tool?",
    "answer": "A made-up debugger. Notes at https://example.com/tools",
}


@pytest.fixture
def seen():
    """What the research model was given."""
    return []


@pytest.fixture
def client(migrated_db, monkeypatch, seen):
    class CitesEverything(ScriptedModel):
        def _generate(self, messages, *args, **kwargs):
            text = str(messages[-1].content)
            seen.append(text)
            ids = re.findall(r"^\[([0-9a-f-]{36})\]", text, re.MULTILINE)
            verdict = "enough" if ids else "none"
            reply = json.dumps({"verdict": verdict, "evidence": ids})
            self.messages = iter([AIMessage(content=reply)])
            return super()._generate(messages, *args, **kwargs)

    async def split(question, history, llm):
        scope = "protected" if "married" in question else "career"
        return [QuestionPart(question, scope)]

    llm = FakeLLM("They like a debugger [S1][S2].", chat=CitesEverything(messages=iter([]), sent=[]))
    monkeypatch.setattr(nodes, "split_into_parts", split)
    monkeypatch.setattr(main, "create_llm", lambda settings: llm)
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    with TestClient(main.app) as client:
        yield client


def key(owner):
    return {"X-API-Key": owner.owner_key}


def add(client, owner, **body):
    return client.post(URL, json=body or BODY, headers=key(owner))


def ask(client, owner, question="What tool do they like?", session_id="a"):
    params = {"q": question, "session_id": session_id, "api_key": owner.chat_key}
    lines = client.get("/api/v1/chat/stream", params=params).text.splitlines()
    sources = [lines[i + 1][6:] for i, line in enumerate(lines) if line == "event: answer_sources"]
    # The name is always known, and the stand-in model cites all it is given.
    return [s for s in json.loads(sources[0]) if s["title"] != "Profile: Name"]


def test_a_saved_answer_is_used_cited_and_can_be_opened(client, seen):
    owner = make_owner("Maya Example")
    saved = add(client, owner).json()

    (source,) = ask(client, owner)

    assert "A made-up debugger" in seen[-1]
    assert (source["type"], source["id"]) == ("answer", saved["id"])
    assert source["title"] == f"Their own answer: {BODY['question']}"
    assert source["url"] == "https://example.com/tools"
    params = {"session_id": "a", "api_key": owner.chat_key}
    section = client.get(f"/api/v1/chat/sources/{saved['id']}", params=params).json()
    assert BODY["answer"] in section["passages"][0]["text"]


def test_switching_off_or_deleting_stops_it_being_used(client, seen):
    owner = make_owner("Maya Example")
    saved = add(client, owner).json()
    ask(client, owner)
    path = f"{URL}/{saved['id']}"
    params = {"session_id": "a", "api_key": owner.chat_key}

    client.patch(path, json={"active": False}, headers=key(owner))

    assert ask(client, owner, session_id="b") == []
    assert "debugger" not in seen[-1]
    assert client.get(f"/api/v1/chat/sources/{saved['id']}", params=params).status_code == 404
    assert client.delete(path, headers=key(owner)).status_code == 204
    assert client.get(URL, headers=key(owner)).json() == []


def test_an_edit_changes_what_is_used(client, seen):
    owner = make_owner("Maya Example")
    saved = add(client, owner).json()

    changed = client.patch(
        f"{URL}/{saved['id']}", json={"answer": "A made-up profiler."}, headers=key(owner)
    )

    assert changed.json()["question"] == BODY["question"]
    ask(client, owner)
    assert "profiler" in seen[-1] and "debugger" not in seen[-1]


def test_a_protected_question_is_still_declined(client, seen):
    owner = make_owner("Maya Example")
    add(client, owner, question="Are you married?", answer="A made-up yes.")

    assert ask(client, owner, "Are they married?") == []
    assert seen == []


def test_one_owner_cannot_reach_another_owners_answers(client, seen):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    theirs = add(client, maya).json()["id"]

    assert client.get(URL, headers=key(sam)).json() == []
    path = f"{URL}/{theirs}"
    assert client.patch(path, json={"active": False}, headers=key(sam)).status_code == 404
    assert client.delete(path, headers=key(sam)).status_code == 404
    assert ask(client, sam) == []
    assert "debugger" not in seen[-1]


@pytest.mark.parametrize(
    "body",
    [
        {"question": " ", "answer": "x"},
        {"question": "q", "answer": "x" * 4001},
        {"question": "q", "answer": "x", "owner_id": "someone-else"},
    ],
)
def test_a_bad_answer_is_refused(client, body):
    owner = make_owner("Maya Example")

    assert client.post(URL, json=body, headers=key(owner)).status_code == 422
