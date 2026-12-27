"""Opening a cited source. All the data is made up."""

import asyncio
import uuid

import pytest

from app import main
from app.storage.conversations import Turn, load_history, save_turn
from tests.test_chat import URL, ask, client, evidence, owner, read  # noqa: F401 (fixtures)
from tests.conftest import make_owner
from tests.test_jobs import admin
from tests.test_lookups import add, chunk, fact, link


def cite(client, owner, *items, session_id="s1") -> None:
    """Record an answer that cited these."""
    ids = tuple(item.id for item in items)
    turn = Turn("q", "a", "SUPPORTED", ids, ids)
    client.portal.call(save_turn, main.app.state.sessions, owner.owner_id, session_id, turn)


def open_it(client, owner, item, session_id="s1"):
    return client.get(
        f"/api/v1/chat/sources/{item.id}",
        params={"session_id": session_id, "api_key": owner.chat_key},
    )


@pytest.fixture
def chunks(owner):
    items = [
        chunk(0, "Before it.", context="Resume: M > Experience > Contoso"),
        chunk(1, "Built Parcel Tracker.", context="Resume: M > Experience > Northwind"),
        chunk(2, "After it.", context="Resume: M > Experience > Fabrikam"),
        chunk(3, "Another section.", context="Resume: M > Education"),
        chunk(4, "Further off.", context="Resume: M > Education"),
    ]
    add(owner, *items)
    return items


def test_it_returns_only_that_section_with_the_cited_part_marked(client, owner, chunks):
    cite(client, owner, chunks[1])

    response = open_it(client, owner, chunks[1])

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "title": "Resume: M > Experience > Northwind",
        "passages": [
            {"text": "Before it.", "highlighted": False},
            {"text": "Built Parcel Tracker.", "highlighted": True},
            {"text": "After it.", "highlighted": False},
        ],
    }


def test_a_fact_opens_the_passage_it_came_from(client, owner):
    passage = chunk(0, "Engineer at Contoso, 2020 to 2021.")
    passage.first_block, passage.last_block = 3, 6
    role = fact("role", "Engineer", "Contoso")
    role.source_block = 4
    add(owner, passage, role)
    cite(client, owner, role)

    (shown,) = open_it(client, owner, role).json()["passages"]

    assert shown == {"text": passage.content, "highlighted": True}


def test_a_job_named_in_a_heading_opens_the_text_under_it(client, owner):
    passage = chunk(0, "Built a made-up thing.", context="Resume: M > Engineer, Contoso")
    passage.first_block, passage.last_block = 5, 6
    role = fact("role", "Engineer", "Contoso")
    role.source_block = 4  # the heading, which is in no passage
    add(owner, passage, role)
    cite(client, owner, role)

    (shown,) = open_it(client, owner, role).json()["passages"]

    assert shown == {"text": passage.content, "highlighted": True}


def test_a_heading_with_nothing_under_it_shows_the_fact_not_the_next_section(client, owner):
    other = chunk(0, "Somebody else's work.", context="Resume: M > Designer, Fabrikam")
    other.first_block, other.last_block = 8, 9
    role = fact("role", "Engineer", "Contoso", "2020", "2021", summary="Paid 90,000 there.")
    role.source_block = 4
    add(owner, other, role)
    cite(client, owner, role)

    response = open_it(client, owner, role).json()

    assert response["title"] == "From their documents"
    assert response["passages"][0]["text"] == "Engineer at Contoso\n2020 to 2021\n(pay details removed)"


def test_only_what_was_cited_to_this_session_can_be_opened(client, owner, chunks):
    cite(client, owner, chunks[1])

    assert open_it(client, owner, chunks[3]).status_code == 404  # not cited
    assert open_it(client, owner, chunks[1], session_id="other").status_code == 404


def test_another_owner_cannot_open_it(client, owner, chunks):
    sam = make_owner("Sam Example")
    cite(client, owner, chunks[1])
    cite(client, sam, chunks[1])  # even if Sam's history somehow held the ID

    assert open_it(client, sam, chunks[1]).status_code == 404


@pytest.mark.parametrize(
    "withdraw",
    [
        "UPDATE chunks SET excluded = true WHERE id = :id",
        "UPDATE documents SET approved_at = NULL WHERE id = "
        "(SELECT document_id FROM chunks WHERE id = :id)",
        "DELETE FROM documents WHERE id = (SELECT document_id FROM chunks WHERE id = :id)",
    ],
)
def test_what_the_owner_withdraws_can_no_longer_be_opened(client, owner, chunks, withdraw):
    cite(client, owner, chunks[1])
    assert open_it(client, owner, chunks[1]).status_code == 200

    admin(withdraw, id=chunks[1].id)

    assert open_it(client, owner, chunks[1]).status_code == 404


def test_excluded_neighbors_are_left_out(client, owner):
    items = [chunk(0, "Hidden.", excluded=True), chunk(1, "Shown.")]
    add(owner, *items)
    cite(client, owner, items[1])

    assert [p["text"] for p in open_it(client, owner, items[1]).json()["passages"]] == ["Shown."]


def test_a_link_has_no_section_to_open(client, owner):
    item = link("https://example.com/demo", "Demo")
    add(owner, item)
    cite(client, owner, item)

    assert open_it(client, owner, item).status_code == 404


def test_it_needs_the_chat_key_and_a_session(client, owner):
    path = f"/api/v1/chat/sources/{uuid.uuid4()}"

    assert client.get(path, params={"session_id": "s1"}).status_code == 401
    assert client.get(path, params={"api_key": owner.chat_key}).status_code == 422


def test_what_an_answer_cites_can_be_opened(client, owner, evidence):
    """The whole path: ask, then open the source that came back."""
    events, _ = read(ask(client, owner))
    (source_id,) = [e["source_id"] for e in dict(events)["answer_metadata"]["evidence"]]
    history = client.portal.call(load_history, main.app.state.sessions, owner.owner_id, "s1")

    assert [str(i) for i in history[0].cited] == [source_id]
