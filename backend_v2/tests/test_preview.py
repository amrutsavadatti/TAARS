"""The owner trying the widget inside the app. The models are fakes."""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api.auth import PREVIEW_KEY
from app.graph import nodes
from app.graph.state import Evidence, Finding, QuestionPart
from tests.conftest import APP_URL
from tests.fakes import FakeLLM
from tests.test_login import new_account, sign_in

URL = "/api/v1/chat/stream"
OWN_PAGE = {"Sec-Fetch-Site": "same-origin"}


@pytest.fixture
def client(migrated_db, monkeypatch):
    async def split(question, history, llm):
        return [QuestionPart(question)]

    async def research(part, context, profile=()):
        return Finding("none")

    monkeypatch.setattr(nodes, "split_into_parts", split)
    monkeypatch.setattr(nodes, "research_part", research)
    monkeypatch.setattr(main, "create_llm", lambda settings: FakeLLM("unused"))
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "chat_daily_limit", 1)
    with TestClient(main.app) as client:
        yield client


def ask(client, api_key=PREVIEW_KEY, headers=OWN_PAGE):
    params = {"q": "Do they know Rust?", "session_id": "p", "api_key": api_key}
    return client.get(URL, params=params, headers=headers)


def gaps(client, owner):
    return client.get("/api/v1/gaps", headers={"X-API-Key": owner.owner_key}).json()


def test_the_signed_in_owner_can_try_it_past_the_limit_without_logging_gaps(client):
    owner, email = new_account()
    sign_in(client, email)

    replies = [ask(client).text for _ in range(3)]

    assert all("couldn't find anything" in reply for reply in replies)
    assert not any("rate_limit" in reply for reply in replies)
    assert gaps(client, owner) == []
    # A visitor still has the whole limit, and their question is logged.
    assert "rate_limit" not in ask(client, owner.chat_key, {}).text
    assert "rate_limit" in ask(client, owner.chat_key, {}).text
    assert len(gaps(client, owner)) == 1


def test_it_needs_a_login(client):
    assert ask(client).status_code == 401


@pytest.mark.parametrize("headers", [{}, {"Sec-Fetch-Site": "same-site"}])
def test_another_page_cannot_use_the_login(client, headers):
    _, email = new_account()
    sign_in(client, email)

    assert ask(client, headers=headers).status_code == 403


def test_a_made_up_key_is_still_refused(client):
    _, email = new_account()
    sign_in(client, email)

    assert ask(client, "not-a-key").status_code == 401


def test_sources_open_only_for_what_this_owner_was_shown(client):
    _, email = new_account()
    sign_in(client, email)

    response = client.get(
        "/api/v1/chat/sources/00000000-0000-0000-0000-000000000000",
        params={"session_id": "p", "api_key": PREVIEW_KEY},
        headers=OWN_PAGE,
    )

    assert response.status_code == 404
