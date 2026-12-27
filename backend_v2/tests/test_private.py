"""Private details never get stored. Every person and figure here is made up."""

import asyncio
import json

import pytest

from app import main
from app.ingestion.flags import flags
from app.ingestion.parse import parse_file
from app.ingestion.private import REMOVED, scrub, scrub_blocks
from app.ingestion.reclean import clean_stored
from app.storage.db import create_engine, create_session_factory
from tests.conftest import APP_URL, make_owner
from tests.test_jobs import admin
from tests.fakes import FakeEmbedder, FakeLLM
from tests.test_review import Review

NOTHING = '{"private": []}'


def cut(text, marks=NOTHING):
    (cleaned,), removed = asyncio.run(scrub(FakeLLM("", private=marks), [text]))
    return cleaned, [r.category for r in removed]


@pytest.mark.parametrize(
    "text, category",
    [
        ("My current salary is 158,000 dollars.", "pay"),
        ("CTC: 24 LPA", "pay"),
        ("I am 29, and I write Go.", "age"),
        ("Date of birth: 3 May 1997", "age"),
        ("I have asthma.", "health"),
        ("I am married.", "marital status"),
        ("Marital status: single", "marital status"),
    ],
)
def test_a_plain_statement_is_removed_without_the_models_help(text, category):
    assert cut(text) == (REMOVED, [category])


@pytest.mark.parametrize(
    "text",
    [
        "Built an app that helps people track diabetes.",
        "Cut payroll costs by $40,000 a year.",
        "I am 90 percent sure the cache was the cause.",
        "Jul 2020 - Feb 2023",
        "Married two billing systems into one.",
        "Built a tool for 30 year old mainframes.",
    ],
)
def test_work_that_only_sounds_private_is_kept(text):
    assert cut(text) == (text, [])


def test_the_model_can_point_at_other_wording_and_only_that_sentence_goes():
    marks = json.dumps({"private": [{"line": 1, "category": "age"}]})

    cleaned, found = cut("I like mornings. Thirty next spring. I write Go.", marks)

    assert cleaned == f"I like mornings. {REMOVED} I write Go."
    assert found == ["age"]


def test_a_reply_that_cannot_be_read_stores_nothing_unchecked():
    with pytest.raises((ValueError, KeyError)):
        cut("Anything.", "not json")


def test_blocks_keep_their_numbers_and_the_record_holds_no_removed_text():
    blocks = parse_file("n.md", b"# Notes\n\n## Private\n\nI have asthma.\n\nI write Go.")

    cleaned, removed = asyncio.run(scrub_blocks(FakeLLM(""), blocks))

    assert [b.text for b in cleaned] == ["Notes", "Private", REMOVED, "I write Go."]
    assert removed == [{"category": "health", "place": "Private"}]


def test_every_kind_of_detail_in_a_sentence_is_recorded():
    assert cut("I am 29, I am married, and I have asthma.") == (
        REMOVED,
        ["age", "health", "marital status"],
    )


def test_phone_numbers_and_addresses_are_pointed_out_not_removed():
    text = "Call +1 555 0100 or visit 12 Made Up Street. Jul 2020 - Feb 2023."

    assert cut(text) == (text, [])
    assert flags(text) == ["phone number", "home address"]
    assert flags("Jul 2020 - Feb 2023, 1,000,000 events") == []


@pytest.fixture
def client(migrated_db, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    admin("DELETE FROM ingestion_jobs")  # the queue is shared by all owners
    embedder = FakeEmbedder()
    facts = json.dumps({"facts": [{"kind": "project", "title": "Parcel Tracker", "source_block": 0}]})
    # The model marks the shared test document's "Paid 90000.", its fourth line.
    marks = json.dumps({"private": [{"line": 3, "category": "pay"}]})
    llm = FakeLLM("notes", json_reply=facts, private=marks)
    monkeypatch.setattr(main, "create_llm", lambda s: llm)
    monkeypatch.setattr(main, "create_embedder", lambda s: embedder)
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    monkeypatch.setattr(main.settings, "ingestion_mode", "embedded")
    monkeypatch.setattr(main.settings, "ingestion_poll_seconds", 0.01)
    with TestClient(main.app) as client:
        client.embedder = embedder
        yield client


def test_an_upload_and_a_later_edit_both_leave_no_private_text_behind(client):
    review = Review(client, make_owner("Maya Example"), client.embedder)

    detail = review.get()

    stored = json.dumps(detail) + "".join(client.embedder.texts)
    assert "90000" not in stored  # "Paid 90000." is in the shared test document
    assert {r["category"] for r in detail["removed"]} == {"pay"}
    chunk = detail["chunks"][0]
    changed = review.change("chunks", chunk, content="I have asthma. It tracks parcels.").json()
    assert changed["content"] == f"{REMOVED} It tracks parcels."
    assert not any("asthma" in text for text in client.embedder.texts)


def test_text_stored_earlier_is_listed_then_cleaned(client):
    owner = make_owner("Sam Example")
    review = Review(client, owner, client.embedder)
    chunk = review.get()["chunks"][0]
    marks = json.dumps({"private": [{"line": 0, "category": "age"}]})

    async def clean(apply):
        engine = create_engine(APP_URL)
        found = await clean_stored(
            create_session_factory(engine), FakeLLM("", private=marks), FakeEmbedder(),
            owner.owner_id, apply=apply,
        )
        await engine.dispose()
        return found

    assert asyncio.run(clean(False)) and review.get()["chunks"][0] == chunk

    assert asyncio.run(clean(True))

    after = review.get()
    assert after["chunks"][0]["content"].startswith(REMOVED)
    assert after["removed"][-1]["category"] == "age"
