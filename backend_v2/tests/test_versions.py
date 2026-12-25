"""Replacing a document with a new version. All documents are made up."""

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app import main
from app.storage.db import create_engine as create_async_engine
from app.storage.db import create_session_factory, owner_session
from app.storage.live import live_chunks
from app.storage.models import Document
from tests.conftest import APP_URL, make_owner
from tests.test_jobs import admin, wait_for_status

OLD = b"# Parcel Tracker\n\nThe old description."
NEW = b"# Parcel Tracker\n\nThe new description."


@pytest.fixture
def client(migrated_db, monkeypatch, tmp_path):
    admin("DELETE FROM ingestion_jobs")  # the queue is shared by all owners
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    monkeypatch.setattr(main.settings, "ingestion_mode", "embedded")
    monkeypatch.setattr(main.settings, "ingestion_poll_seconds", 0.01)
    with TestClient(main.app) as client:
        yield client


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


def key(owner) -> dict:
    return {"X-API-Key": owner.owner_key}


def send(client, owner, path, data):
    return client.post(path, headers=key(owner), files={"file": ("p.md", data)})


def processed(client, owner, response) -> str:
    document_id = response.json()["id"]
    wait_for_status(client, owner, document_id, "done")
    return document_id


def approve(client, owner, document_id):
    return client.post(f"/api/v1/documents/{document_id}/approve", headers=key(owner))


def new_version(client, owner, document_id, data=NEW):
    return send(client, owner, f"/api/v1/documents/{document_id}/versions", data)


@pytest.fixture
def approved(client, owner) -> str:
    """An approved document, ready to be replaced."""
    document_id = processed(client, owner, send(client, owner, "/api/v1/documents", OLD))
    approve(client, owner, document_id)
    return document_id


def live(owner) -> list[str]:
    async def read():
        engine = create_async_engine(APP_URL)
        async with owner_session(create_session_factory(engine), owner.owner_id) as session:
            found = [c.content for c in await session.scalars(live_chunks(owner.owner_id))]
        await engine.dispose()
        return found

    return asyncio.run(read())


def files() -> list[str]:
    root = main.settings.upload_dir
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def listed(client, owner) -> list[tuple]:
    documents = client.get("/api/v1/documents", headers=key(owner)).json()
    return sorted((d["version"], d["id"], d["replaces_id"]) for d in documents)


def test_the_old_version_stays_live_until_the_new_one_is_approved(client, owner, approved):
    response = new_version(client, owner, approved)

    assert response.status_code == 201
    assert (response.json()["version"], response.json()["replaces_id"]) == (2, approved)
    assert live(owner) == ["The old description."]  # while it is processed
    new = processed(client, owner, response)
    assert live(owner) == ["The old description."]  # and while it waits for review
    assert len(files()) == 2

    assert approve(client, owner, new).status_code == 200

    assert live(owner) == ["The new description."]
    assert listed(client, owner) == [(2, new, None)]
    assert files() == [f"{owner.owner_id}/{new}/v2/original.md"]
    for table in ("chunks", "ingestion_jobs"):
        assert admin(f"SELECT count(*) FROM {table} WHERE document_id = :id", id=approved)[0][0] == 0


def test_a_version_after_that_is_numbered_on(client, owner, approved):
    second = processed(client, owner, new_version(client, owner, approved))
    approve(client, owner, second)

    third = new_version(client, owner, second, b"# Parcel Tracker\n\nThird.")

    assert third.json()["version"] == 3


def test_deleting_the_new_version_leaves_the_old_one_live(client, owner, approved):
    new = processed(client, owner, new_version(client, owner, approved))

    client.delete(f"/api/v1/documents/{new}", headers=key(owner))

    assert live(owner) == ["The old description."]
    assert listed(client, owner) == [(1, approved, None)]
    assert len(files()) == 1


def test_deleting_the_document_also_removes_the_waiting_version(client, owner, approved):
    processed(client, owner, new_version(client, owner, approved))

    response = client.delete(f"/api/v1/documents/{approved}", headers=key(owner))

    assert response.status_code == 204
    assert (listed(client, owner), live(owner), files()) == ([], [], [])


def test_only_one_new_version_waits_at_a_time(client, owner, approved):
    new = processed(client, owner, new_version(client, owner, approved))

    other = new_version(client, owner, approved, b"# Parcel Tracker\n\nAnother.")
    onto_waiting = new_version(client, owner, new, b"# Parcel Tracker\n\nOn top.")
    repeat = new_version(client, owner, approved)

    assert (other.status_code, onto_waiting.status_code) == (409, 409)
    assert (repeat.status_code, repeat.json()["duplicate"], repeat.json()["id"]) == (200, True, new)
    assert len(files()) == 2


def test_the_current_file_is_not_a_new_version(client, owner, approved):
    response = new_version(client, owner, approved, OLD)

    assert (response.status_code, response.json()["duplicate"]) == (200, True)
    assert response.json()["id"] == approved and len(files()) == 1


def test_another_owner_cannot_replace_a_document(client, owner, approved):
    sam = make_owner("Sam Example")

    assert new_version(client, sam, approved).status_code == 404
    assert new_version(client, owner, uuid.uuid4()).status_code == 404
    assert live(owner) == ["The old description."]

    # Nor can the database be made to do it.
    async def plant():
        engine = create_async_engine(APP_URL)
        try:
            async with owner_session(create_session_factory(engine), sam.owner_id) as session:
                session.add(
                    Document(owner_id=sam.owner_id, filename="x.md", content_hash="x",
                             size_bytes=1, replaces_id=uuid.UUID(approved))
                )
        finally:
            await engine.dispose()

    with pytest.raises(IntegrityError, match="foreign key"):
        asyncio.run(plant())
