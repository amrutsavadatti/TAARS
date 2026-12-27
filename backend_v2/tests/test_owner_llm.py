"""Choosing a model. Every person, key and model here is made up, and none is called."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import main, owner_llm
from tests.conftest import APP_URL, key, make_owner
from tests.fakes import FakeLLM
from tests.test_jobs import admin

URL = "/api/v1/model"
KEY = "made-up-provider-key"
CHOICE = {"provider": "groq", "model": "made-up-model", "api_key": KEY}


@pytest.fixture
def client(migrated_db, monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    monkeypatch.setattr(main.settings, "secrets_key", SecretStr("made-up-secret-for-tests"))

    async def fine(llm):
        return None

    monkeypatch.setattr(owner_llm, "problem_with", fine)
    monkeypatch.setattr(owner_llm, "client_for", lambda *choice: choice)
    with TestClient(main.app) as client:
        yield client


def used_for(client, owner):
    models = client.app.state.models
    return client.portal.call(models.for_owner, owner.owner_id)


def stored(owner):
    ((value,),) = admin("SELECT llm FROM owner_settings WHERE owner_id = :o", o=owner.owner_id)
    return value


def test_their_choice_is_used_for_them_only(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")

    response = client.put(URL, json=CHOICE, headers=key(maya))

    assert response.status_code == 200
    assert used_for(client, maya) == ("groq", "made-up-model", KEY)
    assert used_for(client, sam) is client.app.state.llm


def test_the_key_is_stored_encrypted_and_never_sent_back(client):
    owner = make_owner("Maya Example")

    saved = client.put(URL, json=CHOICE, headers=key(owner))
    shown = client.get(URL, headers=key(owner))

    assert KEY not in saved.text + shown.text
    assert KEY not in str(stored(owner))
    assert (shown.json()["provider"], shown.json()["model"]) == ("groq", "made-up-model")


def test_a_saved_key_is_kept_only_for_the_same_provider(client):
    owner = make_owner("Maya Example")
    client.put(URL, json=CHOICE, headers=key(owner))

    renamed = {"provider": "groq", "model": "another-model"}
    moved = {"provider": "openrouter", "model": "another-model"}

    assert client.put(URL, json=renamed, headers=key(owner)).status_code == 200
    assert used_for(client, owner) == ("groq", "another-model", KEY)
    assert client.put(URL, json=moved, headers=key(owner)).status_code == 422


def test_a_model_that_fails_the_test_is_not_saved(client, monkeypatch):
    async def broken(llm):
        return "The provider didn't accept that API key."

    monkeypatch.setattr(owner_llm, "problem_with", broken)
    owner = make_owner("Maya Example")

    response = client.put(URL, json=CHOICE, headers=key(owner))

    assert (response.status_code, response.json()["detail"]) == (
        422,
        "The provider didn't accept that API key.",
    )
    assert used_for(client, owner) is client.app.state.llm


def test_going_back_to_the_servers_model(client):
    owner = make_owner("Maya Example")
    client.put(URL, json=CHOICE, headers=key(owner))

    client.put(URL, json={"provider": ""}, headers=key(owner))

    assert used_for(client, owner) is client.app.state.llm


def test_only_listed_providers_and_only_the_owner(client):
    owner = make_owner("Maya Example")
    own_address = {**CHOICE, "provider": "http://localhost:5433"}

    assert client.put(URL, json=own_address, headers=key(owner)).status_code == 422
    chat = client.put(URL, json=CHOICE, headers={"X-API-Key": owner.chat_key})
    assert chat.status_code in (401, 403)


def test_without_a_secrets_key_nothing_is_saved(client):
    client.app.state.models.box = None
    owner = make_owner("Maya Example")

    assert client.put(URL, json=CHOICE, headers=key(owner)).status_code == 503


def test_a_model_without_tools_does_not_pass():
    problem = asyncio.run(owner_llm.problem_with(FakeLLM('{"ok": true}')))

    assert "tool calling" in problem


@pytest.mark.parametrize(
    "address, service",
    [("https://integrate.api.nvidia.com/v1", "NVIDIA"), ("https://api.openai.com/v1", "")],
)
def test_a_free_server_model_is_named(address, service):
    settings = main.settings.model_copy(update={"llm_base_url": address})

    assert owner_llm.free_service(settings) == service
