"""The widget's picture. Every person and picture here is made up."""

import base64

import pytest

from tests.conftest import key, make_owner
from tests.test_similar import client  # noqa: F401  (client is a fixture)

URL = "/api/v1/avatar"


def data_url(data: bytes, kind="png") -> str:
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"


PICTURE = data_url(b"\x89PNG\r\n\x1a\n" + b"made-up")


def shown_to_visitors(client, owner):
    params = {"api_key": owner.chat_key}
    return client.get("/api/v1/chat/owner", params=params).json()["avatar"]


def test_a_saved_picture_reaches_that_owners_widget_only(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")

    client.put(URL, json={"image": PICTURE}, headers=key(maya))

    assert client.get(URL, headers=key(maya)).json() == {"image": PICTURE}
    assert shown_to_visitors(client, maya) == PICTURE
    assert shown_to_visitors(client, sam) is None
    client.put(URL, json={"image": ""}, headers=key(maya))
    assert shown_to_visitors(client, maya) is None


@pytest.mark.parametrize(
    "image",
    [
        "https://example.com/me.png",
        data_url(b"<svg onload=alert(1)>", "svg+xml"),
        data_url(b"<html>"),  # says PNG, but isn't
        "data:image/png;base64,not base64!",
        data_url(b"\x89PNG\r\n\x1a\n" + b"0" * 110_000),  # too big
    ],
)
def test_only_a_small_png_is_saved(client, image):
    owner = make_owner("Maya Example")

    assert client.put(URL, json={"image": image}, headers=key(owner)).status_code == 422


def test_a_chat_key_cannot_change_it(client):
    owner = make_owner("Maya Example")

    response = client.put(URL, json={"image": PICTURE}, headers={"X-API-Key": owner.chat_key})

    assert response.status_code in (401, 403)
