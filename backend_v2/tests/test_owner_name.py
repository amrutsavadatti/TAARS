"""The owner's name has one home. Every person here is made up."""

from tests.conftest import make_owner
from tests.test_similar import client, key  # noqa: F401  (client is a fixture)

PROFILE = "/api/v1/profile"


def chat_name(client, owner):
    return client.get("/api/v1/chat/owner", params={"api_key": owner.chat_key}).json()["name"]


def save(client, owner, **fields):
    response = client.put(PROFILE, json={"fields": fields}, headers=key(owner))
    assert response.status_code == 200
    return {f["key"]: f for f in response.json()["fields"]}["name"]


def test_the_profile_and_the_chat_show_and_change_the_same_name(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    assert save(client, maya, headline={"value": "x"})["value"] == "Maya Example"

    saved = save(client, maya, name={"value": "Maya R. Example"})

    assert (saved["value"], saved["share"]) == ("Maya R. Example", True)
    assert chat_name(client, maya) == "Maya R. Example"
    assert chat_name(client, sam) == "Sam Example"


def test_an_empty_name_keeps_the_old_one(client):
    owner = make_owner("Maya Example")

    assert save(client, owner, name={"value": "  "})["value"] == "Maya Example"


def test_the_name_needs_a_key(client):
    assert client.get("/api/v1/chat/owner", params={"api_key": "wrong"}).status_code == 401
