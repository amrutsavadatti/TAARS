"""The booking link. Every person and link here is made up."""

import pytest

from tests.conftest import key, make_owner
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
