"""Reviewing and approving extracted content. All documents are made up."""

import asyncio
import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app import main
from app.storage.db import create_engine as create_async_engine
from app.storage.db import create_session_factory, owner_session
from app.storage.live import live_chunks, live_facts, live_links
from tests.conftest import ADMIN_URL, APP_URL, make_owner
from tests.fakes import FakeEmbedder, FakeLLM
from tests.test_jobs import admin, press_process, wait_for_status

DOCUMENT = b"""# Parcel Tracker

Shows where parcels are.

# Tide Clock

Paid 90000. [Code](https://example.com/tide)
"""
# Blocks: 0 heading, 1 text, 2 heading, 3 text.
FACTS = [
    {"kind": "project", "title": "Parcel Tracker", "source_block": 0},
    {"kind": "project", "title": "Tide Clock", "source_block": 2},
]


class Review:
    """One owner's uploaded and processed document, and calls on it."""

    def __init__(self, client, owner, embedder):
        self.client, self.owner, self.embedder = client, owner, embedder
        self.headers = {"X-API-Key": owner.owner_key}
        response = client.post(
            "/api/v1/documents", headers=self.headers, files={"file": ("p.md", DOCUMENT)}
        )
        self.id = response.json()["id"]
        press_process(client, owner)
        wait_for_status(client, owner, self.id, "done")

    def get(self) -> dict:
        return self.client.get(f"/api/v1/documents/{self.id}", headers=self.headers).json()

    def approve(self, headers=None):
        return self.client.post(
            f"/api/v1/documents/{self.id}/approve", headers=headers or self.headers
        )

    def change(self, kind: str, item: dict, headers=None, **values):
        return self.client.patch(
            f"/api/v1/documents/{self.id}/{kind}/{item['id']}",
            headers=headers or self.headers,
            json=values,
        )

    def live(self) -> tuple[list, list, list]:
        """What visitors could see: chunk text, fact titles and link URLs."""

        async def read():
            engine = create_async_engine(APP_URL)
            async with owner_session(create_session_factory(engine), self.owner.owner_id) as s:
                me = self.owner.owner_id
                found = (
                    sorted(c.content for c in await s.scalars(live_chunks(me))),
                    sorted(f.title for f in await s.scalars(live_facts(me))),
                    sorted(k.url for k in await s.scalars(live_links(me))),
                )
            await engine.dispose()
            return found

        return asyncio.run(read())


@pytest.fixture
def review(migrated_db, monkeypatch, tmp_path):
    admin("DELETE FROM ingestion_jobs")  # the queue is shared by all owners
    embedder = FakeEmbedder()
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    monkeypatch.setattr(main.settings, "ingestion_mode", "embedded")
    monkeypatch.setattr(main, "create_embedder", lambda settings: embedder)
    monkeypatch.setattr(
        main, "create_llm", lambda settings: FakeLLM("project", json.dumps({"facts": FACTS}))
    )
    with TestClient(main.app) as client:
        yield Review(client, make_owner("Maya Example"), embedder)


def test_the_owner_sees_what_was_extracted(review):
    detail = review.get()

    assert [c["content"] for c in detail["chunks"]] == [
        "Shows where parcels are.",
        "Paid 90000. Code",
    ]
    assert [(f["title"], f["source_text"]) for f in detail["facts"]] == [
        ("Parcel Tracker", "Parcel Tracker"),
        ("Tide Clock", "Tide Clock"),
    ]
    assert [k["url"] for k in detail["links"]] == ["https://example.com/tide"]
    assert "embedding" not in detail["chunks"][0]


def test_content_is_live_only_after_approval(review):
    assert review.live() == ([], [], [])
    assert review.get()["approved_at"] is None

    response = review.approve()

    assert response.status_code == 200
    assert response.json()["approved_at"] is not None
    assert review.live() == (
        ["Paid 90000. Code", "Shows where parcels are."],
        ["Parcel Tracker", "Tide Clock"],
        ["https://example.com/tide"],
    )
    # Approving again changes nothing.
    assert review.approve().json()["approved_at"] == response.json()["approved_at"]


@pytest.mark.parametrize("status", ["queued", "running", "failed"])
def test_an_unfinished_document_cannot_be_approved(review, status):
    # run_after keeps the job loop from picking the queued job up.
    admin(
        "UPDATE ingestion_jobs SET status = :status, run_after = now() + interval '1 hour'",
        status=status,
    )

    assert review.approve().status_code == 409
    assert review.live() == ([], [], [])


