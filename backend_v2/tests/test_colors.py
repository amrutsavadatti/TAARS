"""The widget's colours. Every person here is made up."""

import pytest

from tests.conftest import key, make_owner
from tests.test_similar import client  # noqa: F401  (client is a fixture)

URL = "/api/v1/colors"


def shown_to_visitors(client, owner):
    params = {"api_key": owner.chat_key}
    return client.get("/api/v1/chat/owner", params=params).json()["colors"]


def test_saved_colours_reach_that_owners_widget_only(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")

    client.put(URL, json={"primary": "#AA3300", "background": "#101010"}, headers=key(maya))

    saved = {"primary": "#aa3300", "background": "#101010", "text": ""}
    assert client.get(URL, headers=key(maya)).json() == saved
    assert shown_to_visitors(client, maya) == {"primary": "#aa3300", "background": "#101010"}
    assert shown_to_visitors(client, sam) is None
    client.put(URL, json={}, headers=key(maya))
    assert shown_to_visitors(client, maya) is None


@pytest.mark.parametrize("value", ["red", "#fff", "#12345g", "#123456;}", "#123456\n", "url(x)"])
def test_only_a_hex_colour_is_saved(client, value):
    owner = make_owner("Maya Example")

    assert client.put(URL, json={"primary": value}, headers=key(owner)).status_code == 422


def test_a_chat_key_cannot_change_them(client):
    owner = make_owner("Maya Example")

    response = client.put(URL, json={}, headers={"X-API-Key": owner.chat_key})

    assert response.status_code in (401, 403)
