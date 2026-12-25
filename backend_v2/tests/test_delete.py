"""Deleting documents. All of them are made up."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app import main
from tests.conftest import APP_URL, make_owner
from tests.fakes import FakeLLM
from tests.test_jobs import admin, wait_for_status

DOCUMENT = b"# Parcel Tracker\n\n[Code](https://example.com/code)\n"
REPLY = json.dumps({"facts": [{"kind": "project", "title": "Parcel Tracker", "source_block": 0}]})


class HeldLLM(FakeLLM):
    """Waits for the test before answering, so a job can be caught part-way."""

    def __init__(self) -> None:
        super().__init__("project", REPLY)
        self.held = False

    async def complete(self, system, user, json_schema=None):
        while self.held:
            await asyncio.sleep(0.01)
        return await super().complete(system, user, json_schema)


@pytest.fixture
def llm(migrated_db, monkeypatch, tmp_path):
    admin("DELETE FROM ingestion_jobs")  # the queue is shared by all owners
    llm = HeldLLM()
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    monkeypatch.setattr(main.settings, "ingestion_mode", "embedded")
    monkeypatch.setattr(main.settings, "ingestion_poll_seconds", 0.01)
    monkeypatch.setattr(main, "create_llm", lambda settings: llm)
    return llm


@pytest.fixture
def client(llm):
    with TestClient(main.app) as client:
        yield client


@pytest.fixture
def owner(llm):
    return make_owner("Maya Example")


def key(owner) -> dict:
    return {"X-API-Key": owner.owner_key}


def upload(client, owner, data=DOCUMENT):
    return client.post("/api/v1/documents", headers=key(owner), files={"file": ("p.md", data)})


def delete(client, owner, document_id):
    return client.delete(f"/api/v1/documents/{document_id}", headers=key(owner))


def rows_for(document_id) -> dict[str, int]:
    """How many rows each table holds for a document, whichever tables those are."""
    tables = [
        name
        for (name,) in admin(
            "SELECT table_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name = 'document_id'"
        )
    ]
    counts = {"documents": admin("SELECT count(*) FROM documents WHERE id = :id", id=document_id)}
    for table in tables:
        counts[table] = admin(
            f"SELECT count(*) FROM {table} WHERE document_id = :id", id=document_id
        )
    return {table: rows[0][0] for table, rows in counts.items()}


def files_in(directory) -> list:
    return [path for path in directory.rglob("*") if path.is_file()]


def test_deleting_an_approved_document_leaves_nothing_behind(client, owner):
    document_id = upload(client, owner).json()["id"]
    wait_for_status(client, owner, document_id, "done")
    client.post(f"/api/v1/documents/{document_id}/approve", headers=key(owner))
    before = rows_for(document_id)
    assert set(before) >= {"documents", "ingestion_jobs", "facts", "links", "chunks"}
    assert all(before.values())

    response = delete(client, owner, document_id)

    assert response.status_code == 204
    assert not any(rows_for(document_id).values())
    assert files_in(main.settings.upload_dir) == []
    assert client.get(f"/api/v1/documents/{document_id}", headers=key(owner)).status_code == 404
    assert delete(client, owner, document_id).status_code == 404


def test_other_documents_are_left_alone(client, owner):
    kept = upload(client, owner, b"# Kept\n\nText.").json()["id"]
    removed = upload(client, owner).json()["id"]
    for document_id in (kept, removed):
        wait_for_status(client, owner, document_id, "done")

    delete(client, owner, removed)

    assert rows_for(kept)["documents"] == 1 and rows_for(kept)["chunks"] == 1
    assert len(files_in(main.settings.upload_dir)) == 1


def test_the_same_file_can_be_uploaded_again_afterwards(client, owner):
    first = upload(client, owner).json()["id"]
    wait_for_status(client, owner, first, "done")
    delete(client, owner, first)

    again = upload(client, owner)

    assert (again.status_code, again.json()["duplicate"]) == (201, False)


def test_a_document_can_be_deleted_while_it_is_being_processed(client, owner, llm, caplog):
    llm.held = True
    document_id = upload(client, owner).json()["id"]
    wait_for_status(client, owner, document_id, "running")

    assert delete(client, owner, document_id).status_code == 204
    llm.held = False
    # The next job only runs once the deleted one has finished.
    next_id = upload(client, owner, b"# Next\n\nText.").json()["id"]
    wait_for_status(client, owner, next_id, "done")

    assert not any(rows_for(document_id).values())
    assert "failed on attempt" not in caplog.text


def test_if_the_file_cannot_be_removed_the_document_stays(client, owner, monkeypatch):
    document_id = upload(client, owner).json()["id"]
    wait_for_status(client, owner, document_id, "done")

    def fail(file):
        raise OSError("disk unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(main.app.state.storage, "delete", fail)
        with pytest.raises(OSError):
            delete(client, owner, document_id)
    assert rows_for(document_id)["documents"] == 1

    assert delete(client, owner, document_id).status_code == 204


def test_only_the_owners_secret_key_can_delete(client, owner):
    document_id = upload(client, owner).json()["id"]
    wait_for_status(client, owner, document_id, "done")
    sam = make_owner("Sam Example")

    assert delete(client, sam, document_id).status_code == 404
    chat = client.delete(f"/api/v1/documents/{document_id}", headers={"X-API-Key": owner.chat_key})
    assert chat.status_code == 403
    assert client.delete(f"/api/v1/documents/{document_id}").status_code == 401
    assert rows_for(document_id)["documents"] == 1