def test_processing_again_withdraws_the_approval(review):
    review.approve()

    admin("UPDATE ingestion_jobs SET status = 'queued'")
    press_process(review.client, review.owner)
    wait_for_status(review.client, review.owner, review.id, "done")

    assert review.get()["approved_at"] is None
    assert review.live() == ([], [], [])


def test_excluding_text_also_hides_the_facts_and_links_from_it(review):
    tide = review.get()["chunks"][1]

    assert review.change("chunks", tide, excluded=True).status_code == 200
    review.approve()

    # The Tide Clock fact comes from a heading, which belongs to that chunk.
    assert review.live() == (["Shows where parcels are."], ["Parcel Tracker"], [])


def test_excluding_a_fact_hides_its_links_but_not_the_text(review):
    tide = review.get()["facts"][1]
    review.approve()

    review.change("facts", tide, excluded=True)  # takes effect at once

    chunks, facts, links = review.live()
    assert (len(chunks), facts, links) == (2, ["Parcel Tracker"], [])

    review.change("facts", tide, excluded=False)
    assert review.live()[1] == ["Parcel Tracker", "Tide Clock"]


def test_an_excluded_link_is_not_live(review):
    (link,) = review.get()["links"]

    review.change("links", link, excluded=True)
    review.approve()

    assert review.live()[2] == []


def test_edited_text_is_embedded_and_indexed_again(review):
    chunk = review.get()["chunks"][1]
    review.embedder.texts.clear()

    response = review.change("chunks", chunk, content="Built with queues.")

    assert response.json()["content"] == "Built with queues."
    assert review.embedder.texts == ["Project: p > Tide Clock\nBuilt with queues."]
    ((matches, size),) = admin(
        "SELECT search @@ plainto_tsquery('english', 'queue'), "
        "(embedding::real[])[1] FROM chunks WHERE id = :id",
        id=chunk["id"],
    )
    assert matches and size == len(review.embedder.texts[0])  # the fake's vector


def test_if_embedding_fails_the_text_is_not_changed(review, monkeypatch):
    chunk = review.get()["chunks"][0]

    async def fail(texts):
        raise RuntimeError("provider down")

    monkeypatch.setattr(review.embedder, "embed", fail)

    assert review.change("chunks", chunk, content="New text").status_code == 502
    assert review.get()["chunks"][0]["content"] == "Shows where parcels are."


def test_only_the_fields_sent_are_changed(review):
    fact = review.get()["facts"][0]

    changed = review.change("facts", fact, organization="Example Co", start_date="2021-03").json()
    cleared = review.change("facts", fact, organization=None).json()

    assert (changed["organization"], changed["title"]) == ("Example Co", "Parcel Tracker")
    assert (cleared["organization"], cleared["start_date"]) == (None, "2021-03")


@pytest.mark.parametrize(
    "kind, values",
    [
        ("facts", {"title": ""}),
        ("facts", {"title": None}),
        ("facts", {"start_date": "March 2021"}),
        ("facts", {"owner_id": str(uuid.uuid4())}),
        ("facts", {"source_text": "rewritten"}),
        ("chunks", {"content": ""}),
        ("chunks", {"excluded": None}),
        ("links", {"url": "javascript:alert(1)"}),
    ],
)
def test_bad_changes_are_refused(review, kind, values):
    item = review.get()[kind][0]

    assert review.change(kind, item, **values).status_code == 422
    assert review.get()[kind][0] == item


def test_another_owner_cannot_see_approve_or_change_anything(review):
    detail = review.get()
    sam = {"X-API-Key": make_owner("Sam Example").owner_key}

    assert review.client.get(f"/api/v1/documents/{review.id}", headers=sam).status_code == 404
    assert review.approve(headers=sam).status_code == 404
    for kind in ("chunks", "facts", "links"):
        response = review.change(kind, detail[kind][0], headers=sam, excluded=True)
        assert response.status_code == 404
    assert review.get() == detail


def test_the_chat_key_cannot_review(review):
    chat = {"X-API-Key": review.owner.chat_key}

    assert review.approve(headers=chat).status_code == 403

