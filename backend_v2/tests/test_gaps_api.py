"""Listing, dismissing and answering unanswered questions. All of it is made up."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.storage.db import create_engine, create_session_factory
from app.storage.gaps import save_gaps
from tests.conftest import APP_URL, make_owner

URL = "/api/v1/gaps"


@pytest.fixture
def client(migrated_db, monkeypatch):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    with TestClient(main.app) as client:
        yield client


def asked(owner, *questions):
    async def run():
        engine = create_engine(APP_URL)
        for question in questions:  # one at a time, so each has its own time
            await save_gaps(create_session_factory(engine), owner.owner_id, [question])
        await engine.dispose()

    asyncio.run(run())


def key(owner):
    return {"X-API-Key": owner.owner_key}


def gaps(client, owner):
    return client.get(URL, headers=key(owner)).json()


def test_the_same_question_is_listed_once_with_how_often_it_was_asked(client):
    owner = make_owner("Maya Example")
    asked(owner, "Do they know Rust?", "Do they know Go?", "do they know rust?")

    listed = gaps(client, owner)

    assert [(g["question"], g["times_asked"]) for g in listed] == [
        ("do they know rust?", 2),
        ("Do they know Go?", 1),
    ]


def test_dismissing_removes_every_time_it_was_asked(client):
    owner = make_owner("Maya Example")
    asked(owner, "Do they know Rust?", "Do they know Go?", "do they know rust?")
    rust = gaps(client, owner)[0]["id"]

    assert client.delete(f"{URL}/{rust}", headers=key(owner)).status_code == 204

    assert [g["question"] for g in gaps(client, owner)] == ["Do they know Go?"]


def test_answering_a_question_takes_it_off_the_list(client):
    owner = make_owner("Maya Example")
    asked(owner, "Do they know Rust?")
    gap = gaps(client, owner)[0]
    body = {"question": gap["question"], "answer": "A made-up yes.", "gap_id": gap["id"]}

    response = client.post("/api/v1/answers", json=body, headers=key(owner))

    assert response.status_code == 201
    assert gaps(client, owner) == []


def test_one_owner_cannot_see_or_close_another_owners_gaps(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    asked(maya, "Do they know Rust?")
    theirs = gaps(client, maya)[0]["id"]

    assert gaps(client, sam) == []
    assert client.delete(f"{URL}/{theirs}", headers=key(sam)).status_code == 404
    body = {"question": "q", "answer": "a", "gap_id": theirs}
    assert client.post("/api/v1/answers", json=body, headers=key(sam)).status_code == 201
    assert len(gaps(client, maya)) == 1
