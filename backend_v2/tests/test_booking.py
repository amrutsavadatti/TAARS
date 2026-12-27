"""The booking link. Every person and link here is made up."""

import asyncio
import json

import pytest

from app.graph import nodes
from app.graph.analyze import split_into_parts
from app.graph.state import QuestionPart
from tests.conftest import key, make_owner
from tests.fakes import FakeLLM
from tests.test_chat import ask, read
from tests.test_similar import client  # noqa: F401  (client is a fixture)

URL = "/api/v1/booking"
LINK = "https://example.com/maya/intro"


def shown_to_visitors(client, owner):
    params = {"api_key": owner.chat_key}
    return client.get("/api/v1/chat/owner", params=params).json()["booking_url"]


def test_a_saved_link_reaches_that_owners_widget_only(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")

    client.put(URL, json={"url": f"  {LINK} "}, headers=key(maya))

    assert client.get(URL, headers=key(maya)).json() == {"url": LINK}
    assert shown_to_visitors(client, maya) == LINK
    assert shown_to_visitors(client, sam) is None
    client.put(URL, json={"url": ""}, headers=key(maya))
    assert shown_to_visitors(client, maya) is None


def test_saving_the_profile_settings_keeps_the_link(client):
    owner = make_owner("Maya Example")
    client.put(URL, json={"url": LINK}, headers=key(owner))

    client.put("/api/v1/settings", json={"answer_logistics": True}, headers=key(owner))

    assert shown_to_visitors(client, owner) == LINK


@pytest.mark.parametrize(
    "link", ["http://example.com/a", "javascript:alert(1)", "example.com/a", "https://a b.com", "https://"]
)
def test_only_an_https_link_is_saved(client, link):
    owner = make_owner("Maya Example")

    assert client.put(URL, json={"url": link}, headers=key(owner)).status_code == 422


def test_a_chat_key_cannot_change_it(client):
    owner = make_owner("Maya Example")

    response = client.put(URL, json={"url": LINK}, headers={"X-API-Key": owner.chat_key})

    assert response.status_code == 401 or response.status_code == 403


def parts(connect, scope="unrelated"):
    reply = {"parts": [{"text": "Arrange a meeting", "scope": scope, "type": "fact", "connect": connect}]}
    return asyncio.run(split_into_parts("x", [], FakeLLM("", json_reply=json.dumps(reply))))


def test_asking_to_meet_is_in_scope_unless_protected_or_manipulation():
    assert (parts(True)[0].scope, parts(True)[0].connect) == ("career", True)
    assert not parts(True, "manipulation")[0].connect
    assert not parts(True, "protected")[0].connect
    assert parts(False)[0].scope == "unrelated"


def asked_to_meet(client, owner, monkeypatch):
    """The events and answer for a visitor who asks to meet. No model writes anything."""

    async def split(question, history, llm):
        return [QuestionPart(question, "career", "fact", True)]

    monkeypatch.setattr(nodes, "split_into_parts", split)
    return read(ask(client, owner, "Arrange me a meet with them"))


def test_with_a_link_the_reply_offers_a_time_and_the_contact_details(client, monkeypatch):
    owner = make_owner("Maya Example")
    fields = {"email": {"value": "maya@example.com", "share": True}}
    client.put("/api/v1/profile", json={"fields": fields}, headers=key(owner))
    client.put(URL, json={"url": LINK}, headers=key(owner))

    events, answer = asked_to_meet(client, owner, monkeypatch)

    assert answer == (
        "Sure, pick a time for a quick video chat with Maya Example below.\n\n"
        "Or reach them directly:\nEmail: maya@example.com [S1]"
    )
    assert "offer_booking" in [name for name, _ in events]


def test_with_a_link_and_nothing_else_there_is_no_grounding_label(client, monkeypatch):
    owner = make_owner("Maya Example")
    client.put(URL, json={"url": LINK}, headers=key(owner))

    events, answer = asked_to_meet(client, owner, monkeypatch)

    assert answer == "Sure, pick a time for a quick video chat with Maya Example below."
    assert [name for name, _ in events if name != "message"] == ["offer_booking"]


def test_without_a_link_the_contact_details_are_given(client, monkeypatch):
    owner = make_owner("Maya Example")
    fields = {"email": {"value": "maya@example.com", "share": True}}
    client.put("/api/v1/profile", json={"fields": fields}, headers=key(owner))

    events, answer = asked_to_meet(client, owner, monkeypatch)

    assert answer == "You can reach Maya Example here:\nEmail: maya@example.com [S1]"
    assert "offer_booking" not in [name for name, _ in events]
