"""The chat endpoint. The models are fakes and all the data is made up."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api.chat import ERROR_MESSAGE, MAX_QUESTION_LENGTH
from app.graph import nodes
from app.graph.state import Evidence, Finding, QuestionPart, Source
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeLLM
from tests.test_jobs import admin
from tests.test_lookups import add, chunk, fact, link

URL = "/api/v1/chat/stream"
REPLY = "They built a parcel tracker [S1]."


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


@pytest.fixture
def evidence(owner, monkeypatch):
    """A project with two links, which research "finds"."""
    project = fact("project", "Parcel Tracker")
    add(
        owner,
        project,
        link("https://example.com/code", "Code", fact_id=project.id),
        link("https://example.com/demo", "Demo", fact_id=project.id),
    )

    async def split(question, history, llm):
        return [QuestionPart(question), QuestionPart("How old are they?", "protected")]

    async def research(part, context, profile=()):
        return Finding("enough", (Evidence(project.id, "project: Parcel Tracker"),))

    monkeypatch.setattr(nodes, "split_into_parts", split)
    monkeypatch.setattr(nodes, "research_part", research)
    return project


@pytest.fixture
def client(migrated_db, monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    monkeypatch.setattr(main, "create_llm", lambda settings: FakeLLM(REPLY))
    with TestClient(main.app) as client:
        yield client


def read(response) -> tuple[list[tuple[str, object]], str]:
    """The events in order, and the answer as the widget would put it together."""
    events = []
    for block in response.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        data = lines["data"]
        events.append((lines.get("event", "message"), data if data == "[DONE]" else json.loads(data)))
    text = "".join(d for name, d in events if name == "message" and d != "[DONE]")
    return events, text


def ask(client, owner, question="What did they build?", **params):
    """As the widget does it: everything in the query string."""
    params = {"q": question, "session_id": "s1", "api_key": owner.chat_key, **params}
    return client.get(URL, params=params)


def test_it_streams_the_answer_then_metadata_then_done(client, owner, evidence):
    response = ask(client, owner)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events, text = read(response)
    names = [name for name, _ in events]
    assert names[-3:] == ["answer_metadata", "answer_sources", "message"]
    assert events[-1][1] == "[DONE]"
    assert set(names[:-3]) == {"message"} and len(names) > 4  # in pieces
    assert text.startswith(REPLY)


def test_the_metadata_has_every_field_the_widget_reads(client, owner, evidence):
    events, _ = read(ask(client, owner))

    metadata = dict(events)["answer_metadata"]
    assert metadata == {
        "status": "PARTIAL",
        "evidence": [
            {
                "source_type": "fact",
                "source_id": str(evidence.id),
                "title": "[S1] Parcel Tracker",
                "quote": "",
            }
        ],
        "snapshot_version": 0,
        "knowledge_backend": "v2_graph",
        "knowledge_backend_version": "1",
        "unsupported_questions": ["How old are they?"],
    }
    assert [s["url"] for s in dict(events)["answer_sources"]] == [
        "https://example.com/code",
        "https://example.com/demo",
    ]


def test_turns_are_saved_under_the_session(client, owner, evidence):
    ask(client, owner)
    ask(client, owner, "And the demo?")

    rows = admin("SELECT question FROM messages WHERE owner_id = :id ORDER BY number", id=owner.owner_id)
    assert [r[0] for r in rows] == ["What did they build?", "And the demo?"]


def test_without_a_session_id_one_is_made(client, owner, evidence):
    response = client.get(URL, params={"q": "hi?"}, headers={"X-API-Key": owner.chat_key})

    assert response.status_code == 200 and response.headers["x-session-id"]


def test_the_widgets_extra_parameters_are_accepted(client, owner, evidence):
    response = ask(client, owner, visitor_email="v@example.com", visitor_name="V")

    assert response.status_code == 200


@pytest.mark.parametrize(
    "params, status",
    [
        ({"api_key": ""}, 401),
        ({"api_key": "wrong"}, 401),
        ({"q": ""}, 422),
        ({"q": "   "}, 422),
        ({"q": "x" * (MAX_QUESTION_LENGTH + 1)}, 422),
        ({"session_id": "x" * 201}, 422),
    ],
)
def test_bad_requests_are_refused_before_any_model_call(client, owner, params, status):
    response = ask(client, owner, **params)

    assert response.status_code == status
    assert main.app.state.llm.calls == []


def test_the_owner_key_is_not_a_chat_key(client, owner):
    assert ask(client, owner, api_key=owner.owner_key).status_code == 403


def test_a_failure_ends_the_stream_with_a_message(client, owner, monkeypatch):
    async def broken(question, history, llm):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(nodes, "split_into_parts", broken)

    events, text = read(ask(client, owner))

    assert text == ERROR_MESSAGE and events[-1][1] == "[DONE]"


def test_the_answer_survives_a_failure_to_save_it(client, owner, evidence, monkeypatch):
    async def broken(*args):
        raise RuntimeError("database gone")

    monkeypatch.setattr(nodes, "save_turn", broken)

    events, text = read(ask(client, owner))

    assert text.startswith(REPLY) and ERROR_MESSAGE not in text
    assert "answer_metadata" in dict(events)


def test_a_browser_on_another_site_can_chat_but_not_change_anything(client, owner, evidence):
    site = {"Origin": "https://portfolio.example.com"}

    response = client.get(URL, params={"q": "hi?", "api_key": owner.chat_key}, headers=site)
    preflight = client.options(
        "/api/v1/settings",
        headers={**site, "Access-Control-Request-Method": "PUT",
                 "Access-Control-Request-Headers": "x-api-key"},
    )

    assert response.headers["access-control-allow-origin"] == "*"
    assert preflight.status_code == 400


def test_cited_links_are_written_in_the_answer_too(client, owner, evidence):
    _, answer = read(ask(client, owner))

    assert answer.endswith(
        "\n\nLinks:\nParcel Tracker: https://example.com/code"
        "\nParcel Tracker: https://example.com/demo"
    )


def test_a_link_already_in_the_answer_is_not_listed_twice():
    link = Source("S1", uuid.uuid4(), "profile", "Profile: GitHub", "https://example.com/me")

    assert nodes.links_block([link], "GitHub: https://example.com/me [S1]") == ""
    assert "https://example.com/me" in nodes.links_block([link], "See their code [S1].")
