"""The owner's questionnaire. Every person here is made up."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import main
from app.profile import FIELDS
from app.storage.db import create_engine, create_session_factory, owner_session
from tests.conftest import APP_URL, make_owner


@pytest.fixture
def client(migrated_db, monkeypatch):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    with TestClient(main.app) as client:
        yield client


def key(owner):
    return {"X-API-Key": owner.owner_key}


def save(client, owner, **fields):
    return client.put("/api/v1/profile", json={"fields": fields}, headers=key(owner))


def read(client, owner):
    fields = client.get("/api/v1/profile", headers=key(owner)).json()["fields"]
    return {field["key"]: field for field in fields}


def test_a_new_owner_has_only_their_name_filled_in(client):
    fields = read(client, make_owner("Maya Example"))

    assert list(fields) == [field.key for field in FIELDS]
    name = fields.pop("name")
    assert (name["value"], name["share"]) == ("Maya Example", True)
    assert all(f["value"] == "" and f["share"] is False for f in fields.values())
    assert fields["notice_period"]["logistics"] is True
    assert "gender" not in fields


def test_saved_fields_come_back(client):
    owner = make_owner("Maya Example")

    response = save(
        client,
        owner,
        name={"value": "  Maya Example ", "share": True},
        github={"value": "github.com/maya-example"},
        motivation={"value": "Made-up reason.\nA second line.", "share": True},
    )

    assert response.status_code == 200
    fields = read(client, owner)
    assert (fields["name"]["value"], fields["name"]["share"]) == ("Maya Example", True)
    assert fields["github"]["value"] == "https://github.com/maya-example"
    assert fields["github"]["share"] is False
    assert "\n" in fields["motivation"]["value"]


def test_saving_replaces_the_whole_form(client):
    owner = make_owner("Maya Example")
    save(client, owner, phone={"value": "555-0100"}, headline={"value": "Made-up engineer"})

    save(client, owner, headline={"value": "Still made up"}, phone={"value": ""})

    fields = read(client, owner)
    assert fields["headline"]["value"] == "Still made up"
    assert fields["phone"]["value"] == ""


def test_one_owners_profile_is_invisible_to_another(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    save(client, maya, headline={"value": "Made-up engineer", "share": True})

    save(client, sam, headline={"value": "Made-up designer"})

    assert read(client, maya)["name"]["value"] == "Maya Example"
    assert read(client, sam)["name"]["value"] == "Sam Example"

    async def count_without_a_filter(owner):
        engine = create_engine(APP_URL)
        async with owner_session(create_session_factory(engine), owner.owner_id) as session:
            found = await session.scalar(text("SELECT count(*) FROM profile_answers"))
        await engine.dispose()
        return found

    assert asyncio.run(count_without_a_filter(maya)) == 1


@pytest.mark.parametrize(
    "fields",
    [
        {"gender": {"value": "x"}},
        {"email": {"value": "not-an-email"}},
        {"website": {"value": "javascript:alert(1)"}},
        {"name": {"value": "two\nlines"}},
        {"headline": {"value": "x" * 201}},
        {"name": {"value": "Maya", "share": "no"}},
        {"name": {"value": "Maya", "owner_id": "someone-else"}},
    ],
)
def test_a_bad_field_is_refused_and_nothing_changes(client, fields):
    owner = make_owner("Maya Example")
    save(client, owner, headline={"value": "Made-up engineer"})

    assert save(client, owner, **fields).status_code == 422
    assert read(client, owner)["headline"]["value"] == "Made-up engineer"


def test_it_needs_the_owner_key(client):
    owner = make_owner("Maya Example")

    response = client.get("/api/v1/profile", headers={"X-API-Key": owner.chat_key})

    assert response.status_code == 403
    assert client.get("/api/v1/profile").status_code == 401
