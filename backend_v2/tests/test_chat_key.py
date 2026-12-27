"""Replacing the chat key. Every account here is made up."""

import pytest
from fastapi.testclient import TestClient

from app import main
from tests.conftest import APP_URL, make_owner
from tests.test_login import HEADERS, new_account, sign_in

URL = "/api/v1/chat-key"
SOURCE = "/api/v1/chat/sources/00000000-0000-0000-0000-000000000000"


@pytest.fixture
def client(migrated_db, monkeypatch):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    with TestClient(main.app) as client:
        yield client


def chat_status(client, key):
    """404 means the key was accepted: there is just no such source."""
    return client.get(SOURCE, params={"session_id": "s", "api_key": key}).status_code


def test_a_new_key_works_and_the_old_one_stops(client):
    owner, email = new_account()
    other = make_owner("Sam Example")
    sign_in(client, email)

    response = client.post(URL, headers=HEADERS)

    new = response.json()["chat_key"]
    assert response.status_code == 201 and new.startswith("taars_chat_")
    assert chat_status(client, new) == 404
    assert chat_status(client, owner.chat_key) == 401
    # The owner key and other owners are untouched.
    documents = client.get("/api/v1/documents", headers={"X-API-Key": owner.owner_key})
    assert documents.status_code == 200
    assert chat_status(client, other.chat_key) == 404


def test_only_the_owner_can_replace_it(client):
    owner, email = new_account()

    assert client.post(URL, headers={"X-API-Key": owner.chat_key}).status_code == 403
    assert client.post(URL).status_code == 401
    sign_in(client, email)
    assert client.post(URL).status_code == 403  # the cookie without the app header
    assert chat_status(client, owner.chat_key) == 404
