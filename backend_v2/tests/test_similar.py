"""Matching facts across documents. Every person, place and job here is made up."""

from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from app import main
from app.similar import similar
from tests.conftest import APP_URL, make_owner
from tests.test_lookups import add, fact, link

URL = "/api/v1/similar"


@dataclass
class E:
    title: str
    organization: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    kind: str = "role"
    is_current: bool = False


SAME = [
    # The employer and title written differently.
    (
        E("Web Applications Developer", "Acme Media.net", "2021-08", "2024-05"),
        E("Web Application Developer", "Media.net", "2022-01", "2024-07"),
    ),
    (
        E("Web Applications Developer", "Acme Media.net", "2021-08", "2024-05"),
        E("Associate Web Application Developer", None, "2021-08", "2022-01"),
    ),
    # Different employer names, but the same dates.
    (
        E("Full Stack Engineer", "UX Northtown", "2025-09", "2026-05"),
        E("Full-stack Developer", "Southtown Polytechnic Institute", "2025-09", "2026-05"),
    ),
    # Only the year in one of them.
    (
        E("AI Automation Engineer", "SPI MME", "2025-05", "2025-07"),
        E("AI Automation Engineer at MME", "Southtown Institute", "2025", "2025"),
    ),
    (
        E("M.S. Computer Science", "Southtown Institute", "2024-08", "2026-05", "education"),
        E("Master of Science - MS, Computer Science", "Southtown Institute", "2024", "2026", "education"),
    ),
    (
        E("B.E. Computer Engineering", "University of Madeup", "2017-07", "2021-05", "education"),
        E("Bachelor of Engineering - BE, Computer Engineering", None, "2017", "2021", "education"),
    ),
]

DIFFERENT = [
    # Two real jobs with similar titles, overlapping in time.
    (
        E("AI and Software Engineer", "Wardrobe App", "2025-06", "2025-12"),
        E("AI Automation Engineer", "SPI MME", "2025-05", "2025-07"),
    ),
    # The same title, years apart.
    (
        E("Frontend Web Developer", "Valley India", "2019", "2019"),
        E("Web Applications Developer", "Acme Media.net", "2021-08", "2024-05"),
    ),
    (
        E("M.S. Computer Science", "Southtown Institute", "2024", "2026", "education"),
        E("B.E. Computer Engineering", "University of Madeup", "2017", "2021", "education"),
    ),
    (E("Learning Assistant"), E("Graduate Coordinator")),
    (E("Parcel Tracker", kind="project"), E("Invoice Tracker", kind="project")),
    (E("Parcel Tracker", kind="project"), E("Parcel Tracker", kind="achievement")),
]


@pytest.mark.parametrize(("a", "b"), SAME)
def test_the_same_thing_written_differently_matches(a, b):
    assert similar(a, b) and similar(b, a)


@pytest.mark.parametrize(("a", "b"), DIFFERENT)
def test_different_things_do_not_match(a, b):
    assert not similar(a, b) and not similar(b, a)


@pytest.fixture
def client(migrated_db, monkeypatch):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    with TestClient(main.app) as client:
        yield client


def key(owner):
    return {"X-API-Key": owner.owner_key}


def job(title, organization, end="2024-05"):
    return fact("role", title, organization=organization, start="2021-08", end=end)


def two_documents(owner):
    """Each call to add() makes its own approved document."""
    first, other = job("Web Developer", "Acme"), job("Barista", "Beans")
    second = job("Web Developer", "Acme", end="2024-07")
    add(owner, first, other)
    add(owner, second)
    return first, second


def groups(client, owner):
    return client.get(URL, headers=key(owner)).json()


def test_one_job_in_two_documents_is_grouped_with_what_differs(client):
    owner = make_owner("Maya Example")
    first, second = two_documents(owner)

    (found,) = groups(client, owner)

    assert found["kind"] == "role" and found["differs"] == ["end_date"]
    assert [entry["id"] for entry in found["entries"]] == [str(first.id), str(second.id)]
    assert all(entry["filename"] and entry["approved"] for entry in found["entries"])


def test_leaving_one_out_or_keeping_both_ends_the_group(client):
    owner = make_owner("Maya Example")
    first, second = two_documents(owner)
    path = f"/api/v1/documents/{second.document_id}/facts/{second.id}"

    client.patch(path, json={"excluded": True}, headers=key(owner))
    assert groups(client, owner) == []
    client.patch(path, json={"excluded": False}, headers=key(owner))
    assert len(groups(client, owner)) == 1

    ids = {"fact_ids": [str(first.id), str(second.id)]}
    assert client.post(f"{URL}/keep-both", json=ids, headers=key(owner)).status_code == 204
    assert client.post(f"{URL}/keep-both", json=ids, headers=key(owner)).status_code == 204
    assert groups(client, owner) == []


def test_one_owner_cannot_see_or_settle_another_owners_entries(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    first, second = two_documents(maya)
    ids = {"fact_ids": [str(first.id), str(second.id)]}

    assert groups(client, sam) == []
    assert client.post(f"{URL}/keep-both", json=ids, headers=key(sam)).status_code == 404
    assert len(groups(client, maya)) == 1


def test_each_entry_shows_the_links_it_would_take_with_it(client):
    owner = make_owner("Maya Example")
    first = job("Web Developer", "Acme")
    add(owner, first, link("https://example.com/work", "Work", fact_id=first.id))
    add(owner, job("Web Developer", "Acme"))

    (found,) = groups(client, owner)

    assert [e["links"] for e in found["entries"]] == [["https://example.com/work"], []]
