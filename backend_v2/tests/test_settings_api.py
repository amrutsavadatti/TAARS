"""The settings endpoints."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import main
from app.storage.models import OwnerSetting
from app.storage.db import owner_session
from tests.conftest import APP_URL, make_owner


@pytest.fixture
def client(migrated_db, monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    with TestClient(main.app) as client:
        yield client


def headers(key: str) -> dict:
    return {"X-API-Key": key}


def test_an_owner_reads_and_changes_their_settings(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    path = "/api/v1/settings"

    assert client.get(path, headers=headers(maya.owner_key)).json() == {"answer_logistics": False}
    response = client.put(path, headers=headers(maya.owner_key), json={"answer_logistics": True})

    assert response.status_code == 200
    assert client.get(path, headers=headers(maya.owner_key)).json() == {"answer_logistics": True}
    assert client.get(path, headers=headers(sam.owner_key)).json() == {"answer_logistics": False}


@pytest.mark.parametrize(
    "body",
    [{}, {"answer_logistics": "no"}, {"answer_logistics": 1}, {"answer_logistics": True, "owner_id": "x"}],
)
def test_unclear_changes_are_refused(client, body):
    owner = make_owner("Maya Example")

    response = client.put("/api/v1/settings", headers=headers(owner.owner_key), json=body)

    assert response.status_code == 422


def test_the_public_chat_key_cannot_change_settings(client):
    owner = make_owner("Maya Example")

    response = client.put(
        "/api/v1/settings", headers=headers(owner.chat_key), json={"answer_logistics": True}
    )

    assert response.status_code == 403


def test_row_level_security_hides_other_owners_settings(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    client.put("/api/v1/settings", headers=headers(maya.owner_key), json={"answer_logistics": True})

    async def read_as_sam():
        async with owner_session(main.app.state.sessions, sam.owner_id) as session:
            return list(await session.scalars(select(OwnerSetting)))

    assert client.portal.call(read_as_sam) == []
